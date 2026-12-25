import random

ROOMS = {
    "labyrinth_hub": {
        "id": "labyrinth_hub",
        "name": "Labyrinth Hub",
        "description": "Magické dveře, nad kterými visí runová tabule. Moderní osvětlené prostředí. Uprostřed místnosti stojí podestál.",
    },
    "start_room": {
        "id": "start_room",
        "name": "Vstupní komnata",
        "description": "Rohová místnost s kamennou podlahou a pochodněmi na stěnách. V rohu stojí masivní okovaná truhla — vypadá, jako by tu čekala na někoho.",
        "spawn_weight": 0,   # přiřazuje se explicitně na rohové souřadnice
    },
    "dark_corridor": {
        "id": "dark_corridor",
        "name": "Zatemnělá chodba",
        "description": "Naprostá tma. Neslyšíš nic kromě vlastního dechu a vzdáleného kapání vody.",
        "description_lit": "V rohu místnosti sedí tvor, připomínající děsivého mimozemského savce. Nehýbe se, ale pozoruje. Něco hlídá…",
        "spawn_weight": 50,
    },
    "abandoned_shrine": {
        "id": "abandoned_shrine",
        "name": "Opuštěná svatyně",
        "description": (
            "Stěny lemují staré rozbité sochy se sklopenými hlavami. Zem pokrývá prach a střepy skla. "
            "Uprostřed stojí kamenný oltář s prázdnou obětní miskou, kolem dokola zhaslé obětní ohně. "
            "Sochy mlčí — ale máš pocit, že ta místnost od tebe něco chce."
        ),
        "description_lit": (
            "Obětní ohně plápolají rudým světlem. Oči soch se rozžhavily a teď jako by tě pozorovaly — "
            "kamenné hlavy se natočily tvým směrem. Působí náhle živě a děsivě. "
            "Na podstavci se odkryl vytesaný číselný symbol."
        ),
        "spawn_weight": 0,  # přesný počet podle velikosti mapy
    },
    "plant_room": {
        "id": "plant_room",
        "name": "Stromová komnata",
        "description": "Místnost je stejná jako ta na začátku, ale středem prostupuje mohutný strom. Jeho kořeny trhají kamennou dlažbu a větve sahají ke stropu. Do kmene byl ručně vytesán otvor — uvnitř spočívá kamenný podstavec s kostkami.",
        "spawn_weight": 50,
        "loot_table": ["wood"],
    },
    "vote_room": {
        "id": "vote_room",
        "name": "Poradní síň",
        "description": "Pod skleněným krytem čeká červené tlačítko. Jednou za hru může svolat všechny živé hráče k hlasování.",
        "unique": True,
    },
    "exit_room": {
        "id": "exit_room",
        "name": "Strojovna úniku",
        "description": (
            "Uprostřed místnosti stojí starý rezavý generátor obrostlý kabely. Vedle něj se tyčí "
            "masivní kovové dveře s elektrickým zámkem. Na generátoru svítí červená kontrolka — "
            "čeká na spuštění."
        ),
        "description_lit": (
            "Generátor hučí na plné obrátky a brána je dokořán. Cestu ven ale blokuje "
            "**elektronický zámek s číselnou klávesnicí** — vyžaduje únikový kód."
        ),
        "spawn_weight": 0,    # nespawnuje náhodně — přiřazuje se explicitně jako unique
        "unique": True,       # v celé mapě může být nejvýše jedna
    },
}

# Váhy spawnu místností (výchozí = 50 pokud není uvedeno)
def _room_weight(room_id: str) -> int:
    return ROOMS[room_id].get("spawn_weight", 50)

def get_room_data(room_id: str) -> dict:
    return ROOMS.get(room_id, ROOMS["start_room"])

def get_random_room_id() -> str:
    """Vrátí náhodné room_id — vylučuje hub, start_room a unique místnosti."""
    pool = [
        r for r in ROOMS.keys()
        if r not in ("labyrinth_hub", "start_room")
        and not ROOMS[r].get("unique", False)
        and _room_weight(r) > 0
    ]
    if not pool:
        return "start_room"
    weights = [_room_weight(r) for r in pool]
    return random.choices(pool, weights=weights, k=1)[0]

def get_unique_room_ids() -> list[str]:
    """Vrátí seznam všech unique místností které se musí přiřadit explicitně."""
    return [rid for rid, r in ROOMS.items() if r.get("unique", False)]
