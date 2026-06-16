"""
items.py
Definice předmětů a hledací mechanika.
"""

import discord
import random
from .player_state import get_state, is_alive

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
        "description": "Opotřebovaný zapalovač. Stále funkční – světlo i nástroj v jednom.",
        "tags": ["světlo", "nástroj"],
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
        "description": "Kus dřeva odlomený ze starého stromu. Surový materiál – k čemu se hodí, to záleží na tobě.",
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
        "description": "Těžká služební pistole. Nabitá. Doufejme, že ji nebudeš potřebovat.",
        "tags": ["zbraň"],
        "rarity": "rare",
        "guaranteed": True,
    },
}

WEAPONS = {iid: item for iid, item in ITEMS.items() if "zbraň" in item["tags"]}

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


def item_embed(item_id: str) -> discord.Embed:
    item = ITEMS[item_id]
    tags_str = ", ".join(item["tags"])
    embed = discord.Embed(
        title=f"{item['emoji']} {item['name']}",
        description=item["description"],
        color=0x8B6914 if item["rarity"] == "rare" else 0x2B2D31,
    )
    embed.add_field(name="Vlastnosti", value=tags_str, inline=True)
    embed.add_field(name="Vzácnost", value=item["rarity"].capitalize(), inline=True)
    return embed


# ── View pro průzkum místnosti ────────────────────────────────────────────────

# ── Room-specific akce ────────────────────────────────────────────────────────
ROOM_ACTIONS: dict[str, list[dict]] = {
    "start_room": [
        {
            "id": "admin_chest",
            "label": "📦 Otevřít truhlu",
            "one_time": True,
            "progress_key": "chest_opened",
            "progress_max": 1,
            "reward_items": [
                {"id": "canister",   "count": 3},
                {"id": "lantern",    "count": 1},
                {"id": "gun",        "count": 1},
                {"id": "gold_coin",  "count": 3},
            ],
            "reward_text": "Otevřeš těžké okované víko. Uvnitř leží kanystry, baterka, pistole a hrst zlatých mincí.\n\n🛢️ 3× Kanystr  🪔 Lucerna  🔫 Pistole  🪙 3× Zlatá mince",
        },
    ],
    "dark_corridor": [
        {
            "id": "use_flashlight",
            "label": "🪔 Rozsvítit lucernu",
            "requires_item": "lantern",
            "one_time": True,
            "progress_key": "lit",
            "progress_max": 1,
            "reward_item": None,
            "reward_count": 0,
            "reward_text": "Baterka ozáří místnost chladným světlem.\n\nV rohu sedí tvor, připomínající děsivého mimozemského savce. Nehýbe se, ale pozoruje. Něco hlídá…",
            "triggers_room_update": True,
        },
        {
            "id": "approach_creature",
            "label": "👁️ Přiblížit se k tvorovi",
            "requires_progress_key": "lit",
            "requires_progress_value": 1,
            "hide_if_key": "creature_dead",
            "hide_if_value": 1,
            "reward_item": None,
            "reward_count": 0,
            "reward_text": "Přiblížíš se opatrně. Tvor otočí hlavu — vydá hluboké, nízkofrekvenční zavrčení. Tvoje srdce přeskočí.",
        },
        {
            "id": "shoot_creature",
            "label": "🔫 Zastřelit tvora",
            "requires_progress_key": "lit",
            "requires_progress_value": 1,
            "requires_item": "gun",
            "hide_if_key": "creature_dead",
            "hide_if_value": 1,
            "one_time": True,
            "progress_key": "creature_dead",
            "progress_max": 1,
            "reward_items": [{"id": "canister", "count": 1}],
            "reward_text": "Výstřel rozburácí tiché chodby. Tvor se skácí. V jeho tlamě byl kanystr s benzínem.\n\n🛢️ Získal jsi **1× Kanystr benzínu**!",
        },
    ],
    "plant_room": [
        {
            "id": "chop_wood",
            "label": "🪓 Nasekat dřevo",
            "requires_equipped_tag": "nástroj",
            "requires_equipped_hint": "Vyžaduje sekeru nebo jiný nástroj",
            "reward_item": "wood",
            "reward_count": 3,
            "reward_text": "Zasadíš ránu do kmene stromu. Třísky létají na všechny strany...\n\n🪵 Získal jsi **3× Dřevo**!",
        },
    ],
    "abandoned_shrine": [
        {
            "id": "offer_coin",
            "label": "🪙 Položit minci na oltář",
            "requires_item": "gold_coin",
            "requires_item_count": 1,
            "consume_item": True,
            "progress_key": "shrine_offering",
            "progress_max": 1,
            "reward_item": None,
            "reward_count": 0,
            "reward_text": (
                "Položíš zlatou minci do prázdné obětní misky. Oltář zhltne tvou obětinu "
                "a v místnosti se rozhostí napjaté ticho. Něco se probouzí..."
            ),
        },
        {
            "id": "light_shrine",
            "label": "🔥 Zažehnout obětní ohně",
            "requires_progress_key": "shrine_offering",
            "requires_progress_value": 1,
            "requires_progress_hint": "Nejdřív polož obětinu na oltář",
            "requires_equipped_tag": "světlo",
            "requires_equipped_hint": "Vyžaduje vybavené světlo (lucerna/zapalovač)",
            "one_time": True,
            "progress_key": "lit",          # rozsvítí svatyni → změní popis (description_lit)
            "progress_max": 1,
            "reward_item": None,
            "reward_count": 0,
            "reward_text": (
                "Zažehneš obětní ohně. Plameny vyšlehnou rudým světlem a oči soch se rozžhaví. "
                "Kamenné hlavy se pomalu otáčejí tvým směrem — jako by ožily a pozorovaly tě.\n\n"
                "Na podstavci se odkryl vytesaný číselný symbol."
            ),
            "triggers_room_update": True,   # přepíše hlavní embed na description_lit
            "triggers_code_reveal": True,   # odhalí jednu část únikového kódu
        },
    ],
    "exit_room": [
        {
            "id": "refuel_generator",
            "label": "🛢️ Doplnit palivo do generátoru",
            "requires_item": "canister",
            "requires_item_count": 1,
            "consume_item": True,
            "reward_item": None,
            "reward_count": 0,
            "reward_text": "Přeliješ kanystr do generátoru. Hladina paliva stoupá...",
            "progress_key": "generator_fuel",   # klíč v room_state pro sledování progressu
            "progress_max": 3,
        },
        {
            "id": "open_gate",
            "label": "🚪 Spustit generátor a otevřít bránu",
            "requires_progress_key": "generator_fuel",
            "requires_progress_value": 3,
            "requires_progress_hint": "Generátor potřebuje palivo",
            "one_time": True,
            "progress_key": "lit",   # 'lit' = brána je otevřená → description_lit
            "progress_max": 1,
            "reward_item": None,
            "reward_count": 0,
            "reward_text": (
                "Generátor zaburácí a naskočí. Těžká kovová brána se s rachotem otevírá dokořán...\n\n"
                "Cestu ven ale blokuje **elektronický zámek** — musíš zadat únikový kód."
            ),
            "triggers_room_update": True,
        },
        {
            "id": "enter_code",
            "label": "🔢 Zadat kód do zámku",
            "requires_progress_key": "lit",
            "requires_progress_value": 1,
            "requires_progress_hint": "Nejdřív otevři bránu",
            "opens_code_modal": True,   # místo běžné akce otevře modal pro zadání kódu
        },
    ],
}


class CodeLockModal(discord.ui.Modal, title="🔢 Elektronický zámek"):
    """Modal pro zadání únikového číselného kódu u východu."""

    code_input = discord.ui.TextInput(
        label="Zadej únikový kód",
        placeholder="např. 4729",
        required=True,
        min_length=1,
        max_length=12,
    )

    def __init__(self, game_id: str, member: discord.Member, room_view=None):
        super().__init__()
        self.game_id = game_id
        self.member = member
        self.room_view = room_view

    async def on_submit(self, interaction: discord.Interaction):
        from .player_state import check_escape_code, code_progress_str

        guess = str(self.code_input.value)

        if check_escape_code(self.game_id, guess):
            embed = discord.Embed(
                title="🚨 ÚTĚK!",
                description=(
                    f"**{interaction.user.display_name}** zadal správný kód!\n\n"
                    "Zámek cvakne, kontrolka zezelená a kovové dveře se otevírají dokořán.\n\n"
                    f"*{interaction.user.display_name} úspěšně utekl z labyrintu!*"
                ),
                color=0xFFD700,
            )
            await interaction.response.send_message(embed=embed, ephemeral=True)
            # Oznam útěk do všech vláken hry
            from .basic_menu import _escape_broadcast
            await _escape_broadcast(interaction, self.game_id, interaction.user)
        else:
            embed = discord.Embed(
                title="⛔ Špatný kód",
                description=(
                    "Zámek zabliká červeně a ostře pípne. Tohle není ten správný kód.\n\n"
                    f"*Tobě zatím známá podoba kódu: `{code_progress_str(self.game_id)}`*"
                ),
                color=0x8B0000,
            )
            await interaction.response.send_message(embed=embed, ephemeral=True)


class SearchView(discord.ui.View):
    """Ephemeral view – hráč hledá předměty v místnosti."""

    def __init__(self, game_id: str, member: discord.Member, room_name: str,
                 room_id: str = None, room_state: dict = None, room_view=None):
        super().__init__(timeout=60)
        self.game_id = game_id
        self.member = member
        self.room_name = room_name
        self.room_id = room_id or room_name
        self.room_state = room_state if room_state is not None else {}
        self.room_view = room_view   # reference pro update embed po rozsvícení
        self.searched = False
        self._add_corpse_buttons()

    def _add_corpse_buttons(self):
        """Přidá tlačítko 'Prohledat tělo' pro každou mrtvolu v místnosti."""
        corpses = self.room_state.get("corpses", [])
        for idx, corpse in enumerate(corpses):
            btn = discord.ui.Button(
                label=f"🔎 Prohledat tělo — {corpse['name']}",
                style=discord.ButtonStyle.secondary,
                custom_id=f"lab2_search_corpse_{idx}",
            )
            btn.callback = self._make_corpse_callback(idx)
            self.add_item(btn)

    def _make_corpse_callback(self, idx: int):
        async def callback(interaction: discord.Interaction):
            if interaction.user.id != self.member.id:
                await interaction.response.send_message("*Tohle není tvoje akce.*", ephemeral=True)
                return

            if not is_alive(self.game_id, self.member):
                await interaction.response.send_message("*Jsi mrtvý — tělo už neprohledáš.*", ephemeral=True)
                return

            corpses = self.room_state.get("corpses", [])
            if idx >= len(corpses):
                await interaction.response.send_message("*Tělo už tu není.*", ephemeral=True)
                return

            corpse = corpses[idx]
            loot = corpse.get("inventory", [])

            if corpse.get("looted") or not loot:
                corpse["looted"] = True
                desc = (
                    f"*Skloníš se k tělu hráče **{corpse['name']}**. Je studené a nehybné.*\n\n"
                    "Někdo už ho prohledal — nic cenného u sebe nemá."
                )
            else:
                state = get_state(self.game_id, self.member)
                for iid in loot:
                    state.inventory.append(iid)
                found = ", ".join(f"{ITEMS[i]['emoji']} {ITEMS[i]['name']}" for i in loot)
                corpse["inventory"] = []
                corpse["looted"] = True
                desc = (
                    f"*Prohledáš tělo hráče **{corpse['name']}**...*\n\n"
                    f"U těla jsi našel: {found}\n\n"
                    "Předměty sis vzal."
                )

            embed = discord.Embed(
                title="💀 Prohledání těla",
                description=desc,
                color=0x8B0000,
            )
            await interaction.response.edit_message(embed=embed, view=self)
        return callback

    @discord.ui.button(label="🔍 Prohledat místnost", style=discord.ButtonStyle.primary, custom_id="lab2_search_room")
    async def search_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id != self.member.id:
            await interaction.response.send_message("*Tohle není tvoje akce.*", ephemeral=True)
            return

        if not is_alive(self.game_id, self.member):
            await interaction.response.send_message("*Jsi mrtvý — mrtví už nehledají.*", ephemeral=True)
            return

        if self.searched:
            await interaction.response.send_message("*Místnost jsi už prohledal.*", ephemeral=True)
            return

        self.searched = True
        button.disabled = True

        # Zkontroluj tmu — ve tmě průzkum nefunguje
        from .darkness import is_dark
        if is_dark(self.room_id, self.room_state):
            embed = discord.Embed(
                title="🌑 Je tu moc tma...",
                description="*Nevidíš na krok. Bez světla tu nic nenajdeš.*",
                color=0x111111,
            )
            self._add_room_action_buttons()
            await interaction.response.edit_message(embed=embed, view=self)
            return

        # 60 % šance na nález
        if random.random() < 0.60:
            found_id = random_item_id(room_name=self.room_name)
            item = ITEMS[found_id]
            state = get_state(self.game_id, self.member)
            state.inventory.append(found_id)

            embed = discord.Embed(
                title="✨ Našel jsi něco!",
                description=f"V koutech místnosti **{self.room_name}** jsi objevil:\n\n"
                            f"{item['emoji']} **{item['name']}** — *{item['description']}*\n\n"
                            f"Předmět byl přidán do tvého inventáře.",
                color=0x4CAF50,
            )
        else:
            embed = discord.Embed(
                title="🌑 Nic jsi nenašel",
                description=f"*Místnost {self.room_name} ti nevydala žádné tajemství... tentokrát.*",
                color=0x555555,
            )

        self._add_room_action_buttons()
        await interaction.response.edit_message(embed=embed, view=self)

    def _refresh_action_buttons(self):
        """Odstraní stará action tlačítka a přidá nová podle aktuálního stavu."""
        to_remove = [
            item for item in self.children
            if getattr(item, "custom_id", "").startswith("lab2_room_action_")
        ]
        for item in to_remove:
            self.remove_item(item)
        self._add_room_action_buttons()

    def _add_room_action_buttons(self):
        """Přidá tlačítka room-specific akcí podle aktuálního stavu místnosti."""
        actions = ROOM_ACTIONS.get(self.room_id, [])
        if not actions:
            return
        state = get_state(self.game_id, self.member)

        for action in actions:
            enabled = True
            hint = ""
            prog_key = action.get("progress_key")
            prog_max = action.get("progress_max", 0)
            current_prog = self.room_state.get(prog_key, 0) if prog_key else 0

            # One-time akce: skryj pokud už byla použita
            if action.get("one_time") and prog_key:
                if current_prog >= prog_max:
                    continue

            # Akce která plní progress: skryj když je plný
            if prog_key and prog_max and not action.get("one_time"):
                if current_prog >= prog_max:
                    continue

            # hide_if_key: skryj akci pokud jiný progress dosáhl hodnoty (např. tvor je mrtvý)
            hide_key = action.get("hide_if_key")
            hide_val = action.get("hide_if_value", 1)
            if hide_key and self.room_state.get(hide_key, 0) >= hide_val:
                continue

            # Podmínka: equipnutý tag
            req_tag = action.get("requires_equipped_tag")
            if req_tag:
                eq = state.equipped
                if not eq or req_tag not in ITEMS.get(eq, {}).get("tags", []):
                    enabled = False
                    hint = action.get("requires_equipped_hint", f"Vyžaduje: {req_tag}")

            # Podmínka: item v inventáři
            req_item = action.get("requires_item")
            req_count = action.get("requires_item_count", 1)
            if req_item:
                has = state.inventory.count(req_item)
                if has < req_count:
                    enabled = False
                    hint = f"Potřebuješ {ITEMS[req_item]['emoji']} {ITEMS[req_item]['name']} (nemáš)"

            # Podmínka: jiný progress musí dosáhnout hodnoty
            req_prog_key = action.get("requires_progress_key")
            req_prog_val = action.get("requires_progress_value", 0)
            if req_prog_key and req_prog_val > 0:
                cur = self.room_state.get(req_prog_key, 0)
                if cur < req_prog_val:
                    enabled = False
                    default_hint = f"Potřeba {req_prog_key} ({cur}/{req_prog_val})"
                    hint = action.get("requires_progress_hint", default_hint)

            label = action["label"] if enabled else f"🔒 {action['label'].lstrip('🛢️🚪🪓📦🔦👁️🔫').strip()} — {hint}"
            btn = discord.ui.Button(
                label=label,
                style=discord.ButtonStyle.success if enabled else discord.ButtonStyle.secondary,
                custom_id=f"lab2_room_action_{action['id']}",
                disabled=not enabled,
            )
            btn.callback = self._make_action_callback(action)
            self.add_item(btn)

    def _make_action_callback(self, action: dict):
        async def callback(interaction: discord.Interaction):
            if interaction.user.id != self.member.id:
                await interaction.response.send_message("*Tohle není tvoje akce.*", ephemeral=True)
                return

            if not is_alive(self.game_id, self.member):
                await interaction.response.send_message("*Jsi mrtvý — mrtví už nejednají.*", ephemeral=True)
                return

            # Speciální akce: otevři modal pro zadání únikového kódu.
            # send_modal MUSÍ být první odpověď na interakci → řeš dřív než cokoli jiného.
            if action.get("opens_code_modal"):
                await interaction.response.send_modal(
                    CodeLockModal(self.game_id, self.member, room_view=self.room_view)
                )
                return

            state = get_state(self.game_id, self.member)

            # Spotřebuj item pokud je nastaveno
            if action.get("consume_item") and action.get("requires_item"):
                item_id = action["requires_item"]
                if item_id in state.inventory:
                    state.inventory.remove(item_id)

            # Přidej odměny — podporuje reward_items (list) i reward_item (string)
            for entry in action.get("reward_items", []):
                for _ in range(entry.get("count", 1)):
                    state.inventory.append(entry["id"])
            reward_id = action.get("reward_item")
            if reward_id:
                for _ in range(action.get("reward_count", 1)):
                    state.inventory.append(reward_id)

            # Aktualizuj room_state progress
            prog_key = action.get("progress_key")
            prog_max = action.get("progress_max", 0)
            if prog_key:
                self.room_state[prog_key] = min(
                    self.room_state.get(prog_key, 0) + 1, prog_max
                )
                current = self.room_state[prog_key]
                # Přidej progress info jen pro generátor (ne pro lit/creature_dead)
                if prog_key == "generator_fuel":
                    reward_text = action["reward_text"] + f"\n\n⛽ Generátor: **{current}/{prog_max}**"
                else:
                    reward_text = action["reward_text"]
            else:
                reward_text = action["reward_text"]

            # Odhalení části únikového kódu (svatyně)
            if action.get("triggers_code_reveal"):
                from .player_state import reveal_next_code_part, code_progress_str
                part = reveal_next_code_part(self.game_id)
                if part is not None:
                    _pos, digit = part
                    reward_text += (
                        f"\n\n🔢 Odhalil jsi část únikového kódu: **{digit}**\n"
                        f"Známá podoba kódu: `{code_progress_str(self.game_id)}`"
                    )
                else:
                    reward_text += "\n\n🔢 Tato svatyně už nemá co odhalit — kód je kompletní."

            embed = discord.Embed(
                title=action["label"],
                description=reward_text,
                color=0x4CAF50,
            )

            # Úspěšný útěk
            if action.get("triggers_escape"):
                embed = discord.Embed(
                    title="🚨 ÚTĚK!",
                    description=(
                        f"**{interaction.user.display_name}** nastartoval generátor!\n\n"
                        f"{reward_text}\n\n"
                        f"*{interaction.user.display_name} úspěšně utekl z labyrintu!*"
                    ),
                    color=0xFFD700,
                )
                for btn in self.children:
                    btn.disabled = True
                await interaction.response.edit_message(embed=embed, view=self)
                from .basic_menu import _escape_broadcast
                await _escape_broadcast(interaction, self.game_id, interaction.user)
                return

            # Refreshni action tlačítka
            self._refresh_action_buttons()
            await interaction.response.edit_message(embed=embed, view=self)

            # Pokud akce rozsvítí místnost, aktualizuj hlavní room embed
            if action.get("triggers_room_update") and self.room_view:
                if self.room_view.message:
                    new_embed = self.room_view._create_embed()
                    await self.room_view.message.edit(embed=new_embed, view=self.room_view)
        return callback