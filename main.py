import os
import json
from datetime import datetime
from zoneinfo import ZoneInfo

import discord
from discord.ext import commands
from discord import app_commands

TOKEN = os.getenv("DISCORD_TOKEN")
REPORT_CHANNEL_ID = 1578005383555981373
DATA_FILE = "pontos.json"
FUSO = ZoneInfo("America/Recife")

intents = discord.Intents.default()
bot = commands.Bot(command_prefix="!", intents=intents)

pontos = {}


def carregar_pontos():
    global pontos
    try:
        with open(DATA_FILE, "r", encoding="utf-8") as arquivo:
            pontos = json.load(arquivo)
    except (FileNotFoundError, json.JSONDecodeError):
        pontos = {}


def salvar_pontos():
    with open(DATA_FILE, "w", encoding="utf-8") as arquivo:
        json.dump(pontos, arquivo, ensure_ascii=False, indent=4)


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

        canal = bot.get_channel(REPORT_CHANNEL_ID)
        if canal is None:
            try:
                canal = await bot.fetch_channel(REPORT_CHANNEL_ID)
            except discord.HTTPException:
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
        embed.add_field(name="Relatório do dia", value=str(self.resumo), inline=False)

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
                "Não consegui enviar o relatório. Verifique as permissões do bot no canal.",
                ephemeral=True
            )
            return

        del pontos[usuario]
        salvar_pontos()

        await interaction.response.send_message(
            "Ponto finalizado e relatório enviado para a liderança!",
            ephemeral=True
        )


@bot.event
async def setup_hook():
    carregar_pontos()
    await bot.tree.sync()


@bot.event
async def on_ready():
    print(f"DZ7 BOT conectado como {bot.user}")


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


@bot.tree.command(name="finalizar", description="Finalizar o ponto e enviar seu relatório")
async def finalizar(interaction: discord.Interaction):
    usuario = str(interaction.user.id)

    if usuario not in pontos:
        await interaction.response.send_message(
            "Você ainda não iniciou seu ponto. Use /ponto.",
            ephemeral=True
        )
        return

    await interaction.response.send_modal(FormularioFinalizar())


if not TOKEN:
    raise RuntimeError("O segredo DISCORD_TOKEN não foi encontrado.")

bot.run(TOKEN)
        
