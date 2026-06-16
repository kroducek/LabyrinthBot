"""
player_state.py
Centrální herní stav – sdílí se napříč všemi moduly.
"""

import random
from dataclasses import dataclass, field
from typing import Optional
import discord

@dataclass
class PlayerState:
    member: discord.Member
    inventory: list[str] = field(default_factory=list)   # list item_id
    equipped: Optional[str] = None                        # item_id nebo None
    is_murderer: bool = False
    alive: bool = True

# game_id -> { user_id -> PlayerState }
game_states: dict[str, dict[int, PlayerState]] = {}

# ── Únikový kód ───────────────────────────────────────────────────────────────
# game_id -> {"code": ["4","7",...], "revealed": [True, False, ...]}
# Kód je čistě číselný. Skládá se z částí, které hráči sbírají ve svatyních
# (každá vyřešená svatyně odhalí jednu část). Celý kód se pak zadává u úniku.
game_escape: dict[str, dict] = {}

def set_escape_code_length(game_id: str, length: int) -> None:
    """(Pře)generuje únikový kód dané délky. Volá se při generování mapy
    (délka = počet svatyní na mapě)."""
    length = max(1, length)
    game_escape[game_id] = {
        "code": [str(random.randint(0, 9)) for _ in range(length)],
        "revealed": [False] * length,
    }

def get_escape_data(game_id: str) -> dict:
    if game_id not in game_escape:
        set_escape_code_length(game_id, 4)   # fallback
    return game_escape[game_id]

def reveal_next_code_part(game_id: str):
    """Odhalí nejnižší dosud neodhalenou část kódu.
    Vrátí (pozice, číslice) nebo None, pokud je celý kód už odhalený."""
    data = get_escape_data(game_id)
    for i, revealed in enumerate(data["revealed"]):
        if not revealed:
            data["revealed"][i] = True
            return i, data["code"][i]
    return None

def code_progress_str(game_id: str) -> str:
    """Vrátí řetězec jako '4 _ _ _' podle dosud odhalených částí."""
    data = get_escape_data(game_id)
    return " ".join(
        data["code"][i] if data["revealed"][i] else "_"
        for i in range(len(data["code"]))
    )

def check_escape_code(game_id: str, guess: str) -> bool:
    """Porovná zadaný kód (ignoruje nečíselné znaky) se správným kódem."""
    data = get_escape_data(game_id)
    secret = "".join(data["code"])
    cleaned = "".join(ch for ch in str(guess) if ch.isdigit())
    return bool(cleaned) and cleaned == secret


def get_state(game_id: str, member: discord.Member) -> PlayerState:
    if game_id not in game_states:
        game_states[game_id] = {}
    if member.id not in game_states[game_id]:
        game_states[game_id][member.id] = PlayerState(member=member)
    return game_states[game_id][member.id]

def is_alive(game_id: str, member: discord.Member) -> bool:
    """Je hráč naživu? Centrální pravda pro zamykání akcí mrtvým hráčům."""
    return get_state(game_id, member).alive

def init_game(game_id: str, players: list[discord.Member]):
    """Inicializuje hru – přiřadí náhodně vraha a dá mu zbraň."""
    from .items import ITEMS, WEAPONS

    game_states[game_id] = {p.id: PlayerState(member=p) for p in players}
    game_escape.pop(game_id, None)   # starý kód (např. ze staré hry ve stejném kanálu) zahoď

    murderer = players[random.randint(0, len(players) - 1)]
    state = game_states[game_id][murderer.id]
    state.is_murderer = True

    # Vrahovi automaticky dáme náhodnou zbraň
    weapon_ids = [iid for iid, item in ITEMS.items() if "zbraň" in item["tags"]]
    if weapon_ids:
        chosen = random.choice(weapon_ids)
        state.inventory.append(chosen)
        state.equipped = chosen