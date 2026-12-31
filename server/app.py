"""The web server: sends the page to phones and passes requests to rooms.

    python -m server                     this computer only
    python -m server --host 0.0.0.0      also phones on the same Wi-Fi

Set ADMIN_PASSWORD in the environment to turn on the list of all games at /admin.
"""
import argparse
import asyncio
import hashlib
import json
import logging
import os
import secrets
import time
from contextlib import asynccontextmanager, suppress
from pathlib import Path

from aiohttp import BasicAuth, WSMsgType, web

from scorch import weapons
from scorch.turns import SaveFormatError, TurnError

from . import assets
from .rooms import MAX_NAME, Room, clean_name
from .store import Store

WEB = Path(__file__).resolve().parent.parent / "web"
PAGES = {".html", ".css", ".js", ".png", ".webmanifest", ".woff2"}
CODE_LETTERS = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"      # no I, L, O, 0 or 1
CODE_LENGTH = 5
MAX_GAMES = 300
MAX_SOCKETS = 300
MAX_MINE = 20
SECRET_LENGTH = range(20, 101)
CLOCK_SECONDS = 20
log = logging.getLogger("server")


class Limit:
    """Allows `most` events in any `seconds`, counted over all visitors together.

    Behind a tunnel everybody seems to come from one address, so there is no fair
    way to count per visitor.  People already in a game are never affected."""

    def __init__(self, most, seconds):
        self.most, self.seconds, self.times = most, seconds, []

    def full(self):
        now = time.monotonic()
        self.times = [t for t in self.times if now - t < self.seconds]
        return len(self.times) >= self.most

    def add(self):
        self.times.append(time.monotonic())


def hashed(key):
    """Players prove who they are with a secret key; only this hash is stored."""
    return hashlib.sha256(str(key).encode()).hexdigest()


def secret_of(msg):
    """The hashed secret that tells who sent this, or None from a page without one."""
    secret = msg.get("me")
    return hashed(secret) if isinstance(secret, str) and len(secret) in SECRET_LENGTH else None


class Game:
    """Shares one engine between all rooms.  The engine handles one turn at a
    time, so `engine` covers every use of it; a turn takes a few hundredths of a
    second.  Each room also has its own lock, so its requests are finished, and
    their replays sent, in order.

    A seat is (room number, hashed key).  Seat numbers can still change in the
    lobby, so they are looked up each time."""

    def __init__(self, store):
        self.store = store
        self.engine = asyncio.Lock()
        self.locks = {}           # room number -> lock, while someone is using it
        self.people = {}          # room number -> {hashed key: socket}
        self.sockets = 0
        self.wrong_codes = Limit(30, 60)
        self.new_games = Limit(30, 3600)

    async def run(self, work, *args):
        async with self.engine:
            return await asyncio.to_thread(work, *args)

    @asynccontextmanager
    async def using(self, room_id):
        """Load a room, with nobody else changing it meanwhile.  None if deleted."""
        lock, users = self.locks.get(room_id) or (asyncio.Lock(), 0)
        self.locks[room_id] = lock, users + 1
        try:
            async with lock:
                try:
                    room = await self.run(self.store.load, room_id)
                except SaveFormatError:
                    room = None
                yield room
        finally:
            lock, users = self.locks[room_id]
            if users == 1:
                del self.locks[room_id]
            else:
                self.locks[room_id] = lock, users - 1

    # ------------------------------------------------------------ connections
    async def socket(self, request):
        if self.sockets >= MAX_SOCKETS:
            raise web.HTTPServiceUnavailable()
        ws = web.WebSocketResponse(heartbeat=25, max_msg_size=4096)
        self.sockets += 1
        seat = None
        try:
            await ws.prepare(request)
            async for raw in ws:
                if raw.type != WSMsgType.TEXT:
                    break
                try:
                    msg = json.loads(raw.data)
                    if not isinstance(msg, dict):
                        raise ValueError
                except ValueError:
                    await ws.close()
                    break
                try:
                    if msg.get("type") == "mine":
                        if "decline" in msg:
                            await self.decline(msg)
                        await send(ws, await self.run(self._mine, msg))
                    elif msg.get("type") == "players":
                        await send(ws, await self.run(self._players, msg))
                    elif msg.get("type") in ("create", "join", "resume"):
                        self.leave(seat, ws)
                        seat = None
                        seat = await self.enter(ws, msg)
                    elif seat is None:
                        raise TurnError("start or join a game first")
                    else:
                        await self.play(seat, msg)
                except TurnError as err:
                    await send(ws, {"type": "error", "text": str(err)})
        finally:
            self.sockets -= 1
            self.leave(seat, ws)
        return ws

    def _mine(self, msg):
        """What is going on in each of the games this phone remembers."""
        keys = msg.get("keys")
        games = []
        for key in keys[:MAX_MINE] if isinstance(keys, list) else []:
            room_id = self.store.find(hashed(key))
            try:
                room = room_id and self.store.load(room_id)
            except SaveFormatError:
                room = None
            if room:
                games.append(dict(room.summary(room.seat(hashed(key))), key=key))
        return {"type": "mine", "games": games, "invitations": self._invitations(msg)}

    def _invitations(self, msg):
        """Games this person can still join because somebody asked them."""
        me = secret_of(msg)
        person = me and self.store.person(me)
        name = msg.get("name")
        if person and isinstance(name, str) and name.strip():      # friends see a new name at once
            self.store.rename(person, clean_name(name))
        found = []
        for room_id, sender in self.store.invitations(person)[:MAX_MINE] if person else []:
            try:
                room = self.store.load(room_id)
            except SaveFormatError:
                room = None
            if room and room.open() and person not in [s.get("person") for s in room.seats]:
                found.append({"code": room.code, "from": sender, "names": [s["name"] for s in room.seats]})
        return found

    def _players(self, msg):
        """People to play against: those this person has played with, or the names found by a
        search.  With `person`, the games against that one."""
        me, search, other = secret_of(msg), msg.get("search"), msg.get("person")
        person = me and self.store.person(me)
        if type(other) is int and 0 < other < 2 ** 63:
            return {"type": "duels", "games": self.store.duels(person, other) if person else []}
        search = search.strip()[:MAX_NAME] if isinstance(search, str) else ""
        return {"type": "players", "players": self.store.players(person, search) if person or search else []}

    async def decline(self, msg):
        """Turn an invitation down, and tell the sender if they are looking."""
        me, code = secret_of(msg), str(msg["decline"])
        person = me and await self.run(self.store.person, me)
        room_id = person and await self.run(self.store.find_code, code)
        if not room_id:
            return
        async with self.using(room_id) as room:
            sender = await self.run(self.store.decline, person, room_id)
            for s in room.seats if room and sender else []:
                if s.get("person") == sender:
                    await self.send_to(room_id, s["key"], await self.run(self._friends, room_id, room, sender))

    def _friends(self, room_id, room, person):
        joined = {s.get("person") for s in room.seats}
        friends = self.store.friends(person, room_id) if person else []
        return {"type": "friends", "friends": [dict(f, state="joined") if f["id"] in joined else f for f in friends]}

    def _social(self, room_id, room, player, msg):
        """Requests about friends and invitations, from the lobby."""
        person, other = room.seats[player].get("person"), msg.get("person")
        if msg["type"] != "friends":
            if not person or type(other) is not int or not 0 < other < 2 ** 63:
                raise TurnError("choose somebody from the list")
            if msg["type"] == "unfriend":
                self.store.unfriend(person, other)
            elif not room.open():
                raise TurnError("every place in this game is taken")
            elif not self.store.invite(person, other, room_id):
                raise TurnError("you can't invite that player")
        return self._friends(room_id, room, person)

    def _identify(self, room_id, room, player, msg):
        """Link a seat to the person on this phone, also in games from before people had
        numbers.  Whoever opens a game with its key is the one who plays it from then on."""
        me, seat = secret_of(msg), room.seats[player]
        if not me:
            return
        person = self.store.person(me)
        if person is None or msg["type"] != "resume":
            person = self.store.enrol(me, clean_name(msg.get("name", seat["name"])), seat["icon"])
        if msg["type"] == "join":
            self.store.accept(person, room_id)
        if seat.get("person") != person:
            seat["person"] = person
            self._save(room_id, room)
            if room.gs:
                self.store.meet(room)

    async def enter(self, ws, msg):
        if msg["type"] == "resume":
            me = hashed(msg.get("key"))
            room_id = await self.run(self.store.find, me)
        else:
            key = secrets.token_urlsafe(24)
            me = hashed(key)
            if msg["type"] == "create":
                room_id = await self.run(self._create, msg, me)
            else:
                room_id = await self.join(msg, me)
        if room_id is None:
            await send(ws, {"type": "gone"})
            return None
        async with self.using(room_id) as room:
            player = room.seat(me) if room else None
            if player is None:
                await send(ws, {"type": "gone"})
                return None
            old = self.people.setdefault(room_id, {}).get(me)
            self.people[room_id][me] = ws
            if old is not None and old is not ws:
                await send(old, {"type": "replaced"})         # opened somewhere else
                await old.close()
            await self.run(self._identify, room_id, room, player, msg)
            if msg["type"] != "resume":
                await send(ws, {"type": "key", "key": key, "code": room.code})
            if not room.gs:
                await self.tell_all(room_id, room)
                return room_id, me
            await send(ws, await self.run(room.snapshot, player))
            seen = msg.get("seen")
            if type(seen) is int and 0 <= seen < room.turn:   # show what they missed
                for text in await self.run(self.store.replays_after, room_id, seen):
                    await send(ws, text)
            room.back(player)
            await self.advance(room_id, room)
        return room_id, me

    def _create(self, msg, me):
        if self.new_games.full() or self.store.count() >= MAX_GAMES:
            raise TurnError("too many new games right now, try again later")
        while True:
            code = "".join(secrets.choice(CODE_LETTERS) for _ in range(CODE_LENGTH))
            if self.store.find_code(code) is None:
                break
        room_id = self.store.add(Room.create(msg, me, code))
        self.new_games.add()
        return room_id

    async def join(self, msg, me):
        if self.wrong_codes.full():
            raise TurnError("too many wrong codes, try again in a minute")
        code = str(msg.get("code")).strip().upper()
        room_id = await self.run(self.store.find_code, code)
        if room_id is None:
            self.wrong_codes.add()
            raise TurnError("no game has that code")
        async with self.using(room_id) as room:
            if room is None:
                raise TurnError("no game has that code")
            room.join(msg, me)
            await self.run(self._save, room_id, room)
        return room_id

    def leave(self, seat, ws):
        if seat is None:
            return
        room_id, me = seat
        here = self.people.get(room_id, {})
        if here.get(me) is ws:
            del here[me]
        if not here:
            self.people.pop(room_id, None)

    # ------------------------------------------------------------------- play
    async def play(self, seat, msg):
        room_id, me = seat
        async with self.using(room_id) as room:
            player = room.seat(me) if room else None
            if player is None:
                return
            kind = msg.get("type")
            try:
                if kind == "log" and room.gs:
                    await self.send_to(room_id, me, await self.run(self._log, room_id, room, player, msg))
                elif kind == "quit":
                    await self.remove(room_id, room, me)
                elif kind in ("friends", "invite", "unfriend") and not room.gs:
                    await self.send_to(room_id, me, await self.run(self._social, room_id, room, player, msg))
                elif room.gs:
                    if await self.run(self._handle, room_id, room, player, msg):
                        await self.advance(room_id, room)
                    elif kind in ("buy", "sell"):
                        await self.tell(room_id, room, me)
                    else:
                        await self.tell_all(room_id, room)
                elif player != 0:
                    raise TurnError("only the player who made this game can do that")
                elif kind == "settings":
                    room.configure(msg)
                    await self.run(self._save, room_id, room)
                    await self.tell_all(room_id, room)
                elif kind == "remove":
                    other = msg.get("player")
                    if type(other) is not int or not 0 < other < len(room.seats):
                        raise TurnError("choose another player")
                    await self.remove(room_id, room, room.seats[other]["key"], tell=True)
                elif kind == "start":
                    await self.run(room.start, secrets.randbits(64))
                    await self.run(self.store.meet, room)
                    for i, s in enumerate(room.seats):
                        await self.send_to(room_id, s["key"], await self.run(room.snapshot, i))
                    await self.advance(room_id, room)
                else:
                    raise TurnError("the game has not started yet")
            except TurnError as err:
                await self.send_to(room_id, me, {"type": "error", "text": str(err)})

    def _log(self, room_id, room, player, msg):
        """The shot log after the last turn this phone already has."""
        after = msg.get("after")
        if type(after) is not int or not 0 <= after <= room.turn:
            after = 0
        return {"type": "log", "shots": [room.visible(entry, player)
                                         for entry in self.store.shots_after(room_id, after)]}

    async def remove(self, room_id, room, me, tell=False):
        ws = self.people.get(room_id, {}).pop(me, None)
        if room.remove(room.seat(me)):
            await self.run(self.store.delete, room_id)
        elif room.gs:
            await self.advance(room_id, room)
        else:
            await self.run(self._save, room_id, room)
            await self.tell_all(room_id, room)
        if tell and ws is not None:
            await send(ws, {"type": "gone"})

    def _save(self, room_id, room, replay=None):
        room.update_deadline(time.time())
        self.store.save(room_id, room, replay)

    def _handle(self, room_id, room, player, msg):
        moves_on = room.handle(player, msg)
        self._save(room_id, room)
        return moves_on

    async def advance(self, room_id, room):
        """Send turns as they are worked out, until a person has to act."""
        while True:
            text = await self.run(self._advance, room_id, room)
            if text is None:
                break
            for me in list(self.people.get(room_id, {})):
                await self.send_to(room_id, me, text)
        await self.tell_all(room_id, room)

    def _advance(self, room_id, room):
        try:
            replay = room.advance()
        except Exception:
            log.exception("game %s failed after turn %s", room.code, room.turn)
            raise
        text = replay and json.dumps(replay, separators=(",", ":"))
        self._save(room_id, room, text)     # a round may also end without a replay
        return text

    async def send_to(self, room_id, me, msg):
        ws = self.people.get(room_id, {}).get(me)
        if ws is not None:
            await send(ws, msg)

    async def tell(self, room_id, room, me):
        """Send a player the current state of the lobby or the game."""
        player = room.seat(me)
        if player is not None and me in self.people.get(room_id, {}):
            view = (self._status, room, player) if room.gs else (room.lobby, player)
            await self.send_to(room_id, me, await self.run(*view))

    def _status(self, room, player):
        status, duel = room.status(player, time.time()), room.duel()
        if duel:                            # how they stand after this game
            status["record"] = self.store.record(duel[player][0], duel[1 - player][0])
        return status

    async def tell_all(self, room_id, room):
        for me in list(self.people.get(room_id, {})):
            await self.tell(room_id, room, me)

    # ------------------------------------------------------------------ admin
    async def overview(self):
        """Every game on the server.  Looks at one at a time, so play can go on."""
        games = []
        for room_id in await self.run(self.store.recent):
            found = await self.run(self.store.look, room_id)
            if found is None:                       # deleted in the meantime
                continue
            code, used, room = found
            games.append({"code": code, "idle": max(0, round(time.time() - used)),
                          **(room.overview(set(self.people.get(room_id, ()))) if room
                             else {"state": "broken"})})
        return {"games": games, "most": MAX_GAMES, "connections": self.sockets}

    def shots(self, code):
        """The full shot log of one game with names filled in, or None without that game."""
        room_id = self.store.find_code(code)
        found = room_id and self.store.look(room_id)
        if not found:
            return None
        room = found[2]
        names = [t.name for t in room.gs.tanks] if room and room.gs else []

        def name(player):
            return names[player] if player is not None and player < len(names) else player

        def item(slot):
            return None if slot is None else weapons.ITEMS[slot].name

        shots = self.store.shots_after(room_id, 0)
        for shot in shots:
            shot["name"] = name(shot["player"])
            if "weapon" in shot:
                shot.update(weapon_name=item(shot["weapon"]), guidance_name=item(shot["guidance"]))
            for hit in shot["hits"]:
                hit["name"] = name(hit["player"])
        return {"code": code, "shots": shots}

    # ------------------------------------------------------------------ clock
    async def clock(self):
        """Move on games in which somebody has run out of time."""
        while True:
            try:
                await self.run(self.store.clean, time.time())
                for room_id in await self.run(self.store.due, time.time()):
                    async with self.using(room_id) as room:
                        if room and room.expire(time.time()):
                            await self.advance(room_id, room)
            except Exception:
                log.exception("clock failed")
            await asyncio.sleep(CLOCK_SECONDS)


async def send(ws, msg):
    """Send a message, ignoring phones that have just disconnected."""
    text = msg if isinstance(msg, str) else json.dumps(msg, separators=(",", ":"))
    try:
        await ws.send_str(text)
    except (ConnectionError, RuntimeError):
        pass


@web.middleware
async def headers(request, handler):
    response = await handler(request)
    if not response.prepared:
        response.headers.update({
            "Cache-Control": "no-cache",
            "X-Content-Type-Options": "nosniff",
            "Referrer-Policy": "no-referrer",
            "Content-Security-Policy": "default-src 'self'; connect-src 'self' ws: wss:; "
                                       "style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
                                       "frame-ancestors 'none'"})
    return response


def admin_only(password, handler):
    """Refuse requests without the admin password, which the login form sends along."""
    wrong = Limit(10, 60)

    async def guarded(request):
        if wrong.full():
            return web.Response(status=429, text="Too many wrong passwords. Try again in a minute.")
        given = request.headers.get("Authorization")
        if given:
            try:
                attempt = BasicAuth.decode(given, encoding="utf-8").password
            except ValueError:
                attempt = ""
            if secrets.compare_digest(attempt.encode(), password.encode()):
                return await handler(request)
            wrong.add()
        # No WWW-Authenticate: the page has its own form, so the browser must not ask too.
        return web.Response(status=401, text="That password is not right.")
    return guarded


async def make_app(database, admin_password=None):
    game, art = Game(Store(database)), assets.build()

    async def page(request):
        path = WEB / (request.match_info["name"] or "index.html")
        if path.parent != WEB or path.suffix not in PAGES or not path.is_file():
            raise web.HTTPNotFound()
        return web.FileResponse(path)

    async def art_file(request):
        response = web.Response(text=art, content_type="application/json")
        response.enable_compression()
        return response

    async def scores_page(request):
        return web.FileResponse(WEB / "highscores.html")

    async def scores(request):
        return web.json_response(await game.run(game.store.highscores))

    async def admin_page(request):
        return web.FileResponse(WEB / "admin.html")

    async def admin_games(request):
        return web.json_response(await game.overview())

    async def admin_shots(request):
        found = await game.run(game.shots, request.query.get("code", ""))
        if found is None:
            raise web.HTTPNotFound(text="That game no longer exists.")
        return web.json_response(found)

    async def background(app):
        clock = asyncio.create_task(game.clock())
        yield
        clock.cancel()
        with suppress(asyncio.CancelledError):
            await clock

    app = web.Application(middlewares=[headers])
    app.cleanup_ctx.append(background)
    if admin_password:                # without one there is no admin page at all
        app.add_routes([web.get("/admin", admin_page),
                        web.get("/admin.json", admin_only(admin_password, admin_games)),
                        web.get("/admin/shots.json", admin_only(admin_password, admin_shots))])
    app.add_routes([web.get("/ws", game.socket), web.get("/assets.json", art_file),
                    web.get("/highscores", scores_page), web.get("/highscores.json", scores),
                    web.get("/{name:[^/]*}", page)])
    return app


def main():
    parser = argparse.ArgumentParser(description="Scorched Earth web server")
    parser.add_argument("--host", default="127.0.0.1", help="0.0.0.0 allows phones on your Wi-Fi")
    parser.add_argument("--port", type=int, default=8080)
    parser.add_argument("--database", default="rooms.sqlite3")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    app = make_app(args.database, os.environ.get("ADMIN_PASSWORD"))
    web.run_app(app, host=args.host, port=args.port, access_log=None)
