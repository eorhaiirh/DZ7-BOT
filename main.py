import os
import json
from datetime import datetime
from zoneinfo import ZoneInfo

import discord
from discord.ext import commands
from discord import app_commands

# ==================================================
# CONFIGURAÇÕES GERAIS
# ==================================================

TOKEN = os.getenv("DISCORD_TOKEN")
FUSO = ZoneInfo("America/Recife")

# Canais
REPORT_CHANNEL_ID = 1578005383555981373
WELCOME_CHANNEL_ID = 1577901218297020578
REQUEST_CHANNEL_ID = 1579952426394460180
APPROVAL_CHANNEL_ID = 1579973771605844080

# Categoria
FAMILY_CATEGORY_ID = 1577903650234179596

# Cargos
ROLES = {
    "Líder": 1579355787724329102,
    "Sub-líder": 1579957901538234509,
    "Gerente": 1579958501336162435,
    "Recrutador": 1579958891926790378,
    "Confidente": 1579959121950670888,
    "Soldado": 1579959691402813601,
    "Novato": 1579959819706703907
}

# Quem pode aprovar solicitações
APPROVER_ROLE_IDS = {
    ROLES["Líder"],
    ROLES["Sub-líder"],
    ROLES["Gerente"]
}

# Arquivos de dados
POINTS_FILE = "pontos.json"
REQUESTS_FILE = "solicitacoes.json"
CONFIG_FILE = "configuracao.json"

# ==================================================
# INTENTS E BOT
# ==================================================

intents = discord.Intents.default()
intents.members = True

class DZ7Bot(commands.Bot):
    async def setup_hook(self):
        carregar_pontos()
        carregar_solicitacoes()
        carregar_configuracao()

        # Painel permanente de solicitação
        self.add_view(SolicitarCargoView())

        # Recupera os botões das solicitações pendentes
        for user_id, dados in solicitacoes.items():
            if dados.get("status") == "pendente":
                message_id = dados.get("message_id")
                if message_id:
                    self.add_view(
                        PainelAprovacao(int(user_id)),
                        message_id=int(message_id)
                    )

        await self.tree.sync()

bot = DZ7Bot(command_prefix="!", intents=intents)

pontos = {}
solicitacoes = {}
configuracao = {}
painel_publicado = False

# ==================================================
# ARQUIVOS
# ==================================================

def carregar_json(caminho):
    try:
        with open(caminho, "r", encoding="utf-8") as arquivo:
            return json.load(arquivo)
    except (FileNotFoundError, json.JSONDecodeError):
        return {}

def salvar_json(caminho, dados):
    with open(caminho, "w", encoding="utf-8") as arquivo:
        json.dump(dados, arquivo, ensure_ascii=False, indent=4)

def carregar_pontos():
    global pontos
    pontos = carregar_json(POINTS_FILE)

def salvar_pontos():
    salvar_json(POINTS_FILE, pontos)

def carregar_solicitacoes():
    global solicitacoes
    solicitacoes = carregar_json(REQUESTS_FILE)

def salvar_solicitacoes():
    salvar_json(REQUESTS_FILE, solicitacoes)

def carregar_configuracao():
    global configuracao
    configuracao = carregar_json(CONFIG_FILE)

def salvar_configuracao():
    salvar_json(CONFIG_FILE, configuracao)

# ==================================================
# FUNÇÕES AUXILIARES
# ==================================================

def tem_permissao_aprovar(interaction):
    if not isinstance(interaction.user, discord.Member):
        return False

    return any(
        role.id in APPROVER_ROLE_IDS
        for role in interaction.user.roles
    )

async def buscar_canal(canal_id):
    canal = bot.get_channel(canal_id)

    if canal is None:
        try:
            canal = await bot.fetch_channel(canal_id)
        except discord.HTTPException:
            return None

    return canal

# ==================================================
# FORMULÁRIO DE SOLICITAÇÃO DE CARGO
# ==================================================

class FormularioSolicitacao(discord.ui.Modal, title="SOLICITAÇÃO DE CARGO — DZ7"):

    nome = discord.ui.TextInput(
        label="Seu nome no RP",
        placeholder="Digite seu nome",
        max_length=80
    )

    identificacao = discord.ui.TextInput(
        label="Seu ID no RP",
        placeholder="Digite seu ID",
        max_length=30
    )

    apresentacao = discord.ui.TextInput(
        label="Apresente-se à família",
        placeholder="Conte um pouco sobre você e sua disponibilidade",
        style=discord.TextStyle.paragraph,
        min_length=5,
        max_length=500
    )

    async def on_submit(self, interaction: discord.Interaction):
        usuario = str(interaction.user.id)

        if usuario in solicitacoes:
            if solicitacoes[usuario].get("status") == "pendente":
                await interaction.response.send_message(
                    "Você já possui uma solicitação aguardando avaliação.",
                    ephemeral=True
                )
                return

        canal = await buscar_canal(APPROVAL_CHANNEL_ID)

        if canal is None:
            await interaction.response.send_message(
                "Não consegui acessar o canal de aprovação. Avise a liderança.",
                ephemeral=True
            )
            return

        agora = datetime.now(FUSO)

        embed = discord.Embed(
            title="NOVA SOLICITAÇÃO DE CARGO",
            description="Uma pessoa deseja fazer parte oficialmente do REAL DZ7.",
            color=discord.Color.red(),
            timestamp=agora
        )

        embed.add_field(name="Nome no RP", value=str(self.nome), inline=True)
        embed.add_field(name="ID no RP", value=str(self.identificacao), inline=True)
        embed.add_field(
            name="Integrante no Discord",
            value=f"{interaction.user.mention}\n`{interaction.user.id}`",
            inline=False
        )
        embed.add_field(
            name="Apresentação",
            value=str(self.apresentacao),
            inline=False
        )
        embed.add_field(name="Situação", value="Aguardando avaliação", inline=False)

        view = PainelAprovacao(interaction.user.id)

        try:
            mensagem = await canal.send(
                content="🔴 **AVALIAÇÃO DA LIDERANÇA**",
                embed=embed,
                view=view
            )
        except discord.HTTPException:
            await interaction.response.send_message(
                "Não consegui enviar sua solicitação. Avise a liderança.",
                ephemeral=True
            )
            return

        solicitacoes[usuario] = {
            "nome": str(self.nome),
            "id_rp": str(self.identificacao),
            "apresentacao": str(self.apresentacao),
            "status": "pendente",
            "data": agora.isoformat(),
            "message_id": mensagem.id,
            "selected_role_id": None
        }
        salvar_solicitacoes()

        await interaction.response.send_message(
            "Sua solicitação foi enviada! Aguarde a avaliação da liderança. 🔴",
            ephemeral=True
        )

# ==================================================
# BOTÃO PARA ABRIR O FORMULÁRIO
# ==================================================

class BotaoSolicitar(discord.ui.Button):
    def __init__(self):
        super().__init__(
            label="SOLICITAR CARGO",
            style=discord.ButtonStyle.danger,
            emoji="📋",
            custom_id="dz7:solicitar"
        )

    async def callback(self, interaction: discord.Interaction):
        usuario = str(interaction.user.id)

        if usuario in solicitacoes:
            if solicitacoes[usuario].get("status") == "pendente":
                await interaction.response.send_message(
                    "Sua solicitação já está aguardando avaliação.",
                    ephemeral=True
                )
                return

        await interaction.response.send_modal(FormularioSolicitacao())

class SolicitarCargoView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)
        self.add_item(BotaoSolicitar())

# ==================================================
# SELETOR DE CARGO PARA A LIDERANÇA
# ==================================================

class SeletorCargo(discord.ui.Select):
    def __init__(self, applicant_id):
        self.applicant_id = applicant_id

        options = [
            discord.SelectOption(label=nome, value=str(role_id))
            for nome, role_id in ROLES.items()
        ]

        super().__init__(
            placeholder="Escolha o cargo para este integrante",
            min_values=1,
            max_values=1,
            options=options,
            custom_id=f"dz7:role:{applicant_id}"
        )

    async def callback(self, interaction: discord.Interaction):
        if not tem_permissao_aprovar(interaction):
            await interaction.response.send_message(
                "Você não tem autorização para escolher cargos.",
                ephemeral=True
            )
            return

        usuario = str(self.applicant_id)
        dados = solicitacoes.get(usuario)

        if not dados or dados.get("status") != "pendente":
            await interaction.response.send_message(
                "Esta solicitação não está mais pendente.",
                ephemeral=True
            )
            return

        role_id = int(self.values[0])
        dados["selected_role_id"] = role_id
        salvar_solicitacoes()

        nome_cargo = next(
            nome for nome, valor in ROLES.items()
            if valor == role_id
        )

        await interaction.response.send_message(
            f"Cargo selecionado: **{nome_cargo}**. "
            "Agora a liderança pode aprovar.",
            ephemeral=True
        )

# ==================================================
# BOTÃO DE APROVAÇÃO
# ==================================================

class BotaoAprovar(discord.ui.Button):
    def __init__(self, applicant_id):
        self.applicant_id = applicant_id

        super().__init__(
            label="APROVAR",
            style=discord.ButtonStyle.success,
            emoji="✅",
            custom_id=f"dz7:aprovar:{applicant_id}"
        )

    async def callback(self, interaction: discord.Interaction):
        if not tem_permissao_aprovar(interaction):
            await interaction.response.send_message(
                "Você não tem autorização para aprovar integrantes.",
                ephemeral=True
            )
            return

        usuario = str(self.applicant_id)
        dados = solicitacoes.get(usuario)

        if not dados or dados.get("status") != "pendente":
            await interaction.response.send_message(
                "Esta solicitação não está mais pendente.",
                ephemeral=True
            )
            return

        role_id = dados.get("selected_role_id")

        if not role_id:
            await interaction.response.send_message(
                "Selecione primeiro o cargo que será atribuído.",
                ephemeral=True
            )
            return

        guild = interaction.guild

        if guild is None:
            await interaction.response.send_message(
                "Não consegui identificar o servidor.",
                ephemeral=True
            )
            return

        membro = guild.get_member(self.applicant_id)

        if membro is None:
            try:
                membro = await guild.fetch_member(self.applicant_id)
            except discord.HTTPException:
                await interaction.response.send_message(
                    "O integrante não está mais no servidor.",
                    ephemeral=True
                )
                return

        cargo = guild.get_role(int(role_id))

        if cargo is None:
            await interaction.response.send_message(
                "Não encontrei o cargo selecionado. Confira o ID do cargo.",
                ephemeral=True
            )
            return

        cargos_familia = [
            guild.get_role(valor)
            for valor in ROLES.values()
        ]
        cargos_familia = [r for r in cargos_familia if r is not None]

        try:
            remover = [
                r for r in membro.roles
                if r.id in ROLES.values()
            ]

            if remover:
                await membro.remove_roles(
                    *remover,
                    reason="Atualização de cargo pelo sistema DZ7"
                )

            await membro.add_roles(
                cargo,
                reason=f"Aprovado por {interaction.user}"
            )

        except discord.Forbidden:
            await interaction.response.send_message(
                "Não consegui atribuir o cargo. Verifique se o cargo do bot "
                "está acima do cargo escolhido e se ele tem Gerenciar Cargos.",
                ephemeral=True
            )
            return
        except discord.HTTPException:
            await interaction.response.send_message(
                "O Discord não permitiu concluir a alteração. Tente novamente.",
                ephemeral=True
            )
            return

        dados["status"] = "aprovado"
        dados["cargo_atribuido"] = cargo.id
        dados["aprovado_por"] = interaction.user.id
        dados["data_aprovacao"] = datetime.now(FUSO).isoformat()
        salvar_solicitacoes()

        embed = interaction.message.embeds[0]
        embed.color = discord.Color.green()
        embed.add_field(
            name="Resultado",
            value=f"✅ Aprovado para o cargo **{cargo.name}**",
            inline=False
        )
        embed.add_field(
            name="Responsável pela aprovação",
            value=interaction.user.mention,
            inline=False
        )

        await interaction.message.edit(embed=embed, view=None)

        try:
            await membro.send(
                f"🔴 **Sua entrada no REAL DZ7 foi aprovada!**\n"
                f"Seu cargo é: **{cargo.name}**.\n"
                "Seja bem-vindo oficialmente à família!"
            )
        except discord.Forbidden:
            pass

        await interaction.response.send_message(
            f"Integrante aprovado! Cargo **{cargo.name}** atribuído.",
            ephemeral=True
        )

# ==================================================
# BOTÃO DE RECUSA
# ==================================================

class BotaoRecusar(discord.ui.Button):
    def __init__(self, applicant_id):
        self.applicant_id = applicant_id

        super().__init__(
            label="RECUSAR",
            style=discord.ButtonStyle.danger,
            emoji="❌",
            custom_id=f"dz7:recusar:{applicant_id}"
        )

    async def callback(self, interaction: discord.Interaction):
        if not tem_permissao_aprovar(interaction):
            await interaction.response.send_message(
                "Você não tem autorização para recusar solicitações.",
                ephemeral=True
            )
            return

        usuario = str(self.applicant_id)
        dados = solicitacoes.get(usuario)

        if not dados or dados.get("status") != "pendente":
            await interaction.response.send_message(
                "Esta solicitação não está mais pendente.",
                ephemeral=True
            )
            return

        dados["status"] = "recusado"
        dados["recusado_por"] = interaction.user.id
        dados["data_recusa"] = datetime.now(FUSO).isoformat()
        salvar_solicitacoes()

        embed = interaction.message.embeds[0]
        embed.color = discord.Color.dark_red()
        embed.add_field(
            name="Resultado",
            value=f"❌ Solicitação recusada por {interaction.user.mention}",
            inline=False
        )

        await interaction.message.edit(embed=embed, view=None)

        try:
            membro = await interaction.guild.fetch_member(self.applicant_id)
            await membro.send(
                "Sua solicitação para entrar oficialmente no REAL DZ7 "
                "não foi aprovada neste momento. Procure a liderança "
                "se precisar de esclarecimentos."
            )
        except (discord.Forbidden, discord.HTTPException):
            pass

        await interaction.response.send_message(
            "Solicitação recusada.",
            ephemeral=True
        )

# ==================================================
# PAINEL DE APROVAÇÃO
# ==================================================

class PainelAprovacao(discord.ui.View):
    def __init__(self, applicant_id):
        super().__init__(timeout=None)
        self.add_item(SeletorCargo(applicant_id))
        self.add_item(BotaoAprovar(applicant_id))
        self.add_item(BotaoRecusar(applicant_id))

# ==================================================
# PAINEL AUTOMÁTICO NO CANAL DE SOLICITAÇÃO
# ==================================================

async def garantir_painel_solicitacao():
    canal = await buscar_canal(REQUEST_CHANNEL_ID)

    if canal is None:
        print("Não consegui acessar o canal de solicitação.")
        return

    painel_id = configuracao.get("painel_solicitacao_id")

    if painel_id:
        try:
            mensagem = await canal.fetch_message(int(painel_id))
            await mensagem.edit(
                content=(
                    "🔴 **CENTRAL DE SOLICITAÇÃO DE CARGO — REAL DZ7**\n\n"
                    "Para entrar oficialmente na família, clique no botão "
                    "abaixo e preencha seus dados.\n\n"
                    "A liderança avaliará sua solicitação e definirá seu cargo.\n\n"
                    "**LEALDADE • RESPEITO • UNIÃO**"
                ),
                view=SolicitarCargoView()
            )
            return
        except discord.NotFound:
            pass
        except discord.HTTPException:
            print("Não consegui atualizar o painel de solicitação.")
            return

    try:
        mensagem = await canal.send(
            "🔴 **CENTRAL DE SOLICITAÇÃO DE CARGO — REAL DZ7**\n\n"
            "Para entrar oficialmente na família, clique no botão "
            "abaixo e preencha seus dados.\n\n"
            "A liderança avaliará sua solicitação e definirá seu cargo.\n\n"
            "**LEALDADE • RESPEITO • UNIÃO**",
            view=SolicitarCargoView()
        )

        configuracao["painel_solicitacao_id"] = mensagem.id
        salvar_configuracao()

    except discord.HTTPException:
        print("Não consegui publicar o painel de solicitação.")

# ==================================================
# BOAS-VINDAS AUTOMÁTICAS
# ==================================================

@bot.event
async def on_member_join(member):
    canal = await buscar_canal(WELCOME_CHANNEL_ID)

    if canal is None:
        print("Não consegui acessar o canal de boas-vindas.")
        return

    embed = discord.Embed(
        title="🔴 BEM-VINDO AO REAL DZ7",
        description=(
            f"Seja muito bem-vindo, {member.mention}!\n\n"
            "Para fazer parte oficialmente da família:\n\n"
            "1. Acesse <#1579952426394460180>.\n"
            "2. Clique em **SOLICITAR CARGO**.\n"
            "3. Preencha seus dados.\n"
            "4. Aguarde a avaliação da liderança.\n\n"
            "Após a aprovação, você receberá seu cargo e acesso "
            "à Central da Família.\n\n"
            "**LEALDADE • RESPEITO • UNIÃO**"
        ),
        color=discord.Color.red(),
        timestamp=datetime.now(FUSO)
    )

    embed.set_thumbnail(url=member.display_avatar.url)

    try:
        await canal.send(embed=embed)
    except discord.HTTPException:
        print("Não consegui enviar a mensagem de boas-vindas.")

# ==================================================
# EVENTO DE CONEXÃO
# ==================================================

@bot.event
async def on_ready():
    global painel_publicado

    print(f"DZ7 BOT conectado como {bot.user}")

    if not painel_publicado:
        await garantir_painel_solicitacao()
        painel_publicado = True

# ==================================================
# SISTEMA DE PONTO — FORMULÁRIO INICIAL
# ==================================================

class FormularioPonto(discord.ui.Modal, title="REGISTRO DE PONTO"):

    nome = discord.ui.TextInput(
        label="Seu nome",
        placeholder="Digite seu nome",
        max_length=80
    )

    identificacao = discord.ui.TextInput(
        label="Seu ID",
        placeholder="Digite seu ID no RP",
        max_length=30
    )

    async def on_submit(self, interaction: discord.Interaction):
        usuario = str(interaction.user.id)

        if usuario in pontos:
            await interaction.response.send_message(
                "Você já possui um ponto em andamento. Use /finalizar.",
                ephemeral=True
            )
            return

        inicio = datetime.now(FUSO)

        pontos[usuario] = {
            "nome": str(self.nome),
            "id": str(self.identificacao),
            "inicio": inicio.isoformat()
        }
        salvar_pontos()

        await interaction.response.send_message(
            f"**Ponto iniciado com sucesso!**\n"
            f"Nome: {self.nome}\n"
            f"ID: {self.identificacao}\n"
            f"Início: {inicio.strftime('%d/%m/%Y às %H:%M:%S')}",
            ephemeral=True
        )

# ==================================================
# SISTEMA DE PONTO — FORMULÁRIO DE FINALIZAÇÃO
# ==================================================

class FormularioFinalizar(discord.ui.Modal, title="RELATÓRIO DE ATIVIDADES"):

    resumo = discord.ui.TextInput(
        label="O que você fez hoje?",
        placeholder="Descreva suas atividades, locais, quantidades e ações...",
        style=discord.TextStyle.paragraph,
        min_length=5,
        max_length=1000
    )

    observacoes = discord.ui.TextInput(
        label="Observações extras (opcional)",
        placeholder="Informações adicionais",
        style=discord.TextStyle.paragraph,
        required=False,
        max_length=500
    )

    async def on_submit(self, interaction: discord.Interaction):
        usuario = str(interaction.user.id)

        if usuario not in pontos:
            await interaction.response.send_message(
                "Você não possui um ponto iniciado. Use /ponto primeiro.",
                ephemeral=True
            )
            return

        registro = pontos[usuario]
        inicio = datetime.fromisoformat(registro["inicio"])
        fim = datetime.now(FUSO)
        duracao = fim - inicio

        horas, resto = divmod(int(duracao.total_seconds()), 3600)
        minutos, segundos = divmod(resto, 60)

        canal = await buscar_canal(REPORT_CHANNEL_ID)

        if canal is None:
            await interaction.response.send_message(
                "Não consegui acessar o canal de relatórios. Avise a liderança.",
                ephemeral=True
            )
            return

        embed = discord.Embed(
            title="RELATÓRIO DE ATIVIDADES — DZ7",
            color=discord.Color.red(),
            timestamp=fim
        )

        embed.add_field(name="Integrante", value=registro["nome"], inline=True)
        embed.add_field(name="ID no RP", value=registro["id"], inline=True)
        embed.add_field(name="Discord", value=interaction.user.mention, inline=False)

        embed.add_field(
            name="Início",
            value=inicio.strftime("%d/%m/%Y às %H:%M:%S"),
            inline=True
        )

        embed.add_field(
            name="Finalização",
            value=fim.strftime("%d/%m/%Y às %H:%M:%S"),
            inline=True
        )

        embed.add_field(
            name="Tempo de atividade",
            value=f"{horas}h {minutos}min {segundos}s",
            inline=False
        )

        embed.add_field(
            name="Relatório do dia",
            value=str(self.resumo),
            inline=False
        )

        if str(self.observacoes).strip():
            embed.add_field(
                name="Observações",
                value=str(self.observacoes),
                inline=False
            )

        try:
            await canal.send(embed=embed)
        except discord.HTTPException:
            await interaction.response.send_message(
                "Não consegui enviar o relatório. Verifique as permissões do bot.",
                ephemeral=True
            )
            return

        del pontos[usuario]
        salvar_pontos()

        await interaction.response.send_message(
            "Ponto finalizado e relatório enviado para a liderança!",
            ephemeral=True
        )

# ==================================================
# COMANDO /PONTO
# ==================================================

@bot.tree.command(
    name="ponto",
    description="Iniciar seu registro de atividades"
)
async def ponto(interaction: discord.Interaction):
    usuario = str(interaction.user.id)

    if usuario in pontos:
        await interaction.response.send_message(
            "Você já tem um ponto em andamento. Use /finalizar.",
            ephemeral=True
        )
        return

    await interaction.response.send_modal(FormularioPonto())

# ==================================================
# COMANDO /FINALIZAR
# ==================================================

@bot.tree.command(
    name="finalizar",
    description="Finalizar o ponto e enviar seu relatório"
)
async def finalizar(interaction: discord.Interaction):
    usuario = str(interaction.user.id)

    if usuario not in pontos:
        await interaction.response.send_message(
            "Você ainda não iniciou seu ponto. Use /ponto.",
            ephemeral=True
        )
        return

    await interaction.response.send_modal(FormularioFinalizar())

# ==================================================
# INICIAR BOT
# ==================================================

if not TOKEN:
    raise RuntimeError("O segredo DISCORD_TOKEN não foi encontrado.")

bot.run(TOKEN)
