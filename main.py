"""Discord bot pro Labyrinth 2.0."""

import logging
import os

import discord
from discord.ext import commands
from dotenv import load_dotenv


class LabyrinthBot(commands.Bot):
    def __init__(self):
        super().__init__(
            command_prefix=os.getenv("PREFIX", "!"),
            intents=discord.Intents.default(),
            help_command=None,
            allowed_mentions=discord.AllowedMentions(everyone=False, roles=False, users=True),
        )

    async def setup_hook(self):
        # Při chybě načtení nikdy nesynchronizovat prázdný seznam příkazů.
        await self.load_extension("labyrinth2.lobby")
        synced = await self.tree.sync()
        logging.info("Labyrinth 2.0 • synchronizováno %d příkazů", len(synced))

    async def on_ready(self):
        logging.info("LabyrinthBot je online jako %s", self.user)


if __name__ == "__main__":
    load_dotenv()
    token = os.getenv("DISCORD_TOKEN")
    if not token:
        raise SystemExit("V prostředí nebo v .env chybí DISCORD_TOKEN.")
    logging.basicConfig(level=logging.INFO)
    LabyrinthBot().run(token)
