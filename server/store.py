"""Saved rooms in a SQLite file, so games survive a restart."""
import hashlib
import json
import sqlite3
import time

from scorch import turns

from .rooms import Room

KEEP_SECONDS = 14 * 24 * 3600


def _hash(key):
    return hashlib.sha256(key.encode()).hexdigest()


class Store:
    """Players prove who they are with a secret key; only its hash is stored."""

    def __init__(self, path):
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.executescript(
            "CREATE TABLE IF NOT EXISTS rooms (id INTEGER PRIMARY KEY, game BLOB NOT NULL,"
            " seats TEXT NOT NULL, used REAL NOT NULL);"
            "CREATE TABLE IF NOT EXISTS keys (hash TEXT PRIMARY KEY, room INTEGER NOT NULL);")

    def add(self, room):
        self.db.execute("DELETE FROM rooms WHERE used < ?", (time.time() - KEEP_SECONDS,))
        self.db.execute("DELETE FROM keys WHERE room NOT IN (SELECT id FROM rooms)")
        room.seats = {_hash(k): v for k, v in room.seats.items()}
        cur = self.db.execute("INSERT INTO rooms (game, seats, used) VALUES (?, ?, ?)",
                              (turns.dump_game(room.gs), json.dumps(room.seats), time.time()))
        self.db.executemany("INSERT INTO keys VALUES (?, ?)",
                            [(h, cur.lastrowid) for h in room.seats])
        self.db.commit()
        return cur.lastrowid

    def save(self, room_id, room):
        self.db.execute("UPDATE rooms SET game = ?, used = ? WHERE id = ?",
                        (turns.dump_game(room.gs), time.time(), room_id))
        self.db.commit()

    def find(self, key):
        """(room number, player number) for a key, or None."""
        row = self.db.execute("SELECT rooms.id, seats FROM keys JOIN rooms ON rooms.id = room"
                              " WHERE hash = ?", (_hash(key),)).fetchone()
        return (row[0], json.loads(row[1])[_hash(key)]) if row else None

    def load(self, room_id):
        game, seats = self.db.execute("SELECT game, seats FROM rooms WHERE id = ?",
                                      (room_id,)).fetchone()
        return Room(turns.load_game(game), json.loads(seats))
