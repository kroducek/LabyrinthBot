"""Regresní testy herních pravidel. Nevyžadují Discord ani jeho token."""

import random
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from labyrinth2 import scores
from labyrinth2.game import Game, RuleError, MAP_SIZES, distance, neighbors


def new_game(count=4, size=4):
    return Game([SimpleNamespace(id=i, display_name=str(i)) for i in range(1, count + 1)], size)


def act(game, p, action, arg=None, now=10):
    return game.act(p.id, p.room, action, now, arg)


def roll(game, p):
    act(game, p, "take")
    act(game, p, "roll")


def walk(game, p, target):
    while p.room != target:
        doors = neighbors(p.room, game.size)
        direction = min(doors, key=lambda d: distance(doors[d], target))
        roll(game, p)
        act(game, p, "door", direction)


class Rules(unittest.TestCase):
    def setUp(self):
        random.seed(47)
        self.g = new_game()
        self.k = self.g.players[self.g.killer]
        self.a, self.b, self.c = [p for p in self.g.occupants() if not p.killer]

    def test_solo_can_finish_every_size_from_scratch(self):
        for size in MAP_SIZES:
            g = new_game(1, size)
            p = g.players[1]
            self.assertFalse(p.killer)
            self.assertEqual(len(g.rooms), size ** 2)
            self.assertEqual(len(g.code), size - 2)
            self.assertEqual(sum(r.kind == "exit_room" for r in g.rooms.values()), 1)
            act(g, p, "chest")
            act(g, p, "equip", "lantern")
            for name, room in g.rooms.items():
                if room.kind == "abandoned_shrine":
                    walk(g, p, g.start)
                    act(g, p, "supplies")
                    walk(g, p, name)
                    act(g, p, "offer")
                    act(g, p, "shrine")
                    with self.assertRaises(RuleError):
                        act(g, p, "shrine")
            for _ in range(3):
                walk(g, p, g.start)
                act(g, p, "supplies")
                walk(g, p, g.exit)
                act(g, p, "fuel")
            act(g, p, "start")
            with self.assertRaises(RuleError):
                act(g, p, "escape", "x")
            act(g, p, "escape", g.progress)
            self.assertTrue(p.escaped)
            self.assertEqual(g.winner, "innocents")
            self.assertEqual(g.winners(), [])

    def test_door_split_merge_and_timers(self):
        g = new_game(12)
        group = g.occupants()
        a = group[0]
        origin = g.start
        room = g.rooms[origin]
        act(g, a, "take")
        with self.assertRaises(RuleError):
            act(g, group[1], "roll")
        g.tick(42)
        self.assertIsNone(room.holder)
        with patch("labyrinth2.game.random.randint", return_value=1):
            roll(g, a)
        self.assertEqual(sum(room.capacity.values()), 12)
        left, right = room.capacity
        for i, p in enumerate(group):
            act(g, p, "door", left if i < 6 else right)
        b = group[-1]
        self.assertNotEqual(a.room, b.room)
        with self.assertRaises(RuleError):
            g.act(a.id, origin, "search", 20)
        for subgroup in (group[:6], group[6:]):
            p = subgroup[0]
            current = g.rooms[p.room]
            roll(g, p)
            back = next(d for d, name in neighbors(p.room, g.size).items() if name == origin)
            current.capacity[back] = 6
            for q in subgroup:
                act(g, q, "door", back)
            if p is a:
                roll(g, p)
                act(g, p, "door", left)
        self.assertEqual(len(g.occupants(origin)), 12)
        self.assertGreaterEqual(sum(room.capacity.values()), 12)
        self.assertEqual(room.choices, {a.id: left})
        g.tick(200)
        self.assertFalse(g.occupants(origin))
        self.assertFalse(room.choices)

    def test_many_groups_always_have_enough_places(self):
        for size in MAP_SIZES:
            g = new_game(12, size)
            for step in range(500):
                now = 100 + step * 10
                g.tick(now)
                actor = random.choice(g.occupants())
                room = g.rooms[actor.room]
                if room.holder is not None:
                    act(g, g.players[room.holder], "roll", now=now)
                elif not room.capacity:
                    act(g, actor, "take", now=now)
                elif actor.id not in room.choices:
                    available = [d for d in room.capacity if room.free(d)]
                    self.assertTrue(available)
                    act(g, actor, "door", random.choice(available), now)
                for name, r in g.rooms.items():
                    ids = {p.id for p in g.occupants(name)}
                    self.assertTrue(r.choices.keys() <= ids)
                    if r.holder is not None:
                        self.assertIn(r.holder, ids)
                    if r.capacity:
                        self.assertGreaterEqual(sum(r.capacity.values()), len(ids))
                        self.assertTrue(all(r.free(d) >= 0 for d in r.capacity))
                        self.assertLess(len(r.choices), len(ids))

    def test_murder_after_victim_holds_dice_and_after_choice(self):
        g, k = self.g, self.k
        self.b.room = self.c.room = g.exit
        act(g, self.a, "take")
        act(g, k, "kill", [self.a.id])
        self.assertIsNone(g.rooms[k.room].holder)
        with self.assertRaises(RuleError):
            act(g, self.a, "take")
        self.b.room = k.room
        roll(g, k)
        act(g, k, "door", next(iter(g.rooms[k.room].capacity)))
        act(g, k, "kill", [self.b.id])
        self.assertNotEqual(k.room, g.start)
        self.c.room = k.room
        act(g, k, "kill", [self.c.id])
        self.assertEqual(g.winner, "killer")
        self.assertEqual(g.winners(), [k.id])

    def test_secrecy_and_double_kill(self):
        g, k = self.g, self.k
        k.role = "sériový vrah"
        with self.assertRaises(RuleError):
            act(g, k, "kill", [self.a.id])
        with self.assertRaises(RuleError):
            act(g, k, "double", [self.a.id, self.b.id])
        k.moves = 2
        with self.assertRaises(RuleError):
            act(g, k, "double", [self.a.id, self.a.id])
        act(g, k, "double", [self.a.id, self.b.id])
        self.assertEqual(len(g.bodies(g.start)), 2)
        self.assertTrue(k.used)
        self.assertIsNone(g.winner)

    def test_doctor_and_looting(self):
        g, a, b = self.g, self.a, self.b
        a.role = "doktor"
        b.inventory = ["canister"]
        g._out(b)
        act(g, a, "loot", [b.id])
        with self.assertRaises(RuleError):
            act(g, a, "loot", [b.id])
        act(g, a, "revive", [b.id])
        self.assertTrue(b.alive)
        self.assertFalse(b.inventory)
        self.assertIn("canister", a.inventory)
        g._out(b)
        with self.assertRaises(RuleError):
            act(g, a, "revive", [b.id])

    def test_detective(self):
        g, a = self.g, self.a
        a.role, a.inventory, a.equipped = "detektiv", ["gun"], "gun"
        with self.assertRaises(RuleError):
            act(g, a, "shoot", [g.killer])
        a.moves = 2
        act(g, a, "shoot", [g.killer])
        self.assertEqual(g.winner, "innocents")
        self.assertFalse(a.inventory)
        self.assertEqual(len(g.winners()), 3)

    def test_scout_and_fool(self):
        g, a = self.g, self.a
        self.k.role = "manipulátor"
        a.role = "skaut"
        a.room = self.k.room = "B2"
        for room in g.rooms.values():
            if room.kind == "abandoned_shrine":
                room.data["lit"] = True
        g.exit = "A2"
        wrong = g.hint(a)
        self.k.room = "A2"
        self.assertNotEqual(g.hint(a), wrong)
        a.role = "blázen"
        self.assertEqual(a.shown_role, "skaut")
        self.assertEqual(g.hint(a), wrong)

    def test_trap(self):
        g, k, a = self.g, self.k, self.a
        k.role = "pastičkář"
        act(g, k, "trap")
        a.room = next(iter(neighbors(k.room, g.size).values()))
        walk(g, a, k.room)
        self.assertTrue(a.trapped_until)
        self.assertTrue(g.can_kill(k, a))
        roll(g, k)
        with self.assertRaises(RuleError):
            act(g, a, "door", next(iter(g.rooms[k.room].capacity)))
        act(g, self.b, "free", [a.id])
        self.assertFalse(g.can_kill(k, a))
        a.trapped_until = 55
        g.tick(56)
        self.assertFalse(a.trapped_until)

    def test_escape_and_scoring(self):
        g, a, b = self.g, self.a, self.b
        for p in g.occupants():
            p.room = g.exit
        a.role = "technik"
        act(g, a, "repair")
        with self.assertRaises(RuleError):
            act(g, a, "repair")
        a.inventory.extend(["canister"] * 2)
        for _ in range(2):
            act(g, a, "fuel")
        act(g, a, "start")
        with self.assertRaises(RuleError):
            act(g, a, "escape", g.code)
        g.revealed = len(g.code)
        with self.assertRaises(RuleError):
            act(g, self.k, "escape", g.code)
        act(g, a, "escape", g.code)
        self.assertIsNone(g.winner)
        act(g, b, "escape")
        act(g, self.k, "kill", [self.c.id])
        self.assertEqual(g.winner, "innocents")
        self.assertCountEqual(g.winners(), [a.id, b.id])

    def test_vote(self):
        g = self.g
        self.a.room = next(n for n, r in g.rooms.items() if r.kind == "vote_room")
        act(g, self.a, "call")
        with self.assertRaises(RuleError):
            act(g, self.b, "take")
        for p in g.occupants():
            act(g, p, "vote", g.killer if not p.killer else self.a.id)
        self.assertEqual(g.winner, "innocents")

    def test_vote_timeout_and_duplicate(self):
        g = self.g
        self.a.room = next(n for n, r in g.rooms.items() if r.kind == "vote_room")
        act(g, self.a, "call")
        act(g, self.a, "vote", g.killer)
        with self.assertRaises(RuleError):
            act(g, self.a, "vote", g.killer)
        g.tick(71)
        self.assertFalse(g.vote_until)
        self.assertTrue(self.k.alive)
        with self.assertRaises(RuleError):
            act(g, self.a, "call")

    def test_inventory_and_stale_chest(self):
        g, a, b = self.g, self.a, self.b
        act(g, a, "chest")
        with self.assertRaises(RuleError):
            act(g, b, "chest")
        act(g, b, "supplies")
        act(g, a, "search")
        with self.assertRaises(RuleError):
            act(g, a, "search")
        a.room = next(n for n, r in g.rooms.items() if r.kind == "dark_corridor")
        with self.assertRaises(RuleError):
            act(g, a, "light")
        act(g, a, "equip", "lantern")
        act(g, a, "light")
        act(g, a, "hunt")
        self.assertEqual(a.inventory.count("canister"), 4)
        a.room = next(n for n, r in g.rooms.items() if r.kind == "plant_room")
        a.inventory.append("axe")
        act(g, a, "equip", "axe")
        act(g, a, "chop")
        act(g, a, "craft")
        self.assertIn("torch", a.inventory)

    def test_scores_are_per_guild(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(scores, "DB", Path(tmp) / "scores.db"):
            scores.record(10, [2, 1])
            scores.record(10, [2])
            self.assertEqual(scores.leaders(10), [(2, 2), (1, 1)])
            self.assertEqual(scores.leaders(20), [])
