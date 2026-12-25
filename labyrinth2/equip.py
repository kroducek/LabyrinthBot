"""Soukromý inventář."""

from collections import Counter

import discord

from .items import ITEMS, item_name


def inventory(panel, player):
    embed = discord.Embed(title="🎒 Inventář", color=0xCE9A47)
    entries = []
    for item, count in Counter(player.inventory).items():
        held = player.equipped == item
        name = item_name(item)
        entries.append(f"**{name} ×{count}**{' • v ruce' if held else ''}\n{ITEMS[item]['description']}")
        panel.button(("Odložit " if held else "") + name, "equip", item,
                     style=discord.ButtonStyle.success if held else discord.ButtonStyle.secondary)
    embed.description = "\n\n".join(entries) or "Zatím nic nemáš. Zkus průzkum nebo truhlu v rohu mapy."
    embed.set_footer(text="Kliknutím vezmeš předmět do ruky nebo jej odložíš zpět do batohu.")
    return embed
