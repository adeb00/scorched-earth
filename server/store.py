"""Saved games in a SQLite file, so they survive a restart."""
import json
import sqlite3
import time

from scorch import turns
from scorch.turns import SaveFormatError

from .rooms import Room

KEEP_SECONDS = 14 * 24 * 3600          # a started game nobody has touched
KEEP_LOBBY_SECONDS = 2 * 24 * 3600     # a game that never started
KEEP_REPLAYS = 30                      # per game, for people who missed some turns


class Store:
    def __init__(self, path):
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.executescript(
            "CREATE TABLE IF NOT EXISTS games (id INTEGER PRIMARY KEY, code TEXT UNIQUE NOT NULL,"
            " info TEXT NOT NULL, game BLOB, deadline REAL, used REAL NOT NULL);"
            "CREATE TABLE IF NOT EXISTS players (key TEXT PRIMARY KEY, game INTEGER NOT NULL);"
            "CREATE TABLE IF NOT EXISTS replays (game INTEGER, n INTEGER, text TEXT NOT NULL,"
            " PRIMARY KEY (game, n));")

    def _one(self, sql, *args):
        row = self.db.execute(sql, args).fetchone()
        return row[0] if row else None

    def count(self):
        return self._one("SELECT COUNT(*) FROM games")

    def find(self, key):
        """The game number for a player's hashed key, or None."""
        return self._one("SELECT game FROM players WHERE key = ?", key)

    def find_code(self, code):
        return self._one("SELECT id FROM games WHERE code = ?", code)

    def due(self, now):
        """Games in which somebody has run out of time."""
        return [r[0] for r in self.db.execute("SELECT id FROM games WHERE deadline <= ?", (now,))]

    def add(self, room):
        with self.db:
            room_id = self.db.execute("INSERT INTO games (code, info, used) VALUES (?, '', 0)",
                                      (room.code,)).lastrowid
            self._write(room_id, room)
        return room_id

    def save(self, room_id, room, replay=None):
        with self.db:
            self._write(room_id, room)
            if replay is not None:
                self.db.execute("INSERT OR REPLACE INTO replays VALUES (?, ?, ?)",
                                (room_id, room.turn, replay))
                self.db.execute("DELETE FROM replays WHERE game = ? AND n <= ?",
                                (room_id, room.turn - KEEP_REPLAYS))

    def _write(self, room_id, room):
        self.db.execute("UPDATE games SET info = ?, game = ?, deadline = ?, used = ? WHERE id = ?",
                        (json.dumps(room.info()), room.gs and turns.dump_game(room.gs),
                         room.deadline, time.time(), room_id))
        self.db.execute("DELETE FROM players WHERE game = ?", (room_id,))
        self.db.executemany("INSERT INTO players VALUES (?, ?)",
                            [(s["key"], room_id) for s in room.seats if s["key"]])

    def load(self, room_id):
        """The room, or None if it has been deleted."""
        row = self.db.execute("SELECT info, game FROM games WHERE id = ?", (room_id,)).fetchone()
        return row and Room(row[1] and turns.load_game(row[1]), **json.loads(row[0]))

    def recent(self):
        """All game numbers, the last used first."""
        return [r[0] for r in self.db.execute("SELECT id FROM games ORDER BY used DESC, id DESC")]

    def look(self, room_id):
        """(code, when it was last used, room) for the admin page.  The room is None
        if this version cannot open it.  None if the game has been deleted."""
        row = self.db.execute("SELECT code, used FROM games WHERE id = ?", (room_id,)).fetchone()
        if row is None:
            return None
        try:
            return (*row, self.load(room_id))
        except SaveFormatError:
            return (*row, None)

    def replays_after(self, room_id, n):
        return [r[0] for r in self.db.execute(
            "SELECT text FROM replays WHERE game = ? AND n > ? ORDER BY n", (room_id, n))]

    def delete(self, room_id):
        with self.db:
            for table, column in (("games", "id"), ("players", "game"), ("replays", "game")):
                self.db.execute(f"DELETE FROM {table} WHERE {column} = ?", (room_id,))

    def clean(self, now):
        """Delete games that nobody has used for a long time."""
        for (room_id,) in self.db.execute(
                "SELECT id FROM games WHERE used < ? OR (game IS NULL AND used < ?)",
                (now - KEEP_SECONDS, now - KEEP_LOBBY_SECONDS)).fetchall():
            self.delete(room_id)
