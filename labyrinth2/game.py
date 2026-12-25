"""Pravidla jedné partie, nezávislá na Discordu. Časy jsou monotónní."""

import random
from collections import Counter, defaultdict
from dataclasses import dataclass, field

from . import items
from .board import ALPHABET
from .darkness import is_dark
from .player_state import INNOCENTS, KILLERS, Player
from .rooms import get_random_room_id, get_unique_room_ids

DIRECTIONS = {"N": ("⬆️ Sever", 0, -1), "S": ("⬇️ Jih", 0, 1),
              "W": ("⬅️ Západ", -1, 0), "E": ("➡️ Východ", 1, 0)}
MAP_SIZES = (3, 4, 6, 8)
MAX_PLAYERS = 12
VOTE_SECONDS = 60
CHOICE_SECONDS = 120
HOLD_SECONDS = 30
TRAP_SECONDS = 45


class RuleError(ValueError):
    """Zamítnutá akce. Text lze přímo ukázat hráči."""


def require(condition, message="Tato akce už není dostupná. Otevři aktuální panel."):
    if not condition:
        raise RuleError(message)


def xy(name):
    return ALPHABET.index(name[0]), int(name[1:]) - 1


def distance(a, b):
    x, y = xy(a)
    u, v = xy(b)
    return abs(x - u) + abs(y - v)


def neighbors(name, size):
    x, y = xy(name)
    return {d: f"{ALPHABET[x+dx]}{y+dy+1}" for d, (_, dx, dy) in DIRECTIONS.items()
            if 0 <= x + dx < size and 0 <= y + dy < size}


@dataclass
class Room:
    kind: str
    data: dict = field(default_factory=dict)
    capacity: dict[str, int] = field(default_factory=dict)
    choices: dict[int, str] = field(default_factory=dict)
    holder: int | None = None
    hold_until: float = 0
    move_at: float = 0

    def free(self, direction):
        return self.capacity.get(direction, 0) - list(self.choices.values()).count(direction)

    def widen(self, count):
        """Přidá místa po nízkém hodu i po spojení dvou skupin."""
        if self.capacity:
            for _ in range(count - sum(self.capacity.values())):
                door = min(self.capacity, key=self.capacity.get)
                self.capacity[door] += 1

    def remove(self, uid):
        if self.holder == uid:
            self.holder = None
        self.choices.pop(uid, None)
        if not self.choices:
            self.move_at = 0


def generate_map(size):
    corners, middle = [], []
    for x in range(size):
        for y in range(size):
            corner = x in (0, size - 1) and y in (0, size - 1)
            (corners if corner else middle).append(f"{ALPHABET[x]}{y+1}")
    random.shuffle(middle)
    rooms = {name: Room("start_room") for name in corners}
    # I 3×3 má strojovnu, síň, svatyni, strom i chodbu. Kód se vždy vejde do formuláře.
    fixed = get_unique_room_ids() + ["abandoned_shrine"] * (size - 2) + ["plant_room", "dark_corridor"]
    for kind in fixed:
        rooms[middle.pop()] = Room(kind)
    for name in middle:
        rooms[name] = Room(get_random_room_id())
    return rooms, random.choice(corners)


class Game:
    def __init__(self, members, size):
        require(size in MAP_SIZES and 1 <= len(members) <= MAX_PLAYERS)
        require(len({m.id for m in members}) == len(members))
        self.size = size
        self.practice = len(members) < 3
        self.rooms, self.start = generate_map(size)
        self.exit = next(n for n, r in self.rooms.items() if r.kind == "exit_room")
        self.code = "".join(str(random.randrange(10)) for r in self.rooms.values() if r.kind == "abandoned_shrine")
        self.revealed = 0
        self.players: dict[int, Player] = {}
        self.killer = random.choice(members).id if len(members) > 1 else None
        roles = []
        for member in members:
            if not roles:
                roles = random.sample(INNOCENTS, len(INNOCENTS))
            role = random.choice(KILLERS) if member.id == self.killer else roles.pop()
            p = Player(member, role, self.start)
            p.visits.add(self.start)
            if p.killer or role == "detektiv":
                p.equipped = random.choice(["knife", "axe"]) if p.killer else "gun"
                p.inventory.append(p.equipped)
            self.players[p.id] = p

        self.winner = None
        self.news: list[str] = []
        self.vote_used = False
        self.vote_until = 0
        self.votes: dict[int, int] = {}
        self.trap = None

    @property
    def progress(self):
        return " ".join(self.code[:self.revealed] + "_" * (len(self.code) - self.revealed))

    def occupants(self, name=None):
        return [p for p in self.players.values() if p.alive and (name is None or p.room == name)]

    def bodies(self, name):
        return [p for p in self.players.values() if not p.alive and not p.escaped and p.room == name]

    def actor(self, uid, name):
        p = self.players.get(uid)
        require(not self.winner and p and p.alive and p.room == name,
                "Už nejsi v této místnosti nebo hra skončila.")
        return p

    def hint(self, p):
        targets = [n for n, r in self.rooms.items() if r.kind == "abandoned_shrine" and not r.data.get("lit")]
        target = min(targets, key=lambda n: distance(n, p.room)) if targets else self.exit
        if target == p.room:
            return "Cíl je tady."
        doors = neighbors(p.room, self.size)
        misled = p.role == "blázen" or any(q.role == "manipulátor" for q in self.occupants(p.room))
        choose = max if misled else min
        direction = choose(doors, key=lambda d: distance(doors[d], target))
        return ("Svatyně" if targets else "Strojovna") + " • " + DIRECTIONS[direction][0]

    def _check_end(self):
        if self.killer is not None and not self.players[self.killer].alive:
            self.winner = "innocents"
        elif not any(not p.killer for p in self.occupants()):
            self.winner = "innocents" if any(p.escaped for p in self.players.values()) else "killer"

    def winners(self):
        if self.practice or not self.winner:
            return []
        return [p.id for p in self.players.values()
                if (p.alive or p.escaped) and p.killer == (self.winner == "killer")]

    def _out(self, p, escaped=False):
        self.rooms[p.room].remove(p.id)
        p.alive = False
        p.escaped = escaped
        p.equipped = None
        p.trapped_until = 0
        self.news.append(("🚪 Unikl/a " if escaped else "💀 Zemřel/a ") + f"<@{p.id}>.")

    def _settle(self, now):
        """Po smrti či útěku může mít zbytek skupiny už zvolené dveře."""
        self._check_end()
        if self.winner:
            return
        for name, room in self.rooms.items():
            group = self.occupants(name)
            if not group:
                room.capacity.clear()
                room.holder = None
            elif len(room.choices) == len(group):
                self._move(name, group, now)

    def _move(self, name, group, now):
        room = self.rooms[name]
        doors = neighbors(name, self.size)
        arrivals = defaultdict(list)
        for p in group:
            arrivals[doors[room.choices[p.id]]].append(p)
        room.capacity.clear()
        room.choices.clear()
        room.move_at = 0
        for dest, party in arrivals.items():
            for p in party:
                p.room = dest
                p.moves += 1
                p.actions.clear()
                p.visits.add(dest)
                if self.trap == dest and not p.killer:
                    p.trapped_until = now + TRAP_SECONDS
                    self.trap = None
            target = self.rooms[dest]
            target.widen(len(self.occupants(dest)))
            if target.choices:
                target.move_at = max(target.move_at, now + TRAP_SECONDS + 5)

    def _travel(self, p, room, action, arg, now):
        if action == "take":
            require(room.holder is None and not room.capacity)
            room.holder, room.hold_until = p.id, now + HOLD_SECONDS
            return "Máš kostky. Hoď nebo je vrať do 30 sekund."
        if action in ("return", "roll"):
            require(room.holder == p.id and not room.capacity, "Kostky už nedržíš.")
            room.holder = None
            if action == "return":
                return "Kostky jsou zpátky na podstavci."
            doors = neighbors(p.room, self.size)
            room.capacity = {d: random.randint(1, len(doors)) for d in doors}
            room.widen(len(self.occupants(p.room)))
            return "Kostky určily kapacitu dveří. Vyber si směr."
        require(action == "door" and p.id not in room.choices)
        require(not p.trapped_until, "Jsi v pasti. Počkej na uvolnění nebo požádej někoho o pomoc.")
        require(room.free(arg) > 0, "Tyto dveře už jsou plné.")
        if not room.choices:
            room.move_at = now + CHOICE_SECONDS
        room.choices[p.id] = arg
        target = neighbors(p.room, self.size)[arg]
        self._settle(now)
        return f"Volíš {DIRECTIONS[arg][0]} → {target}."

    def _finish_vote(self, now):
        counts = Counter(self.votes.values())
        self.vote_until = 0
        if counts and max(counts.values()) > len(self.occupants()) // 2:
            uid, total = counts.most_common(1)[0]
            self.news.append(f"🗳️ Většina označila <@{uid}> ({total} hlasů).")
            self._out(self.players[uid])
        else:
            self.news.append("🗳️ Bez nadpoloviční většiny. Nikdo nebyl vyřazen.")
        for room in self.rooms.values():
            if room.choices:
                room.move_at = now + CHOICE_SECONDS
        self._settle(now)

    def tick(self, now):
        """Časovače bez čekání v callbacku. Vrací místnosti k překreslení."""
        changed = set()
        if self.vote_until:
            if now >= self.vote_until:
                self._finish_vote(now)
                changed.update(self.rooms)
            return changed
        for p in self.occupants():
            if p.trapped_until and now >= p.trapped_until:
                p.trapped_until = 0
                changed.add(p.room)
        for name, room in self.rooms.items():
            if room.holder is not None and now >= room.hold_until:
                room.holder = None
                changed.add(name)
            if room.choices and now >= room.move_at:
                group = self.occupants(name)
                for p in group:
                    if p.id not in room.choices:
                        room.choices[p.id] = random.choice([d for d in room.capacity if room.free(d)])
                self._move(name, group, now)
                changed.add(name)
        return changed

    def can_kill(self, p, target):
        return (p.alive and p.killer and items.has_tag(p, "zbraň") and target.alive
                and target.room == p.room and p.id != target.id
                and (len(self.occupants(p.room)) == 2 or bool(target.trapped_until)))

    def _ability(self, p, room, action, ids, now):
        if action == "trap":
            require(p.role == "pastičkář" and self.trap is None and "trap" not in p.actions)
            self.trap = p.room
            p.actions.add("trap")
            return "Past je nastražená pro dalšího příchozího."
        if action == "repair":
            require(p.role == "technik" and not p.used and p.room == self.exit and room.data.get("fuel", 0) < 3)
            room.data["fuel"] = room.data.get("fuel", 0) + 1
            p.used = True
            return "Oprava nahradila jeden kanystr."
        require(len(ids) == (2 if action == "double" else 1) and len(ids) == len(set(ids)))
        require(all(uid in self.players and uid != p.id and self.players[uid].room == p.room for uid in ids))
        target = self.players[ids[0]]
        if action in ("loot", "revive"):
            require(not target.alive and not target.escaped, "Tělo už tu není.")
            if action == "loot":
                require(target.inventory, "Tělo už je prázdné.")
                p.inventory.extend(target.inventory)
                target.inventory.clear()
                return "Předměty z těla jsou v inventáři."
            require(p.role == "doktor" and not p.used)
            target.alive = True
            p.used = True
            room.widen(len(self.occupants(p.room)))
            if room.choices:
                room.move_at = now + CHOICE_SECONDS
            self.news.append(f"💊 <@{target.id}> se vrací mezi živé.")
            return "Oživení se podařilo."
        require(all(self.players[uid].alive for uid in ids))
        if action == "free":
            require(target.trapped_until)
            target.trapped_until = 0
            return "Past povolila."
        if action == "kill":
            require(self.can_kill(p, target), "Příležitost k vraždě pominula.")
        elif action == "double":
            require(p.role == "sériový vrah" and p.moves >= 2 and not p.used and items.has_tag(p, "zbraň"))
            p.used = True
        elif action == "shoot":
            require(p.role == "detektiv" and p.moves >= 2 and not p.used and p.equipped == "gun")
            p.consume("gun")
            p.used = True
        else:
            raise RuleError("Neznámá akce.")
        for uid in ids:
            self._out(self.players[uid])
        self._settle(now)
        return "Útok dokončen."

    def act(self, uid, name, action, now, arg=None):
        """Jediný vstup pro akce hráčů, včetně soukromých panelů a formuláře."""
        p = self.actor(uid, name)
        room = self.rooms[name]
        if self.vote_until:
            require(action == "vote" and now < self.vote_until, "Probíhá hlasování. Použij hlasovací lístek.")
            require(uid not in self.votes, "Tvůj hlas už je uložený.")
            require(arg in self.players and self.players[arg].alive)
            self.votes[uid] = arg
            if len(self.votes) == len(self.occupants()):
                self._finish_vote(now)
            return "Hlas zaznamenán."
        if action == "call":
            require(room.kind == "vote_room" and not self.vote_used and len(self.occupants()) >= 3)
            self.vote_used = True
            self.vote_until = now + VOTE_SECONDS
            for r in self.rooms.values():
                r.holder = None
            self.news.append("🗳️ Hlasování začalo. Máte 60 sekund na diskusi a tajnou volbu.")
            return "Svoláváš hlasování."
        if action in ("take", "return", "roll", "door"):
            return self._travel(p, room, action, arg, now)
        if action == "equip":
            require(arg in p.inventory, "Předmět už nemáš.")
            p.equipped = None if p.equipped == arg else arg
            return "Vybavení změněno."
        if action == "search":
            require(not is_dark(room.kind, room.data), "Nejdřív rozsviť.")
            require("search" not in p.actions, "Už jsi tu hledal/a.")
            p.actions.add("search")
            if random.random() < 0.6:
                found = items.random_item_id(room.kind)
                p.inventory.append(found)
                return "Nález • " + items.item_name(found)
            return "Nic jsi nenašel/a."
        if action == "escape":
            require(not p.killer and name == self.exit and room.data.get("lit"))
            if not room.data.get("open"):
                require(self.revealed == len(self.code), "Nejdřív rozsvěťte všechny svatyně.")
                require(str(arg).replace(" ", "") == self.code, "Nesprávný kód.")
                room.data["open"] = True
            self._out(p, escaped=True)
            self._settle(now)
            return "Unikl/a jsi. Ostatní nevinní mohou odejít bez kódu."
        if action in ("trap", "repair", "loot", "revive", "free", "kill", "double", "shoot"):
            return self._ability(p, room, action, arg or [], now)
        available = items.options(room, p)
        require(action in available)
        _, blocked = available[action]
        require(not blocked, blocked)
        if action == "shrine":
            room.data["lit"] = True
            self.revealed += 1
            return f"Ohně hoří. Společný kód • {self.progress}"
        return items.perform(room, p, action)
