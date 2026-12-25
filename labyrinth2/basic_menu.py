"""Discord panely. Sdílená zpráva nikdy neobsahuje roli ani inventář."""

import time

import discord

from . import items
from .board import ALPHABET
from .darkness import is_dark
from .equip import inventory
from .game import DIRECTIONS, RuleError, neighbors, require
from .rooms import get_room_data
from .stats import abilities

PRIMARY = discord.ButtonStyle.primary
SECONDARY = discord.ButtonStyle.secondary
DANGER = discord.ButtonStyle.danger
SUCCESS = discord.ButtonStyle.success


def deadline(at):
    return f"<t:{int(time.time() + at - time.monotonic())}:R>"


def map_embed(game, p):
    lines = []
    markers = {"start_room": "T", "exit_room": "E", "abandoned_shrine": "S",
               "vote_room": "H", "dark_corridor": "C", "plant_room": "D"}
    for y in range(1, game.size + 1):
        row = []
        for x in ALPHABET[:game.size]:
            name = x + str(y)
            room = game.rooms[name]
            mark = markers[room.kind] if name in p.visits else "·"
            if mark == "S" and room.data.get("lit"):
                mark = "+"
            row.append("@" if name == p.room else mark)
        lines.append(f"{y}  " + "  ".join(row))
    grid = "   " + "  ".join(ALPHABET[:game.size]) + "\n" + "\n".join(lines)
    embed = discord.Embed(title=f"🧭 Mapa • {p.room}", color=0x508090,
                          description=f"```\n{grid}\n```\n"
                          "@ ty   · neznámo   T truhla   E strojovna\n"
                          "S svatyně   + zažehnutá   H hlasování   C chodba   D strom")
    embed.add_field(name="Společný kód", value=f"`{game.progress}`")
    embed.add_field(name="Palivo", value=f"{game.rooms[game.exit].data.get('fuel', 0)}/3")
    return embed


def room_embed(game, name):
    room = game.rooms[name]
    data = get_room_data(room.kind)
    desc = data["description_lit"] if room.data.get("lit") else data["description"]
    if room.data.get("creature_dead"):
        desc = "Na podlaze zůstaly stopy po souboji. Tvor se už nehýbe."
    if room.data.get("open"):
        desc = "Zámek je otevřený. Přes Průzkum můžeš uniknout."
    if room.data.get("chest"):
        desc = "Truhla je otevřená. Doplň si chybějící zásoby přes Průzkum."
    embed = discord.Embed(title=f"🚪 {name}  •  {data['name']}", description=desc,
                          color=0x171526 if is_dark(room.kind, room.data) else 0x426F78)
    people = []
    for p in game.occupants(name):
        choice = room.choices.get(p.id)
        suffix = " → " + DIRECTIONS[choice][0] if choice else ""
        if p.trapped_until:
            suffix += " 🪤 uvolnění " + deadline(p.trapped_until)
        people.append(f"<@{p.id}>{suffix}")
    embed.add_field(name="Ve skupině", value="\n".join(people))
    bodies = game.bodies(name)
    if bodies:
        embed.add_field(name="💀 Těla", value="\n".join(f"<@{p.id}>" for p in bodies))
    doors = neighbors(name, game.size)
    paths = [f"{DIRECTIONS[d][0]} → **{target}**" for d, target in doors.items()]
    if game.vote_until:
        title = "🗳️ Hlasování končí " + deadline(game.vote_until)
        paths = ["Domluvte se v hlavním kanálu. V hlasování vyber jednoho podezřelého. Pohyb je pozastaven."]
    elif room.holder is not None:
        title = "🎲 Kostky jsou v ruce"
        paths.append(f"Drží je <@{room.holder}> • vrátí se {deadline(room.hold_until)}")
    elif room.capacity:
        title = "Vyber dveře • číslo udává volná místa"
        if room.move_at:
            paths.append("⏳ Automatická volba pro čekající " + deadline(room.move_at))
    else:
        title = "Průchody • vezmi kostky a hoď"
    embed.add_field(name=title, value="\n".join(paths), inline=False)
    footer = f"Kód {game.progress}   •   Palivo {game.rooms[game.exit].data.get('fuel', 0)}/3"
    embed.set_footer(text=footer + "   •   Svou třídu najdeš v Moje role")
    return embed


class Controls(discord.ui.View):
    def __init__(self, place, owner=None, page=None):
        super().__init__(timeout=None if owner is None else 180)
        self.place = place
        self.owner = owner
        self.page = page

    def button(self, label, action, arg=None, *, style=PRIMARY, disabled=False, row=None):
        btn = discord.ui.Button(label=label[:80], style=style, disabled=disabled, row=row)

        async def click(interaction):
            await self.dispatch(interaction, action, arg)

        btn.callback = click
        self.add_item(btn)

    def targets(self, label, action, candidates, count=1):
        if len(candidates) < count:
            return
        opts = [discord.SelectOption(label=p.member.display_name, value=str(p.id),
                                     description=f"ID {p.id}") for p in candidates]
        select = discord.ui.Select(placeholder=label + (" • vyber dva" if count == 2 else " • vyber hráče"),
                                   min_values=count, max_values=count, options=opts)

        async def select_target(interaction):
            # Čteme hodnoty konkrétní interakce i při souběhu kliknutí.
            ids = [int(value) for value in interaction.data["values"]]
            await self.dispatch(interaction, action, ids[0] if action == "vote" else ids)

        select.callback = select_target
        self.add_item(select)

    async def dispatch(self, interaction, action, arg):
        session = self.place.session
        try:
            require(self.owner is None or self.owner == interaction.user.id, "Tento panel ti nepatří.")
            p = session.check(self.place, interaction.user.id)
            if action == "panel":
                view = PrivatePanel(self.place, p, arg)
                await interaction.response.send_message(embed=view.embed, view=view, ephemeral=True)
            elif action == "code":
                await interaction.response.send_modal(CodeModal(self.place, p.id))
            else:
                await session.play(interaction, self.place, action, arg, self.page or "shared")
        except RuleError as error:
            if interaction.response.is_done():
                await interaction.followup.send(str(error), ephemeral=True)
            else:
                await interaction.response.send_message(str(error), ephemeral=True)


class RoomView(Controls):
    def __init__(self, place):
        super().__init__(place)
        game = place.session.game
        room = game.rooms[place.name]
        self.button("🎒 Inventář", "panel", "inventory", style=SECONDARY, row=0)
        self.button("🎭 Moje role", "panel", "role", style=SECONDARY, row=0)
        self.button("🔍 Průzkum", "panel", "explore", row=0)
        self.button("🧭 Mapa", "panel", "map", style=SECONDARY, row=0)
        if game.vote_until:
            self.button("🗳️ Tajně hlasovat", "panel", "ballot", style=DANGER, row=1)
        elif room.capacity:
            for d, dest in neighbors(place.name, game.size).items():
                free = room.free(d)
                self.button(f"{DIRECTIONS[d][0]} → {dest} [{free}]", "door", d,
                            disabled=free == 0, style=SUCCESS, row=1)
        elif room.holder is not None:
            self.button("🎲 Hodit", "roll", style=SUCCESS, row=1)
            self.button("↩️ Vrátit", "return", style=SECONDARY, row=1)
        else:
            self.button("🎲 Vzít kostky", "take", style=SUCCESS, row=1)


class PrivatePanel(Controls):
    def __init__(self, place, p, page, note=""):
        super().__init__(place, p.id, page)
        game = place.session.game
        if page == "inventory":
            self.embed = inventory(self, p)
        elif page == "role":
            self.embed = abilities(self, game, p)
        elif page == "map":
            self.embed = map_embed(game, p)
        elif page == "ballot":
            require(game.vote_until and p.id not in game.votes, "Hlasování skončilo nebo už máš odhlasováno.")
            self.embed = discord.Embed(title="🗳️ Kdo je vrah?",
                description="Volba je konečná. K vyřazení je potřeba více než polovina všech živých hráčů.")
            self.targets("Obvinit", "vote", game.occupants())
        else:
            self.embed = self.explore(game, p)
        if note:
            self.embed.add_field(name="Výsledek", value=note, inline=False)

    def explore(self, game, p):
        room = game.rooms[p.room]
        tips = []
        if is_dark(room.kind, room.data):
            tips.append("Je tu tma. V inventáři vezmi do ruky zdroj světla.")
        else:
            self.button("🔎 Hledat předmět", "search", disabled="search" in p.actions)
            tips.append("Předmět můžeš hledat jednou za návštěvu.")
        for action, (label, blocked) in items.options(room, p).items():
            self.button(label, action, disabled=bool(blocked), style=SUCCESS)
            if blocked:
                tips.append(f"{label} • {blocked}")
        self.targets("💀 Prohledat tělo", "loot", [q for q in game.bodies(p.room) if q.inventory])
        self.targets("🪤 Osvobodit", "free", [q for q in game.occupants(p.room) if q.trapped_until and q != p])
        if room.kind == "vote_room" and not game.vote_used:
            self.button("🗳️ Svolat hlasování", "call", style=DANGER, disabled=len(game.occupants()) < 3)
            tips.append("Jedno hlasování za hru. Potřebuješ nejméně tři živé hráče.")
        if p.room == game.exit:
            tips.append(f"Palivo **{room.data.get('fuel', 0)}/3** • Kód `{game.progress}`")
            if room.data.get("lit") and not p.killer:
                if room.data.get("open"):
                    self.button("🚪 Uniknout", "escape", style=SUCCESS)
                else:
                    self.button("🔢 Zadat kód", "code", style=SUCCESS, disabled=game.revealed < len(game.code))
                    tips.append("Kód můžeš zadat po zažehnutí všech svatyní.")
        embed = discord.Embed(title="🔍 Průzkum • " + p.room, description="\n".join(tips), color=0x426F78)
        embed.set_footer(text="Po změně vybavení nebo akci spoluhráče znovu otevři Průzkum.")
        return embed


class CodeModal(discord.ui.Modal, title="🔢 Elektronický zámek"):
    guess = discord.ui.TextInput(label="Únikový kód", min_length=1, max_length=12)

    def __init__(self, place, uid):
        super().__init__(timeout=120)
        self.place = place
        self.uid = uid

    async def on_submit(self, interaction):
        if interaction.user.id != self.uid:
            return await interaction.response.send_message("Tento zámek ti nepatří.", ephemeral=True)
        await self.place.session.play(interaction, self.place, "escape", self.guess.value)
