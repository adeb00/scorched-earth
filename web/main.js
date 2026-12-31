import { Field, aimTip, angleText, drawIcon, drawTank, moveTip, unpackLand } from "./draw.js";
import { play, setSound, soundOn, wakeSound } from "./sound.js";

const $ = (id) => document.getElementById(id);
const FAST = 8;                       // replay speed after "Skip ahead"
const art = await (await fetch("assets.json")).json();
const field = new Field($("canvas"), art);

let game = null;                      // latest "game" message
let status = null;                    // latest "status" message
let aim = null;                       // {angle, power, weapon} while it is your turn
let waiting = [];                     // messages to show once the replay ends
let replay = null;                    // {frames, at}
let behind = false;                   // still showing turns played while this phone was away
let speed = 1;
let tab = "weapons";
let lobby = null;                     // latest "lobby" message, until the game starts

// Games this phone is in: {key, code, seen: last turn watched, shown: last results read}
let mine = JSON.parse(localStorage.getItem("games") || "[]");
let current = null;                   // the one that is open
function remember() {
  mine = mine.slice(-20);
  localStorage.setItem("games", JSON.stringify(mine));
}
function forget(key) {
  mine = mine.filter((g) => g.key !== key);
  remember();
}

// Tells the server who we are, so that friends can invite us.  Made when the first game is
// opened and kept secret: whoever has it is this person.
let secret = localStorage.getItem("me");
function whoAmI() {
  if (!secret) {
    secret = [...crypto.getRandomValues(new Uint8Array(24))].map((n) => n.toString(16).padStart(2, "0")).join("");
    localStorage.setItem("me", secret);
  }
  return secret;
}

// ------------------------------------------------------------------- helpers
function make(tag, props = {}, ...children) {
  const node = Object.assign(document.createElement(tag), props);
  node.append(...children.filter((c) => c != null));
  return node;
}

function icon(slot) {
  const canvas = make("canvas", { width: 22, height: 22 });
  drawIcon(canvas, art.items[slot].icon);
  return canvas;
}

const money = (n) => `$${n.toLocaleString("en-US")}`;
const count = (slot) => status.items[slot];

function show(screen) {
  for (const s of document.querySelectorAll(".screen")) s.hidden = s.id !== screen;
  if (screen === "battle") field.fit();
}

const TOAST_TIME = 2500;              // ms that a message stays up
let toastTimer;
function toast(text) {
  $("toast").textContent = text[0].toUpperCase() + text.slice(1) + (/[.!?]$/.test(text) ? "" : ".");
  $("toast").hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => ($("toast").hidden = true), TOAST_TIME);
}

// ---------------------------------------------------------------- connection
const address = `${location.protocol === "https:" ? "wss" : "ws"}://${location.host}/ws`;
let socket = null;
let hello = null;                     // first message to send after connecting
let retry = 0;
let retryTimer;
let inbox = Promise.resolve();

function connect(first) {
  hello = first;
  clearTimeout(retryTimer);
  if (socket) {
    socket.onclose = null;
    socket.close();
  }
  const ws = (socket = new WebSocket(address));
  ws.onopen = () => {
    retry = 0;
    $("offline").hidden = true;
    ws.send(JSON.stringify({ ...hello, me: whoAmI(), ...(hello.type === "resume" && { seen: current?.seen }) }));
  };
  // Unpacking land takes a moment, so keep messages in the order they came.
  ws.onmessage = (event) => {
    inbox = inbox.then(async () => {
      const msg = await unpack(JSON.parse(event.data));
      if (ws === socket) receive(msg);
    }).catch((error) => console.error(error));
  };
  ws.onclose = () => {
    if (hello.type !== "resume") {     // repeating it could make a second game
      disconnect();
      return toast("Could not reach the game server. Try again in a moment.");
    }
    $("offline").hidden = false;
    retryTimer = setTimeout(() => connect(hello), Math.min(8000, 500 * 2 ** retry++));
  };
}

function disconnect() {
  clearTimeout(retryTimer);
  if (socket) socket.onclose = null;
  socket?.close();
  socket = null;
  $("offline").hidden = true;
}

function send(msg) {
  if (socket?.readyState !== WebSocket.OPEN) {
    toast("Not connected yet. Try again in a moment.");
    return false;
  }
  socket.send(JSON.stringify(msg));
  return true;
}

async function unpack(msg) {
  const pictures = msg.type === "game" ? [msg.picture] : msg.type === "replay" ? [msg.start, ...msg.frames] : [];
  await Promise.all(pictures.map(async (p) => {
    if (p.land) p.land = await unpackLand(p.land);
  }));
  return msg;
}

function receive(msg) {
  if (msg.type === "key") {
    const { rival } = hello;           // chosen from the list of players
    current = { key: msg.key, code: msg.code, seen: 0, shared: !!rival };
    if (rival) send({ type: "invite", person: rival });
    invite("");
    mine.push(current);
    remember();
    history.replaceState(null, "", location.pathname);
    hello = { type: "resume", key: msg.key };
  } else if (msg.type === "lobby") {
    lobby = msg;
    current.code = msg.code;
    showLobby();
    if (inviting() || $("opponents").querySelector(".invite")) send({ type: "friends" });   // who is invited
  } else if (msg.type === "friends") {
    const no = msg.friends.find((f) => f.state === "declined" && friends.some((o) => o.id === f.id && o.state === "invited"));
    const before = invited().join();
    friends = msg.friends;
    if (inviting()) redoSheet();
    if (lobby && invited().join() !== before) showLobby();
    if (no) toast(`${no.name} can't join this game`);
  } else if (msg.type === "gone") {
    if (current) forget(current.key);
    leave();
    toast("That game is no longer available.");
  } else if (msg.type === "replaced") {
    leave();
    toast("This game was opened on another screen.");
  } else if (msg.type === "log") {
    const last = shots.at(-1)?.turn ?? 0;
    shots.push(...msg.shots.filter((shot) => shot.turn > last));
    showLog();
  } else if (msg.type === "error") {
    toast(msg.text);
    fired = false;
    if (game) controls();
    $("shop-done").disabled = $("ranks-next").disabled = false;
    play("ui_beep");
    if (lobby) connect(hello);        // show what the server has
    else if (!game) {
      invite("");                     // that game is full, started or gone
      disconnect();
      listGames();
    }
  } else if (msg.type === "game" && !sameGame(msg)) {
    lobby = null;
    away = null;
    current.code = msg.code;
    waiting = [msg];                  // starting or reconnecting: catch up at once
    replay = null;
    behind = msg.turn > 0;
    shots = [];
    askLog();
  } else {
    if (msg.type === "status") {
      askLog();                       // the turns before it have all been sent
      if (behind && (msg.phase === "shop" || msg.phase === "game_over")) skipToLastTurn();
    }
    waiting.push(msg);
  }
}

// The round ended while this phone was away: show only how, and then the results.
function skipToLastTurn() {
  const missed = waiting.filter((msg) => msg.type === "replay");
  if (!missed.length) return;         // the last turn is already on the screen
  waiting = [...waiting.filter((msg) => msg.type === "game"), missed.at(-1)];
  replay = null;
}

// After a reconnect the server sends the current state, so drop old replays.
let lastSocket = null;
function sameGame() {
  const same = lastSocket === socket;
  lastSocket = socket;
  return same;
}

// ------------------------------------------------------------------ playback
let last = 0;
let owed = 0;
function tick(now) {
  const dt = Math.min(0.1, (now - last) / 1000);
  last = now;
  while (!replay && waiting.length) next(waiting.shift());
  if (replay) {
    owed += dt * 60 * speed;
    for (; owed >= 1 && replay; owed--) {
      const frame = replay.frames[replay.at++];
      if (!frame) {
        watched(replay.n);
        replay = null;
        while (!replay && waiting.length) next(waiting.shift());
        continue;
      }
      if (field.step(frame)) report();
      if (speed === 1) for (const [name, options] of frame.sounds || []) play(name, options);
    }
    info();
  }
  if (!$("battle").hidden) field.render(aim, status?.your_turn && aim ? status.target : null);
  requestAnimationFrame(tick);
}

let reportedUntil = 0;                // when the message about the last damage is gone
let resultsTimer;
// Tells what the shot has done so far; it adds up while napalm burns or a tank falls.
// What lightning did is told apart from it.
function report() {
  const shooter = field.hitBy, { hits, struck } = field;
  const shot = hits.map((hit, i) => struck[i] ? { health: hit.health - struck[i].health,
    shield: hit.shield - struck[i].shield, dead: hit.dead && !struck[i].dead } : hit);
  const whose = shooter === game.you ? "Your shot" : `${game.players[shooter]?.name}'s shot`;
  const texts = [shooter != null && damageText(whose, shot, shooter), damageText("Lightning", struck)].filter(Boolean);
  if (!texts.length) return;
  toast(texts.join(". "));
  reportedUntil = performance.now() + TOAST_TIME;
}

// "Your shot: 40 damage to Bob, 12 to yourself", or "" without damage.
function damageText(cause, hits, shooter, most = 3) {
  const list = hits.map((hit, i) => ({ ...hit, i, total: Math.round(hit.health + hit.shield) }))
    .filter((hit) => hit.total).sort((a, b) => b.total - a.total);
  const parts = list.slice(0, most).map(({ i, health, shield, dead, total }, n) => {
    const me = i === game.you, self = i === shooter;
    const target = health ? (me ? (self ? "yourself" : "you") : self ? "themselves" : game.players[i].name)
      : me ? "your shield" : self ? "their own shield" : `${game.players[i].name}'s shield`;
    const note = dead ? " (destroyed)" : health && shield ? ` (${Math.round(shield)} to the shield)` : "";
    return `${total}${n ? "" : " damage"} to ${target}${note}`;
  });
  if (list.length > most) parts.push(`${list.length - most} more hit`);
  return parts.length ? `${cause}: ${parts.join(", ")}` : "";
}

function watched(turn) {
  current.seen = turn;
  remember();
  showLog();
}

let away = null;                      // players who are being skipped
function next(msg) {
  fired = false;
  if (msg.type === "game") {
    game = msg;
    if (msg.turn !== status?.turn) status = aim = null;    // else it is still your turn: keep your aim
    field.start(msg);
    openLog(logOpen);
    show("battle");
    controls();
  } else if (msg.type === "replay") {
    aim = null;
    owed = 0;
    field.newShot();
    // A laser or a plasma blast has done its damage before the replay starts.
    const hurt = msg.start.phase === "firing" && field.hurt(field.pic.tanks, msg.start.tanks);
    field.show(msg.start);
    field.hitBy = msg.start.shooter;
    if (hurt) report();
    replay = { frames: msg.frames, at: 0, n: msg.n };
    show("battle");
    if (status) status.your_turn = false;
    controls();
  } else if (msg.type === "status") {
    const mineBefore = status?.your_turn;
    status = msg;
    status.until = msg.seconds == null ? null : Date.now() + msg.seconds * 1000;
    speed = 1;
    if (!waiting.length) behind = false;
    watched(msg.turn);
    const left = msg.away.filter((i) => away && !away.includes(i) && i !== game.you);
    if (left.length) toast(`${names(left)} ${left.length > 1 ? "are" : "is"} away, so the game goes on without waiting`);
    away = msg.away;
    if (msg.your_turn && !mineBefore && people() > 1) navigator.vibrate?.(80);
    document.title = msg.waiting.includes(game.you) ? "Your turn! Scorched Earth" : "Scorched Earth";
    setTimeout(() => ($("shop-done").disabled = $("ranks-next").disabled = false), 400);
    field.pic.tanks = msg.tanks;
    if (msg.your_turn) {
      const { angle, power, weapon } = aim || msg;
      aim = { angle, power, weapon: count(weapon) ? weapon : 0 };
    } else {
      aim = null;
      $("sheet").close();
    }
    place();
    controls();
    if (redoSheet && $("sheet").open) redoSheet();
  }
}

// Results stay up until you have read them, even when others are shopping already.
// The battle stays on screen until the message about the last shot is gone.
function place() {
  clearTimeout(resultsTimer);
  if (!status) return;                // left the game while waiting
  const { results, phase } = status;
  const unread = results && (results.over || current.shown !== results.round);
  const wait = reportedUntil - performance.now();
  if (unread && wait > 0) {
    show("battle");
    resultsTimer = setTimeout(place, wait + 50);  // just after the message has gone
  } else if (unread) ranks(results);
  else if (phase === "shop") shop();
  else show("battle");
}

const people = () => game.players.filter((p) => p.human).length;
const names = (list) => list.map((i) => game.players[i].name).join(", ");

function timeLeft() {
  if (!status?.until) return "";
  const minutes = Math.max(1, Math.round((status.until - Date.now()) / 60000));
  return minutes >= 90 ? `${Math.round(minutes / 60)} hours left` : `${minutes} min left`;
}

// -------------------------------------------------------------------- battle
function info() {
  const { round, shooter, wind, phase } = field.pic;
  $("round").textContent = `Round ${Math.min(game.rounds, round + 1)} of ${game.rounds}`;
  $("turn").textContent = shooter == null || phase === "round_end" ? "" :
    (shooter === game.you ? "Your turn" : game.players[shooter].name) +
    (!replay && timeLeft() ? `, ${timeLeft()}` : "");
  const cave = field.pic.sky === "CAVERN" && ["turn_start", "aim", "firing"].includes(phase) && round;
  if (cave !== false && current.cave !== cave) {
    current.cave = cave;
    toast("You are in a cave! Shots that go too high hit the roof");
  }
  $("wind").textContent = wind === 0 ? "No wind" : wind > 0 ? `Wind ${wind} →` : `← Wind ${-wind}`;
}

function controls() {
  const aiming = !!aim && !fired;
  $("battle").classList.toggle("aiming", aiming);
  for (const id of ["weapon", "angle", "left", "right", "power", "less", "more", "gear", "fire"]) $(id).disabled = !aiming;
  if (!aiming) tune(null);
  else placeFire();
  $("skip").hidden = !replay || speed > 1;
  const a = aim || { angle: null, power: null, weapon: null };
  $("angle").textContent = a.angle == null ? "" : angleText(a.angle);
  $("power").textContent = a.power ?? "";
  $("angle").ariaLabel = `Angle ${$("angle").textContent}`;
  $("power").ariaLabel = `Power ${$("power").textContent}`;
  const item = art.items[a.weapon ?? 0];
  if (aim || !$("weapon").textContent) {     // hidden while watching, but it keeps its width
    drawIcon($("weapon").querySelector("canvas"), item.icon);
    $("weapon").querySelector("span").textContent = aim ? `${item.name} ×${count(a.weapon)}` : item.name;
  }
  info();
}

// Tapping the angle or the power shows small buttons for fine changes.
function tune(id) {
  for (const key of ["angle", "power"]) {
    const box = $(key).nextElementSibling;
    box.hidden = key !== id || !box.hidden;
    $(key).ariaExpanded = String(!box.hidden);
    $(key).classList.toggle("on", !box.hidden);
  }
}
$("angle").onclick = () => tune("angle");
$("power").onclick = () => tune("power");

// Fire sits in the lower right corner.  If it would cover a tank there, it goes to the
// lower left, or else to the middle.
function placeFire() {
  const fire = $("fire"), map = $("canvas").getBoundingClientRect();
  let best = null, fewest = Infinity;
  for (const place of ["", "left", "middle"]) {
    fire.dataset.place = place;
    const box = fire.getBoundingClientRect();
    const covered = field.pic.tanks.filter((t) => {
      const x = map.left + t.x * field.scale, y = map.top + t.y * field.scale;
      return t.alive && x > box.left - 14 && x < box.right + 14 && y > box.top - 4 && y - 40 < box.bottom;
    }).length;
    if (covered < fewest) [best, fewest] = [place, covered];
    if (!covered) break;
  }
  fire.dataset.place = best;
}

function setAim(changes) {
  if (!aim) return;
  Object.assign(aim, changes);
  aim.angle = Math.max(0, Math.min(180, Math.round(aim.angle)));
  aim.power = Math.max(0, Math.min(1000, Math.round(aim.power)));
  controls();
}

let fired = false;                    // waiting for the server, so a double tap is one shot
$("fire").onclick = () => {
  if (!aim || fired) return;
  if (status.guidance != null && status.guidance !== art.heat && !status.target) {
    return toast("Tap a target first.");
  }
  fired = send({ type: "fire", ...aim });
  if (fired) field.lastShot = { angle: aim.angle, power: aim.power, round: field.pic.round };
  controls();
};

// Hold a button to keep changing the value, slowly at first.
function hold(id, key, direction, first, fastest) {
  let timer = null;
  const stop = () => {
    clearInterval(timer);
    timer = null;
  };
  $(id).onpointerdown = (event) => {
    if (!aim) return;
    stop();
    event.currentTarget.setPointerCapture(event.pointerId);
    setAim({ [key]: aim[key] + direction });
    const began = performance.now();
    timer = setInterval(() => {
      const held = (performance.now() - began) / 1000 - 0.3;
      if (!aim) return stop();
      if (held > 0) setAim({ [key]: aim[key] + direction * Math.min(fastest, first + held * first * 3) });
    }, 50);
  };
  $(id).onpointerup = $(id).onpointercancel = $(id).onlostpointercapture = stop;
  // Keyboards and screen readers click without a pointer.
  $(id).onclick = (event) => event.detail === 0 && aim && setAim({ [key]: aim[key] + direction });
}
hold("left", "angle", 1, 0.6, 3);
hold("right", "angle", -1, 0.6, 3);
hold("less", "power", -1, 1, 18);
hold("more", "power", 1, 1, 18);

// Drag anywhere on the field to move the tip of the aim line by as much as the finger moves.
// Its direction is the angle and its length the power.  Touching the field changes nothing:
// the drag goes on from the aim there was, wherever it starts.
const SLOW = 0.45, FAST_DRAG = 1.7;   // how far the tip moves per pixel of a slow and a fast drag
const FULL_SPEED = 0.8;               // pixels per ms that count as fast
let drag = null;
$("field").onpointerdown = (event) => {
  if (drag || !game || event.target.closest("button")) return;
  drag = { id: event.pointerId, x: event.clientX, y: event.clientY, at: event.timeStamp, moved: false, speed: 0 };
  event.currentTarget.setPointerCapture(event.pointerId);
};
$("field").onpointermove = (event) => {
  if (drag?.id !== event.pointerId) return;
  const dx = event.clientX - drag.x, dy = drag.y - event.clientY, far = Math.hypot(dx, dy);
  if (!drag.moved) {
    if (far <= 8) return;             // still a tap
    drag.moved = true;
  } else if (aim && !fired) {
    drag.speed += (far / Math.max(1, event.timeStamp - drag.at) - drag.speed) * 0.4;
    const gain = (SLOW + (FAST_DRAG - SLOW) * Math.min(1, drag.speed / FULL_SPEED)) / field.scale;
    // The tip keeps its fractions, so slow drags add up, unless something else changed the aim.
    if (aim.angle !== drag.angle || aim.power !== drag.power) drag.tip = aimTip(aim);
    const [tip, changes] = moveTip(drag.tip, dx * gain, dy * gain, aim.angle);
    setAim(changes);
    Object.assign(drag, { tip, angle: aim.angle, power: aim.power });
    field.dragging = true;
  }
  drag.x = event.clientX;
  drag.y = event.clientY;
  drag.at = event.timeStamp;
};
$("field").onpointerup = (event) => {
  if (drag?.id !== event.pointerId) return;
  if (!drag.moved) tap(...field.locate(event));
  drag = null;
  field.dragging = false;
};
$("field").onpointercancel = (event) => {
  if (drag?.id !== event.pointerId) return;
  drag = null;
  field.dragging = false;
};

function tap(x, y) {
  const near = field.pic.tanks
    .map((t, i) => ({ t, i, far: Math.hypot(t.x - x, t.y - 5 - y) }))
    .filter((o) => o.t.alive && o.far < 30).sort((a, b) => a.far - b.far)[0];
  if (aim && status.guidance != null && status.guidance !== art.heat) {
    if (near?.i === game.you) return;
    const spot = { x: Math.max(0, Math.min(field.w - 1, Math.round(x))),
                   y: Math.max(0, Math.min(field.h - 1, Math.round(y))) };
    send({ type: "gear", do: "target", ...(near ? { player: near.i } : spot) });
  } else if (near) {
    const shield = near.t.shield_hp > 0 ? `, ${art.items[near.t.shield_item].name} ${Math.round(near.t.shield_hp)}` : "";
    toast(`${game.players[near.i].name}: health ${Math.round(near.t.health)}${shield}`);
  }
}

$("skip").onclick = () => {
  speed = FAST;
  controls();
};

// A phone drops a tap when the finger slides a little, so during a battle the buttons
// decide for themselves.  Mouse and keyboard keep using plain clicks.
const SLIDE = 24;                     // pixels a finger may end up outside a button
for (const id of ["menu", "weapon", "gear", "angle", "power", "fire", "skip"]) {
  $(id).addEventListener("touchend", (event) => {
    if (event.touches.length || !event.cancelable) return;
    event.preventDefault();           // no second click from the browser
    const { clientX: x, clientY: y } = event.changedTouches[0];
    const box = $(id).getBoundingClientRect();
    if (x > box.left - SLIDE && x < box.right + SLIDE && y > box.top - SLIDE && y < box.bottom + SLIDE) $(id).click();
  }, { passive: false });
}

// ------------------------------------------------------------------ shot log
let shots = [];                       // every shot so far, also those still to be shown
let logOpen = localStorage.getItem("log") === "open";
let logged = null;                    // what the pane shows now

// Ask for the part that is still missing.
function askLog() {
  if (logOpen && socket?.readyState === WebSocket.OPEN) {
    socket.send(JSON.stringify({ type: "log", after: shots.at(-1)?.turn ?? 0 }));
  }
}

function openLog(open) {
  logOpen = open;
  localStorage.setItem("log", open ? "open" : "closed");
  $("log").hidden = !open;
  $("battle").classList.toggle("logging", open);
  logged = null;
  showLog();
}
$("log-close").onclick = () => openLog(false);

// The newest shot is at the top.  A shot appears once its replay has been watched.
function showLog() {
  if (!logOpen || !game || !current) return;
  const seen = shots.filter((shot) => shot.turn <= current.seen);
  const now = `${game.code} ${seen.length}`;
  if (logged === now) return;         // keeps text that is being selected
  logged = now;
  const list = $("log-list"), scrolled = list.scrollTop, below = list.scrollHeight - scrolled;
  const lines = [];
  let round;
  for (const shot of seen.toReversed()) {
    if (shot.round !== round) lines.push(make("h2", { textContent: `Round ${round = shot.round}` }));
    lines.push(logLine(shot));
  }
  list.replaceChildren(...(lines.length ? lines : [make("p", { className: "note", textContent: "Every shot appears here after it has landed." })]));
  if (scrolled) list.scrollTop = list.scrollHeight - below;      // stay at the shot being read
}

function logLine(shot) {
  const { player, weapon, angle, power, wind, retreat } = shot;
  const colour = make("i");
  if (player != null) colour.style.background = field.colour(field.pic.tanks[player].color);
  const who = player == null ? "No shot" : player === game.you ? "You" : game.players[player].name;
  const by = (cause) => {
    const hits = [];
    for (const hit of shot.hits) if (hit.cause === cause) hits[hit.player] = hit;
    return hits;
  };
  const results = [damageText(retreat ? "Blast" : "Hit", by("shot"), player, Infinity),
    damageText("Fall", by("fall"), player, Infinity), damageText("Lightning", by("lightning"), player, Infinity)].filter(Boolean);
  if (!results.length && weapon != null) results.push("No damage");
  // What the tanks that were hit have left.  Shots from before this was kept have no `left`.
  const left = (shot.left || []).filter(([, health]) => health > 0).map(([i, health, shield]) => {
    const lost = shot.hits.some((hit) => hit.player === i && hit.shield);
    return `${i === game.you ? "You" : game.players[i].name}: ${Math.round(health)} health${
      shield > 0 ? `, ${Math.round(shield)} shield` : lost ? ", no shield" : ""} left`;
  });
  const aim = weapon == null ? [] : [angleText(angle), power != null && `power ${power}`,
    wind ? `wind ${wind > 0 ? `${wind} →` : `← ${-wind}`}` : "no wind"].filter(Boolean);
  return make("article", {}, make("small", { textContent: `#${shot.turn}` }), colour, make("strong", { textContent: who }),
    retreat ? " retreated" : weapon != null ? ` ${art.items[weapon].name}` : "",
    aim.length ? make("p", { textContent: aim.join(", ") }) : null,
    ...results.map((text) => make("p", { className: text === "No damage" ? "" : "hit", textContent: text })),
    ...left.map((text) => make("p", { textContent: text })));
}

// -------------------------------------------------------------------- sheets
let redoSheet = null;
function sheet(title, fill) {
  redoSheet = () => {
    $("sheet").querySelector("h1").textContent = title;
    $("sheet").lastElementChild.replaceChildren(...fill().filter(Boolean));
  };
  redoSheet();
  if (!$("sheet").open) $("sheet").showModal();
}
$("sheet-close").onclick = () => $("sheet").close();
$("sheet").onclick = (event) => event.target === $("sheet") && $("sheet").close();

$("weapon").onclick = () => sheet("Weapons", () => art.items.map((item, slot) =>
  item.offensive && count(slot) > 0 ? make("button", {
    className: aim?.weapon === slot ? "on" : "", title: item.about,
    onclick: () => {
      setAim({ weapon: slot });
      $("sheet").close();
    },
  }, icon(slot), item.name, make("b", { textContent: `×${count(slot)}` })) : null));

$("gear").onclick = () => sheet("Gear", gear);

function gear() {
  const act = (what) => () => send({ type: "gear", ...what });
  const row = (slot, text, note, onclick, on, disabled) => make("button",
    { onclick, className: on ? "on" : "", disabled: !!disabled }, slot == null ? null : icon(slot), text, make("b", { textContent: note }));
  const { slots } = art, s = status;
  const list = [make("p", { textContent: `Health ${s.health}` +
    (s.shield != null ? `, ${art.items[s.shield].name} ${s.shield_hp}` : "") })];
  if (count(slots.battery)) {
    list.push(row(slots.battery, "Use battery", `×${count(slots.battery)}`, act({ do: "battery" }), false, s.health >= 100));
  }
  art.items.forEach((item, slot) => {
    if (item.category === "shield" && count(slot)) {
      list.push(row(slot, `Raise ${item.name}`, `×${count(slot)}`, act({ do: "shield", item: slot }), s.shield === slot));
    }
  });
  if (count(slots.parachute)) {
    list.push(row(slots.parachute, `Parachute ${s.parachute ? "on" : "off"}`, `×${count(slots.parachute)}`, act({ do: "parachute" }), s.parachute));
  }
  if (count(slots.trigger) || s.trigger) {
    list.push(row(slots.trigger, `Contact trigger ${s.trigger ? "on" : "off"}`, `×${count(slots.trigger)}`, act({ do: "trigger" }), s.trigger));
  }
  art.items.forEach((item, slot) => {
    if (item.category !== "guidance" || !count(slot)) return;
    const on = s.guidance === slot;
    list.push(row(slot, item.name, `×${count(slot)}`, () => {
      send({ type: "gear", do: "guidance", item: on ? null : slot });
      if (!on && slot !== art.heat) {
        $("sheet").close();
        toast("Tap a target on the battlefield.");
      }
    }, on));
  });
  if (s.can_move) {
    list.push(make("h2", { textContent: `Drive (fuel ${s.fuel})` }));
    list.push(row(null, "◀ Left", "", act({ do: "move", dir: -1, steps: 5 })));
    list.push(row(null, "Right ▶", "", act({ do: "move", dir: 1, steps: 5 })));
  }
  if (list.length === 1) list.push(make("p", { className: "note", textContent: "You have no gear. You can buy it in the shop between rounds." }));
  return list;
}

$("menu").onclick = () => sheet("Menu", () => [
  make("button", { textContent: `Sound ${soundOn() ? "on" : "off"}`, onclick: () => {
    setSound(!soundOn());
    redoSheet();
  } }),
  make("button", { textContent: `${logOpen ? "Hide" : "Show"} shot log`, onclick: () => {
    openLog(!logOpen);
    askLog();
    $("sheet").close();
  } }),
  document.fullscreenEnabled ? make("button", { textContent: document.fullscreenElement ? "Leave full screen" : "Full screen", onclick: fullScreen }) : null,
  make("button", { textContent: "Retreat from this round", disabled: !aim || fired, onclick: retreat }),
  make("button", { textContent: "Back to start screen", onclick: leave }),
  make("button", { textContent: "Play on another device", onclick: moveDevice }),
  make("button", { textContent: "Quit for good", onclick: () => sheet("Quit for good?", () => [
    make("p", { textContent: "You cannot come back to this game. Your turns are skipped and the others play on." }),
    make("button", { textContent: "Quit", className: "go", onclick: quit }),
    make("button", { textContent: "Keep playing", onclick: () => $("sheet").close() }),
  ]) }),
  make("p", { textContent: "Going back to the start screen keeps your place. If others are waiting for you, you have a day to come back." }),
  document.fullscreenEnabled || navigator.standalone ? null :
    make("p", { textContent: "For full screen on iPhone: tap Share, then Add to Home Screen. To continue this game there, copy the link under Play on another device and paste it under Join game." }),
]);

// Only possible in your own turn.
const retreat = () => sheet("Retreat?", () => [
  make("p", { textContent: "Your tank leaves this round. You earn nothing more, but nobody scores for destroying you." }),
  make("button", { textContent: "Retreat", className: "go", onclick: () => {
    fired = send({ type: "gear", do: "retreat" });
    controls();
    $("sheet").close();
  } }),
  make("button", { textContent: "Keep fighting", onclick: () => $("sheet").close() }),
]);

async function fullScreen() {
  $("sheet").close();
  if (!document.fullscreenElement) return hideBars();
  await document.exitFullscreen().catch(() => {});
}
async function hideBars() {
  try {
    await document.documentElement.requestFullscreen({ navigationUI: "hide" });
    await screen.orientation?.lock?.("landscape");
  } catch {
    // Not every phone allows this; the game works without it.
  }
}

// Browsers only allow full screen after a tap, so Android phones get it on the way into a
// game.  Apple's browsers have navigator.standalone: iPads keep their bars, iPhones can't.
function hideBarsOnPhone() {
  if (navigator.standalone === undefined && matchMedia("(pointer: coarse)").matches
    && !matchMedia("(display-mode: fullscreen)").matches) hideBars();
}

// Leave the game or lobby for good.
function quit() {
  if (!send({ type: "quit" })) return;
  forget(current.key);
  leave();
}

// A link to copy or share.  Phones only allow the share menu on https pages.
function linkSheet(title, text, hash, first = () => []) {
  const url = `${location.origin}/#${hash}`;
  sheet(title, () => [
    ...first(),
    make("p", { textContent: text }),
    make("input", { value: url, readOnly: true, ariaLabel: "Link", onclick: (e) => e.target.select() }),
    make("button", { textContent: "Copy link", onclick: async (e) => {
      try {
        await navigator.clipboard.writeText(url);
      } catch {
        $("sheet").querySelector("input").select();
        document.execCommand("copy");
      }
      e.target.textContent = "Copied";
    } }),
    navigator.share ? make("button", { textContent: "Share", onclick: () => navigator.share({ url }).catch(() => {}) }) : null,
  ]);
}
const moveDevice = () => linkSheet("Play on another device",
  "Open this link on the other device to take over your place. Keep it to yourself: anyone who has it can play as you.", `key=${current.key}`);

function leave() {
  disconnect();
  $("sheet").close();
  document.title = "Scorched Earth";
  game = status = aim = replay = lobby = current = null;
  friends = [];
  waiting = [];
  shots = [];
  setup();
}

// ---------------------------------------------------------- shop and rankings
function shop() {
  $("shop-cash").textContent = money(status.cash);
  for (const name of ["weapons", "gear"]) $(`shop-${name}`).ariaSelected = String(tab === name);
  const others = status.waiting.filter((i) => i !== game.you);
  $("shop-done").textContent = status.ready ? "Keep shopping" : people() > 1 ? "I'm ready" : "Start round";
  $("shop-done").classList.toggle("go", !status.ready);
  const top = $("goods").scrollTop;
  const note = !others.length ? null : make("p", { className: "note", textContent:
    `${status.ready ? "The round starts when everyone is ready. Waiting" : "Also waiting"} for ${names(others)}${timeLeft() ? `, ${timeLeft()}` : ""}.` });
  $("goods").replaceChildren(...(note ? [note] : []), ...(status.ready ? [] : status.shop)
    .filter((row) => art.items[row.item].offensive === (tab === "weapons"))
    .map((row) => {
      const item = art.items[row.item];
      return make("article", { className: "item" }, icon(row.item), make("strong", { textContent: item.name }),
        make("span", { className: "own", textContent: `Own ${count(row.item)}` }),
        make("p", { textContent: item.about }),
        make("div", {},
          make("button", { textContent: `Buy ${item.bundle}: ${money(row.price)}`, disabled: !row.buy,
            onclick: () => send({ type: "buy", item: row.item }) }),
          row.sell ? make("button", { textContent: `Sell: ${money(row.sell)}`, className: "quiet",
            onclick: () => send({ type: "sell", item: row.item }) }) : null));
    }));
  show("shop");
  $("goods").scrollTop = top;
}
for (const name of ["weapons", "gear"]) {
  $(`shop-${name}`).onclick = () => {
    tab = name;
    $("goods").scrollTop = 0;
    shop();
  };
}

// Ignore extra taps until the next screen arrives.
function ready() {
  $("shop-done").disabled = $("ranks-next").disabled = send({ type: "ready", ready: !status.ready });
}
$("shop-done").onclick = ready;

function ranks({ rows, left, over, quote }) {
  $("ranks-title").textContent = over ? "Final scores" : "Round over";
  $("ranks-left").textContent = over ? "" : `${left} ${left === 1 ? "round" : "rounds"} left`;
  $("ranks-next").textContent = over ? "Done" : "Go to shop";
  $("ranks-next").onclick = over ? () => {
    forget(current.key);
    leave();
  } : () => {
    current.shown = status.results.round;
    remember();
    place();
  };
  const cells = (tag, ...texts) => texts.map((t) => make(tag, {}, t));
  const body = rows.map((r, i) => {
    const name = make("span", {}, make("i"), game.players[r.player].name + (r.player === game.you ? " (you)" : ""));
    const { computer } = game.players[r.player];
    if (computer) name.append(make("small", {}, art.computers[computer - 1]));
    name.firstChild.style.background = field.colour(status.tanks[r.player].color);
    return make("tr", {}, ...cells("td", `${i + 1}`, name, `${r.wins}`, r.score.toLocaleString("en-US"), money(r.cash)));
  });
  // How two people stand against each other, after a game without other people.
  const other = game.players.findIndex((p, i) => p.human && i !== game.you);
  $("ranks-body").replaceChildren(
    ...(over && status.record ? [versus(status.record, game.players[other].name)] : []),
    make("table", {}, make("thead", {}, make("tr", {}, ...cells("th", "#", "Player", "Survived", "Score", "Cash"))),
      make("tbody", {}, ...body)),
    ...(quote ? [make("blockquote", {}, `“${quote[0]}”`, make("cite", {}, quote[1]))] : []));
  show("ranks");
}

// --------------------------------------------------------------------- setup
const HUMAN = 0;                          // other opponents are computer types
const choices = { name: "", icon: 3, rounds: 3, cash: 50000, opponents: [HUMAN, 4, 6],
                  ...JSON.parse(localStorage.getItem("setup") || "{}") };

const save = () => localStorage.setItem("setup", JSON.stringify(choices));

function picks(id, options, chosen, label, choose, allowed = () => true) {
  $(id).replaceChildren(...options.map((value) => make("button", {
    className: chosen === value ? "on" : "", disabled: !choose || !allowed(value), onclick: () => choose(value),
  }, label(value))));
}

function tankPicture(i, colour) {
  const canvas = make("canvas", { width: 44, height: 36, role: "img", ariaLabel: art.tanks[i].name });
  drawTank(canvas.getContext("2d"), art.tanks[i], 22, 32, 60, colour, 2.6);
  return canvas;
}

function setup() {
  $("name").value = choices.name;
  $("name").maxLength = art.maxName;
  picks("tanks", art.tanks.flatMap((t, i) => (t.computerOnly ? [] : [i])), choices.icon,
    (i) => tankPicture(i, "#fc2828"), (i) => {
      choices.icon = i;
      save();
      setup();
    });
  const tank = art.tanks[choices.icon];
  $("tank-about").textContent = `${tank.name}: ${tank.mobile ? "can drive if you buy fuel" : "can't drive"}`;
  invite(invitation);
  show("setup");
  listGames();
}

// After opening a friend's link, joining that game is the main button.
let invitation = "";
function invite(code) {
  invitation = code;
  $("invited").hidden = !code;
  // An iPhone opens links in the browser, even with the game on the Home Screen.
  $("invited-home").hidden = !code || navigator.standalone !== false;
  $("invited-home").textContent = `Do you play from your Home Screen? Open the game there, tap Join game and type ${code}.`;
  $("invited").parentElement.classList.toggle("invited", !!code);
  $("to-join").textContent = code ? `Join game ${code}` : "Join game";
  $("to-join").classList.toggle("go", !!code);
  $("create").classList.toggle("go", !code);
}

// Ask the server how each saved game is doing and who invites us.
function listGames(more = {}) {
  if (!mine.length && !secret) return $("mine").replaceChildren();
  const ws = new WebSocket(address);
  ws.onopen = () => ws.send(JSON.stringify({ type: "mine", keys: mine.map((g) => g.key), me: secret, name: choices.name, ...more }));
  ws.onmessage = (event) => {
    const { games, invitations } = JSON.parse(event.data);
    ws.close();
    $("create").classList.toggle("go", !invitation && !invitations.length);
    $("invitations").replaceChildren(...invitations.map(({ code, from, names }) => {
      const others = names.filter((name) => name !== from);
      return make("div", {},
        make("p", {}, make("strong", { textContent: from }), ` invites you to a game${others.length ? ` with ${others.join(", ")}` : ""}.`),
        make("div", { className: "row" },
          make("button", { textContent: "Join", className: "go", onclick: () => {
            hideBarsOnPhone();
            join(code);
          } }),
          make("button", { textContent: "No thanks", onclick: () => listGames({ decline: code }) })));
    }));
    mine = mine.filter((g) => games.some((o) => o.key === g.key));
    remember();
    const order = ["you", "lobby", "others", "over"];
    const text = { you: "Your turn", others: "Waiting for others", over: "Finished" };
    games.sort((a, b) => order.indexOf(a.state) - order.indexOf(b.state));
    $("mine").replaceChildren(...(games.length ? [make("h2", { textContent: "Your games" })] : []),
      ...games.map((g) => make("button", { onclick: () => {
        hideBarsOnPhone();
        resume(g.key);
      } }, make("strong", { textContent: g.code }),
        make("span", { textContent: g.names.length ? `with ${g.names.join(", ")}` : "only you" }),
        make(g.state === "you" ? "b" : "small", { textContent: text[g.state]
          || (g.names.length + 1 < g.people ? `${g.names.length + 1} of ${g.people} joined` : "Ready to start") }))));
  };
}
setInterval(() => !$("setup").hidden && !document.hidden && listGames(), 30000);

function resume(key) {
  current = mine.find((g) => g.key === key);
  connect({ type: "resume", key });
}

$("name").oninput = () => {
  choices.name = $("name").value;
  save();
};
$("name").onchange = () => listGames();       // tells the server, so friends see the new name
$("to-highscores").onclick = () => (location.href = `highscores${invitation && `#${invitation}`}`);
$("create").onclick = () => {
  hideBarsOnPhone();
  connect({ type: "create", ...choices });
};
function join(code) {
  const known = mine.find((g) => g.code === code);
  if (known) return resume(known.key);
  connect({ type: "join", code, name: choices.name, icon: choices.icon });
}
$("to-join").onclick = () => {
  if (invitation) {
    hideBarsOnPhone();
    return join(invitation);
  }
  $("code").value = "";
  show("enter");
  $("code").focus();
};
$("enter-back").onclick = () => setup();
$("join").onsubmit = (event) => {
  event.preventDefault();
  const code = $("code").value.trim().split("#").pop();   // A pasted link has the code after the #.
  if (!code) return toast("Type the code your friend gave you.");
  $("code").blur();
  hideBarsOnPhone();
  if (code.startsWith("key=")) takeOver(code.slice(4));
  else join(code.toUpperCase());
};

// ------------------------------------------------------------------- players
// People you have played with, or everybody whose name matches the search.
let asked = 0;                        // only the answer to the last question counts
function ask(msg, answer, failed) {
  const ws = new WebSocket(address);
  let answered = false;
  ws.onopen = () => ws.send(JSON.stringify({ type: "players", me: secret, ...msg }));
  ws.onmessage = (event) => {
    answered = true;
    ws.close();
    answer(JSON.parse(event.data));
  };
  ws.onclose = () => answered || failed();
}

function findPlayers() {
  const search = $("search").value.trim(), number = ++asked;
  const note = (textContent) => $("found").replaceChildren(make("p", { className: "note", textContent }));
  ask({ search }, ({ players }) => {
    if (number !== asked) return;
    if (!players.length) {
      return note(search ? "Nobody found. You can find people once they have started or joined a game."
        : "People you play with appear here. Search a name to play against somebody new.");
    }
    $("found").replaceChildren(...players.map((p) => {
      const played = p.won + p.lost + p.drawn;
      return make("button", { onclick: () => showPlayer(p) }, tankPicture(p.icon, "#fc2828"), make("strong", { textContent: p.name }),
        make("small", { textContent: p.time ? playedWhen(p.time) : "Not played yet" }),
        played ? make("b", { textContent: `${p.won} – ${p.lost}`, ariaLabel: `${p.won} won, ${p.lost} lost` }) : null);
    }));
  }, () => number === asked && note("Could not reach the game server. Try again in a moment."));
}

function versus({ won, lost, drawn }, name) {
  return make("p", { className: "versus", textContent:
    `You ${won} – ${lost} ${name}${drawn ? ` (${drawn} ${drawn === 1 ? "draw" : "draws"})` : ""}` });
}

function showPlayer(player) {
  const { id, name } = player, played = player.won + player.lost + player.drawn;
  let games = null, text = "Loading…";
  const cells = (tag, ...texts) => make("tr", {}, ...texts.map((t) => make(tag, {}, t)));
  const fill = () => [
    played ? versus(player, name) : make("p", { textContent: "You have not finished a game with just the two of you yet. Computer players may join in." }),
    make("button", { className: "go challenge", textContent: `Start game against ${name}`, onclick: () => challenge(id) }),
    played && !games ? make("p", { className: "note", textContent: text }) : null,
    games?.length ? make("table", {},
      make("thead", {}, cells("th", "Date", "Result", "You", name, "Rounds", "Computers")),
      make("tbody", {}, ...games.map((g) => cells("td", new Date(g.time * 1000).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" }),
        ["Lost", "Draw", "Won"][g.result + 1], g.score.toLocaleString("en-US"), g.other_score.toLocaleString("en-US"), `${g.rounds}`, `${g.computers}`)))) : null,
  ];
  sheet(name, fill);
  const mySheet = redoSheet;
  const update = () => $("sheet").open && redoSheet === mySheet && redoSheet();
  if (played) {
    ask({ person: id }, (msg) => {
      games = msg.games;
      update();
    }, () => {
      text = "Could not load the games.";
      update();
    });
  }
}

// A new game with one place for this person, next to the computers of the last game.
function challenge(rival) {
  $("sheet").close();
  hideBarsOnPhone();
  const opponents = [HUMAN, ...choices.opponents.filter((kind) => kind !== HUMAN)];
  connect({ type: "create", ...choices, opponents, rival });
}

$("to-players").onclick = () => {
  $("search").value = "";
  $("found").replaceChildren();
  show("players");
  findPlayers();
};
$("players-back").onclick = () => setup();
let searchTimer;
$("search").oninput = () => {
  clearTimeout(searchTimer);
  searchTimer = setTimeout(findPlayers, 250);
};
$("search").onkeydown = (event) => {
  if (event.key === "Enter") $("search").blur();   // puts the keyboard away
};

// --------------------------------------------------------------------- lobby
// How good a computer type is: up to five blocks, or a question mark.
const skill = (kind) => blocks(art.computerChoices.find(([k]) => k === kind)[1]);
function blocks(level) {
  return make("span", { className: "skill", role: "img", ariaLabel: level ? `Skill ${level} of 5` : "Skill unknown" },
    ...(level ? [1, 2, 3, 4, 5].map((n) => make("i", { className: n <= level ? "full" : "" })) : ["?"]));
}
// Small pictures of a person and a computer, one character for each pixel.
const FACES = {
  human: ["...####...", "..######..", "..######..", "..######..", "...####...", "..........", ".########.", "##########", "##########", "##########"],
  computer: ["##########", "#........#", "#.##..##.#", "#........#", "#.######.#", "#........#", "##########", "....##....", "..######..", ".########."],
};
function face(kind) {
  const canvas = make("canvas", { className: "face", width: 10, height: 10 }), pen = canvas.getContext("2d");
  pen.fillStyle = kind === HUMAN ? "#fff" : "#ffd84a";
  FACES[kind === HUMAN ? "human" : "computer"].forEach((line, y) => [...line].forEach((c, x) => c === "#" && pen.fillRect(x, y, 1, 1)));
  return canvas;
}
function showLobby() {
  const { players, you, rounds, cash, opponents } = lobby;
  const people = opponents.filter((kind) => kind === HUMAN).length + 1;
  const host = you === 0, missing = people - players.length;
  const change = (what) => {
    Object.assign(choices, { rounds, cash, opponents }, what);
    save();
    if (!send({ type: "settings", rounds: choices.rounds, cash: choices.cash, opponents: choices.opponents })) return;
    lobby = { ...lobby, ...what };          // at once, so a quick second tap builds on this one
    showLobby();
  };
  $("lobby-me").replaceChildren(tankPicture(players[you].icon, art.colours[you]), make("span", { textContent: players[you].name }));
  $("start").hidden = !host;
  $("start").disabled = missing > 0 || !opponents.length;
  $("lobby-note").textContent = missing > 0
    ? `${players.length} of ${people} people are here. ${host ? "Tap Invite next to each open place. You can close this page and start later." : "The game starts after everyone has joined."}`
    : !host ? `Waiting for ${players[0].name} to start the game.`
    : !opponents.length ? "Add an opponent first."
    : people > 1 ? "Everyone is here. Tap Start game." : "Playing on your own against the computer. Tap Start game. To play with a friend, change an opponent to Human.";
  picks("rounds", art.rounds, rounds, String, host && ((value) => change({ rounds: value })));
  picks("cash", art.cash, cash, money, host && ((value) => change({ cash: value })));
  const kinds = ["Human", ...art.computers];
  // Friends who have joined take the human places from the top.
  const joined = players.map((p, i) => ({ ...p, i })).filter((p) => p.i !== you);
  // The places after them show who is invited, but are for whoever joins first.
  const asked = invited();
  $("opponents").replaceChildren(...opponents.map((kind, row) => {
    const friend = kind === HUMAN && joined.shift();
    const open = kind === HUMAN && !friend, guest = open && asked.shift();
    return make("div", {}, friend
      ? make("div", { className: "joined" }, tankPicture(friend.icon, art.colours[friend.i]), make("strong", { textContent: friend.name }),
        make("small", { textContent: friend.i ? "joined" : "made this game" }))
      : make("button", { className: kind === HUMAN ? "kind human" : "kind", ariaLabel: `Opponent ${row + 1}: ${guest ? `${guest}, invited` : kinds[kind]}`, disabled: !host,
        onclick: () => sheet(`Opponent ${row + 1}`, () => {
          const choice = (k) => make("button", {
            className: `choice${k === HUMAN ? " human" : ""}${k === kind ? " on" : ""}`, onclick: () => {
              $("sheet").close();
              change({ opponents: opponents.with(row, k) });
            } }, make("strong", { textContent: kinds[k] }), k === HUMAN ? null : skill(k));
          return [choice(HUMAN),
            make("p", { className: "legend" }, make("span", { textContent: "Computer players" }),
              make("span", {}, "Skill:"), blocks(1), "low", blocks(5), "high", blocks(0), "surprise"),
            ...art.computerChoices.map(([k]) => choice(k))];
        }) },
        face(kind), make("strong", { textContent: guest || kinds[kind] }), guest ? make("small", { textContent: "invited" }) : null,
        kind === HUMAN ? null : skill(kind), make("span", { textContent: "▾" })),
      open ? make("button", { className: "invite", textContent: "Invite", onclick: openInvite }) : null,
      host ? make("button", { textContent: "✕", ariaLabel: friend ? `Remove ${friend.name}` : "Remove opponent",
        onclick: () => (friend ? send({ type: "remove", player: friend.i }) : change({ opponents: opponents.toSpliced(row, 1) })) }) : null);
  }));
  $("add").hidden = !host;
  $("add").disabled = opponents.length + 1 >= art.maxTanks;
  $("add").onclick = () => change({ opponents: [...opponents, opponents.at(-1) ?? HUMAN] });
  show("lobby");
}
let friends = [];                     // people we have played with, for the open lobby
const invited = () => friends.filter((f) => f.state === "invited").map((f) => f.name);
const INVITE = "Invite friends";
const inviting = () => lobby && $("sheet").open && $("sheet").querySelector("h1").textContent === INVITE;
function openInvite() {
  current.shared = true;
  remember();
  linkSheet(INVITE, `Send this link, or let them type the code ${lobby.code}.`, lobby.code, friendList);
  send({ type: "friends" });
}
function friendList() {
  if (!friends.length) return [make("p", { textContent: "People you have played with appear here. To invite somebody else without a link, start the game from Players on the start screen." })];
  const full = lobby.players.length > lobby.opponents.filter((kind) => kind === HUMAN).length;
  const notes = { invited: "Invited", declined: "Can't join", joined: "Joined" };
  return [
    make("p", { textContent: full ? `Every place is taken.${lobby.you === 0 ? " Add a human opponent to invite somebody." : ""}`
      : "Tap a name to invite them. They see it when they open the game." }),
    ...friends.map((f) => make("div", { className: "friend" },
      make("button", { disabled: full || !!f.state, onclick: () => send({ type: "invite", person: f.id }) },
        make("strong", { textContent: f.name }), make("b", { textContent: notes[f.state] ?? playedWhen(f.time) })),
      make("button", { textContent: "✕", ariaLabel: `Remove ${f.name} from this list`, onclick: () => sheet(`Remove ${f.name}?`, () => [
        make("p", { textContent: "You can't invite each other until you play together again." }),
        make("button", { textContent: "Remove", className: "go", onclick: () => {
          send({ type: "unfriend", person: f.id });
          openInvite();
        } }),
        make("button", { textContent: "Keep", onclick: openInvite }),
      ]) }))),
    make("h2", { textContent: "Somebody new" }),
  ];
}
function playedWhen(time) {
  const days = Math.floor((Date.now() / 1000 - time) / 86400);
  return days < 1 ? "Played today" : days < 2 ? "Played yesterday" : `Played ${days} days ago`;
}
$("start").onclick = () => send({ type: "start" });
// Only started games are kept, so Back gives this one up.  Ask first when friends would notice.
$("lobby-back").onclick = () => {
  const { players, you } = lobby;
  if (players.length < 2 && !current.shared) return quit();
  sheet("Go back?", () => [
    make("p", { textContent: you ? "You give up your place in this game."
      : players.length > 1 ? `You give up your place, and ${players[1].name} can start the game instead.`
      : "This game is deleted, and the invitation you sent stops working." }),
    make("p", { textContent: "To wait for the others, stay here or just close the page." }),
    make("button", { textContent: "Go back", className: "go", onclick: quit }),
    make("button", { textContent: "Stay", onclick: () => $("sheet").close() }),
  ]);
};

// --------------------------------------------------------------------- start
// Opened from the Home Screen, an iPhone on its side reports a page that is shorter
// than the screen and leaves a strip empty, so take the height from the screen itself.
function fill() {
  const wide = Math.max(screen.width, screen.height), high = Math.min(screen.width, screen.height);
  const full = navigator.standalone && innerWidth === wide;
  if (full) document.documentElement.style.setProperty("--full", `${high}px`);
  else document.documentElement.style.removeProperty("--full");
}
// Which side an iPhone's camera is on.  Elsewhere the safe areas are left as they are.
function findCamera() {
  const angle = navigator.standalone === undefined ? undefined : screen.orientation?.angle ?? window.orientation;
  const side = { 90: "left", 270: "right", "-90": "right" }[angle];
  if (side) document.documentElement.dataset.camera = side;
  else delete document.documentElement.dataset.camera;
}
function fit() {
  fill();
  findCamera();
  field.fit();
  if (aim && !$("battle").hidden) placeFire();
}
addEventListener("resize", fit);
addEventListener("orientationchange", fit);  // Turning the phone end for end resizes nothing.
new ResizeObserver(fit).observe($("field"));
fill();
findCamera();
$("home-tip").hidden = navigator.standalone !== false || document.fullscreenEnabled;
for (const kind of ["pointerup", "click", "keydown"]) addEventListener(kind, wakeSound);
document.addEventListener("visibilitychange", () => {
  if (!document.hidden && !$("setup").hidden) listGames();
  // A locked phone falls behind, and its connection can be dead without the page knowing.
  if (!document.hidden && game) connect(hello);
});
// After a day of absence your turns are skipped until you touch the screen again.
addEventListener("pointerdown", () => {
  if (game && status?.away.includes(game.you)) send({ type: "back" });
});
setInterval(() => game && !replay && !$("battle").hidden && info(), 30000);

function takeOver(key) {
  if (!mine.some((g) => g.key === key)) mine.push({ key });
  remember();
  resume(key);
}
// Links look like /#ABCDE (join a game) or /#key=... (take over from another device).
function openLink() {
  const link = location.hash.slice(1);
  if (!link) return;
  history.replaceState(null, "", location.pathname);
  if (game || lobby) leave();
  if (link.startsWith("key=")) return takeOver(link.slice(4));
  const known = mine.find((g) => g.code === link.toUpperCase());
  if (known) return resume(known.key);
  invite(link.slice(0, 5).toUpperCase());
  show("setup");
}
addEventListener("hashchange", openLink);
setup();
openLink();
requestAnimationFrame(tick);
