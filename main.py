import discord import os
from discord.ext import commands

intents = discord.Intents.default()
intents.members = True

bot = commands.Bot(
    command_prefix="!",
    intents=intents
)

@bot.event
async def on_ready():
    print(f" DZ7 BOT conectado como {bot.user}")

bot.run(os.getenv("DISCORD_TOKEN"))
