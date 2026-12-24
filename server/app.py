"""The web server: sends the page to phones and passes requests to rooms.

    python -m server                     this computer only
    python -m server --host 0.0.0.0      also phones on the same Wi-Fi
"""
import argparse
import asyncio
import json
import logging
import secrets
from contextlib import asynccontextmanager
from pathlib import Path

from aiohttp import WSMsgType, web

from scorch.turns import SaveFormatError, TurnError

from . import assets
from .rooms import Room
from .store import Store

WEB = Path(__file__).resolve().parent.parent / "web"
PAGES = {".html", ".css", ".js", ".png", ".webmanifest"}
log = logging.getLogger("server")


class Game:
    """Shares one engine between all rooms.  The engine handles one turn at a
    time, so `engine` covers every use of it; a turn takes a few hundredths of a
    second.  Each room also has its own lock, so its requests are finished, and
    their replays sent, in order."""

    def __init__(self, store):
        self.store = store
        self.engine = asyncio.Lock()
        self.locks = {}           # room number -> lock, while someone is using it
        self.people = {}          # room number -> {player number: socket}

    async def run(self, work, *args):
        async with self.engine:
            return await asyncio.to_thread(work, *args)

    @asynccontextmanager
    async def using(self, room_id):
        """Load a room, with nobody else changing it meanwhile."""
        lock, users = self.locks.get(room_id) or (asyncio.Lock(), 0)
        self.locks[room_id] = lock, users + 1
        try:
            async with lock:
                yield await self.run(self.store.load, room_id)
        finally:
            lock, users = self.locks[room_id]
            if users == 1:
                del self.locks[room_id]
            else:
                self.locks[room_id] = lock, users - 1

    # ------------------------------------------------------------ connections
    async def socket(self, request):
        ws = web.WebSocketResponse(heartbeat=25, max_msg_size=4096)
        await ws.prepare(request)
        seat = None
        try:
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
                    if msg.get("type") in ("create", "resume"):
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
            self.leave(seat, ws)
        return ws

    async def enter(self, ws, msg):
        if msg["type"] == "create":
            key = secrets.token_urlsafe(24)
            seat = await self.run(self._create, msg, key), 0
            await send(ws, {"type": "key", "key": key})
        else:
            seat = await self.run(self.store.find, str(msg.get("key")))
            if seat is None:
                await send(ws, {"type": "gone"})
                return None
        room_id, player = seat
        try:
            async with self.using(room_id) as room:
                old = self.people.setdefault(room_id, {}).get(player)
                self.people[room_id][player] = ws
                if old is not None and old is not ws:
                    await send(old, {"type": "replaced"})     # opened somewhere else
                    await old.close()
                await send(ws, await self.run(room.snapshot, player))
                await self.advance(room_id, room)
        except SaveFormatError:
            await send(ws, {"type": "gone"})
            return None
        return seat

    def _create(self, msg, key):
        return self.store.add(Room.create(msg, key, secrets.randbits(64)))

    def leave(self, seat, ws):
        if seat is None:
            return
        room_id, player = seat
        here = self.people.get(room_id, {})
        if here.get(player) is ws:
            del here[player]
        if not here:
            self.people.pop(room_id, None)

    # ------------------------------------------------------------------- play
    async def play(self, seat, msg):
        room_id, player = seat
        async with self.using(room_id) as room:
            try:
                moves_on = await self.run(self._handle, room_id, room, player, msg)
            except TurnError as err:
                await self.tell(room_id, player, {"type": "error", "text": str(err)})
                moves_on = False
            if moves_on:
                if msg["type"] == "ready":          # new land, or the next screen
                    await self.send_all(room_id, room.snapshot)
                await self.advance(room_id, room)
            else:
                await self.tell(room_id, player, await self.run(room.status, player))

    def _handle(self, room_id, room, player, msg):
        moves_on = room.handle(player, msg)
        self.store.save(room_id, room)
        return moves_on

    async def advance(self, room_id, room):
        """Send turns as they are worked out, until a person has to act."""
        while True:
            replay = await self.run(self._advance, room_id, room)
            if replay is None:
                break
            text = json.dumps(replay, separators=(",", ":"))
            for player in list(self.people.get(room_id, {})):
                await self.tell(room_id, player, text)
        await self.send_all(room_id, room.status)

    def _advance(self, room_id, room):
        replay = room.advance()
        self.store.save(room_id, room)      # the round may end without a replay
        return replay

    async def tell(self, room_id, player, msg):
        ws = self.people.get(room_id, {}).get(player)
        if ws is not None:
            await send(ws, msg)

    async def send_all(self, room_id, view):
        for player in list(self.people.get(room_id, {})):
            await self.tell(room_id, player, await self.run(view, player))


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


async def make_app(database):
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

    app = web.Application(middlewares=[headers])
    app.add_routes([web.get("/ws", game.socket), web.get("/assets.json", art_file),
                    web.get("/{name:[^/]*}", page)])
    return app


def main():
    parser = argparse.ArgumentParser(description="Scorched Earth web server")
    parser.add_argument("--host", default="127.0.0.1", help="0.0.0.0 allows phones on your Wi-Fi")
    parser.add_argument("--port", type=int, default=8080)
    parser.add_argument("--database", default="rooms.sqlite3")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    web.run_app(make_app(args.database), host=args.host, port=args.port, access_log=None)
