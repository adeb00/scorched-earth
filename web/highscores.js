// The public list of best scores, one table for each number of rounds.
const box = document.getElementById("scores");
document.getElementById("back").onclick = () => (location.href = `./${location.hash}`);   // keeps an invitation

// Names come from players, so they are only ever added as text.
function make(tag, ...children) {
  const node = document.createElement(tag);
  node.append(...children);
  return node;
}

const count = (n, one, many) => (n ? [`${n} ${n === 1 ? one : many}`] : []);
const opponents = (s) => [...count(s.people, "person", "people"), ...count(s.computers, "computer", "computers")].join(", ");
const date = (seconds) => new Date(seconds * 1000).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" });
const row = (tag, ...texts) => make("tr", ...texts.map((text) => make(tag, text)));

function table(rounds, scores) {
  return make("section", make("h2", rounds === 1 ? "1 round" : `${rounds} rounds`),
    make("table", make("thead", row("th", "#", "Player", "Score", "Starting cash", "Opponents", "Date")),
      make("tbody", ...scores.map((s, i) =>
        row("td", `${i + 1}`, s.name, s.score.toLocaleString("en-US"), `$${s.cash.toLocaleString("en-US")}`, opponents(s), date(s.time))))));
}

function note(text) {
  const p = make("p", text);
  p.className = "note";
  box.replaceChildren(p);
}

try {
  const response = await fetch("highscores.json");
  if (!response.ok) throw new Error(response.status);
  const all = await response.json();
  const lengths = [...new Set(all.map((s) => s.rounds))];
  if (lengths.length) box.replaceChildren(...lengths.map((n) => table(n, all.filter((s) => s.rounds === n))));
  else note("No highscores yet. Finish a game to be the first.");
} catch (error) {
  console.error(error);
  note("Could not load the highscores. Try again in a moment.");
}
