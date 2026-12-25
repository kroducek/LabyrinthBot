"""Skutečné komponenty discord.py, bez připojení k serveru."""

import asyncio
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

import discord

from main import LabyrinthBot
from labyrinth2.basic_menu import CodeModal, PrivatePanel, RoomView
from labyrinth2.game import RuleError, neighbors
from labyrinth2.items import ITEMS
from labyrinth2.lobby import LabyrinthLobby, classes_embed, rules
from labyrinth2.thread_manager import Place, Session, tell_role


class Message:
    def __init__(self):
        self.payload = {}

    async def edit(self, **kwargs):
        self.payload.update(kwargs)
        return self


class Thread:
    def __init__(self, tid):
        self.id = tid
        self.mention = f"<#{tid}>"
        self.messages = []
        self.members = set()
        self.edit = AsyncMock()

    async def add_user(self, member):
        self.members.add(member.id)

    async def send(self, *args, **kwargs):
        msg = Message()
        self.messages.append(msg)
        return await msg.edit(**kwargs)


class Channel(Thread):
    def __init__(self):
        super().__init__(123)
        self.guild = SimpleNamespace(id=1)
        self.threads = []

    async def create_thread(self, **kwargs):
        assert kwargs["type"] == discord.ChannelType.private_thread
        t = Thread(1000 + len(self.threads))
        self.threads.append(t)
        return t


def click(user):
    return SimpleNamespace(user=user, response=AsyncMock(), followup=AsyncMock(),
                           edit_original_response=AsyncMock())


class DiscordTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.channel = Channel()
        self.registry = {}
        self.members = [SimpleNamespace(id=i, display_name=f"Hráč {i}", send=AsyncMock()) for i in range(1, 13)]

    def session(self, count=3):
        session = Session(self.registry, self.channel, 1, self.members[:count], 4)
        self.registry[self.channel.id] = session
        self.addAsyncCleanup(session.finish, "Konec testu")
        return session

    async def test_commands_load_offline(self):
        async with LabyrinthBot() as bot:
            await bot.load_extension("labyrinth2.lobby")
            self.assertCountEqual([c.name for c in bot.tree.get_commands()],
                ["lobby", "labyrinth_status", "labyrinth_cancel", "labyrinth_rules", "labyrinth_leaderboard"])

    async def test_lobby(self):
        lobby = LabyrinthLobby(self.registry, self.channel, self.members[0])
        self.registry[self.channel.id] = lobby
        self.assertIn("Trénink", lobby.embed().description)
        await lobby.join_btn.callback(click(self.members[1]))
        await lobby.join_btn.callback(click(self.members[2]))
        self.assertIn("Bodovaná", lobby.embed().description)
        await lobby.leave_btn.callback(click(self.members[0]))
        self.assertEqual(lobby.host, 2)
        await lobby.start_btn.callback(click(self.members[1]))
        session = self.registry[self.channel.id]
        self.assertIsInstance(session, Session)
        await session.finish("Konec")
        self.assertFalse(self.registry)

    async def test_discord_component_limits(self):
        session = self.session(12)
        game = session.game
        for embed in (rules(), classes_embed()):
            self.assertLess(len(embed), 6000)
            for field in embed.fields:
                self.assertLessEqual(len(field.value), 1024)
        for p in game.occupants():
            await tell_role(p)
            p.member.send.assert_awaited_once()
            p.inventory = list(ITEMS) + ["wood", "wood"]
            p.moves = 3
        for name in game.rooms:
            for p in game.players.values():
                p.room = name
            place = Place(session, name, frozenset(game.players), Thread(8))
            game.vote_until = 600
            self.assertLessEqual(len(RoomView(place).to_components()), 5)
            for p in game.occupants():
                for page in ("role", "explore", "inventory", "map", "ballot"):
                    view = PrivatePanel(place, p, page)
                    self.assertLessEqual(len(view.to_components()), 5)
                    self.assertLessEqual(len(view.embed.description or ""), 4096)
                    for item in view.children:
                        if isinstance(item, discord.ui.Button):
                            self.assertLessEqual(len(item.label), 80)
                        if isinstance(item, discord.ui.Select):
                            self.assertLessEqual(len(item.options), 25)
        self.assertTrue(CodeModal(place, p.id).to_components())

    async def test_concurrent_clicks_and_old_panels(self):
        session = self.session()
        await session.start()
        g = session.game
        old = session.places[g.start]
        clicks = list(map(click, self.members[:3]))
        await asyncio.gather(*(session.play(i, old, "chest", page="explore") for i in clicks))
        self.assertEqual(sum(p.inventory.count("canister") for p in g.occupants()), 3)
        self.assertEqual(sum(i.followup.send.await_count for i in clicks), 2)
        await session.play(clicks[0], old, "take")
        await session.play(clicks[0], old, "roll")
        doors = list(g.rooms[g.start].capacity)
        g.rooms[g.start].capacity[doors[0]] = 2
        for idx, d in enumerate([doors[0], doors[0], doors[1]]):
            await session.play(clicks[idx], old, "door", d)
        self.assertEqual(len(session.places), 2)
        self.assertEqual(len(session.threads), 2)
        old.thread.edit.assert_awaited_once_with(archived=True, locked=True)
        for place in session.places.values():
            self.assertEqual(place.group, place.thread.members)
        with self.assertRaises(RuleError):
            session.check(old, 1)
        # Obě skupiny se vrátí na původní pozici. Stará zpráva nesmí ožít.
        for place in list(session.places.values()):
            ids = sorted(place.group)
            back = next(d for d, n in neighbors(place.name, 4).items() if n == g.start)
            user = g.players[ids[0]].member
            await session.play(click(user), place, "take")
            await session.play(click(user), place, "roll")
            g.rooms[place.name].capacity[back] = 2
            for uid in ids:
                await session.play(click(g.players[uid].member), place, "door", back)
        self.assertEqual(len(session.places), 1)
        self.assertEqual(session.places[g.start].thread.members, {1, 2, 3})
        with self.assertRaises(RuleError):
            session.check(old, 1)
        await session.finish("Zrušeno")
        self.assertFalse(self.registry)
        self.assertFalse(session.threads)
        for thread in self.channel.threads:
            thread.edit.assert_awaited_once()

    async def test_result_only_once(self):
        session = self.session()
        await session.start()
        game = session.game
        p = next(p for p in game.occupants() if not p.killer)
        p.role = "detektiv"
        p.moves = 2
        p.inventory = ["gun"]
        p.equipped = "gun"
        place = session.places[p.room]
        with patch("labyrinth2.scores.record") as record:
            await session.play(click(p.member), place, "shoot", [game.killer], "role")
            await session.finish()
            record.assert_called_once_with(1, game.winners())
        self.assertTrue(session.closed)
        self.assertFalse(session.places)
        self.assertFalse(self.registry)
        self.assertIn("Nevinní", self.channel.messages[-1].payload["embed"].title)

    async def test_shared_controls_and_timeout(self):
        session = self.session(1)
        await session.start()
        g = session.game
        place = session.places[g.start]
        member = self.members[0]
        for label in ("Vzít", "Vrátit", "Vzít", "Hodit", "→"):
            interaction = click(member)
            btn = next(b for b in place.view.children if label in b.label)
            await btn.callback(interaction)
            interaction.response.defer.assert_awaited_once()
            interaction.edit_original_response.assert_not_awaited()
        next_place = session.places[g.players[member.id].room]
        self.assertIs(next_place.thread, place.thread)
        self.assertIsNot(next_place, place)
        await session.play(click(member), next_place, "take", page="shared")
        room = g.rooms[next_place.name]
        await session.advance(room.hold_until + 1)
        self.assertIsNone(room.holder)
        self.assertTrue(any("Vzít" in b.label for b in next_place.view.children))

    async def test_modal_escape_and_stale_submission(self):
        session = self.session(1)
        game = session.game
        p = game.occupants()[0]
        p.room = game.exit
        game.rooms[game.exit].data.update(lit=True, fuel=3)
        game.revealed = len(game.code)
        await session.start()
        place = session.places[game.exit]
        modal = CodeModal(place, p.id)
        modal.guess._value = game.code
        await modal.on_submit(click(p.member))
        self.assertTrue(p.escaped)
        self.assertTrue(session.closed)
        replacement = self.session(1)
        await replacement.start()
        stale = click(p.member)
        await modal.on_submit(stale)
        stale.followup.send.assert_awaited_once()
        self.assertFalse(replacement.closed)
        self.assertTrue(replacement.game.players[p.id].alive)

    async def test_failure_archives_partial_thread_and_releases_channel(self):
        session = self.session()
        with patch.object(Thread, "add_user", side_effect=RuntimeError("test")), self.assertLogs(level="ERROR"):
            await session.start()
        self.assertFalse(self.registry)
        self.assertTrue(session.closed)
        self.channel.threads[0].edit.assert_awaited_once()

    async def test_no_dm_needed_for_actions(self):
        session = self.session(2)
        for member in self.members:
            member.send.side_effect = discord.Forbidden(Mock(status=403, reason="DM"), "DM")
        await session.start()
        await asyncio.gather(*session.dm_tasks)
        g = session.game
        p = g.players[g.killer]
        place = session.places[p.room]
        panel = PrivatePanel(place, p, "role")
        target = next(item for item in panel.children if isinstance(item, discord.ui.Select))
        interaction = click(p.member)
        interaction.data = {"values": [target.options[0].value]}
        await target.callback(interaction)
        self.assertTrue(session.closed)
        self.assertEqual(g.winner, "killer")
