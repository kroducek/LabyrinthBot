"""Jedna aktivní partie na kanál. Discord I/O je oddělené od herních pravidel."""

import asyncio
from contextlib import closing
from dataclasses import dataclass
import logging
import sqlite3
import time

import discord

from . import scores
from .basic_menu import PrivatePanel, RoomView, room_embed
from .game import Game, RuleError, require
from .stats import ASSETS, PORTRAITS, role_embed

log = logging.getLogger(__name__)
IDLE_SECONDS = 30 * 60


@dataclass(eq=False)
class Place:
    """Platí jen po dobu jedné návštěvy se stejnou sestavou hráčů."""
    session: "Session"
    name: str
    group: frozenset[int]
    thread: discord.Thread
    message: discord.Message | None = None
    view: RoomView | None = None


async def archive(thread):
    try:
        await thread.edit(archived=True, locked=True)
    except discord.HTTPException:
        log.warning("Archivace vlákna %s se nezdařila", thread.id, exc_info=True)


async def tell_role(p):
    embed = role_embed(p)
    embed.set_footer(text="Akce máš v soukromém panelu Moje role ve vlákně své skupiny.")
    try:
        path = ASSETS / PORTRAITS[p.shown_role]
        if path.is_file():
            embed.set_thumbnail(url="attachment://role.png")
            with closing(discord.File(path, filename="role.png")) as portrait:
                await p.member.send(embed=embed, file=portrait)
        else:
            await p.member.send(embed=embed)
    except (discord.HTTPException, OSError):
        # Moje role funguje i při blokovaných DM.
        log.info("Nedostupná soukromá zpráva pro %s", p.id)


class Session:
    def __init__(self, registry, channel, host, members, size):
        self.registry = registry
        self.channel = channel
        self.host = host
        self.game = Game(members, size)
        self.lock = asyncio.Lock()
        self.places: dict[str, Place] = {}
        self.threads = {}
        self.closed = False
        self.last_action = time.monotonic()
        self.timer = None
        self.dm_tasks = set()
        self.opportunity = None

    def background(self, coroutine):
        task = asyncio.create_task(coroutine)
        self.dm_tasks.add(task)
        task.add_done_callback(self.dm_tasks.discard)

    def check(self, place, uid):
        require(not self.closed and self.places.get(place.name) is place and uid in place.group,
                "Tento panel už neplatí. Použij poslední zprávu ve svém vlákně.")
        return self.game.actor(uid, place.name)

    async def start(self):
        async with self.lock:
            if self.closed:
                return
            try:
                await self.sync({self.game.start})
                for p in self.game.players.values():
                    self.background(tell_role(p))
                self.timer = asyncio.create_task(self.watch())
            except Exception:
                await self.failed()

    async def failed(self):
        log.exception("Chyba partie v kanálu %s", self.channel.id)
        await self.finish("Partii se nepodařilo obsloužit. Zkontroluj oprávnění bota a jeho log.")

    async def watch(self):
        while not self.closed:
            await asyncio.sleep(3)
            async with self.lock:
                if self.closed:
                    return
                try:
                    now = time.monotonic()
                    if now - self.last_action >= IDLE_SECONDS:
                        await self.finish("Partie skončila po 30 minutách nečinnosti.")
                    else:
                        await self.advance(now)
                except Exception:
                    await self.failed()

    async def advance(self, now):
        changed = self.game.tick(now)
        if changed:
            await self.sync(changed)

    async def play(self, interaction, place, action, arg=None, page=None):
        # Potvrdit před čekáním na zámek i před tvorbou Discord vláken.
        await interaction.response.defer(ephemeral=True, thinking=page is None)
        uid = interaction.user.id
        async with self.lock:
            try:
                self.check(place, uid)
                await self.advance(time.monotonic())
                p = self.check(place, uid)
                now = time.monotonic()
                voting = bool(self.game.vote_until)
                result = self.game.act(uid, place.name, action, now, arg)
                self.last_action = now
                private = {"equip", "search", "loot", "vote", "chop", "craft", "supplies", "approach", "trap"}
                changed = set() if action in private else {place.name}
                if voting != bool(self.game.vote_until) or action in ("fuel", "repair", "shrine"):
                    changed.update(self.places)
            except RuleError as error:
                await interaction.followup.send(str(error), ephemeral=True)
                return
            except Exception:
                await self.failed()
                return

            # Soukromá odpověď musí předcházet archivaci vlákna. U pohybu stačí
            # aktualizace společné zprávy, hráči nepotřebují potvrzení každého kroku.
            try:
                if page != "shared":
                    same_group = place.group == {q.id for q in self.game.occupants(place.name)}
                    if page and page != "ballot" and not self.game.winner and same_group:
                        panel = PrivatePanel(place, p, page, result)
                        await interaction.edit_original_response(embed=panel.embed, view=panel)
                    else:
                        await interaction.edit_original_response(content=result, embed=None, view=None)
            except discord.HTTPException:
                log.warning("Soukromou zprávu hráče %s nelze upravit", uid, exc_info=True)
            finally:
                try:
                    await self.sync(changed)
                except Exception:
                    await self.failed()

    async def new_thread(self, group):
        names = [self.game.players[uid].member.display_name for uid in sorted(group)]
        title = "🚪 Labyrinth • " + ", ".join(names[:3])
        thread = await self.channel.create_thread(name=title[:95], type=discord.ChannelType.private_thread,
                                                  invitable=False, auto_archive_duration=60)
        self.threads[thread.id] = thread
        for uid in group:
            await thread.add_user(self.game.players[uid].member)
        return thread

    async def refresh(self, place, *, announce=False):
        view = RoomView(place)
        embed = room_embed(self.game, place.name)
        if place.view:
            place.view.stop()
        place.view = view
        if place.message:
            place.message = await place.message.edit(embed=embed, view=view)
        else:
            mentions = " ".join(f"<@{uid}>" for uid in place.group) if announce else None
            place.message = await place.thread.send(mentions, embed=embed, view=view)

    async def sync(self, changed):
        """Porovná skupiny s Discordem. Historii lze sdílet jen při shodě členů."""
        game = self.game
        if game.winner:
            await self.finish()
            return
        groups = {}
        for p in game.occupants():
            groups.setdefault(p.room, set()).add(p.id)
        reuse = {}
        for name, old in list(self.places.items()):
            if old.group == groups.get(name):
                continue
            del self.places[name]
            if old.view:
                old.view.stop()
            if old.message:
                await old.message.edit(view=None)
            reuse[old.group] = old.thread

        for name, ids in groups.items():
            group = frozenset(ids)
            announce = False
            if name not in self.places:
                thread = reuse.pop(group, None)
                if thread is None:
                    thread = await self.new_thread(group)
                    announce = True
                self.places[name] = Place(self, name, group, thread)
                changed.add(name)
            if name in changed:
                await self.refresh(self.places[name], announce=announce)
        for thread in reuse.values():
            await archive(thread)
            self.threads.pop(thread.id, None)

        if game.news:
            news = "\n".join(game.news)
            game.news.clear()
            await self.channel.send(news, allowed_mentions=discord.AllowedMentions.none())
            for place in self.places.values():
                await place.thread.send(news, allowed_mentions=discord.AllowedMentions.none())
        self.notify_killer()

    def notify_killer(self):
        """Zpráva neobsahuje vzdálené tlačítko platné po odchodu oběti."""
        game = self.game
        killer = game.players.get(game.killer)
        if not killer or game.vote_until:
            return
        targets = tuple(p.id for p in game.occupants(killer.room) if game.can_kill(killer, p))
        current = (self.places[killer.room], targets)
        if targets and current != self.opportunity:
            self.background(self.send_opportunity(killer, current[0]))
        self.opportunity = current

    async def send_opportunity(self, killer, place):
        try:
            await killer.member.send(f"🔪 Příležitost v **{place.name}**. Otevři **Moje role** ve vlákně {place.thread.mention}.")
        except discord.HTTPException:
            pass

    def outcome(self, reason):
        game = self.game
        if reason:
            return discord.Embed(title="Partie ukončena bez bodů", description=reason, color=0x928C83)
        title = "🏆 Nevinní zvítězili" if game.winner == "innocents" else "🔪 Vrah zvítězil"
        lines = []
        for p in game.players.values():
            state = "unikl/a" if p.escaped else "přežil/a" if p.alive else "zemřel/a"
            lines.append(f"<@{p.id}> • **{p.role}** • {state}")
        embed = discord.Embed(title=title, description="\n".join(game.news + [""] + lines), color=0xC49749)
        if game.practice:
            embed.set_footer(text="Trénink • bez zápisu do žebříčku")
        else:
            embed.set_footer(text="Bod získávají přeživší a uprchlí vítězové • /labyrinth_leaderboard")
        return embed

    async def finish(self, reason=None):
        if self.closed:
            return
        self.closed = True
        if self.timer and self.timer is not asyncio.current_task():
            self.timer.cancel()
        for task in self.dm_tasks:
            task.cancel()
        for place in self.places.values():
            if place.view:
                place.view.stop()
        try:
            embed = self.outcome(reason)
            if not reason:
                try:
                    scores.record(self.channel.guild.id, self.game.winners())
                except (sqlite3.Error, OSError):
                    log.exception("Zápis skóre se nezdařil")
                    embed.set_footer(text="Výsledek se nepodařilo uložit.")
            try:
                await self.channel.send(embed=embed)
            except discord.HTTPException:
                log.exception("Nelze zveřejnit výsledek")
            for place in self.places.values():
                try:
                    if place.message:
                        await place.message.edit(view=None)
                    await place.thread.send(embed=embed)
                except discord.HTTPException:
                    log.warning("Nelze zobrazit výsledek ve vlákně %s", place.thread.id)
        finally:
            if self.registry.get(self.channel.id) is self:
                self.registry.pop(self.channel.id)
            self.places.clear()
            await asyncio.gather(*(archive(t) for t in self.threads.values()))
            self.threads.clear()
