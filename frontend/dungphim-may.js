// Phần máy của trang Dựng video: tính mốc thời gian, vẽ khung hình, phát thử, nghe tìm câu thoại.
// Cách tính mốc và vị trí ở đây phải khớp với backend/media_worker/edit_video.py, để xem thử và bản xuất giống nhau.
import { api, el } from "./ui.js";

export const round = (v) => Math.floor(v + .5);
export const TRANSITIONS = [["", "Cắt thẳng"], ["fade", "Mờ chồng"], ["black", "Qua màu đen"], ["white", "Qua màu trắng"], ["slideleft", "Trượt sang trái"], ["slideup", "Trượt lên"], ["wipe", "Quét sang trái"], ["circle", "Mở vòng tròn"]];
export const SHAPES = { "9:16": [9, 16], "16:9": [16, 9], "1:1": [1, 1], "4:5": [4, 5] };
export function sizeOf(ratio, short) {
  const [a, b] = SHAPES[ratio] || SHAPES["9:16"], k = short / Math.min(a, b);
  return [round(a * k / 2) * 2, round(b * k / 2) * 2];
}
export const urlOf = (src) => src.startsWith("job:") ? `/media/videos/${src.slice(4)}` : `/media/uploads/${src.slice(3)}`;
export const lengthOf = (c) => c.kind === "video" ? (c.to - c.from) / c.speed : c.hold;

/** Chỗ đứng của từng đoạn trên dòng thời gian, tính theo số khung hình. Đoạn có chuyển cảnh thì chồng lên đuôi đoạn trước. */
export function layout(p) {
  const at = new Map(), list = [];
  let end = 0;
  p.clips.forEach((c, i) => {
    const n = Math.max(1, round(lengthOf(c) * p.fps)), before = list[i - 1];
    const lap = before && c.trans ? Math.min(round(c.transSec * p.fps), Math.floor(n / 2), Math.floor(before.n / 2)) : 0;
    const row = { c, n, lap: lap / p.fps, start: (end - lap) / p.fps, len: n / p.fps };
    row.end = row.start + row.len;
    end = end - lap + n;
    list.push(row); at.set(c.id, row);
  });
  return { list, at, total: end / p.fps };
}
export const startOf = (x, plan) => Math.max(0, x.anchor && plan.at.has(x.anchor) ? plan.at.get(x.anchor).start + x.start : x.start);

// --- Vẽ -------------------------------------------------------------------------------------------------

const NS = "http://www.w3.org/2000/svg";
/** Bộ lọc màu dạng ma trận, cùng công thức với máy chủ (chỉnh trên Y, U, V của BT.709). */
function tint(c) {
  if (!c.light && c.contrast === 1 && c.color === 1 && !c.warm) return "none";
  const id = `mau-${[c.light, c.contrast, c.color, c.warm].map((v) => Math.round(v * 1000)).join("_")}`;
  if (!document.getElementById(id)) {
    const change = ([r, g, b]) => {
      const y = .2126 * r + .7152 * g + .0722 * b, Y = (y - .5) * c.contrast + .5 + c.light, U = (b - y) / 1.8556 * c.color - c.warm, V = (r - y) / 1.5748 * c.color + c.warm;
      const R = Y + 1.5748 * V, B = Y + 1.8556 * U;
      return [R, (Y - .2126 * R - .0722 * B) / .7152, B];
    };
    const zero = change([0, 0, 0]), unit = [[1, 0, 0], [0, 1, 0], [0, 0, 1]].map((v) => change(v).map((x, i) => x - zero[i]));
    let box = document.getElementById("dung-mau");
    if (!box) { box = document.createElementNS(NS, "svg"); box.id = "dung-mau"; box.setAttribute("width", 0); box.setAttribute("height", 0); box.setAttribute("aria-hidden", "true"); box.classList.add("ed-filters"); document.body.append(box); }
    while (box.childElementCount > 60) box.firstChild.remove();
    const filter = document.createElementNS(NS, "filter"), matrix = document.createElementNS(NS, "feColorMatrix");
    filter.id = id; filter.setAttribute("color-interpolation-filters", "sRGB");
    matrix.setAttribute("type", "matrix");
    matrix.setAttribute("values", [0, 1, 2].map((i) => `${unit[0][i]} ${unit[1][i]} ${unit[2][i]} 0 ${zero[i]}`).join(" ") + " 0 0 0 1 0");
    filter.append(matrix); box.append(filter);
  }
  return `url(#${id})`;
}
function drawClip(pen, pic, c, W, H) {
  const iw = pic.videoWidth || pic.naturalWidth, ih = pic.videoHeight || pic.naturalHeight, color = tint(c);
  const put = (cover, zoom, dx, dy, filter) => {
    const k = (cover ? Math.max : Math.min)(W / iw, H / ih) * zoom, w = iw * k, h = ih * k;
    pen.save();
    pen.filter = filter;
    pen.translate(W / 2 + dx * W, H / 2 + dy * H);
    if (c.flip) pen.scale(-1, 1);
    pen.drawImage(pic, -w / 2, -h / 2, w, h);
    pen.restore();
  };
  pen.fillStyle = "#000";
  pen.fillRect(0, 0, W, H);
  if (c.fit === "blur") { put(true, 1, 0, 0, color); put(true, 1, 0, 0, `blur(${W / 36}px)${color === "none" ? "" : ` ${color}`}`); }  // lớp không mờ nằm dưới để mép không bị tối
  put(c.fit === "cover", c.zoom, c.x, c.y, color);
}
function blend(pen, a, b, kind, p, W, H) {
  pen.drawImage(a, 0, 0);
  if (kind === "slideleft") { pen.drawImage(a, -p * W, 0); pen.drawImage(b, (1 - p) * W, 0); return; }
  if (kind === "slideup") { pen.drawImage(a, 0, -p * H); pen.drawImage(b, 0, (1 - p) * H); return; }
  pen.save();
  if (kind === "wipe") { pen.beginPath(); pen.rect((1 - p) * W, 0, p * W, H); pen.clip(); } else if (kind === "circle") { pen.beginPath(); pen.arc(W / 2, H / 2, p * Math.hypot(W, H) / 2, 0, 7); pen.clip(); } else if (kind === "fade") pen.globalAlpha = p;
  else {
    const show = p < .5 ? a : b, dark = 1 - Math.abs(p - .5) * 2;
    pen.drawImage(show, 0, 0);
    pen.globalAlpha = dark; pen.fillStyle = kind === "white" ? "#fff" : "#000"; pen.fillRect(0, 0, W, H);
    pen.restore();
    return;
  }
  pen.drawImage(b, 0, 0);
  pen.restore();
}

const paper = el("canvas", { width: 8, height: 8 }).getContext("2d");
/** Đo và vẽ một lớp chữ hoặc ảnh. Vẽ với tâm ở (cx, cy). */
export function shapeLayer(x, W, H, pictures) {
  if (x.kind === "image") {
    const pic = pictures(x.src);
    if (!pic) return null;
    const w = x.scale * W, h = w * pic.naturalHeight / pic.naturalWidth;
    return { w, h, draw: (pen, cx, cy) => pen.drawImage(pic, cx - w / 2, cy - h / 2, w, h) };
  }
  const unit = Math.min(W, H) / 1080, size = x.size * unit, font = `${x.bold ? 700 : 400} ${size}px "${x.font}", "Segoe UI", Arial, sans-serif`, most = x.width * W, lines = [];
  paper.font = font;
  for (const row of x.text.split("\n")) {
    let line = "";
    for (const word of row.split(/\s+/)) {
      const next = line ? `${line} ${word}` : word;
      if (line && paper.measureText(next).width > most) { lines.push(line); line = word; } else line = next;
    }
    lines.push(line);
  }
  const widest = Math.max(1, ...lines.map((l) => paper.measureText(l).width)), stroke = x.stroke * unit, pad = x.back ? size * .32 : stroke + 2, step = size * 1.24;
  const w = widest + pad * 2, h = lines.length * step + pad * 2;
  return { w, h, draw(pen, cx, cy) {
    const left = cx - w / 2, top = cy - h / 2;
    pen.save();
    if (x.back) { pen.fillStyle = x.backColor; pen.globalAlpha *= x.backAlpha; pen.beginPath(); pen.roundRect(left, top, w, h, size * .22); pen.fill(); pen.globalAlpha /= x.backAlpha || 1; }
    pen.font = font; pen.textBaseline = "middle"; pen.textAlign = x.align; pen.lineJoin = "round";
    const at = x.align === "left" ? left + pad : x.align === "right" ? left + w - pad : cx;
    lines.forEach((line, i) => {
      const y = top + pad + step * (i + .5);
      if (stroke) { pen.strokeStyle = x.strokeColor; pen.lineWidth = stroke * 2; pen.strokeText(line, at, y); }
      pen.fillStyle = x.color; pen.fillText(line, at, y);
    });
    pen.restore();
  } };
}

// --- Nghe: tìm chỗ nói và chỗ lặng ---------------------------------------------------------------------------

const heard = new Map();
/** Độ to từng 20 ms của một file, tính ngay trong trình duyệt. null nếu file không có tiếng. */
export function listen(src) {
  if (!heard.has(src)) heard.set(src, (async () => {
    const file = await fetch(urlOf(src));
    if (!file.ok) throw new Error("Không đọc được file này.");
    let sound;
    try { sound = await new OfflineAudioContext(1, 1, 16000).decodeAudioData(await file.arrayBuffer()); } catch { return null; }
    const all = Array.from({ length: sound.numberOfChannels }, (_, i) => sound.getChannelData(i)), step = 320, db = new Float32Array(Math.floor(all[0].length / step));
    for (let n = 0; n < db.length; n++) {
      let sum = 0;
      for (const data of all) for (let i = n * step; i < (n + 1) * step; i++) sum += data[i] * data[i];
      db[n] = 20 * Math.log10(Math.sqrt(sum / step / all.length) + 1e-7);
    }
    return { db, seconds: sound.duration, line: threshold(db) };
  })().catch((e) => { heard.delete(src); throw e; }));
  return heard.get(src);
}
function threshold(db) {
  const sorted = [...db].sort((a, b) => a - b), low = sorted[Math.floor(sorted.length * .1)], high = sorted[Math.floor(sorted.length * .95)];
  return high - low > 20 ? Math.max(low + 10, high - 28) : (low + high) / 2;
}
/** Các khoảng có tiếng nói trong [from, to], tính bằng giây của file. Chỗ lặng ngắn hơn gap thì coi là liền. */
export function spoken(sound, from, to, gap = .36) {
  const out = [];
  for (let n = Math.floor(from / .02); n < Math.min(sound.db.length, to / .02); n++) {
    if (sound.db[n] <= sound.line) continue;
    const last = out.at(-1);
    if (last && n * .02 - last[1] <= gap) last[1] = (n + 1) * .02; else out.push([n * .02, (n + 1) * .02]);
  }
  return out.filter(([a, b]) => b - a >= .1);
}
/** Câu thoại trong mô tả đã dùng để tạo video: phần trong ngoặc kép, sau chữ "Hành động:". */
export function linesOf(prompt) {
  const at = prompt.lastIndexOf("Hành động:");
  return [...prompt.slice(Math.max(0, at)).matchAll(/["“]([^"“”]{2,400})["”]/g)].map((m) => m[1].trim());
}
/** Chia các khoảng nói thành đúng số câu: mỗi câu dài gần tỉ lệ với số chữ, và chỗ lặng dài thì nên là chỗ ngắt. null nếu không khớp được. */
export function matchLines(parts, lines) {
  const N = lines.length, M = parts.length;
  if (!N || M < N) return null;
  const chars = lines.reduce((t, l) => t + l.length, 0), talk = parts.reduce((t, [a, b]) => t + b - a, 0), want = lines.map((l) => talk * l.length / chars);
  const best = Array.from({ length: N + 1 }, () => Array(M + 1).fill(Infinity)), from = Array.from({ length: N + 1 }, () => Array(M + 1).fill(0));
  best[0][0] = 0;
  for (let i = 1; i <= N; i++) for (let m = i; m <= M; m++) for (let k = i - 1; k < m; k++) {
    let inside = 0, long = 0;
    for (let s = k; s < m; s++) { long += parts[s][1] - parts[s][0]; if (s > k) inside += (parts[s][0] - parts[s - 1][1]) ** 2; }
    const cost = best[i - 1][k] + ((long - want[i - 1]) / want[i - 1]) ** 2 * 2 + inside;
    if (cost < best[i][m]) { best[i][m] = cost; from[i][m] = k; }
  }
  const out = [];
  for (let i = N, m = M; i; m = from[i][m], i--) out.unshift({ from: parts[from[i][m]][0], to: parts[m - 1][1], text: lines[i - 1] });
  return out;
}
/** Chừa một chút trước và sau mỗi câu, nhưng không lấn sang câu bên cạnh. */
export function padded(rows, from, to) {
  return rows.map((r, i) => ({ ...r, from: Math.max(from, i ? (rows[i - 1].to + r.from) / 2 : 0, r.from - .2), to: Math.min(to, i < rows.length - 1 ? (r.to + rows[i + 1].from) / 2 : Infinity, r.to + .25) }));
}

// --- Phát thử ------------------------------------------------------------------------------------------------

export class Player {
  constructor(canvas, project, ontime) {
    Object.assign(this, { canvas, project, ontime, time: 0, playing: false, films: new Map(), sounds: new Map(), images: new Map(), audio: null, closed: false });
    this.pen = canvas.getContext("2d");
    this.a = el("canvas"); this.b = el("canvas");
  }
  /** Chỉ tạo được sau khi người dùng bấm, theo luật của trình duyệt. */
  wire(media) {
    if (!this.audio) this.audio = new AudioContext();
    this.audio.resume();
    for (const m of media) if (!m.gain) { m.gain = this.audio.createGain(); this.audio.createMediaElementSource(m.node).connect(m.gain).connect(this.audio.destination); }
  }
  image(src) {
    if (!this.images.has(src)) { const pic = new Image(); pic.onload = () => this.draw(); pic.src = urlOf(src); this.images.set(src, pic); }
    const pic = this.images.get(src);
    return pic.complete && pic.naturalWidth ? pic : null;
  }
  film(c, before) {
    let m = this.films.get(c.id);
    if (m && m.src !== c.src) { this.drop(this.films, c.id); m = null; }
    // Đoạn sau nối liền đoạn trước trong cùng file thì dùng tiếp, để không khựng ở chỗ tách.
    const old = before && this.films.get(before.id);
    if (!m && old && old.src === c.src && c.kind === "video" && before.kind === "video" && before.speed === c.speed && Math.abs(before.to - c.from) < .01 && !c.trans) { this.films.delete(before.id); this.films.set(c.id, old); return old; }
    if (!m) {
      const node = el("video", { preload: "auto", playsInline: true, src: urlOf(c.src) });
      m = { node, src: c.src, gain: null };
      node.addEventListener("seeked", () => { if (!this.playing) this.draw(); });
      node.addEventListener("loadeddata", () => { if (!this.playing) this.draw(); });
      this.films.set(c.id, m);
    }
    return m;
  }
  drop(pool, id) { const m = pool.get(id); if (!m) return; m.node.pause(); m.node.removeAttribute("src"); m.node.load(); m.gain?.disconnect(); pool.delete(id); }
  get plan() { return layout(this.project()); }

  play() {
    if (this.playing || !this.plan.total) return;
    if (this.time >= this.plan.total - .05) this.time = 0;
    this.wire([]);
    this.playing = true;
    this.last = performance.now();
    requestAnimationFrame((t) => this.tick(t));
    this.ontime();
  }
  pause() {
    this.playing = false;
    for (const m of [...this.films.values(), ...this.sounds.values()]) m.node.pause();
    this.draw(); this.ontime();
  }
  seek(t) {
    this.time = Math.max(0, Math.min(t, this.plan.total));
    for (const m of this.sounds.values()) m.node.pause();
    this.draw(); this.ontime();
  }
  tick(now) {
    if (!this.playing || this.closed) return;
    const plan = this.plan, step = Math.min(.2, (now - this.last) / 1000);
    this.last = now;
    const on = plan.list.filter((r) => r.start <= this.time + 1e-4 && this.time + 1e-4 < r.end), lead = on[0];
    let next = this.time + step;
    if (lead?.c.kind === "video") {
      const { node } = this.film(lead.c, plan.list[plan.list.indexOf(lead) - 1]?.c);
      if (!node.ended) next = node.readyState < 3 || node.seeking || node.paused ? this.time : Math.max(this.time, lead.start + (node.currentTime - lead.c.from) / lead.c.speed);
    }
    this.time = next;
    if (this.time >= plan.total) { this.time = plan.total; this.pause(); return; }
    this.draw(); this.hear(plan); this.ontime();
    requestAnimationFrame((t) => this.tick(t));
  }
  hear(plan) {
    const p = this.project(), live = new Set();
    for (const s of p.sounds) {
      const at = this.time - startOf(s, plan);
      if (at < 0 || at >= s.len) continue;
      live.add(s.id);
      let m = this.sounds.get(s.id);
      if (m && m.src !== s.src) { this.drop(this.sounds, s.id); m = null; }
      if (!m) { m = { node: el(/\.(mp4|mov)$/.test(s.src) || s.src.startsWith("job:") ? "video" : "audio", { preload: "auto", src: urlOf(s.src) }), src: s.src }; this.sounds.set(s.id, m); }
      this.wire([m]);
      const want = s.from + at, { node } = m;
      if (Math.abs(node.currentTime - want) > .25 && !node.seeking) node.currentTime = want;
      if (node.paused) node.play().catch(() => {});
      const fade = Math.min(1, s.fadeIn ? at / s.fadeIn : 1, s.fadeOut ? (s.len - at) / s.fadeOut : 1);
      m.gain.gain.value = s.volume * Math.max(0, fade) * (s.duck && this.talking ? .35 : 1);
    }
    for (const [id, m] of this.sounds) if (!live.has(id)) m.node.pause();
  }
  /** Vẽ khung ở thời điểm hiện tại. Hình chưa tải kịp thì giữ khung cũ, tự vẽ lại khi có. */
  draw() {
    if (this.closed) return;
    const p = this.project(), plan = this.plan, { width: W, height: H } = this.canvas, t = Math.min(this.time, Math.max(0, plan.total - .5 / p.fps));
    for (const c of [this.a, this.b]) if (c.width !== W || c.height !== H) { c.width = W; c.height = H; }
    const on = plan.list.filter((r) => r.start <= t + 1e-4 && t + 1e-4 < r.end).slice(-2), at = on.length ? plan.list.indexOf(on.at(-1)) : -1, soon = plan.list[at + 1];
    const keep = new Set([...on, soon].filter(Boolean).map((r) => r.c.id)), shown = [];
    let ready = true;
    for (const r of on) {
      const { c } = r;
      if (c.kind === "image") { const pic = this.image(c.src); ready &&= !!pic; shown.push(pic); continue; }
      const m = this.film(c, plan.list[plan.list.indexOf(r) - 1]?.c), { node } = m, want = c.kind === "still" ? c.from : Math.min(c.to, c.from + (t - r.start) * c.speed);
      if (this.playing && c.kind === "video") {
        this.wire([m]);
        node.playbackRate = c.speed;
        const fade = on.length > 1 ? (r === on[0] ? 1 - (t - on[1].start) / on[1].lap : (t - r.start) / r.lap) : 1;
        m.gain.gain.value = c.volume * Math.max(0, Math.min(1, fade));
        if (node.paused && !node.ended) { if (Math.abs(node.currentTime - want) > .08) node.currentTime = want; node.play().catch(() => {}); }
      } else { if (!node.paused) node.pause(); if (Math.abs(node.currentTime - want) > .015 && !node.seeking) node.currentTime = want; }
      ready &&= node.readyState >= 2;
      shown.push(node);
      const sound = c.kind === "video" && this.levels?.(c.src);
      if (r === on.at(-1)) this.talking = !!sound && sound.db[Math.floor(want / .02)] > sound.line;
    }
    if (soon && soon.c.kind !== "image" && !(on.at(-1)?.c.src === soon.c.src && Math.abs(on.at(-1).c.to - soon.c.from) < .01)) {
      const { node } = this.film(soon.c);
      if (!node.paused) node.pause();
      if (Math.abs(node.currentTime - soon.c.from) > .03 && !node.seeking) node.currentTime = soon.c.from;
    }
    for (const id of [...this.films.keys()]) if (!keep.has(id)) { this.films.get(id).node.pause(); if (this.films.size > 5) this.drop(this.films, id); }
    if (!ready) return;
    const { pen } = this;
    pen.fillStyle = "#000"; pen.fillRect(0, 0, W, H);
    if (shown.length === 1) drawClip(pen, shown[0], on[0].c, W, H);
    else if (shown.length === 2) {
      drawClip(this.a.getContext("2d"), shown[0], on[0].c, W, H); drawClip(this.b.getContext("2d"), shown[1], on[1].c, W, H);
      blend(pen, this.a, this.b, on[1].c.trans, Math.min(1, (t - on[1].start) / on[1].lap), W, H);
    }
    for (const x of p.layers) {
      const s = startOf(x, plan), from = t - s;
      if (from < 0 || from >= x.len) continue;
      const shape = shapeLayer(x, W, H, (src) => this.image(src)), d = Math.min(.3, x.len / 3);
      if (!shape) continue;
      const moving = this.playing || this.focus?.() !== x.id;  // đang chỉnh lớp này thì hiện rõ luôn, không chờ hiệu ứng
      pen.save();
      if (moving && x.anim !== "none") pen.globalAlpha = Math.max(0, Math.min(1, from / d, (x.len - from) / d));
      shape.draw(pen, x.x * W, x.y * H + (moving && x.anim === "rise" ? H * .04 * (1 - Math.min(1, from / d)) ** 2 : 0));
      pen.restore();
    }
  }
  close() { this.playing = false; this.closed = true; for (const pool of [this.films, this.sounds]) for (const id of [...pool.keys()]) this.drop(pool, id); this.audio?.close(); }
}

// --- Gửi đi xuất ------------------------------------------------------------------------------------------------

/** Dự án thành đơn xuất: chữ được vẽ sẵn thành ảnh PNG ở đúng cỡ, nên bản xuất giống hệt bản xem thử. */
export async function orderOf(p, name, short, image) {
  const [W, H] = sizeOf(p.ratio, short), plan = layout(p), pictures = [], known = new Map(), layers = [];
  for (const x of p.layers) {
    const start = startOf(x, plan), end = Math.min(plan.total, start + x.len);
    if (start >= plan.total || x.kind === "text" && !x.text.trim()) continue;
    if (x.kind === "image") for (let i = 0; i < 100 && !image(x.src); i++) await new Promise((ok) => setTimeout(ok, 100));
    const shape = shapeLayer(x, W, H, image);
    if (!shape) throw new Error("Có ảnh chồng lên chưa tải được. Hãy kiểm tra lại ảnh đó.");
    const w = Math.ceil(shape.w), h = Math.ceil(shape.h), look = JSON.stringify({ ...x, id: 0, anchor: 0, start: 0, len: 0, x: 0, y: 0, anim: 0 });
    if (!known.has(look)) {
      const canvas = el("canvas", { width: w, height: h });
      shape.draw(canvas.getContext("2d"), w / 2, h / 2);
      known.set(look, pictures.push(canvas.toDataURL("image/png").split(",")[1]) - 1);
    }
    layers.push({ picture: known.get(look), x: Math.round(x.x * W - w / 2), y: Math.round(x.y * H - h / 2), start, end, anim: x.anim });
  }
  const sounds = p.sounds.flatMap((s) => { const start = startOf(s, plan), length = Math.min(s.len, plan.total - start); return length > .03 && s.volume ? [{ src: s.src, from: s.from, start, length, volume: s.volume, fade_in: s.fadeIn, fade_out: s.fadeOut, duck: s.duck }] : []; });
  return { name, width: W, height: H, fps: p.fps, pictures, layers, sounds, clips: p.clips.map((c) => ({ kind: c.kind, src: c.src, from: c.from, to: c.to, speed: c.speed, hold: c.hold, volume: c.volume, fit: c.fit, zoom: c.zoom, x: c.x, y: c.y, flip: c.flip, light: c.light, contrast: c.contrast, color: c.color, warm: c.warm, trans: c.trans, trans_s: c.transSec })) };
}
export const sendOrder = (order) => api("/api/edits/exports", { json: order });
