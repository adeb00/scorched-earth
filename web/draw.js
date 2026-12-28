// Draws the battlefield.  Shapes and colours follow scorch/render.py.

const SKIES = {                      // [top, bottom]; the server adds SHADED
  PLAIN: [[30, 80, 170], [30, 80, 170]],
  SUNSET: [[252, 252, 0], [150, 40, 60]],
  STORMY: [[24, 26, 38], [50, 54, 72]],
  CAVERN: [[10, 8, 6], [36, 28, 22]],
  STARS: [[4, 4, 16], [4, 4, 16]],
  BLACK: [[0, 0, 0], [0, 0, 0]],
};
const FONT = "VT323, ui-monospace, Menlo, Consolas, monospace";
const TANK_SIZE = 1.6;               // tanks are drawn as wide as the area that can be hit
const DARK = "#1a1050";               // marks on a yellow sky
const TRAIL = 14;                    // frames that a shot's trail stays visible
const HIT_TIME = 2500;                // ms that the damage stays above a tank
const css = ([r, g, b], a = 1) => `rgba(${r | 0},${g | 0},${b | 0},${a})`;
const mix = (a, b, t) => a.map((v, i) => v + (b[i] - v) * t);

// Land arrives as [x, y, width, height, data]: zlib, one column after another.
export async function unpackLand(patch) {
  const packed = Uint8Array.from(atob(patch[4]), (c) => c.charCodeAt(0));
  const stream = new Blob([packed]).stream().pipeThrough(new DecompressionStream("deflate"));
  return [...patch.slice(0, 4), new Uint8Array(await new Response(stream).arrayBuffer())];
}

export function drawIcon(canvas, [w, h, cells]) {
  const ctx = canvas.getContext("2d");
  const size = Math.max(1, Math.floor(canvas.width / Math.max(w, h)));
  ctx.clearRect(0, 0, canvas.width, canvas.height);
  const left = (canvas.width - w * size) >> 1, top = (canvas.height - h * size) >> 1;
  cells.forEach((colour, i) => {
    if (!colour) return;
    ctx.fillStyle = colour === "#000000" ? "#777" : colour;
    ctx.fillRect(left + (i % w) * size, top + Math.floor(i / w) * size, size, size);
  });
}

export function drawTank(ctx, design, x, y, angle, colour, size = TANK_SIZE) {
  const a = (angle * Math.PI) / 180;
  const [tx, ty] = design.turret;
  ctx.strokeStyle = colour;
  ctx.lineWidth = size;
  ctx.beginPath();
  ctx.moveTo(x + tx * size, y + ty * size);
  ctx.lineTo(x + (tx + Math.cos(a) * design.barrel) * size, y + (ty - Math.sin(a) * design.barrel) * size);
  ctx.stroke();
  for (const [dx, dy, shade] of design.strokes) {
    ctx.fillStyle = shade === 7 ? "#787878" : shade === 5 ? "#fcfcfc" : colour;
    ctx.fillRect(x + (dx - 0.5) * size, y + (dy - 1) * size, size + 0.15, size + 0.15);
  }
}

export class Field {
  constructor(canvas, art) {
    this.canvas = canvas;
    this.ctx = canvas.getContext("2d");
    this.art = art;
    this.skies = { ...SKIES, ...art.sky };
    this.land = document.createElement("canvas");
    this.sky = document.createElement("canvas");
    this.scale = 1;
  }

  start(game) {
    this.players = game.players;
    this.you = game.you;
    [this.w, this.h] = game.size;
    for (const c of [this.land, this.sky]) [c.width, c.height] = game.size;
    this.hits = [];
    this.struck = [];                // the part of `hits` that lightning did
    this.earlier = [];               // still fading after the shot before
    this.lastShot = null;            // {angle, power, round} of your shot before
    this.dragging = false;           // a finger is moving the aim line
    this.show(game.picture);
    this.fit();
  }

  // Replace the whole picture.  `land` must already be unpacked.
  show(picture) {
    this.pic = { ...picture };
    this.trail = [];
    this.arcs = [];                  // of the Funky Bomb: arcs[n] = [[x, y], ...]
    this.land.getContext("2d").clearRect(0, 0, this.w, this.h);
    this.paintLand(picture.land);
    this.paintSky();
  }

  // Returns true when a shot or lightning did damage in this frame.
  step(frame) {
    const { tanks, phase } = this.pic;
    const flying = (p) => p === "firing" || p === "settle";
    Object.assign(this.pic, frame);
    const shooting = flying(phase) || flying(this.pic.phase);
    // The last damage can come in the frame that already gives the turn to the next player,
    // and lightning can strike in that same frame.
    if (this.pic.phase === "firing") this.hitBy = this.pic.shooter;
    const { lightning } = frame;
    const hurt = !!frame.tanks && (shooting || !!lightning) && this.hurt(tanks, frame.tanks, lightning);
    if (frame.land) this.paintLand(frame.land);
    if (frame.sky) this.paintSky();
    this.trail.push(this.pic.shots);
    if (this.trail.length > TRAIL) this.trail.shift();
    const bomblets = this.pic.shots.filter((shot) => shot[3]);
    if (!bomblets.length && !this.pic.explosions.length) this.arcs = [];
    for (const [x, y, , n] of bomblets) (this.arcs[n] ||= []).push([x, y]);
    return hurt;
  }

  newShot() {
    this.earlier = this.hits;
    this.hits = [];
    this.struck = [];
  }

  // Adds up what every tank lost: hits[player] = {health, shield, dead, at}.
  // `lightning` lists what it did in this frame: [player, health, shield].
  hurt(before, after, lightning = []) {
    let any = false;
    for (const [i, health, shield] of lightning) {
      const hit = this.struck[i] || { health: 0, shield: 0 };
      this.struck[i] = { health: hit.health + health, shield: hit.shield + shield, dead: !after[i].alive };
    }
    after.forEach((t, i) => {
      const health = Math.max(0, before[i].health - t.health);
      const shield = Math.max(0, before[i].shield_hp - t.shield_hp);
      if (!health && !shield) return;
      const hit = this.hits[i] || { health: 0, shield: 0 };
      this.hits[i] = { health: hit.health + health, shield: hit.shield + shield, dead: !t.alive, at: performance.now() };
      any = true;
    });
    return any;
  }

  fit() {
    if (!this.w) return;
    const box = this.canvas.parentElement;
    this.scale = Math.min(box.clientWidth / this.w, box.clientHeight / this.h);
    if (this.scale <= 0) return;
    // Names stay below the controls at the top; `clear` is where that starts on the map.
    this.clear = Math.max(14, 84 - (box.clientHeight - this.h * this.scale)) / this.scale;
    const sharp = Math.min(3, window.devicePixelRatio || 1);
    this.canvas.style.width = `${this.w * this.scale}px`;
    this.canvas.style.height = `${this.h * this.scale}px`;
    this.canvas.width = Math.round(this.w * this.scale * sharp);
    this.canvas.height = Math.round(this.h * this.scale * sharp);
  }

  // Screen position -> battlefield position.
  locate(event) {
    const box = this.canvas.getBoundingClientRect();
    return [(event.clientX - box.left) / this.scale, (event.clientY - box.top) / this.scale];
  }

  colour(index) {
    return css(this.art.palette[index]);
  }

  paintLand([x, y, w, h, cells]) {
    const image = new ImageData(w, h);
    const { palette, digger, diggerBase } = this.art;
    for (let i = 0, col = 0; col < w; col++) {
      for (let row = 0; row < h; row++, i++) {
        const v = cells[i];
        const rgb = v === 0x50 || (v >= 0x58 && v <= 0x68) ? palette[v] : digger[v - diggerBase];
        if (rgb) image.data.set([...rgb, 255], (row * w + col) * 4);
      }
    }
    this.land.getContext("2d").putImageData(image, x, y);
  }

  paintSky() {
    const ctx = this.sky.getContext("2d");
    const [top, bottom] = this.skies[this.pic.sky] || this.skies.SHADED;
    for (let band = 0; band < 30; band++) {
      ctx.fillStyle = css(mix(top, bottom, band / 29));
      ctx.fillRect(0, Math.floor((band * this.h) / 30), this.w, Math.ceil(this.h / 30) + 1);
    }
    if (this.pic.sky !== "STARS") return;
    for (let i = 0, n = 7; i < 300; i++) {
      n = (n * 48271) % 2147483647;
      ctx.fillStyle = css([1, 1, 1].map(() => 160 + (n % 96)));
      ctx.fillRect(n % this.w, (n >> 11) % this.h, 1, 1);
    }
  }

  // `aim` is {angle, power} while this player aims; `target` is a chosen spot.
  render(aim, target) {
    if (!this.pic) return;
    const { ctx, pic } = this;
    const zoom = this.canvas.width / this.w;
    ctx.setTransform(zoom, 0, 0, zoom, 0, 0);
    ctx.imageSmoothingEnabled = false;
    ctx.drawImage(this.sky, 0, 0);
    const flash = Math.max(0, ...pic.flashes.map(flashLevel));
    if (flash) this.wash(flash);
    ctx.drawImage(this.land, 0, 0);
    if (flash) this.wash(flash * 0.25);

    for (const [x, y, c] of pic.trace_marks) this.dot(x, y, this.colour(c), 1);
    for (const { pts } of pic.active_bolts) {
      this.line(pts, "#5a78ff", 3);
      this.line(pts, "#fffff0", 1);
    }
    for (const r of pic.plasma_rings) this.ring(r.x, r.y, r.r, "#a23c3c");
    for (const b of pic.beams) {
      ctx.globalAlpha = Math.max(0, 1 - b.frame / 31);
      this.line(b.pts, this.colour(0xe6), 5);
      this.line(b.pts, "#fff", 1.5);
      ctx.globalAlpha = 1;
    }
    pic.tanks.forEach((t, i) => this.tank(t, i, aim));
    for (const arc of this.arcs) if (arc) this.line(arc, this.yellowSky() ? DARK : "#8080ff", 1.2);
    this.shots();
    this.napalm(pic.napalm || []);
    for (const e of pic.explosions) this.explosion(e);
    for (const f of pic.death_fountains) this.ghost(f);
    for (const e of pic.throe_fx) this.throe(e);
    if (aim) this.guide(aim);
    if (target) {
      if (this.yellowSky()) this.ring(target[0], target[1], 10, DARK);
      this.ring(target[0], target[1], 9, this.yellowSky() ? "#fff" : "#ffd84a");
      this.dot(target[0] - 1, target[1] - 1, this.yellowSky() ? DARK : "#ffd84a", 2);
    }
    for (const hits of [this.earlier, this.hits]) {
      hits.forEach((hit, i) => {
        if (hits === this.hits || !this.hits[i]) this.damage(hit, pic.tanks[i], pic.speech?.tank === i);
      });
    }
    if (pic.speech) this.bubble(pic.speech.text, pic.tanks[pic.speech.tank]);
  }

  wash(level) {
    this.ctx.fillStyle = `rgba(255,255,235,${level * 0.8})`;
    this.ctx.fillRect(0, 0, this.w, this.h);
  }

  dot(x, y, colour, size) {
    this.ctx.fillStyle = colour;
    this.ctx.fillRect(x, y, size, size);
  }

  line(points, colour, width) {
    const { ctx } = this;
    ctx.strokeStyle = colour;
    ctx.lineWidth = width;
    ctx.beginPath();
    for (const [x, y] of points) ctx.lineTo(x, y);
    ctx.stroke();
  }

  ring(x, y, r, colour) {
    const { ctx } = this;
    ctx.strokeStyle = colour;
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.arc(x, y, Math.max(0.5, r), 0, 7);
    ctx.stroke();
  }

  disc(x, y, r, colour) {
    this.ctx.fillStyle = colour;
    this.ctx.beginPath();
    this.ctx.arc(x, y, Math.max(0.5, r), 0, 7);
    this.ctx.fill();
  }

  // What a tank just lost, rising above its name: its shield in blue, its health in red.
  damage({ health, shield, at }, tank, talking) {
    const age = (performance.now() - at) / HIT_TIME;
    if (age > 1) return;
    this.ctx.globalAlpha = Math.min(1, (1 - age) * 3);
    const up = 34 + (talking ? 42 : 16) / this.scale + 14 * age;
    const size = 26, parts = [[shield, "#78c8ff"], [health, "#ff8a70"]]
      .map(([lost, colour]) => [`−${Math.round(lost)}`, colour]).filter(([text]) => text !== "−0");
    this.ctx.font = `${size / this.scale}px ${FONT}`;
    const gap = 8 / this.scale, widths = parts.map(([text]) => this.ctx.measureText(text).width);
    const half = (widths.reduce((sum, w) => sum + w, 0) + gap * (parts.length - 1)) / 2 + 2;
    let x = Math.min(this.w - half, Math.max(half, tank.x)) - half + 2;       // next to each other
    parts.forEach(([text, colour], i) => {
      this.label(text, { x: x + widths[i] / 2, y: tank.y }, up, colour, size);
      x += widths[i] + gap;
    });
    this.ctx.globalAlpha = 1;
  }

  label(text, tank, up, colour, size = 16) {
    const { ctx } = this;
    ctx.font = `${size / this.scale}px ${FONT}`;
    ctx.textAlign = "center";
    ctx.lineWidth = 3 / this.scale;
    ctx.lineJoin = "round";
    ctx.strokeStyle = "#000c";
    const half = ctx.measureText(text).width / 2 + 2;
    const x = Math.min(this.w - half, Math.max(half, tank.x));
    const y = Math.max(this.clear, tank.y - up);
    ctx.strokeText(text, x, y);
    ctx.fillStyle = colour;
    ctx.fillText(text, x, y);
  }

  // What a tank says: a white box above its name, or below the tank if there is no room.
  bubble(text, tank) {
    const { ctx } = this;
    const unit = 1 / this.scale;
    ctx.font = `${18 * unit}px ${FONT}`;
    ctx.textAlign = "center";
    const w = ctx.measureText(text).width + 14 * unit, h = 21 * unit;
    const x = Math.min(this.w - w - 2, Math.max(2, tank.x - w / 2));
    let y = tank.y - (tank.alive ? 32 + 14 * unit : 12) - h;
    if (y < this.clear - 11 * unit) y = tank.y + 8;
    ctx.fillStyle = "#000";
    ctx.fillRect(x - 2 * unit, y - 2 * unit, w + 4 * unit, h + 4 * unit);
    ctx.fillStyle = "#fff";
    ctx.fillRect(x, y, w, h);
    ctx.fillStyle = "#000";
    ctx.fillText(text, x + w / 2, y + 15 * unit);
  }

  tank(t, i, aim) {
    const { ctx } = this;
    const player = this.players[i];
    if (!t.alive) {
      ctx.fillStyle = "#282828";
      ctx.fillRect(t.x - 7, t.y - 3, 14, 3);
      return;
    }
    const colour = this.colour(t.color);
    const [x, y] = t.chute || [t.x, t.y];
    const angle = aim && i === this.you ? aim.angle : t.angle;
    drawTank(ctx, this.art.tanks[player.icon], x, y, angle, colour);
    if (t.chute) {
      ctx.fillStyle = css(this.art.palette[t.color].map((v) => Math.min(255, v + 70)));
      ctx.beginPath();
      ctx.arc(x, y - 18, 11, Math.PI, 0);
      ctx.fill();
      this.line([[x - 11, y - 18], [x, y - 6], [x + 11, y - 18]], ctx.fillStyle, 0.7);
      return;
    }
    if (t.shield_hp > 0) {
      this.ring(x, y - 4, 15, "#78c8ff");
      const name = this.art.items[t.shield_item].name;
      if (name === "Mag Deflector") this.ring(x, y - 4, 18, "#78c8ff");
      if (name === "Force Shield" || name === "Super Mag") this.ring(x, y - 4, 14, "#78c8ff");
    }
    ctx.fillStyle = "#3c0000";
    ctx.fillRect(x - 11, y - 27, 22, 3);
    ctx.fillStyle = "#00dc00";
    ctx.fillRect(x - 11, y - 27, (22 * Math.max(0, Math.min(100, t.health))) / 100, 3);
    this.label(player.name, t, 30, colour);
    if (this.pic.shooter === i && (this.pic.phase === "aim" || this.pic.phase === "turn_start")) {
      ctx.fillStyle = this.yellowSky() ? DARK : "#ffd84a";
      const top = y - 32 - 11 / this.scale;
      ctx.beginPath();
      ctx.moveTo(x, top);
      ctx.lineTo(x - 5, top - 7);
      ctx.lineTo(x + 5, top - 7);
      ctx.fill();
    }
  }

  // Yellow and white marks do not show on the sunset, which is bright yellow at the top.
  yellowSky() {
    return this.pic.sky === "SUNSET";
  }

  shots() {
    this.trail.forEach((shots, age) => {
      for (const [x, y] of shots) this.dot(x, y, `rgba(${this.yellowSky() ? "26,16,80" : "255,255,255"},${(0.5 * age) / TRAIL})`, 1.2);
    });
    for (const [x, y, item] of this.pic.shots) {
      if (this.art.items[item].category === "roller") {
        this.ball(x, y, { "Baby Roller": 3, Roller: 4 }[this.art.items[item].name] || 5.5);
        continue;
      }
      this.dot(x - 1.5, y - 0.5, this.yellowSky() ? DARK : "#fff", 0);
      this.ctx.fillRect(x - 2, y - 0.5, 5, 2);
      this.ctx.fillRect(x - 0.5, y - 2, 2, 5);
    }
  }

  // A roller: a ball that turns as it moves along the ground at y.
  ball(x, y, r) {
    const { ctx } = this;
    this.disc(x, y - r + 1, r, "#e8e8e8");
    ctx.strokeStyle = "#333";
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.arc(x, y - r + 1, r, 0, 7);
    const turn = x / r, dx = Math.cos(turn) * r, dy = Math.sin(turn) * r;
    ctx.moveTo(x - dx, y - r + 1 - dy);
    ctx.lineTo(x + dx, y - r + 1 + dy);
    ctx.stroke();
  }

  // Burning liquid: a flat list x, y, x, y, ...  Every flame flickers on its own.
  napalm(spots) {
    const now = performance.now() / 90;
    for (const [colour, size, up] of [["#c81e00", 3.6, 5], ["#ff8200", 2.6, 3.5], ["#fff082", 1.2, 1.5]]) {
      for (let i = 0; i < spots.length; i += 2) {
        const flick = 0.75 + 0.25 * Math.sin(now * (1 + (i % 7) / 9) + i * 1.7);
        this.ctx.fillStyle = colour;
        this.ctx.beginPath();
        this.ctx.ellipse(spots[i], spots[i + 1] - up * flick * 0.6, size, size + up * flick, 0, 0, 7);
        this.ctx.fill();
      }
    }
  }

  explosion(e) {
    if (e.style === "stamp") return this.disc(e.x, e.y, e.maxr, "#5a3c1e");
    const r = e.phase === 0 ? Math.min(e.maxr, Math.max(1, e.frame * e.step)) : e.maxr;
    const fade = e.phase === 2 ? 1 - 0.9 * Math.min(1, e.frame / 25) : 1;
    if (e.rgb) {                      // Funky Bomb: rings, from black to bright
      for (let k = 0; k < 6; k++) this.disc(e.x, e.y, r * (1 - k / 6), css(e.rgb.map((c) => (c * fade * k) / 5)));
      return;
    }
    const red = (level) => css([(24 + 228 * Math.min(1, level)) * fade, 0, 0]);
    if (e.style === "nuke") {
      this.disc(e.x, e.y, r, red(8 / 21));
      this.disc(e.x, e.y, r * 0.7, red(0.75));
      return this.disc(e.x, e.y, r * 0.4, red(1));
    }
    this.disc(e.x, e.y, r, red(1 - (r / e.maxr) * (20 / 21)));
    this.disc(e.x, e.y, e.phase === 0 ? r / 3 : r * 0.45, red(1));
  }

  ghost(f) {                          // the pilot leaves a wrecked tank
    const c = this.colour(f.color);
    this.dot(f.col - 3, f.y - 1, "#3c3c3c", 0);
    this.ctx.fillRect(f.col - 3, f.y, 7, 1.5);
    this.dot(f.col - 1.5, f.y + 3, c, 5);
  }

  throe(e) {
    const base = this.art.palette[e.color];
    const dim = css(base), hot = css(base.map((v) => Math.min(255, v + 90)));
    const put = (x, y, c) => this.dot(x, y, c, 2);
    const f = e.frame, { x, y } = e;
    if (e.kind === "spiral") {
      for (let a = 0; a < f * 0.5; a += 0.32) {
        const r = 2 + 1.6 * a;
        put(x + r * Math.cos(a), y - r * Math.sin(a), Math.floor(a * 2) % 2 ? hot : dim);
      }
    } else if (e.kind === "ball") {
      this.disc(x, y, 2 + f * 0.9, "#7882dc");
      this.ring(x, y, 1 + f * 0.9, "#c8c8ff");
    } else if (e.kind === "ring") {
      const far = 3 + f * 1.7;
      for (let k = 0; k < 12; k++) {
        const a = (k * Math.PI) / 6 + f * 0.04;
        for (let r = 3; r < far; r += 2) put(x + r * Math.cos(a), y - r * Math.sin(a), r > far - 6 ? hot : dim);
      }
    } else if (e.kind === "fireworks" && f <= Math.floor(e.life / 2)) {
      for (let j = 0; j < 6; j++) {
        for (let up = 0; up < f * 4; up += 3) put(x + (j - 2.5) * 6, y - up, up > f * 4 - 8 ? hot : dim);
      }
    } else if (e.kind === "sink") {
      for (let k = 0; k < 16; k++) put(x + (k - 8) * 2, y - 6 + ((f + k * 3) % 14), (f + k) % 2 ? hot : dim);
    } else {
      for (const p of e.parts || []) {
        put(p[0], p[1], hot);
        put(p[0], p[1] - 1, dim);
      }
    }
  }

  // The dotted aim line, and a faint one for your shot before in this round.
  guide(aim) {
    const t = this.pic.tanks[this.you], { ctx } = this;
    const from = (r, a) => [t.x + r * Math.cos(a), t.y - 4 - r * Math.sin(a)];
    const ray = ({ angle, power }) => [16, lineLength(power)].map((r) => from(r, (angle * Math.PI) / 180));
    const dark = this.yellowSky(), last = this.lastShot;
    if (last?.round === this.pic.round && (last.angle !== aim.angle || last.power !== aim.power)) {
      ctx.globalAlpha = 0.45;
      this.line(ray(last), dark ? DARK : "#fff", 1);
      ctx.globalAlpha = 1;
    }
    const points = ray(aim);
    ctx.setLineDash([4, 4]);
    if (dark) this.line(points, DARK, 3.4);      // an edge, to show on the ground too
    this.line(points, dark ? "#fff" : "#ffd84a", 1.2);
    ctx.setLineDash([]);
    if (!this.dragging) return;
    const [x, y] = points[1];
    this.disc(x, y, 3, dark ? DARK : "#ffd84a");
    this.label(`${angleText(aim.angle)}  ${aim.power}`, { x, y }, 10 / this.scale, "#fff", 22);
  }
}

// ------------------------------------------------------------------ aim line
// Lengths are in battlefield pixels.  Even without power the line has some length, so that
// a small drag does not swing a weak shot around.
const NO_POWER = 40, PER_PIXEL = 4;
const lineLength = (power) => NO_POWER + power / PER_PIXEL;

export const angleText = (angle) =>
  angle === 90 ? "90°" : angle < 90 ? `${angle}° →` : `← ${180 - angle}°`;

// Where the aim line ends, seen from the tank: [right, up].
export function aimTip({ angle, power }) {
  const a = (angle * Math.PI) / 180, r = lineLength(power);
  return [r * Math.cos(a), r * Math.sin(a)];
}

// Moves the tip and returns [tip, {angle, power}].  It stays above the horizon and within
// full power, so a drag that goes too far slides along the edge.
export function moveTip([x, y], right, up, angle) {
  x += right;
  y = Math.max(0, y + up);
  const r = Math.hypot(x, y), most = lineLength(1000);
  if (r > most) [x, y] = [(x * most) / r, (y * most) / r];
  if (r > 0) angle = (Math.atan2(y, x) * 180) / Math.PI;
  return [[x, y], { angle, power: (Math.min(r, most) - NO_POWER) * PER_PIXEL }];
}

function flashLevel({ frame, up, down }) {
  if (frame < 0) return 0;
  return frame <= up ? frame / up : Math.max(0, 1 - (frame - up) / down);
}
