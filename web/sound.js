// Speaker beeps, following the recipes in scorch/sound.py.
// Each recipe is a list of [pitch in Hz, length in ms]; pitch 0 is a pause.

const steps = (from, step, count, ms) =>
  Array.from({ length: count }, (_, i) => [from + step * i, ms]);
const blast = (size = 20) => {
  const count = Math.round(Math.min(14, Math.max(4, 4 + size / 8)));
  const ms = Math.min(60, Math.max(22, 22 + size * 0.4));
  return Array.from({ length: count }, (_, i) => [i % 2 ? 100 : 200, ms]);
};
const warble = Array.from({ length: 12 }, (_, i) => [1000 + ((i * 37) % 100) * 90, 10]);

const RECIPES = {
  fire: () => steps(0, 15, 7, 14),
  explosion: (o) => blast(o.size),
  nuke: (o) => blast(o.size),
  plasma: () => [...steps(1000, 1000, 9, 16), ...steps(9000, -1000, 9, 16)],
  shield_collapse: () => [...steps(6000, -100, 51, 6), [1000, 40]],
  shield_deploy: () => steps(1000, 100, 51, 6),
  shield_hit: () => [[900, 40]],
  throe_front: () => Array.from({ length: 40 }, (_, i) => [1000 + (i % 16) * 200, 12]),
  throe_thud: () => [[100, 90]],
  sink: () => steps(5000, -200, 24, 10),
  death: () => steps(20, 0, 10, 22).flatMap((tone, i) => [tone, [0, 25 - 2 * i]]),
  battery: () => [[100, 22], [200, 28], [100, 34]],
  parachute: () => [[2000, 48]],
  dirt_settle: () => [[30, 36], [20, 30]],
  teleport: () => warble,
  lightning: () => [[2000, 70]],
  thunder: () => [[70, 24], [40, 30], [90, 22], [50, 28]],
  laser: () => steps(1000, 500, 11, 8),
  bounce: () => [[520, 36]],
  mirv: () => [[700, 30]],
  fizzle: () => [[300, 40]],
  victory: () => steps(5000, 800, 13, 20),
  turn: () => [[20, 70]],
  ui_beep: () => [[200, 60]],
};

let audio = null;
let on = localStorage.getItem("sound") !== "off";

export const soundOn = () => on;

export function setSound(value) {
  on = value;
  localStorage.setItem("sound", on ? "on" : "off");
}

// Phones only allow sound after a tap, and pause it when the page is hidden.
export function wakeSound() {
  audio ??= new (window.AudioContext || window.webkitAudioContext)();
  if (audio.state !== "running") audio.resume().catch(() => {});
}

export function play(name, options = {}) {
  const recipe = RECIPES[name];
  if (!on || !recipe || audio?.state !== "running") return;
  const tone = audio.createOscillator();
  const volume = audio.createGain();
  tone.type = "square";
  let at = audio.currentTime;
  for (const [pitch, ms] of recipe(options)) {
    volume.gain.setValueAtTime(pitch < 19 ? 0 : 0.06, at);
    if (pitch >= 19) tone.frequency.setValueAtTime(pitch, at);
    at += ms / 1000;
  }
  volume.gain.setValueAtTime(0, at);
  tone.connect(volume).connect(audio.destination);
  tone.start();
  tone.stop(at + 0.01);
}
