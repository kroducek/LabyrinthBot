"""Slash příkazy a životní cyklus lobby."""

import asyncio
import logging
import sqlite3

import discord
from discord import app_commands
from discord.ext import commands

from . import scores
from .board import generate_text_board
from .game import MAP_SIZES, MAX_PLAYERS
from .stats import classes_embed
from .thread_manager import Session

log = logging.getLogger(__name__)


def rules():
    embed = discord.Embed(title="🚪 Labyrinth 2.0 • Jak hrát", color=0x426F78,
        description="Hrajte ve 3–12 lidech. Jeden z vás je vrah. Ve dvou hrajete bez bodů, sólo trénink je bez vraha.")
    embed.add_field(name="1 • Zjisti svou roli",
        value="V soukromém vlákně otevři **Moje role**. Najdeš tu i útok a další schopnosti. "
              "Přes **Průzkum** otevři truhlu, ostatní si v ní mohou doplnit chybějící zásoby. "
              "Předměty vezmeš do ruky přes **Inventář**.", inline=False)
    embed.add_field(name="2 • Rozhodni, komu věříš",
        value="Vezmi kostky a hoď. Volná místa u dveří platí pro celou skupinu. "
              "Po první volbě máte dvě minuty, pak bot zbývající hráče rozřadí. "
              "Pozor na dvojice s vrahem. Aktuální vlákno najdeš přes /labyrinth_status.", inline=False)
    embed.add_field(name="3 • Útěk",
        value="V každé svatyni obětuj minci a s vybaveným světlem zažehni ohně. "
              "Všechny číslice jsou společné. Ve strojovně doplň 3 kanystry, spusť generátor a zadej kód. "
              "Po prvním útěku mohou další nevinní projít bez kódu. Zásoby najdeš v rozích.", inline=False)
    embed.add_field(name="4 • Vítězství",
        value="Nevinní vyhrají smrtí vraha nebo pokud alespoň jeden unikne a ostatní už dohráli. "
              "Vrah musí zabít všechny nevinné dřív, než někdo uprchne. V poradní síni lze jednou svolat "
              "60s hlasování všech živých. Nadpoloviční většina vyřadí obviněného.", inline=False)
    embed.set_footer(text="Zakladatel nebo správce může hru zrušit přes /labyrinth_cancel.")
    return embed


class MapSizeSelect(discord.ui.Select):
    def __init__(self):
        options = [discord.SelectOption(label=f"{size}×{size} • {size**2} místností",
                   description=f"Počet svatyní a číslic kódu • {size-2}",
                   value=str(size), default=size == 4) for size in MAP_SIZES]
        super().__init__(placeholder="Velikost mapy", options=options, row=2)

    async def callback(self, interaction):
        lobby = self.view
        if interaction.user.id != lobby.host:
            return await interaction.response.send_message("Mapu vybírá zakladatel.", ephemeral=True)
        lobby.size = int(interaction.data["values"][0])
        for option in self.options:
            option.default = option.value == str(lobby.size)
        await lobby.update(interaction)


class LabyrinthLobby(discord.ui.View):
    def __init__(self, registry, channel, author):
        super().__init__(timeout=600)
        self.registry = registry
        self.channel = channel
        self.players = {author.id: author}
        self.host = author.id
        self.size = 4
        self.message = None
        self.lock = asyncio.Lock()
        self.add_item(MapSizeSelect())

    def embed(self):
        count = len(self.players)
        practice = count < 3
        self.start_btn.label = "Spustit trénink" if practice else "Začít hru"
        embed = discord.Embed(title="🚪 Labyrinth 2.0 • Lobby", color=0x426F78,
            description="Mezi vámi je vrah. Komu svěříš poslední místo u dveří?\n\n"
                        f"**{self.size}×{self.size}** • {self.size**2} místností • "
                        + ("Trénink bez bodů" if practice else "Bodovaná hra"))
        embed.add_field(name=f"Hráči {count}/{MAX_PLAYERS}",
                        value="\n".join(f"<@{uid}>" + (" 👑" if uid == self.host else "") for uid in self.players))
        embed.set_footer(text="3–12 hráčů • 1–2 trénink • Po 10 minutách nečinnosti se lobby zavře.")
        return embed

    async def interaction_check(self, interaction):
        if self.registry.get(self.channel.id) is self:
            return True
        await interaction.response.send_message("Lobby už není aktivní.", ephemeral=True)
        return False

    async def update(self, interaction):
        async with self.lock:
            if await self.interaction_check(interaction):
                await interaction.response.edit_message(embed=self.embed(), view=self)

    async def close(self, reason):
        if self.registry.get(self.channel.id) is not self:
            return
        self.registry.pop(self.channel.id)
        self.stop()
        if self.message:
            try:
                await self.message.edit(content=reason, embed=None, view=None)
            except discord.HTTPException:
                log.warning("Nelze zavřít zprávu lobby.")

    async def on_timeout(self):
        async with self.lock:
            await self.close("⌛ Čas lobby vypršel. Novou založíš přes /lobby.")

    @discord.ui.button(label="Připojit se", style=discord.ButtonStyle.success, row=0)
    async def join_btn(self, interaction, button):
        if interaction.user.id in self.players or len(self.players) >= MAX_PLAYERS:
            return await interaction.response.send_message("Už jsi v lobby nebo je plno.", ephemeral=True)
        self.players[interaction.user.id] = interaction.user
        await self.update(interaction)

    @discord.ui.button(label="Odejít", style=discord.ButtonStyle.secondary, row=0)
    async def leave_btn(self, interaction, button):
        if not self.players.pop(interaction.user.id, None):
            return await interaction.response.send_message("Nejsi v lobby.", ephemeral=True)
        if not self.players:
            await interaction.response.defer()
            async with self.lock:
                await self.close("Poslední hráč odešel. Lobby je zavřená.")
            return
        if interaction.user.id == self.host:
            self.host = next(iter(self.players))
        await self.update(interaction)

    @discord.ui.button(label="Začít hru", style=discord.ButtonStyle.primary, row=0)
    async def start_btn(self, interaction, button):
        async with self.lock:
            if not await self.interaction_check(interaction):
                return
            if interaction.user.id != self.host or not self.players:
                return await interaction.response.send_message("Hru spouští zakladatel.", ephemeral=True)
            session = Session(self.registry, self.channel, self.host, list(self.players.values()), self.size)
            self.registry[self.channel.id] = session
            self.stop()
            board = generate_text_board(self.size, self.size)
            embed = discord.Embed(title="🗺️ Labyrinth 2.0 • Trénink" if session.game.practice else "🗺️ Labyrinth 2.0",
                description=f"Start **{session.game.start}** • Pokračujte v soukromém vlákně.\n"
                            "Najdete ho přes /labyrinth_status. Pravidla otevře /labyrinth_rules.\n"
                            f"```\n{board}\n```", color=0x426F78)
            try:
                await interaction.response.edit_message(embed=embed, view=None)
            except discord.HTTPException:
                await session.finish("Lobby se nepodařilo spustit. Založ novou přes /lobby.")
                return
        await session.start()

    @discord.ui.button(label="Pravidla", style=discord.ButtonStyle.secondary, row=1)
    async def rules_btn(self, interaction, button):
        await interaction.response.send_message(embed=rules(), ephemeral=True)

    @discord.ui.button(label="Třídy", style=discord.ButtonStyle.secondary, row=1)
    async def classes_btn(self, interaction, button):
        await interaction.response.send_message(embed=classes_embed(), ephemeral=True)


def parent_id(interaction):
    channel = interaction.channel
    return channel.parent_id if isinstance(channel, discord.Thread) else interaction.channel_id


class LobbyCog(commands.Cog):
    def __init__(self):
        self.active: dict[int, LabyrinthLobby | Session] = {}

    async def cog_unload(self):
        for entry in list(self.active.values()):
            async with entry.lock:
                if isinstance(entry, Session):
                    await entry.finish("Bot se vypíná.")
                else:
                    await entry.close("Bot se vypíná.")

    @app_commands.command(name="lobby", description="Založí partii Labyrinth 2.0")
    @app_commands.guild_only()
    async def create_lobby(self, interaction: discord.Interaction):
        channel = interaction.channel
        if not isinstance(channel, discord.TextChannel) or channel.is_news():
            return await interaction.response.send_message("Použij běžný textový kanál serveru.", ephemeral=True)
        if channel.id in self.active:
            return await interaction.response.send_message("Tady už běží lobby nebo hra.", ephemeral=True)
        perms = interaction.app_permissions
        needed = ("view_channel", "send_messages", "embed_links", "read_message_history",
                  "create_private_threads", "send_messages_in_threads", "manage_threads")
        missing = [key for key in needed if not getattr(perms, key)]
        if missing:
            return await interaction.response.send_message("Botovi chybí oprávnění • " + ", ".join(missing), ephemeral=True)
        lobby = LabyrinthLobby(self.active, channel, interaction.user)
        self.active[channel.id] = lobby
        try:
            await interaction.response.send_message(embed=lobby.embed(), view=lobby)
            lobby.message = await interaction.original_response()
        except discord.HTTPException:
            await lobby.close("Vytvoření lobby selhalo.")
            raise

    @app_commands.command(name="labyrinth_rules", description="Zobrazí pravidla hry a schopnosti tříd")
    async def show_rules(self, interaction: discord.Interaction):
        await interaction.response.send_message(embeds=[rules(), classes_embed()], ephemeral=True)

    @app_commands.command(name="labyrinth_status", description="Najde tvoji skupinu a ukáže průběh partie")
    @app_commands.guild_only()
    async def status(self, interaction: discord.Interaction):
        entry = self.active.get(parent_id(interaction))
        if not isinstance(entry, Session):
            text = "Čekáme v lobby." if entry else "Hra neběží. Začni přes /lobby."
        else:
            game = entry.game
            p = game.players.get(interaction.user.id)
            text = f"Naživu **{len(game.occupants())}** • Kód `{game.progress}` • Palivo **{game.rooms[game.exit].data.get('fuel', 0)}/3**"
            if p and p.alive:
                place = entry.places.get(p.room)
                if place and p.id in place.group and place.message:
                    text += f"\nTvá skupina • {place.thread.mention} • [Ovládání místnosti]({place.message.jump_url})"
                else:
                    text += "\nProbíhá přesun."
            elif p:
                text += "\nUnikl/a jsi." if p.escaped else "\nJsi mimo hru."
        await interaction.response.send_message(text, ephemeral=True)

    @app_commands.command(name="labyrinth_cancel", description="Zakladatel nebo správce zruší lobby či partii")
    @app_commands.guild_only()
    async def cancel(self, interaction: discord.Interaction):
        entry = self.active.get(parent_id(interaction))
        if not entry or (interaction.user.id != entry.host and not interaction.permissions.manage_guild):
            return await interaction.response.send_message("Hra neběží nebo nejsi zakladatel ani správce.", ephemeral=True)
        await interaction.response.defer(ephemeral=True)
        async with entry.lock:
            if isinstance(entry, Session):
                await entry.finish("Partie byla zrušena.")
            else:
                await entry.close("Lobby byla zrušena.")
        await interaction.followup.send("Hotovo.", ephemeral=True)

    @app_commands.command(name="labyrinth_leaderboard", description="Deset nejúspěšnějších hráčů na serveru")
    @app_commands.guild_only()
    async def leaderboard(self, interaction: discord.Interaction):
        try:
            rows = scores.leaders(interaction.guild_id)
        except (sqlite3.Error, OSError):
            log.exception("Nelze načíst žebříček")
            return await interaction.response.send_message("Úložiště skóre není dostupné.", ephemeral=True)
        lines = [f"**{i}.** <@{uid}> • {wins}" for i, (uid, wins) in enumerate(rows, 1)]
        embed = discord.Embed(title="🏆 Labyrinth 2.0 • Výhry", color=0xC49749,
                              description="\n".join(lines) or "Zatím žádné bodované vítězství.")
        await interaction.response.send_message(embed=embed)


async def setup(bot):
    await bot.add_cog(LobbyCog())
