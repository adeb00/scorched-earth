// The admin page: a list of all games, refreshed while it is open.
const REFRESH = 10000;                // ms
const STATES = { lobby: "In lobby", shop: "In the shop", playing: "Playing", over: "Finished",
  broken: "Cannot be opened by this version" };
const $ = (selector) => document.querySelector(selector);

// Names come from players, so they are only ever added as text.
function make(tag, text = "", className = "") {
  return Object.assign(document.createElement(tag), { textContent: text, className });
}

function ago(seconds) {
  if (seconds < 60) return "just now";
  if (seconds < 3600) return `${Math.floor(seconds / 60)} min ago`;
  if (seconds < 86400) return `${Math.floor(seconds / 3600)} h ago`;
  const days = Math.floor(seconds / 86400);
  return `${days} ${days === 1 ? "day" : "days"} ago`;
}

function person(p, state) {
  const notes = [p.online && "online", p.quit ? "left" : p.away ? "away" : p.waiting && (state === "shop" ? "shopping" : "to move")].filter(Boolean);
  const line = make("div", p.name);
  if (notes.length) line.append(" ", make("small", notes.join(", "), p.online ? "online" : ""));
  return line;
}

function row(game) {
  const tr = make("tr"), people = make("td");
  people.append(...(game.people ?? []).map((p) => person(p, game.state)));
  if (game.missing) people.append(make("small", `${game.missing} still to join`));
  const code = make("td"), open = make("button", game.code);
  open.title = "Show the shot log";
  open.onclick = () => showShots(game.code);
  code.append(open);
  tr.append(code, make("td", STATES[game.state]), people, make("td", game.computers ?? ""),
    make("td", game.round ? `${game.round} of ${game.rounds}` : game.rounds ? `${game.rounds} planned` : ""),
    make("td", ago(game.idle)));
  return tr;
}

// The password is kept until this tab is closed.
let password = sessionStorage.getItem("admin") || "";

function askPassword(problem = "") {
  password = "";
  sessionStorage.removeItem("admin");
  $("#games").hidden = true;
  $("#summary").textContent = "";
  $("#problem").textContent = problem;
  $("#login").hidden = false;
  $("#password").focus();
}

function load(path) {
  const bytes = new TextEncoder().encode(`:${password}`);
  return fetch(path, { headers: { Authorization: `Basic ${btoa(String.fromCharCode(...bytes))}` } });
}

function result({ player, hits }) {
  return hits.map((h) => `${h.cause}: ${player === h.player ? "self" : h.name} ${[h.health && `-${h.health}`,
    h.shield && `-${h.shield} shield`].filter(Boolean).join(", ")}${h.dead ? " (destroyed)" : ""}`).join("; ") || "no damage";
}

function shotRow(shot) {
  const tr = make("tr"), extra = [shot.guidance_name, shot.trigger && "contact trigger"].filter(Boolean);
  const weapon = shot.retreat ? "Retreated" : shot.weapon_name ?? "No shot";
  tr.append(...[shot.turn, shot.round, new Date(shot.time * 1000).toLocaleString(), shot.name ?? "",
    extra.length ? `${weapon} (${extra.join(", ")})` : weapon, shot.angle ?? "", shot.power ?? "", shot.wind ?? "",
    shot.x == null ? "" : `${shot.x}, ${shot.y}`, shot.land?.join(", ") ?? "", shot.seconds, result(shot)].map((text) => make("td", text)));
  return tr;
}

// Every shot of one game, the newest first.  The download is for bug reports.
async function showShots(code) {
  try {
    const response = await load(`admin/shots.json?code=${encodeURIComponent(code)}`);
    if (!response.ok) throw new Error(await response.text());
    const log = await response.json();
    $("#shots h1").textContent = `Shots in game ${code}`;
    $("#shots tbody").replaceChildren(...log.shots.toReversed().map(shotRow));
    $("#shots table").hidden = !log.shots.length;
    $("#shots .note").hidden = log.shots.length > 0;
    $("#download").onclick = () => {
      const url = URL.createObjectURL(new Blob([JSON.stringify(log, null, 1)], { type: "application/json" }));
      Object.assign(document.createElement("a"), { href: url, download: `shots-${code}.json` }).click();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
    };
    $("#shots").showModal();
  } catch (error) {
    console.error(error);
    $("#summary").textContent = `Could not open the shot log. ${error.message}`;
  }
}
$("#shots-close").onclick = () => $("#shots").close();

async function refresh() {
  const used = password;
  if (!used) return;
  try {
    const response = await load("admin.json");
    if (used !== password) return;    // another password was typed meanwhile
    if (response.status === 404) return askPassword("The admin page is turned off on this server.");
    if (response.status === 401 || (response.status === 429 && $("#games").hidden)) return askPassword(await response.text());
    if (!response.ok) throw new Error(await response.text());
    const { games, most, connections } = await response.json();
    sessionStorage.setItem("admin", used);
    $("#password").value = "";
    $("#login").hidden = true;
    $("#games").hidden = false;
    $("#summary").textContent = `${games.length} of at most ${most} games, ${connections} connected`;
    $("tbody").replaceChildren(...games.map(row));
    $("table").hidden = !games.length;
    $("#games .note").hidden = games.length > 0;
  } catch (error) {
    console.error(error);
    $("#summary").textContent = "Could not reach the server. Trying again…";
  }
}

async function loop() {
  if (!document.hidden) await refresh();
  setTimeout(loop, REFRESH);
}
$("#login").onsubmit = (event) => {
  event.preventDefault();
  password = $("#password").value;
  refresh();
};
document.addEventListener("visibilitychange", () => !document.hidden && refresh());
if (!password) askPassword();
loop();
