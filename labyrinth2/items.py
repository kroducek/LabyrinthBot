"""
items.py
Definice předmětů a hledací mechanika.
"""

import random

# ── Definice předmětů ────────────────────────────────────────────────────────

ITEMS: dict[str, dict] = {
    "lantern": {
        "id": "lantern",
        "name": "Lucerna",
        "emoji": "🪔",
        "description": "Stará olejová lucerna. Osvětluje i ta nejtemnější zákoutí.",
        "tags": ["světlo"],
        "rarity": "common",
    },
    "torch": {
        "id": "torch", "emoji": "🏮", "name": "Pochodeň", "tags": ["světlo"],
        "description": "Vyrobená ze dřeva. Rozsvítí chodbu i svatyni.",
        "rarity": "common", "guaranteed": True,
    },
    "knife": {
        "id": "knife",
        "name": "Nůž",
        "emoji": "🔪",
        "description": "Ostrý kapesní nůž. Může posloužit jako zbraň i nástroj.",
        "tags": ["zbraň", "nástroj"],
        "rarity": "common",
    },
    "gold_coin": {
        "id": "gold_coin",
        "name": "Zlatá mince",
        "emoji": "🪙",
        "description": "Lesklá zlatá mince s neznámým erbem. Možná má nějakou hodnotu.",
        "tags": ["cennost"],
        "rarity": "rare",
    },
    "lighter": {
        "id": "lighter",
        "name": "Zapalovač",
        "emoji": "🔥",
        "description": "Opotřebovaný zapalovač. Jeho plamen stačí na osvětlení chodby i zažehnutí ohňů.",
        "tags": ["světlo"],
        "rarity": "common",
    },
    "axe": {
        "id": "axe",
        "name": "Sekera",
        "emoji": "🪓",
        "description": "Těžká dřevorubecká sekera. Smrtící zbraň, ale i praktický nástroj.",
        "tags": ["zbraň", "nástroj"],
        "rarity": "uncommon",
    },
    "wood": {
        "id": "wood",
        "name": "Dřevo",
        "emoji": "🪵",
        "description": "Ze tří kusů vyrobíš pochodeň při průzkumu.",
        "tags": ["materiál"],
        "rarity": "common",
        "room_exclusive": ["plant_room"],
    },
    "canister": {
        "id": "canister",
        "name": "Kanystr benzínu",
        "emoji": "🛢️",
        "description": "Těžký kanystr plný benzínu. Cítíš ostrý zápach paliva. Někde se to bude hodit.",
        "tags": ["materiál", "palivo"],
        "rarity": "uncommon",
        "guaranteed": True,
    },
    "gun": {
        "id": "gun",
        "name": "Pistole",
        "emoji": "🔫",
        "description": "Jedna rána na tvora. Detektiv může místo toho po dvou přesunech vystřelit na hráče.",
        "tags": ["zbraň"],
        "rarity": "rare",
        "guaranteed": True,
    },
}

# Váhy pro rarity
RARITY_WEIGHT = {"common": 60, "uncommon": 30, "rare": 10}


def random_item_id(room_name: str = None) -> str:
    ids = [
        iid for iid, item in ITEMS.items()
        if not item.get("guaranteed", False)                          # nikdy náhodně
        and (
            "room_exclusive" not in item
            or (room_name is not None and room_name in item["room_exclusive"])
        )
    ]
    weights = [RARITY_WEIGHT[ITEMS[i]["rarity"]] for i in ids]
    return random.choices(ids, weights=weights, k=1)[0]



def item_name(item):
    return f"{ITEMS[item]['emoji']} {ITEMS[item]['name']}"


def has_tag(player, tag):
    return tag in ITEMS.get(player.equipped, {}).get("tags", [])


# Název a důvod nedostupnosti se počítají znovu i při kliknutí na staré menu.
def options(room, player):
    data = room.data
    inv = player.inventory
    light = "" if has_tag(player, "světlo") else "Vezmi do ruky světlo."
    result = {}
    if room.kind == "start_room":
        if not data.get("chest"):
            result["chest"] = ("📦 Otevřít truhlu", "")
        elif "supplies" not in player.actions:
            result["supplies"] = ("🎒 Doplnit zásoby", "")
    elif room.kind == "dark_corridor":
        if not data.get("lit"):
            result["light"] = ("🪔 Osvětlit chodbu", light)
        elif not data.get("creature_dead"):
            result["approach"] = ("👁️ Přiblížit se k tvorovi", "")
            result["hunt"] = ("🔫 Zastřelit tvora", "" if "gun" in inv else "Chybí pistole.")
    elif room.kind == "plant_room" and "chop" not in player.actions:
        result["chop"] = ("🪓 Nasekat dřevo", "" if has_tag(player, "nástroj") else "Vybav nůž nebo sekeru.")
    elif room.kind == "abandoned_shrine":
        if not data.get("offering"):
            result["offer"] = ("🪙 Obětovat minci", "" if "gold_coin" in inv else "Chybí mince.")
        elif not data.get("lit"):
            result["shrine"] = ("🔥 Zažehnout ohně", light)
    elif room.kind == "exit_room":
        if data.get("fuel", 0) < 3:
            result["fuel"] = ("🛢️ Doplnit palivo", "" if "canister" in inv else "Chybí kanystr.")
        elif not data.get("lit"):
            result["start"] = ("⚙️ Spustit generátor", "")
    if inv.count("wood") >= 3:
        result["craft"] = ("🏮 Vyrobit pochodeň", "")
    return result


def perform(room, player, action):
    """Volá Game až po kontrole options. Změny probíhají bez čekání na Discord."""
    data = room.data
    inv = player.inventory
    if action == "chest":
        data["chest"] = True
        inv.extend(["canister", "gold_coin"] * 3 + ["lantern", "gun"])
        return "Získáváš tři kanystry, tři mince, lucernu a pistoli. Další hráči si mohou doplnit zásoby."
    if action == "supplies":
        # I po smrti nosiče nebo sabotáži musí být možné hru dokončit.
        found = [i for i in ("canister", "lantern", "gold_coin") if i not in inv]
        inv.extend(found)
        player.actions.add("supplies")
        return "Zásoby doplněny. " + (", ".join(map(item_name, found)) or "Nic ti nechybí.")
    if action == "light":
        data["lit"] = True
        return "Světlo odhalilo tvora. Něco hlídá…"
    if action == "approach":
        return "Pod tlapou tvora vidíš kanystr. Kdo má pistoli?"
    if action == "hunt":
        player.consume("gun")
        data["creature_dead"] = True
        inv.append("canister")
        return "Tvor padl. Získáváš kanystr."
    if action == "chop":
        player.actions.add("chop")
        inv.extend(["wood"] * 3)
        return "Získáváš tři kusy dřeva."
    if action == "craft":
        for _ in range(3):
            player.consume("wood")
        inv.append("torch")
        return "Pochodeň je v inventáři."
    if action == "offer":
        player.consume("gold_coin")
        data["offering"] = True
        return "Oltář přijal oběť. Teď zažehni ohně."
    if action == "fuel":
        player.consume("canister")
        data["fuel"] = data.get("fuel", 0) + 1
        return f"Palivo doplněno ({data['fuel']}/3)."
    if action == "start":
        data["lit"] = True
        return "Generátor běží. Zámek čeká na únikový kód."
    raise ValueError(action)
