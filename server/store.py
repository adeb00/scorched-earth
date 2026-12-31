"""Saved games in a SQLite file, so they survive a restart."""
import json
import sqlite3
import time
from itertools import permutations

from scorch import turns
from scorch.turns import SaveFormatError

from .rooms import Room

KEEP_SECONDS = 14 * 24 * 3600          # a started game nobody has touched
KEEP_LOBBY_SECONDS = 2 * 24 * 3600     # a game that never started
KEEP_PEOPLE_SECONDS = 365 * 24 * 3600  # somebody who has not opened the game
DAY = 24 * 3600
MOST_FRIENDS = 30                      # shown in the list, the latest first
MOST_FOUND = 20                        # people shown for one search
MOST_INVITED = 20                      # people asked for one game
MOST_DUELS = 20                        # latest games shown against one person
TOP = 10                               # highscores kept for each number of rounds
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
            " PRIMARY KEY (game, n));"
            "CREATE TABLE IF NOT EXISTS shots (game INTEGER, n INTEGER, text TEXT NOT NULL,"
            " PRIMARY KEY (game, n));"
            # A person has a permanent number, which is never used again.  Seats, friends and
            # invitations use the number.  The hashed secrets that prove who somebody is are kept
            # apart, so that one person can have several (devices now, a login later).
            "CREATE TABLE IF NOT EXISTS people (id INTEGER PRIMARY KEY AUTOINCREMENT,"
            " name TEXT NOT NULL, icon INTEGER NOT NULL, used REAL NOT NULL);"
            "CREATE TABLE IF NOT EXISTS devices (secret TEXT PRIMARY KEY, person INTEGER NOT NULL);"
            "CREATE TABLE IF NOT EXISTS friends (person INTEGER, friend INTEGER, time REAL NOT NULL,"
            " PRIMARY KEY (person, friend));"
            "CREATE TABLE IF NOT EXISTS invitations (person INTEGER, game INTEGER, sender INTEGER NOT NULL,"
            " declined INTEGER NOT NULL DEFAULT 0, PRIMARY KEY (person, game));"
            # Who removed whom from their list.  It works both ways, until they play together again.
            "CREATE TABLE IF NOT EXISTS blocks (person INTEGER, other INTEGER, PRIMARY KEY (person, other));")
        self.db.create_function("fold", 1, lambda text: str(text).casefold())   # LOWER() only knows a-z

        if not self._one("SELECT 1 FROM sqlite_master WHERE name = 'highscores'"):
            with self.db:
                self.db.execute("CREATE TABLE highscores (code TEXT, name TEXT, score INTEGER NOT NULL,"
                                " rounds INTEGER NOT NULL, cash INTEGER NOT NULL, people INTEGER NOT NULL,"
                                " computers INTEGER NOT NULL, time REAL NOT NULL, PRIMARY KEY (code, name))")
                for room_id in self.recent():        # games that finished before there was a list
                    _, used, room = self.look(room_id)
                    if room:
                        self._add_highscores(room, used)
        elif not self._one("SELECT 1 FROM pragma_table_info('highscores') WHERE name = 'cash'"):
            with self.db:                            # made before the starting cash was kept
                self.db.execute("ALTER TABLE highscores ADD COLUMN cash INTEGER NOT NULL DEFAULT 0")
                self.db.execute("UPDATE highscores SET cash = IFNULL((SELECT json_extract(info, '$.settings.cash')"
                                " FROM games WHERE games.code = highscores.code), 0)")

        if not self._one("SELECT 1 FROM sqlite_master WHERE name = 'duels'"):
            with self.db:
                # Finished games between two people, one row for each of them.  Kept after the game is gone.
                self.db.execute("CREATE TABLE duels (code TEXT, person INTEGER, other INTEGER NOT NULL,"
                                " score INTEGER NOT NULL, other_score INTEGER NOT NULL, result INTEGER NOT NULL,"
                                " rounds INTEGER NOT NULL, computers INTEGER NOT NULL, time REAL NOT NULL,"
                                " PRIMARY KEY (code, person))")
                self.db.execute("CREATE INDEX duels_people ON duels (person, other)")
                for room_id in self.recent():        # games that finished before this was kept
                    _, used, room = self.look(room_id)
                    if room:
                        self._add_duel(room, used)

    def _add_duel(self, room, now):
        """Remember who won a finished game between two people.  Doing it again changes nothing."""
        if duel := room.duel():
            self.db.executemany(
                "INSERT OR IGNORE INTO duels VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                [(room.code, person, other, score, other_score, result, room.settings["rounds"],
                  len(room.gs.tanks) - 2, now)
                 for (person, score, result), (other, other_score, _) in permutations(duel, 2)])

    def _add_highscores(self, room, now):
        """Remember the scores of a finished game.  Doing it again changes nothing."""
        rounds, cash = room.settings["rounds"], room.settings["cash"]
        rows = [(room.code, name, score, rounds, cash, people, computers, now)
                for name, score, people, computers in room.highscores()]
        if rows:
            self.db.executemany("INSERT OR IGNORE INTO highscores (code, name, score, rounds, cash, people,"
                                " computers, time) VALUES (?, ?, ?, ?, ?, ?, ?, ?)", rows)
            self.db.execute("DELETE FROM highscores WHERE rounds = ? AND rowid NOT IN (SELECT rowid"
                            " FROM highscores WHERE rounds = ? ORDER BY score DESC, time LIMIT ?)",
                            (rounds, rounds, TOP))

    def highscores(self):
        """The best scores, shortest games first."""
        columns = ("rounds", "name", "score", "cash", "people", "computers", "time")
        return [dict(zip(columns, row)) for row in self.db.execute(
            f"SELECT {', '.join(columns)} FROM highscores ORDER BY rounds, score DESC, time")]

    def _one(self, sql, *args):
        row = self.db.execute(sql, args).fetchone()
        return row[0] if row else None

    def count(self):
        return self._one("SELECT COUNT(*) FROM games")

    def find(self, key):
        """The game number for a player's hashed key, or None."""
        return self._one("SELECT game FROM players WHERE key = ?", key)

    # ---------------------------------------------------------------- people
    def person(self, secret, now=None):
        """The number of the person with this hashed secret, or None."""
        found = self._one("SELECT person FROM devices WHERE secret = ?", secret)
        if found is not None:
            now = now or time.time()
            with self.db:                       # at most one write a day
                self.db.execute("UPDATE people SET used = ? WHERE id = ? AND used < ?", (now, found, now - DAY))
        return found

    def enrol(self, secret, name, icon):
        """The person with this hashed secret, made if needed, now with this name and tank."""
        person = self.person(secret)
        with self.db:
            if person is None:
                person = self.db.execute("INSERT INTO people (name, icon, used) VALUES (?, ?, ?)",
                                         (name, icon, time.time())).lastrowid
                self.db.execute("INSERT INTO devices VALUES (?, ?)", (secret, person))
            else:
                self.db.execute("UPDATE people SET name = ?, icon = ? WHERE id = ?", (name, icon, person))
        return person

    def rename(self, person, name):
        with self.db:
            self.db.execute("UPDATE people SET name = ? WHERE id = ? AND name != ?", (name, person, name))

    def meet(self, room):
        """Everybody in this game can invite each other from now on."""
        people = {s["person"] for s in room.seats if s.get("person")}
        with self.db:
            self.db.executemany("INSERT OR REPLACE INTO friends VALUES (?, ?, ?)",
                                [(a, b, time.time()) for a, b in permutations(people, 2)])
            self.db.executemany("DELETE FROM blocks WHERE person = ? AND other = ?", list(permutations(people, 2)))

    def friends(self, person, room_id):
        """People this person has played with or invited to this game, and whether they are
        invited.  The time is None for somebody they have not played with."""
        return [{"id": i, "name": name, "icon": icon, "time": when and round(when),
                 "state": None if declined is None else "declined" if declined else "invited"}
                for i, name, icon, when, declined in self.db.execute(
                    "SELECT p.id, p.name, p.icon, f.time, i.declined FROM people p"
                    " LEFT JOIN friends f ON f.friend = p.id AND f.person = ?"
                    " LEFT JOIN invitations i ON i.person = p.id AND i.game = ?"
                    " WHERE f.person IS NOT NULL OR i.sender = ?"
                    " ORDER BY f.time IS NOT NULL, f.time DESC, p.id LIMIT ?",
                    (person, room_id, person, MOST_FRIENDS))]

    def players(self, person, search=""):
        """People this person has played with, the latest first, or everybody whose name contains
        `search`.  Each with their name, tank and the games won, lost and drawn against them."""
        me, search = person or 0, search.casefold()
        found = self.db.execute(
            "SELECT p.id, p.name, p.icon, f.time FROM people p"
            " LEFT JOIN friends f ON f.friend = p.id AND f.person = ?"
            " WHERE p.id != ? AND instr(fold(p.name), ?)" + ("" if search else " AND f.person IS NOT NULL") +
            " AND NOT EXISTS (SELECT 1 FROM blocks b WHERE (b.person = ? AND b.other = p.id)"
            " OR (b.person = p.id AND b.other = ?))"
            " ORDER BY fold(p.name) = ? DESC, f.time IS NULL, f.time DESC, p.used DESC, p.id LIMIT ?",
            (me, me, search, me, me, search, MOST_FOUND if search else MOST_FRIENDS)).fetchall()
        return [{"id": i, "name": name, "icon": icon, "time": when and round(when), **self.record(me, i)}
                for i, name, icon, when in found]

    def record(self, person, other):
        """How many games between these two the first one won, lost and drew."""
        results = dict(self.db.execute("SELECT result, COUNT(*) FROM duels WHERE person = ? AND other = ?"
                                       " GROUP BY result", (person, other)).fetchall())
        return {"won": results.get(1, 0), "lost": results.get(-1, 0), "drawn": results.get(0, 0)}

    def duels(self, person, other):
        """The latest games between these two, as the first one sees them."""
        columns = ("score", "other_score", "result", "rounds", "computers", "time")
        return [dict(zip(columns, row)) for row in self.db.execute(
            f"SELECT {', '.join(columns)} FROM duels WHERE person = ? AND other = ?"
            " ORDER BY time DESC LIMIT ?", (person, other, MOST_DUELS))]

    def unfriend(self, person, other):
        """Neither can invite the other until they play together again."""
        with self.db:
            for a, b in ((person, other), (other, person)):
                self.db.execute("DELETE FROM friends WHERE person = ? AND friend = ?", (a, b))
                self.db.execute("DELETE FROM invitations WHERE person = ? AND sender = ?", (a, b))
            self.db.execute("INSERT OR IGNORE INTO blocks VALUES (?, ?)", (person, other))

    def invite(self, sender, person, room_id):
        """Returns False if there is no such person, or one of the two removed the other.
        A refusal stays a refusal."""
        if (person == sender or not self._one("SELECT 1 FROM people WHERE id = ?", person)
                or self._one("SELECT 1 FROM blocks WHERE (person = ? AND other = ?) OR (person = ? AND other = ?)",
                             sender, person, person, sender)
                or self._one("SELECT COUNT(*) FROM invitations WHERE game = ?", room_id) >= MOST_INVITED):
            return False
        with self.db:
            self.db.execute("INSERT OR IGNORE INTO invitations (person, game, sender) VALUES (?, ?, ?)",
                            (person, room_id, sender))
        return True

    def invitations(self, person):
        """(game number, name of the sender) for each open invitation, the newest first."""
        return self.db.execute(
            "SELECT i.game, p.name FROM invitations i JOIN people p ON p.id = i.sender"
            " WHERE i.person = ? AND NOT i.declined ORDER BY i.game DESC", (person,)).fetchall()

    def decline(self, person, room_id):
        """Returns the sender's number, or None without an open invitation."""
        sender = self._one("SELECT sender FROM invitations WHERE person = ? AND game = ? AND NOT declined",
                           person, room_id)
        with self.db:
            self.db.execute("UPDATE invitations SET declined = 1 WHERE person = ? AND game = ?", (person, room_id))
        return sender

    def accept(self, person, room_id):
        with self.db:
            self.db.execute("DELETE FROM invitations WHERE person = ? AND game = ?", (person, room_id))

    # ----------------------------------------------------------------- games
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
                if room.entry:
                    self.db.execute("INSERT OR REPLACE INTO shots VALUES (?, ?, ?)",
                                    (room_id, room.turn, json.dumps(dict(room.entry, time=round(time.time())))))

    def _write(self, room_id, room):
        self.db.execute("UPDATE games SET info = ?, game = ?, deadline = ?, used = ? WHERE id = ?",
                        (json.dumps(room.info()), room.gs and turns.dump_game(room.gs),
                         room.deadline, time.time(), room_id))
        self.db.execute("DELETE FROM players WHERE game = ?", (room_id,))
        self.db.executemany("INSERT INTO players VALUES (?, ?)",
                            [(s["key"], room_id) for s in room.seats if s["key"]])
        self._add_highscores(room, time.time())
        self._add_duel(room, time.time())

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

    def shots_after(self, room_id, n):
        """The shot log from after turn `n`, oldest first.  Kept as long as the game."""
        return [json.loads(r[0]) for r in self.db.execute(
            "SELECT text FROM shots WHERE game = ? AND n > ? ORDER BY n", (room_id, n))]

    def delete(self, room_id):
        with self.db:
            for table, column in (("games", "id"), ("players", "game"), ("replays", "game"),
                                  ("shots", "game"), ("invitations", "game")):
                self.db.execute(f"DELETE FROM {table} WHERE {column} = ?", (room_id,))

    def clean(self, now):
        """Delete games and people that have not been seen for a long time."""
        gone = self.db.execute("SELECT id FROM people WHERE used < ?", (now - KEEP_PEOPLE_SECONDS,)).fetchall()
        with self.db:
            for table, column in (("devices", "person"), ("friends", "person"), ("friends", "friend"),
                                  ("invitations", "person"), ("invitations", "sender"),
                                  ("blocks", "person"), ("blocks", "other"),
                                  ("duels", "person"), ("duels", "other"), ("people", "id")):
                self.db.executemany(f"DELETE FROM {table} WHERE {column} = ?", gone)
        for (room_id,) in self.db.execute(
                "SELECT id FROM games WHERE used < ? OR (game IS NULL AND used < ?)",
                (now - KEEP_SECONDS, now - KEEP_LOBBY_SECONDS)).fetchall():
            self.delete(room_id)
