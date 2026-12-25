"""Soukromé schopnosti a veřejný přehled tříd."""

from pathlib import Path

import discord

from .items import has_tag, item_name
from .player_state import ABILITIES, KILLERS

ASSETS = Path(__file__).resolve().parents[1] / "labyrinth" / "assets" / "classes"
PORTRAITS = {
    "detektiv": "detektiv.png", "doktor": "doktor.png", "skaut": "skaut.png",
    "technik": "technik.png", "blázen": "blazen.png", "manipulátor": "manipulator.png",
    "pastičkář": "pastickar.png", "sériový vrah": "seriovy-vrah.png",
}
KILL_RULE = "Se zbraní v ruce můžeš zabít hráče, když jste v místnosti sami dva. Útoč přes **Moje role**."


def classes_embed():
    embed = discord.Embed(title="🎭 Osm tříd Labyrinthu", color=0x7560B9)
    for killer in (False, True):
        lines = [f"**{role.capitalize()}** • {desc}" for role, desc in ABILITIES.items()
                 if (role in KILLERS) == killer]
        embed.add_field(name="Vrazi" if killer else "Nevinní", value="\n".join(lines), inline=False)
    embed.set_footer(text=KILL_RULE.replace("**", ""))
    return embed


def role_embed(p):
    embed = discord.Embed(
        title=("🔪 Vrah" if p.killer else "🕯️ Nevinný") + " • " + p.shown_role.capitalize(),
        description=ABILITIES[p.shown_role],
        color=0xA53143 if p.killer else 0x359C88,
    )
    if p.killer:
        embed.add_field(name="Zlikviduj všechny nevinné", value=KILL_RULE, inline=False)
    return embed


def abilities(panel, game, p):
    embed = role_embed(p)
    room = game.rooms[p.room]
    others = [q for q in game.occupants(p.room) if q.id != p.id]
    hand = item_name(p.equipped) if p.equipped else "prázdná"
    lines = [f"Přesuny **{p.moves}** • V ruce **{hand}**"]
    if p.used:
        lines.append("Jednorázová schopnost je vyčerpaná.")
    if p.shown_role == "skaut":
        lines.append("🧭 " + game.hint(p))
    elif p.role == "technik":
        lines.append("⚙️ Strojovna • **" + game.exit + "**")
        if p.room == game.exit and not p.used and room.data.get("fuel", 0) < 3:
            panel.button("🛠️ Opravit generátor", "repair")
    elif p.role == "doktor" and not p.used:
        panel.targets("💊 Oživit", "revive", game.bodies(p.room))
    elif p.role == "detektiv" and not p.used:
        if p.moves >= 2 and p.equipped == "gun":
            panel.targets("🔫 Vystřelit", "shoot", others)
        elif "gun" not in p.inventory:
            lines.append("Potřebuješ další pistoli z truhly.")
    elif p.role == "manipulátor":
        names = [f"<@{q.id}>" for q in game.occupants() if q.role == "skaut"]
        lines.append("Živí skauti • " + (", ".join(names) or "žádní"))
    elif p.role == "pastičkář":
        if game.trap:
            lines.append("🪤 Aktivní past • **" + game.trap + "**")
        elif "trap" not in p.actions:
            panel.button("🪤 Nastražit past", "trap")

    if p.killer:
        panel.targets("🔪 Zabít", "kill", [q for q in others if game.can_kill(p, q)])
        if p.role == "sériový vrah" and p.moves >= 2 and not p.used and has_tag(p, "zbraň"):
            panel.targets("🩸 Dvojitá vražda", "double", others, count=2)
    if p.trapped_until:
        lines.append("🪤 Jsi v pasti. Jiný hráč tě může uvolnit přes průzkum.")
    embed.add_field(name="Tvůj stav", value="\n".join(lines), inline=False)
    embed.add_field(name="Ostatní zde", value=", ".join(f"<@{q.id}>" for q in others) or "Nikdo", inline=False)
    embed.set_footer(text="Výběr cíle rovnou provede akci. Po změně skupiny otevři nový panel.")
    return embed
