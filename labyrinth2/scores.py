"""Žebříček oddělený podle serveru. Jedna partie se zapíše v jedné transakci."""

from contextlib import closing
from pathlib import Path
import sqlite3

DB = Path(__file__).resolve().parents[1] / "data" / "labyrinth2.sqlite3"


def connect():
    DB.parent.mkdir(exist_ok=True)
    db = sqlite3.connect(DB)
    db.execute("""CREATE TABLE IF NOT EXISTS wins (
        guild INTEGER, player INTEGER, total INTEGER NOT NULL,
        PRIMARY KEY (guild, player))""")
    return db


def record(guild, winners):
    if not winners:
        return
    with closing(connect()) as db, db:
        db.executemany("""INSERT INTO wins VALUES (?, ?, 1)
            ON CONFLICT(guild, player) DO UPDATE SET total=total+1""",
            [(guild, uid) for uid in winners])


def leaders(guild):
    with closing(connect()) as db:
        return db.execute("""SELECT player, total FROM wins WHERE guild=?
            ORDER BY total DESC, player LIMIT 10""", (guild,)).fetchall()
