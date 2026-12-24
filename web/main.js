import { Field, drawIcon, drawTank, unpackLand } from "./draw.js";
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
let speed = 1;
let tab = "weapons";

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

let toastTimer;
function toast(text) {
  $("toast").textContent = text[0].toUpperCase() + text.slice(1) + (/[.!?]$/.test(text) ? "" : ".");
  $("toast").hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => ($("toast").hidden = true), 2500);
}

// ---------------------------------------------------------------- connection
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
  const mine = (socket = new WebSocket(`${location.protocol === "https:" ? "wss" : "ws"}://${location.host}/ws`));
  mine.onopen = () => {
    retry = 0;
    $("offline").hidden = true;
    mine.send(JSON.stringify(hello));
  };
  // Unpacking land takes a moment, so keep messages in the order they came.
  mine.onmessage = (event) => {
    inbox = inbox.then(async () => {
      const msg = await unpack(JSON.parse(event.data));
      if (mine === socket) receive(msg);
    }).catch((error) => console.error(error));
  };
  mine.onclose = () => {
    const key = localStorage.getItem("key");
    $("offline").hidden = false;
    // Never repeat "create": that would start a second game.
    if (key && hello.type === "create" && game) hello = { type: "resume", key };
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
    localStorage.setItem("key", msg.key);
    hello = { type: "resume", key: msg.key };
  } else if (msg.type === "gone") {
    localStorage.removeItem("key");
    leave();
    toast("That game is no longer available.");
  } else if (msg.type === "replaced") {
    leave();
    toast("This game was opened on another screen.");
  } else if (msg.type === "error") {
    toast(msg.text);
    fired = false;
    if (game) controls();
    $("shop-done").disabled = $("ranks-next").disabled = false;
    play("ui_beep");
    if (!game) disconnect();
  } else if (msg.type === "game" && !sameGame(msg)) {
    waiting = [msg];                  // starting or reconnecting: catch up at once
    replay = null;
  } else {
    waiting.push(msg);
  }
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
        replay = null;
        while (!replay && waiting.length) next(waiting.shift());
        continue;
      }
      field.step(frame);
      if (speed === 1) for (const [name, options] of frame.sounds || []) play(name, options);
    }
    info();
  }
  if (!$("battle").hidden) field.render(aim, status?.your_turn && aim ? status.target : null);
  requestAnimationFrame(tick);
}

function next(msg) {
  fired = false;
  if (msg.type === "game") {
    game = msg;
    status = aim = null;
    field.start(msg);
    show("battle");
    controls();
  } else if (msg.type === "replay") {
    aim = null;
    owed = 0;
    field.show(msg.start);
    replay = { frames: msg.frames, at: 0 };
    if (status) status.your_turn = false;
    controls();
  } else if (msg.type === "status") {
    status = msg;
    speed = 1;
    setTimeout(() => ($("shop-done").disabled = $("ranks-next").disabled = false), 400);
    field.pic.tanks = msg.tanks;
    if (msg.your_turn) {
      const { angle, power, weapon } = aim || msg;
      aim = { angle, power, weapon: count(weapon) ? weapon : 0 };
    } else {
      aim = null;
      $("sheet").close();
    }
    if (msg.phase === "shop") shop();
    else if (msg.rankings) ranks(msg.rankings);
    else show("battle");
    controls();
    if (redoSheet && $("sheet").open) redoSheet();
  }
}

// -------------------------------------------------------------------- battle
function info() {
  const { round, shooter, wind, phase } = field.pic;
  $("round").textContent = `Round ${Math.min(game.rounds, round + 1)} of ${game.rounds}`;
  $("turn").textContent = shooter == null || phase === "round_end" ? "" :
    shooter === game.you ? "Your turn" : game.players[shooter].name;
  $("wind").textContent = wind === 0 ? "No wind" : wind > 0 ? `Wind ${wind} →` : `← Wind ${-wind}`;
}

function controls() {
  for (const b of document.querySelectorAll("#controls button")) b.disabled = (!aim || fired) && b.id !== "menu";
  $("skip").hidden = !replay || speed > 1;
  const a = aim || { angle: null, power: null, weapon: null };
  $("angle").textContent = a.angle == null ? "" : a.angle === 90 ? "90°" :
    a.angle < 90 ? `${a.angle}° →` : `← ${180 - a.angle}°`;
  $("power").textContent = a.power ?? "";
  const item = art.items[a.weapon ?? 0];
  drawIcon($("weapon").querySelector("canvas"), item.icon);
  $("weapon").querySelector("span").textContent = aim ? `${item.name} ×${count(a.weapon)}` : "";
  info();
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

// Drag anywhere: the barrel points at your finger, and further away is stronger.
let drag = null;
$("canvas").onpointerdown = (event) => {
  if (drag || !game) return;
  drag = { id: event.pointerId, x: event.clientX, y: event.clientY, moved: false };
  event.currentTarget.setPointerCapture(event.pointerId);
};
$("canvas").onpointermove = (event) => {
  if (drag?.id !== event.pointerId) return;
  if (Math.hypot(event.clientX - drag.x, event.clientY - drag.y) > 8) drag.moved = true;
  if (!drag.moved || !aim) return;
  const me = field.pic.tanks[game.you];
  const [x, y] = field.locate(event);
  const dx = x - me.x, dy = me.y - 4 - y;
  const angle = dy > 0 ? (Math.atan2(dy, dx) * 180) / Math.PI : dx >= 0 ? 0 : 180;
  setAim({ angle, power: (Math.hypot(dx, dy) - 20) * 4 });
};
$("canvas").onpointerup = (event) => {
  if (drag?.id !== event.pointerId) return;
  if (!drag.moved) tap(...field.locate(event));
  drag = null;
};
$("canvas").onpointercancel = () => (drag = null);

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
  list.push(make("h2", { textContent: "Give up" }));
  list.push(row(null, "Retreat from this round", "", () => {
    sheet("Retreat?", () => [
      make("p", { textContent: "Your tank leaves this round. You earn nothing more, but nobody scores for destroying you." }),
      make("button", { textContent: "Retreat", className: "go", onclick: () => {
        send({ type: "gear", do: "retreat" });
        $("sheet").close();
      } }),
      make("button", { textContent: "Keep fighting", onclick: () => sheet("Gear", gear) }),
    ]);
  }));
  return list;
}

$("menu").onclick = () => sheet("Menu", () => [
  make("button", { textContent: `Sound ${soundOn() ? "on" : "off"}`, onclick: () => {
    setSound(!soundOn());
    redoSheet();
  } }),
  document.fullscreenEnabled ? make("button", { textContent: document.fullscreenElement ? "Leave full screen" : "Full screen", onclick: fullScreen }) : null,
  make("button", { textContent: "Leave game", onclick: leave }),
  make("p", { textContent: "Your game is saved. You can continue it later on this phone." }),
  document.fullscreenEnabled || navigator.standalone ? null :
    make("p", { textContent: "For full screen on iPhone: tap Share, then Add to Home Screen." }),
]);

async function fullScreen() {
  $("sheet").close();
  try {
    if (document.fullscreenElement) return await document.exitFullscreen();
    await document.documentElement.requestFullscreen({ navigationUI: "hide" });
    await screen.orientation?.lock?.("landscape");
  } catch {
    // Not every phone allows this; the game works without it.
  }
}

function leave() {
  disconnect();
  $("sheet").close();
  game = status = aim = replay = null;
  waiting = [];
  setup();
}

// ---------------------------------------------------------- shop and rankings
function shop() {
  $("shop-cash").textContent = money(status.cash);
  $("shop-weapons").classList.toggle("on", tab === "weapons");
  $("shop-gear").classList.toggle("on", tab === "gear");
  const top = $("goods").scrollTop;
  $("goods").replaceChildren(...status.shop
    .filter((row) => art.items[row.item].offensive === (tab === "weapons"))
    .map((row) => {
      const item = art.items[row.item];
      return make("article", { className: "item" }, icon(row.item), make("strong", { textContent: item.name }),
        make("span", { className: "own", textContent: `Own ${count(row.item)}` }),
        make("p", { textContent: item.about }),
        make("div", {},
          make("button", { textContent: `Buy ${item.bundle} for ${money(row.price)}`, disabled: !row.buy,
            onclick: () => send({ type: "buy", item: row.item }) }),
          row.sell ? make("button", { textContent: `Sell for ${money(row.sell)}`, className: "quiet",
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
  $("shop-done").disabled = $("ranks-next").disabled = send({ type: "ready" });
}
$("shop-done").onclick = ready;

function ranks({ rows, left, over, quote }) {
  $("ranks-title").textContent = over ? "Final scores" : "Round over";
  $("ranks-left").textContent = over ? "" : left === 0 ? "That was the last round" : `${left} ${left === 1 ? "round" : "rounds"} left`;
  $("ranks-next").textContent = over ? "New game" : left ? "Go to shop" : "Final scores";
  $("ranks-next").onclick = over ? () => {
    localStorage.removeItem("key");
    leave();
  } : ready;
  const cells = (tag, ...texts) => texts.map((t) => make(tag, {}, t));
  const body = rows.map((r, i) => {
    const name = make("span", {}, make("i"), game.players[r.player].name + (r.player === game.you ? " (you)" : ""));
    name.firstChild.style.background = field.colour(status.tanks[r.player].color);
    return make("tr", {}, ...cells("td", `${i + 1}`, name, `${r.wins}`, r.score.toLocaleString("en-US"), money(r.cash)));
  });
  $("ranks-body").replaceChildren(
    make("table", {}, make("thead", {}, make("tr", {}, ...cells("th", "#", "Player", "Survived", "Score", "Cash"))),
      make("tbody", {}, ...body)),
    ...(quote ? [make("blockquote", {}, `“${quote[0]}”`, make("cite", {}, quote[1]))] : []));
  show("ranks");
}

// --------------------------------------------------------------------- setup
const choices = { name: "", icon: 3, rounds: 3, cash: 50000, computers: [2, 6],
                  ...JSON.parse(localStorage.getItem("setup") || "{}") };

function picks(id, options, key, label) {
  $(id).replaceChildren(...options.map((value) => make("button", {
    className: choices[key] === value ? "on" : "",
    onclick: () => {
      choices[key] = value;
      setup();
    },
  }, label(value))));
}

function setup() {
  $("name").value = choices.name;
  $("name").maxLength = art.maxName;
  picks("tanks", art.tanks.flatMap((t, i) => (t.computerOnly ? [] : [i])), "icon", (i) => {
    const canvas = make("canvas", { width: 44, height: 36, title: art.tanks[i].mobile ? "Can drive" : "Cannot drive" });
    drawTank(canvas.getContext("2d"), art.tanks[i], 22, 32, 60, "#fc2828", 2.6);
    return canvas;
  });
  picks("rounds", art.rounds, "rounds", String);
  picks("cash", art.cash, "cash", money);
  $("computers").replaceChildren(...choices.computers.map((kind, i) => make("div", {},
    make("select", { ariaLabel: `Opponent ${i + 1}`, onchange: (e) => (choices.computers[i] = Number(e.target.value)) },
      ...art.computers.map((name, k) => make("option", { value: k + 1, textContent: name, selected: k + 1 === kind }))),
    make("button", { textContent: "✕", ariaLabel: "Remove opponent", disabled: choices.computers.length === 1, onclick: () => {
      choices.computers.splice(i, 1);
      setup();
    } }))));
  $("add").disabled = choices.computers.length >= art.maxComputers;
  $("continue").hidden = !localStorage.getItem("key");
  show("setup");
}
$("name").oninput = () => (choices.name = $("name").value);
$("add").onclick = () => {
  choices.computers.push(choices.computers.at(-1));
  setup();
};
$("start").onclick = () => {
  localStorage.setItem("setup", JSON.stringify(choices));
  game = null;
  connect({ type: "create", ...choices });
};
$("continue").onclick = () => connect({ type: "resume", key: localStorage.getItem("key") });

// --------------------------------------------------------------------- start
addEventListener("resize", () => field.fit());
new ResizeObserver(() => field.fit()).observe($("field"));
for (const kind of ["pointerup", "click", "keydown"]) addEventListener(kind, wakeSound);
document.addEventListener("visibilitychange", () => {
  if (!document.hidden && socket?.readyState === WebSocket.CLOSED && game) connect(hello);
});
setup();
requestAnimationFrame(tick);
