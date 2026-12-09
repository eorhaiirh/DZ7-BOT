import os
from dotenv import load_dotenv
load_dotenv()

import json
from datetime import datetime
from zoneinfo import ZoneInfo

import discord
from discord.ext import commands
from discord import app_commands

# ==================================================
# CONFIGURAÇÕES
# ==================================================

TOKEN = os.getenv("DISCORD_TOKEN")
FUSO = ZoneInfo("America/Recife")

REPORT_CHANNEL_ID = 1578005383555981373
WELCOME_CHANNEL_ID = 1577901218297020578
REQUEST_CHANNEL_ID = 1579952426394460180
APPROVAL_CHANNEL_ID = 1579973771605844080
FINANCE_CHANNEL_ID = 1579995349513412608

FAMILY_CATEGORY_ID = 1577903650234179596

ROLES = {
    "Líder": 1579355787724329102,
    "Sub-líder": 1579957901538234509,
    "Gerente": 1579958501336162435,
    "Recrutador": 1579958891926790378,
    "Confidente": 1579959121950670888,
    "Soldado": 1579959691402813601,
    "Novato": 1579959819706703907
}

APPROVER_ROLE_IDS = {
    ROLES["Líder"],
    ROLES["Sub-líder"],
    ROLES["Gerente"]
}

POINTS_FILE = "pontos.json"
REQUESTS_FILE = "solicitacoes.json"
CONFIG_FILE = "configuracao.json"
FINANCE_FILE = "financeiro.json"

# ==================================================
# DADOS
# ==================================================

def carregar_json(caminho, padrao=None):
    if padrao is None:
        padrao = {}

    try:
        with open(caminho, "r", encoding="utf-8") as arquivo:
            return json.load(arquivo)
    except (FileNotFoundError, json.JSONDecodeError):
        return padrao


def salvar_json(caminho, dados):
    with open(caminho, "w", encoding="utf-8") as arquivo:
        json.dump(dados, arquivo, ensure_ascii=False, indent=4)


pontos = carregar_json(POINTS_FILE)
solicitacoes = carregar_json(REQUESTS_FILE)
configuracao = carregar_json(CONFIG_FILE)
financeiro = carregar_json(FINANCE_FILE, {
    "solicitacoes": {},
    "movimentos": []
})

# ==================================================
# BOT
# ==================================================

intents = discord.Intents.default()
intents.members = True

class DZ7Bot(commands.Bot):
    async def setup_hook(self):
        self.add_view(SolicitarCargoView())

        for user_id, dados in solicitacoes.items():
            if dados.get("status") == "pendente" and dados.get("message_id"):
                self.add_view(
                    PainelAprovacao(int(user_id)),
                    message_id=int(dados["message_id"])
                )

        for pedido_id, dados in financeiro["solicitacoes"].items():
            if dados.get("status") == "pendente" and dados.get("message_id"):
                self.add_view(
                    PainelFinanceiro(pedido_id),
                    message_id=int(dados["message_id"])
                )

        await self.tree.sync()


bot = DZ7Bot(command_prefix="!", intents=intents)
painel_publicado = False

# ==================================================
# FUNÇÕES AUXILIARES
# ==================================================

def salvar_pontos():
    salvar_json(POINTS_FILE, pontos)


def salvar_solicitacoes():
    salvar_json(REQUESTS_FILE, solicitacoes)


def salvar_configuracao():
    salvar_json(CONFIG_FILE, configuracao)


def salvar_financeiro():
    salvar_json(FINANCE_FILE, financeiro)


def agora():
    return datetime.now(FUSO)


def tem_permissao_aprovar(interaction):
    if not isinstance(interaction.user, discord.Member):
        return False

    return any(
        cargo.id in APPROVER_ROLE_IDS
        for cargo in interaction.user.roles
    )


def exigir_lideranca():
    async def predicate(interaction: discord.Interaction):
        if not tem_permissao_aprovar(interaction):
            raise app_commands.CheckFailure(
                "Este comando é exclusivo da liderança."
            )
        return True
    return app_commands.check(predicate)


async def buscar_canal(canal_id):
    canal = bot.get_channel(canal_id)

    if canal is None:
        try:
            canal = await bot.fetch_channel(canal_id)
        except discord.HTTPException:
            return None

    return canal


def formatar_dinheiro(valor):
    return f"R$ {valor:.2f}".replace(".", ",")


# ==================================================
# CADASTRO DE MEMBROS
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

    nivel = discord.ui.TextInput(
        label="Seu nível no RP",
        placeholder="Informe seu nível atual",
        max_length=10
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
                "Não consegui acessar o canal de aprovação.",
                ephemeral=True
            )
            return

        momento = agora()

        embed = discord.Embed(
            title="NOVA SOLICITAÇÃO — REAL DZ7",
            description="Uma pessoa deseja entrar oficialmente para a família.",
            color=discord.Color.red(),
            timestamp=momento
        )

        embed.add_field(name="Nome RP", value=str(self.nome), inline=True)
        embed.add_field(name="ID RP", value=str(self.identificacao), inline=True)
        embed.add_field(name="Nível RP", value=str(self.nivel), inline=True)
        embed.add_field(
            name="Integrante",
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
                "Não consegui enviar sua solicitação.",
                ephemeral=True
            )
            return

        solicitacoes[usuario] = {
            "nome": str(self.nome),
            "id_rp": str(self.identificacao),
            "nivel": str(self.nivel),
            "apresentacao": str(self.apresentacao),
            "status": "pendente",
            "data": momento.isoformat(),
            "message_id": mensagem.id,
            "selected_role_id": None
        }
        salvar_solicitacoes()

        await interaction.response.send_message(
            "Sua solicitação foi enviada! Aguarde a avaliação da liderança. 🔴",
            ephemeral=True
        )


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


class SeletorCargo(discord.ui.Select):
    def __init__(self, applicant_id):
        self.applicant_id = applicant_id

        options = [
            discord.SelectOption(label=nome, value=str(role_id))
            for nome, role_id in ROLES.items()
        ]

        super().__init__(
            placeholder="Escolha o cargo do integrante",
            min_values=1,
            max_values=1,
            options=options,
            custom_id=f"dz7:role:{applicant_id}"
        )

    async def callback(self, interaction: discord.Interaction):
        if not tem_permissao_aprovar(interaction):
            await interaction.response.send_message(
                "Você não tem autorização.",
                ephemeral=True
            )
            return

        dados = solicitacoes.get(str(self.applicant_id))

        if not dados or dados.get("status") != "pendente":
            await interaction.response.send_message(
                "Solicitação não está mais pendente.",
                ephemeral=True
            )
            return

        role_id = int(self.values[0])
        dados["selected_role_id"] = role_id
        salvar_solicitacoes()

        nome = next(
            nome for nome, valor in ROLES.items()
            if valor == role_id
        )

        await interaction.response.send_message(
            f"Cargo selecionado: **{nome}**. Agora a liderança pode aprovar.",
            ephemeral=True
        )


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
                "Você não tem autorização para aprovar.",
                ephemeral=True
            )
            return

        dados = solicitacoes.get(str(self.applicant_id))

        if not dados or dados.get("status") != "pendente":
            await interaction.response.send_message(
                "Solicitação não está mais pendente.",
                ephemeral=True
            )
            return

        role_id = dados.get("selected_role_id")

        if not role_id:
            await interaction.response.send_message(
                "Selecione primeiro o cargo.",
                ephemeral=True
            )
            return

        await interaction.response.defer(ephemeral=True)

        guild = interaction.guild
        membro = guild.get_member(self.applicant_id)

        if membro is None:
            try:
                membro = await guild.fetch_member(self.applicant_id)
            except discord.HTTPException:
                await interaction.followup.send(
                    "O integrante não está mais no servidor.",
                    ephemeral=True
                )
                return

        cargo = guild.get_role(int(role_id))

        if cargo is None:
            await interaction.followup.send(
                "Cargo não encontrado. Confira o ID.",
                ephemeral=True
            )
            return

        try:
            remover = [
                r for r in membro.roles
                if r.id in ROLES.values()
            ]

            if remover:
                await membro.remove_roles(
                    *remover,
                    reason="Atualização de cargo pelo DZ7 BOT"
                )

            await membro.add_roles(
                cargo,
                reason=f"Aprovado por {interaction.user}"
            )

        except discord.Forbidden:
            await interaction.followup.send(
                "Sem permissão para atribuir o cargo. Confira a hierarquia do bot.",
                ephemeral=True
            )
            return

        dados["status"] = "aprovado"
        dados["cargo_atribuido"] = cargo.id
        dados["aprovado_por"] = interaction.user.id
        dados["data_aprovacao"] = agora().isoformat()
        salvar_solicitacoes()

        embed = interaction.message.embeds[0]
        embed.color = discord.Color.green()
        embed.add_field(
            name="Resultado",
            value=f"✅ Aprovado para **{cargo.name}**",
            inline=False
        )
        embed.add_field(
            name="Aprovado por",
            value=interaction.user.mention,
            inline=False
        )

        await interaction.message.edit(embed=embed, view=None)

        try:
            await membro.send(
                f"🔴 Sua entrada no REAL DZ7 foi aprovada!\n"
                f"Seu cargo: **{cargo.name}**.\nSeja bem-vindo à família!"
            )
        except discord.Forbidden:
            pass

        await interaction.followup.send(
            f"Integrante aprovado! Cargo **{cargo.name}** atribuído.",
            ephemeral=True
        )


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
                "Você não tem autorização.",
                ephemeral=True
            )
            return

        dados = solicitacoes.get(str(self.applicant_id))

        if not dados or dados.get("status") != "pendente":
            await interaction.response.send_message(
                "Solicitação não está mais pendente.",
                ephemeral=True
            )
            return

        dados["status"] = "recusado"
        dados["recusado_por"] = interaction.user.id
        dados["data_recusa"] = agora().isoformat()
        salvar_solicitacoes()

        embed = interaction.message.embeds[0]
        embed.color = discord.Color.dark_red()
        embed.add_field(
            name="Resultado",
            value=f"❌ Recusado por {interaction.user.mention}",
            inline=False
        )

        await interaction.message.edit(embed=embed, view=None)

        try:
            membro = await interaction.guild.fetch_member(self.applicant_id)
            await membro.send(
                "Sua solicitação para entrar no REAL DZ7 não foi aprovada. "
                "Procure a liderança se precisar de esclarecimentos."
            )
        except (discord.Forbidden, discord.HTTPException):
            pass

        await interaction.response.send_message(
            "Solicitação recusada.",
            ephemeral=True
        )


class PainelAprovacao(discord.ui.View):
    def __init__(self, applicant_id):
        super().__init__(timeout=None)
        self.add_item(SeletorCargo(applicant_id))
        self.add_item(BotaoAprovar(applicant_id))
        self.add_item(BotaoRecusar(applicant_id))


# ==================================================
# PAINEL DE SOLICITAÇÃO
# ==================================================

async def garantir_painel_solicitacao():
    canal = await buscar_canal(REQUEST_CHANNEL_ID)

    if canal is None:
        print("Canal de solicitação não encontrado.")
        return

    texto = (
        "🔴 **CENTRAL DE SOLICITAÇÃO DE CARGO — REAL DZ7**\n\n"
        "Para entrar oficialmente na família, clique no botão abaixo "
        "e preencha seus dados.\n\n"
        "A liderança avaliará sua solicitação e definirá seu cargo.\n\n"
        "**LEALDADE • RESPEITO • UNIÃO**"
    )

    painel_id = configuracao.get("painel_solicitacao_id")

    if painel_id:
        try:
            mensagem = await canal.fetch_message(int(painel_id))
            await mensagem.edit(content=texto, view=SolicitarCargoView())
            return
        except discord.NotFound:
            pass
        except discord.HTTPException:
            return

    mensagem = await canal.send(texto, view=SolicitarCargoView())
    configuracao["painel_solicitacao_id"] = mensagem.id
    salvar_configuracao()


# ==================================================
# BOAS-VINDAS
# ==================================================

@bot.event
async def on_member_join(member):
    canal = await buscar_canal(WELCOME_CHANNEL_ID)

    if canal is None:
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
            "Após a aprovação, você receberá seu cargo e acesso à Central da Família.\n\n"
            "**LEALDADE • RESPEITO • UNIÃO**"
        ),
        color=discord.Color.red(),
        timestamp=agora()
    )

    embed.set_thumbnail(url=member.display_avatar.url)
    await canal.send(embed=embed)


# ==================================================
# SISTEMA DE PONTO
# ==================================================

class FormularioPonto(discord.ui.Modal, title="INICIAR ATIVIDADE — DZ7"):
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

    atividade = discord.ui.TextInput(
        label="Atividade que vai realizar",
        placeholder="Ex.: recrutamento, organização, ação...",
        max_length=200
    )

    async def on_submit(self, interaction: discord.Interaction):
        usuario = str(interaction.user.id)

        if usuario in pontos:
            await interaction.response.send_message(
                "Você já possui um ponto em andamento.",
                ephemeral=True
            )
            return

        inicio = agora()

        pontos[usuario] = {
            "nome": str(self.nome),
            "id": str(self.identificacao),
            "atividade": str(self.atividade),
            "inicio": inicio.isoformat()
        }
        salvar_pontos()

        await interaction.response.send_message(
            f"✅ Ponto iniciado às **{inicio.strftime('%H:%M:%S')}**.\n"
            f"Atividade: **{self.atividade}**",
            ephemeral=True
        )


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
                "Você não possui ponto iniciado. Use /ponto.",
                ephemeral=True
            )
            return

        registro = pontos[usuario]
        inicio = datetime.fromisoformat(registro["inicio"])
        fim = agora()
        duracao = fim - inicio

        horas, resto = divmod(int(duracao.total_seconds()), 3600)
        minutos, segundos = divmod(resto, 60)

        canal = await buscar_canal(REPORT_CHANNEL_ID)

        if canal is None:
            await interaction.response.send_message(
                "Canal de relatórios não encontrado.",
                ephemeral=True
            )
            return

        embed = discord.Embed(
            title="RELATÓRIO DE ATIVIDADES — DZ7",
            color=discord.Color.red(),
            timestamp=fim
        )

        embed.add_field(name="Integrante", value=registro["nome"], inline=True)
        embed.add_field(name="ID RP", value=registro["id"], inline=True)
        embed.add_field(name="Discord", value=interaction.user.mention, inline=False)
        embed.add_field(name="Atividade iniciada", value=registro["atividade"], inline=False)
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
                "Não consegui enviar o relatório. Confira as permissões.",
                ephemeral=True
            )
            return

        del pontos[usuario]
        salvar_pontos()

        await interaction.response.send_message(
            "✅ Ponto finalizado e relatório enviado à liderança!",
            ephemeral=True
        )


@bot.tree.command(name="ponto", description="Iniciar seu registro de atividades")
async def ponto(interaction: discord.Interaction):
    usuario = str(interaction.user.id)

    if usuario in pontos:
        await interaction.response.send_message(
            "Você já tem um ponto em andamento. Use /finalizar.",
            ephemeral=True
        )
        return

    await interaction.response.send_modal(FormularioPonto())


@bot.tree.command(name="finalizar", description="Finalizar seu ponto e enviar relatório")
async def finalizar(interaction: discord.Interaction):
    usuario = str(interaction.user.id)

    if usuario not in pontos:
        await interaction.response.send_message(
            "Você ainda não iniciou seu ponto. Use /ponto.",
            ephemeral=True
        )
        return

    await interaction.response.send_modal(FormularioFinalizar())


@bot.tree.command(name="meuponto", description="Consultar seu ponto atual")
async def meuponto(interaction: discord.Interaction):
    registro = pontos.get(str(interaction.user.id))

    if not registro:
        await interaction.response.send_message(
            "Você não possui ponto em andamento.",
            ephemeral=True
        )
        return

    inicio = datetime.fromisoformat(registro["inicio"])
    duracao = agora() - inicio
    minutos = int(duracao.total_seconds() // 60)

    await interaction.response.send_message(
        f"🟢 **Seu ponto está ativo.**\n"
        f"Atividade: {registro['atividade']}\n"
        f"Início: {inicio.strftime('%d/%m/%Y às %H:%M')}\n"
        f"Tempo decorrido: **{minutos} minutos**.",
        ephemeral=True
    )


@bot.tree.command(name="ativos", description="Ver integrantes com ponto aberto")
@exigir_lideranca()
async def ativos(interaction: discord.Interaction):
    if not pontos:
        await interaction.response.send_message(
            "Não há pontos ativos no momento.",
            ephemeral=True
        )
        return

    linhas = []

    for usuario, registro in pontos.items():
        inicio = datetime.fromisoformat(registro["inicio"])
        minutos = int((agora() - inicio).total_seconds() // 60)
        linhas.append(
            f"<@{usuario}> — **{registro['nome']}** — "
            f"{minutos} min — {registro['atividade']}"
        )

    await interaction.response.send_message(
        "\n".join(linhas)[:1900],
        ephemeral=True
    )


# ==================================================
# SISTEMA FINANCEIRO
# ==================================================

class FormularioContribuicao(discord.ui.Modal, title="NOVA CONTRIBUIÇÃO — DZ7"):
    valor = discord.ui.TextInput(
        label="Valor da contribuição (R$)",
        placeholder="Ex.: 25,00",
        max_length=15
    )

    destino = discord.ui.TextInput(
        label="Finalidade / destino",
        placeholder="Ex.: caixa da família, compra, evento...",
        max_length=200
    )

    metodo = discord.ui.TextInput(
        label="Forma de pagamento",
        placeholder="Ex.: Pix, dinheiro, outro",
        max_length=50
    )

    observacao = discord.ui.TextInput(
        label="Observação (opcional)",
        required=False,
        style=discord.TextStyle.paragraph,
        max_length=300
    )

    async def on_submit(self, interaction: discord.Interaction):
        valor_texto = str(self.valor).strip().replace(",", ".")

        try:
            valor = float(valor_texto)
            if valor <= 0 or valor > 1000000:
                raise ValueError
        except ValueError:
            await interaction.response.send_message(
                "Informe um valor válido, maior que zero. Ex.: 25,00",
                ephemeral=True
            )
            return

        canal = await buscar_canal(FINANCE_CHANNEL_ID)

        if canal is None:
            await interaction.response.send_message(
                "Canal financeiro não encontrado. Avise a liderança.",
                ephemeral=True
            )
            return

        pedido_id = str(interaction.id)
        momento = agora()

        dados = {
            "usuario_id": interaction.user.id,
            "valor": round(valor, 2),
            "destino": str(self.destino),
            "metodo": str(self.metodo),
            "observacao": str(self.observacao),
            "status": "pendente",
            "data": momento.isoformat()
        }

        embed = discord.Embed(
            title="💰 NOVA CONTRIBUIÇÃO",
            description="Aguardando conferência da liderança.",
            color=discord.Color.gold(),
            timestamp=momento
        )
        embed.add_field(name="Integrante", value=interaction.user.mention, inline=True)
        embed.add_field(name="Valor", value=formatar_dinheiro(valor), inline=True)
        embed.add_field(name="Finalidade", value=str(self.destino), inline=False)
        embed.add_field(name="Pagamento informado", value=str(self.metodo), inline=True)
        embed.add_field(
            name="Observação",
            value=str(self.observacao) or "Nenhuma",
            inline=False
        )
        embed.add_field(name="Situação", value="🟡 Pendente de confirmação", inline=False)

        try:
            mensagem = await canal.send(
                content="**CENTRAL FINANCEIRA — REAL DZ7**",
                embed=embed,
                view=PainelFinanceiro(pedido_id)
            )
        except discord.HTTPException:
            await interaction.response.send_message(
                "Não consegui registrar sua solicitação.",
                ephemeral=True
            )
            return

        dados["message_id"] = mensagem.id
        financeiro["solicitacoes"][pedido_id] = dados
        salvar_financeiro()

        await interaction.response.send_message(
            "Sua contribuição foi registrada e enviada para conferência. "
            "Ela só entrará no caixa após a aprovação da liderança.",
            ephemeral=True
        )


class PainelFinanceiro(discord.ui.View):
    def __init__(self, pedido_id):
        super().__init__(timeout=None)

        aprovar = discord.ui.Button(
            label="CONFIRMAR",
            style=discord.ButtonStyle.success,
            emoji="✅",
            custom_id=f"dz7:financeiro:aprovar:{pedido_id}"
        )
        recusar = discord.ui.Button(
            label="RECUSAR",
            style=discord.ButtonStyle.danger,
            emoji="❌",
            custom_id=f"dz7:financeiro:recusar:{pedido_id}"
        )

        async def aprovar_callback(interaction: discord.Interaction):
            await self.processar(interaction, pedido_id, True)

        async def recusar_callback(interaction: discord.Interaction):
            await self.processar(interaction, pedido_id, False)

        aprovar.callback = aprovar_callback
        recusar.callback = recusar_callback

        self.add_item(aprovar)
        self.add_item(recusar)

    async def processar(self, interaction, pedido_id, aprovado):
        if not tem_permissao_aprovar(interaction):
            await interaction.response.send_message(
                "Somente a liderança pode confirmar contribuições.",
                ephemeral=True
            )
            return

        dados = financeiro["solicitacoes"].get(pedido_id)

        if not dados or dados.get("status") != "pendente":
            await interaction.response.send_message(
                "Este pedido já foi processado ou não existe.",
                ephemeral=True
            )
            return

        await interaction.response.defer(ephemeral=True)

        if aprovado:
            dados["status"] = "aprovado"
            dados["aprovado_por"] = interaction.user.id
            dados["data_aprovacao"] = agora().isoformat()

            financeiro["movimentos"].append({
                "tipo": "entrada",
                "valor": dados["valor"],
                "descricao": dados["destino"],
                "usuario_id": dados["usuario_id"],
                "responsavel_id": interaction.user.id,
                "data": agora().isoformat(),
                "pedido_id": pedido_id
            })

            resultado = (
                f"✅ Contribuição confirmada por {interaction.user.mention}.\n"
                f"Valor lançado no caixa: **{formatar_dinheiro(dados['valor'])}**"
            )
            cor = discord.Color.green()
        else:
            dados["status"] = "recusado"
            dados["recusado_por"] = interaction.user.id
            dados["data_recusa"] = agora().isoformat()

            resultado = f"❌ Solicitação recusada por {interaction.user.mention}."
            cor = discord.Color.dark_red()

        salvar_financeiro()

        embed = interaction.message.embeds[0]
        embed.color = cor
        embed.add_field(name="Resultado", value=resultado, inline=False)

        await interaction.message.edit(embed=embed, view=None)

        await interaction.followup.send(
            "Solicitação processada.",
            ephemeral=True
        )


@bot.tree.command(name="contribuir", description="Registrar uma contribuição para a família")
async def contribuir(interaction: discord.Interaction):
    await interaction.response.send_modal(FormularioContribuicao())


@bot.tree.command(
    name="minhas_contribuicoes",
    description="Consultar suas contribuições e solicitações"
)
async def minhas_contribuicoes(interaction: discord.Interaction):
    usuario = interaction.user.id

    registros = [
        dados for dados in financeiro["solicitacoes"].values()
        if dados.get("usuario_id") == usuario
    ]

    if not registros:
        await interaction.response.send_message(
            "Você ainda não possui contribuições registradas.",
            ephemeral=True
        )
        return

    linhas = []

    for dados in registros[-10:]:
        status = dados["status"].upper()
        linhas.append(
            f"**{formatar_dinheiro(dados['valor'])}** — "
            f"{dados['destino']} — `{status}`"
        )

    await interaction.response.send_message(
        "\n".join(linhas),
        ephemeral=True
    )


@bot.tree.command(name="financas", description="Consultar o caixa da família")
@exigir_lideranca()
async def financas(interaction: discord.Interaction):
    entradas = sum(
        m["valor"] for m in financeiro["movimentos"]
        if m["tipo"] == "entrada"
    )
    saidas = sum(
        m["valor"] for m in financeiro["movimentos"]
        if m["tipo"] == "despesa"
    )
    saldo = entradas - saidas

    pendentes = sum(
        1 for p in financeiro["solicitacoes"].values()
        if p["status"] == "pendente"
    )

    embed = discord.Embed(
        title="💰 FINANCEIRO — REAL DZ7",
        color=discord.Color.gold(),
        timestamp=agora()
    )
    embed.add_field(name="Total de entradas", value=formatar_dinheiro(entradas))
    embed.add_field(name="Total de despesas", value=formatar_dinheiro(saidas))
    embed.add_field(name="Saldo atual", value=formatar_dinheiro(saldo))
    embed.add_field(name="Contribuições pendentes", value=str(pendentes))

    await interaction.response.send_message(embed=embed, ephemeral=True)


class FormularioDespesa(discord.ui.Modal, title="REGISTRAR DESPESA — DZ7"):
    valor = discord.ui.TextInput(
        label="Valor da despesa (R$)",
        placeholder="Ex.: 50,00",
        max_length=15
    )

    motivo = discord.ui.TextInput(
        label="Motivo da despesa",
        placeholder="Descreva o que foi pago",
        max_length=200
    )

    responsavel = discord.ui.TextInput(
        label="Responsável",
        placeholder="Nome de quem realizou o pagamento",
        max_length=80
    )

    async def on_submit(self, interaction: discord.Interaction):
        try:
            valor = float(str(self.valor).strip().replace(",", "."))
            if valor <= 0 or valor > 1000000:
                raise ValueError
        except ValueError:
            await interaction.response.send_message(
                "Informe um valor válido.",
                ephemeral=True
            )
            return

        entradas = sum(
            m["valor"] for m in financeiro["movimentos"]
            if m["tipo"] == "entrada"
        )
        saidas = sum(
            m["valor"] for m in financeiro["movimentos"]
            if m["tipo"] == "despesa"
        )
        saldo = entradas - saidas

        if valor > saldo:
            await interaction.response.send_message(
                f"Saldo insuficiente. Saldo atual: {formatar_dinheiro(saldo)}",
                ephemeral=True
            )
            return

        financeiro["movimentos"].append({
            "tipo": "despesa",
            "valor": round(valor, 2),
            "descricao": str(self.motivo),
            "responsavel": str(self.responsavel),
            "responsavel_id": interaction.user.id,
            "data": agora().isoformat()
        })
        salvar_financeiro()

        canal = await buscar_canal(FINANCE_CHANNEL_ID)

        if canal:
            embed = discord.Embed(
                title="📤 DESPESA REGISTRADA",
                color=discord.Color.red(),
                timestamp=agora()
            )
            embed.add_field(name="Valor", value=formatar_dinheiro(valor))
            embed.add_field(name="Motivo", value=str(self.motivo), inline=False)
            embed.add_field(name="Responsável", value=str(self.responsavel))
            embed.add_field(name="Registrado por", value=interaction.user.mention)
            await canal.send(embed=embed)

        await interaction.response.send_message(
            f"Despesa registrada. Novo saldo: **{formatar_dinheiro(saldo - valor)}**",
            ephemeral=True
        )


@bot.tree.command(name="despesa", description="Registrar uma despesa do caixa")
@exigir_lideranca()
async def despesa(interaction: discord.Interaction):
    await interaction.response.send_modal(FormularioDespesa())


@bot.tree.command(name="historico", description="Consultar histórico financeiro")
@exigir_lideranca()
async def historico(interaction: discord.Interaction):
    movimentos = financeiro["movimentos"]

    if not movimentos:
        await interaction.response.send_message(
            "Ainda não existem movimentos financeiros.",
            ephemeral=True
        )
        return

    linhas = []

    for m in movimentos[-15:]:
        sinal = "+" if m["tipo"] == "entrada" else "-"
        tipo = "ENTRADA" if m["tipo"] == "entrada" else "DESPESA"
        linhas.append(
            f"`{tipo}` {sinal}{formatar_dinheiro(m['valor'])} — "
            f"{m['descricao']}"
        )

    await interaction.response.send_message(
        "\n".join(linhas)[:1900],
        ephemeral=True
    )


# ==================================================
# CONEXÃO
# ==================================================

@bot.event
async def on_ready():
    global painel_publicado

    print(f"DZ7 BOT conectado como {bot.user}")

    if not painel_publicado:
        await garantir_painel_solicitacao()
        painel_publicado = True


@bot.event
async def on_app_command_error(interaction, error):
    mensagem = str(error)

    if isinstance(error, app_commands.CheckFailure):
        mensagem = "Este comando é exclusivo da liderança."

    try:
        if interaction.response.is_done():
            await interaction.followup.send(mensagem, ephemeral=True)
        else:
            await interaction.response.send_message(mensagem, ephemeral=True)
    except discord.HTTPException:
        pass


# ==================================================
# INICIAR
# ==================================================

if not TOKEN:
    raise RuntimeError("O segredo DISCORD_TOKEN não foi encontrado.")

bot.run(TOKEN)
