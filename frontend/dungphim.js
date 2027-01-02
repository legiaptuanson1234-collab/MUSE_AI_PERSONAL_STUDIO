// Dựng video (chỉ trang của chủ): cắt, xếp, chữ, nhạc, màu, chuyển cảnh, xuất MP4. Dựng trên máy này, không mất tiền.
import { api, attempt, button, choices, confirmBox, el, empty, field, icon, lazyVideo, openDialog, select, toast, when } from "./ui.js";
import { layout, lengthOf, linesOf, listen, matchLines, orderOf, padded, Player, sendOrder, SHAPES, shapeLayer, sizeOf, spoken, startOf, TRANSITIONS, urlOf } from "./dungphim-may.js";

const LAST = "studio-edit-last", NAME = "Dự án chưa đặt tên";
const id = () => crypto.randomUUID().slice(0, 12);
const blank = () => ({ ratio: "9:16", fps: 24, clips: [], layers: [], sounds: [], media: [] });
const LOOK = { fit: "cover", zoom: 1, x: 0, y: 0, flip: false, light: 0, contrast: 1, color: 1, warm: 0 };
const clip = (over) => ({ id: id(), kind: "video", from: 0, to: 0, full: 0, speed: 1, hold: 3, volume: 1, trans: "", transSec: .5, ...LOOK, ...over });
const TEXT = { kind: "text", text: "", x: .5, y: .78, size: 58, width: .86, font: "Segoe UI", bold: true, align: "center", color: "#ffffff", stroke: 5, strokeColor: "#000000", back: false, backColor: "#000000", backAlpha: .6, anim: "fade" };
const STYLES = [["Phụ đề", {}], ["Tiêu đề", { y: .16, size: 92, stroke: 0, back: true, backColor: "#111843", backAlpha: .8, anim: "rise" }], ["Từ khoá", { y: .68, size: 72, color: "#ffd23c", stroke: 6 }], ["Góc nhỏ", { x: .2, y: .07, size: 40, stroke: 0, back: true, backAlpha: .5, width: .4 }]];
const COLORS = [["Gốc", {}], ["Ấm", { warm: .03, color: 1.05 }], ["Lạnh", { warm: -.03 }], ["Rực", { color: 1.35, contrast: 1.06 }], ["Điện ảnh", { contrast: 1.12, color: .82, warm: .015, light: -.015 }], ["Sáng dịu", { light: .05, contrast: .94 }], ["Đen trắng", { color: 0, contrast: 1.08 }]];
const FONTS = ["Segoe UI", "Arial", "Tahoma", "Verdana", "Times New Roman", "Georgia", "Impact", "Courier New"];
const COLOR_KEYS = ["light", "contrast", "color", "warm"];

let P = blank(), doc = {}, sel = null, player = null, ui = null, px = 46;
let past = [], future = [], last = "", saved = "", wait = 0, settle = 0, saving = null, trouble = "", exporting = null, pollTimer = 0, library = [], tab = "video";
const levels = new Map();  // src -> độ to, khi đã nghe xong

const plan = () => layout(P);
const clock = (t) => `${Math.floor(t / 60)}:${(t % 60).toFixed(1).padStart(4, "0")}`;
const find = (s = sel) => s && P[s.type].find((x) => x.id === s.id);
const now = () => player.time;

// --- Lưu, hoàn tác -------------------------------------------------------------------------------------------

/** Gọi sau mỗi thay đổi. quiet: đang kéo, chưa ghi vào lịch sử hoàn tác. */
function changed(quiet) {
  drawTimeline(); player.draw(); drawTime();
  clearTimeout(settle);
  if (!quiet) settle = setTimeout(record, 250);
  later();
  drawState();
}
function record() {
  clearTimeout(settle);
  const s = JSON.stringify(P);
  if (s === last) return;
  past.push(last); future = []; last = s;
  if (past.length > 80) past.shift();
  drawState();
}
function step(a, b) {
  record();
  if (!a.length) return;
  b.push(last);
  last = a.pop();
  P = JSON.parse(last);
  if (!find()) sel = null;
  drawAll(); later();
}
const later = () => { clearTimeout(wait); wait = setTimeout(flush, 1500); };
const dirty = () => JSON.stringify(P) !== saved;
async function flush() {
  clearTimeout(wait);
  if (saving) await saving;
  if (!dirty() || !doc.id && !P.clips.length && !P.layers.length && !P.sounds.length && !P.media.length) return;
  const body = JSON.stringify(P), mine = doc;
  saving = (async () => {
    try {
      const data = JSON.parse(body);
      let done = null;
      if (mine.id) done = await api(`/api/edits/projects/${mine.id}`, { method: "PUT", json: { data, name: mine.name, base: mine.at } }).catch((e) => {
        if (e.status === 409) { mine.name = `${mine.name.slice(0, 60)} (bản ở tab này)`; toast("Dự án vừa được sửa ở nơi khác, nên phần của bạn được lưu thành dự án riêng.", true); } else if (e.status !== 404) throw e;
        return null;
      });
      done ||= await api("/api/edits/projects", { json: { data, name: mine.name || `Dự án ${when(Date.now() / 1000)}` } });
      Object.assign(mine, { id: done.id, name: done.name, at: done.updated_at });
      if (mine === doc) { saved = body; trouble = ""; try { localStorage.setItem(LAST, doc.id); } catch { /* chỉ mất chỗ nhớ dự án gần nhất */ } }
    } catch (e) { trouble = e.message; later(); }
  })();
  drawState();
  await saving;
  saving = null;
  drawState();
}
async function use(next, info) {
  record();
  if (ui) await flush();
  player?.pause();
  P = { ...blank(), ...next }; doc = info; sel = null; past = []; future = [];
  last = JSON.stringify(P); saved = info.id ? last : "";
  if (player) player.time = 0;
  if (ui) drawAll();
  hearAll();
}

// --- Dựng trang ------------------------------------------------------------------------------------------------

export async function open(main) {
  const tool = (label, pic, act, title) => button(label ? [icon(pic), label] : icon(pic), act, "ghost", { title: title || label, "aria-label": title || label });
  ui = {
    name: button("", rename, "fl-name", { title: "Đổi tên dự án" }), state: el("span", { className: "hint" }), job: el("span", { className: "ed-job", role: "status" }),
    undo: tool("", "undo", () => step(past, future), "Hoàn tác (Ctrl+Z)"), redo: tool("", "redo", () => step(future, past), "Làm lại (Ctrl+Y)"),
    bin: el("section", { className: "ed-bin" }), side: el("section", { className: "ed-side" }), time: el("span", { className: "num ed-time" }),
    canvas: el("canvas", { className: "ed-canvas" }), line: el("div", { className: "ed-line" }), head: el("i", { className: "ed-head" }), mark: el("i", { className: "ed-mark", hidden: true }), stage: el("div", { className: "ed-stage" }),
  };
  ui.play = tool("", "play", toggle, "Phát hoặc dừng (phím cách)");
  ui.scroll = el("div", { className: "ed-scroll", tabIndex: -1 }, ui.line);
  ui.stage.append(ui.canvas);
  main.append(el("h1", { className: "sr" }, "Dựng video"),
    el("div", { className: "fl-bar" }, ui.name, ui.state, el("span", { className: "fl-gap" }), ui.job, ui.undo, ui.redo, button("Dự án", showProjects), button("Bản đã xuất", showExports), button("Xuất video", askExport, "primary")),
    el("div", { className: "ed-work" }, ui.bin,
      el("section", { className: "ed-view" }, ui.stage, el("div", { className: "ed-controls" }, button("⏮", () => hop(-1), "ghost", { title: "Về chỗ cắt trước", "aria-label": "Về chỗ cắt trước" }), ui.play, button("⏭", () => hop(1), "ghost", { title: "Tới chỗ cắt sau", "aria-label": "Tới chỗ cắt sau" }), ui.time,
        select(Object.keys(SHAPES).map((r) => [r, r]), P.ratio, (v) => { P.ratio = v; fitStage(); changed(); }, { "aria-label": "Khung hình", className: "ed-ratio" }))), ui.side),
    el("div", { className: "fl-bar ed-tools" }, tool("Tách", "edit", split, "Tách tại vạch đang đứng (S)"), tool("Nhân bản", "duplicate", duplicate, "Nhân bản (Ctrl+D)"), tool("Xoá", "close", remove, "Xoá phần đang chọn (Delete)"), button("Dừng hình", freeze, "ghost", { title: "Chèn 1,5 giây đứng hình tại vạch" }), button("Tự cắt theo câu thoại", autoCut, "ghost", { title: "Nghe tiếng, bỏ chỗ lặng, tách mỗi câu một đoạn và gắn phụ đề" }),
      el("span", { className: "fl-gap" }), button("−", () => zoom(1 / 1.35), "ghost", { "aria-label": "Thu nhỏ dòng thời gian" }), button("+", () => zoom(1.35), "ghost", { "aria-label": "Phóng to dòng thời gian" }), button("Vừa khung", () => { px = Math.max(4, (ui.scroll.clientWidth - 30) / Math.max(1, plan().total)); drawTimeline(); })), ui.scroll);
  ui.ratio = main.querySelector(".ed-ratio");
  player = new Player(ui.canvas, () => P, ontime);
  player.levels = (src) => levels.get(src);
  player.focus = () => sel?.id;
  ui.canvas.addEventListener("pointerdown", dragStage);
  ui.scroll.addEventListener("pointerdown", pressTimeline);
  document.addEventListener("keydown", keys);
  window.addEventListener("beforeunload", closing);
  ui.sizes = new ResizeObserver(fitStage);
  ui.sizes.observe(ui.stage);
  drawAll();
  await loadLibrary();
  if (!doc.id && !dirtyWork()) {
    let id = null;
    try { id = localStorage.getItem(LAST); } catch { /* mở dự án gần nhất */ }
    const list = await api("/api/edits/projects").catch(() => []), want = list.find((p) => p.id === id) || list[0];
    const whole = want && await api(`/api/edits/projects/${want.id}`).catch(() => null);
    if (whole && ui) await use(whole.data, { id: whole.id, name: whole.name, at: whole.updated_at });
  }
  hearAll();
  watchExport();
}
const dirtyWork = () => P.clips.length || P.layers.length || P.sounds.length;
const closing = (e) => { if (doc.id && dirty()) { flush(); e.preventDefault(); } };
export function leave() {
  record(); flush();
  player?.close(); ui?.sizes.disconnect();
  document.removeEventListener("keydown", keys); window.removeEventListener("beforeunload", closing);
  clearTimeout(pollTimer);
  ui = player = null;
}
export async function update(fresh) { if (fresh && ui) await loadLibrary(); }
async function loadLibrary() {
  const data = await api("/api/library?status=completed&limit=200").catch(() => null);
  if (!data || !ui) return;
  library = data.items.filter((j) => j.video_url && !j.is_demo && j.mine);
  drawBin();
}
function drawAll() { if (!ui) return; ui.ratio.value = P.ratio; fitStage(); drawTimeline(); drawSide(); drawBin(); drawState(); drawTime(); player?.draw(); }
function drawState() {
  if (!ui) return;
  ui.name.textContent = doc.name || NAME;
  ui.state.textContent = saving ? "Đang lưu…" : trouble ? `Chưa lưu được. ${trouble}` : !dirty() && doc.id ? "Đã lưu" : P.clips.length ? "Chưa lưu" : "";
  ui.state.classList.toggle("error", !!trouble);
  ui.undo.disabled = !past.length && JSON.stringify(P) === last;
  ui.redo.disabled = !future.length;
}
function fitStage() {
  if (!ui || !player) return;
  const [W, H] = sizeOf(P.ratio, 540), k = Math.min(ui.stage.clientWidth / W, ui.stage.clientHeight / H) || .5;
  if (ui.canvas.width !== W || ui.canvas.height !== H) { ui.canvas.width = W; ui.canvas.height = H; }
  ui.canvas.style.width = `${W * k}px`; ui.canvas.style.height = `${H * k}px`;
  player.draw();
}
function ontime() {
  if (!ui) return;
  drawTime();
  if (player.playing) { const x = now() * px, s = ui.scroll; if (x < s.scrollLeft || x > s.scrollLeft + s.clientWidth - 60) s.scrollLeft = Math.max(0, x - 60); }
}
let playingShown = null;
function drawTime() {
  ui.time.textContent = `${clock(now())} / ${clock(plan().total)}`;
  ui.head.style.transform = `translateX(${now() * px}px)`;
  if (playingShown !== player.playing || !ui.play.childElementCount) { playingShown = player.playing; ui.play.replaceChildren(icon(playingShown ? "pause" : "play")); }
}
const toggle = () => player.playing ? player.pause() : player.play();
function hop(way) {
  const points = [0, ...plan().list.map((r) => r.end)], t = now();
  player.seek(way < 0 ? points.findLast((p) => p < t - .05) ?? 0 : points.find((p) => p > t + .05) ?? plan().total);
}
function keys(e) {
  if (e.target.closest?.("input:not([type=range]):not([type=checkbox]), textarea, select") || document.getElementById("dialog").open) return;
  const key = e.key.toLowerCase(), ctrl = e.ctrlKey || e.metaKey;
  const act = ctrl && key === "z" ? () => e.shiftKey ? step(future, past) : step(past, future) : ctrl && key === "y" ? () => step(future, past) : ctrl && key === "d" ? duplicate : ctrl && key === "s" ? flush : ctrl ? null
    : key === " " ? toggle : key === "s" ? split : key === "delete" || key === "backspace" ? remove : key === "arrowleft" ? () => { player.pause(); player.seek(now() - (e.shiftKey ? 1 : 1 / P.fps)); } : key === "arrowright" ? () => { player.pause(); player.seek(now() + (e.shiftKey ? 1 : 1 / P.fps)); } : null;
  if (act) { e.preventDefault(); act(); }
}

// --- Kho: video, ảnh, chữ, nhạc --------------------------------------------------------------------------------

function drawBin() {
  if (!ui) return;
  const pick = choices("Kho", [["video", "Video"], ["file", "Tải lên"], ["text", "Chữ"], ["music", "Nhạc"]], tab, (v) => { tab = v; drawBin(); });
  const parts = {
    video: () => library.length ? library.map((j) => el("article", { className: "ed-item" }, lazyVideo(j), el("div", {}, el("p", { className: "two" }, linesOf(j.prompt)[0] || j.prompt), el("p", { className: "hint" }, `${j.duration} giây · ${when(j.created_at)}`), button("Thêm", () => addVideo(`job:${j.id}`, linesOf(j.prompt)[0] || j.prompt.slice(0, 40)), "text")))) : [empty("Chưa có video nào", "Video bạn tạo xong sẽ nằm ở đây.")],
    file: () => [uploader("Chọn video hoặc ảnh", "video/mp4,video/quicktime,image/png,image/jpeg"), ...P.media.filter((m) => m.type !== "audio").map(mine)],
    text: () => [el("p", { className: "hint" }, "Bấm để đặt chữ tại vạch đang đứng."), el("div", { className: "ed-styles" }, STYLES.map(([name, look]) => button(name, () => addText(look, name)))), button("Dán phụ đề SRT", pasteSubs), button("Tải phụ đề ra file SRT", saveSubs)],
    music: () => [uploader("Chọn nhạc hoặc giọng đọc", "audio/mpeg,audio/wav,audio/x-wav,.mp3,.wav"), el("p", { className: "hint" }, "MP3 hoặc WAV tới 15 MB. Chỉ dùng nhạc bạn có quyền dùng."), ...P.media.filter((m) => m.type === "audio").map(mine)],
  };
  ui.bin.replaceChildren(pick, el("div", { className: "ed-list" }, parts[tab]()));
}
const mine = (m) => el("article", { className: "ed-item" }, m.type === "image" ? el("img", { src: urlOf(m.src), alt: "" }) : m.type === "video" ? el("video", { src: `${urlOf(m.src)}#t=0.3`, preload: "metadata", muted: true }) : el("span", { className: "ed-note" }, "♪"),
  el("div", {}, el("p", { className: "two" }, m.name), el("div", { className: "tools" }, button("Thêm", () => m.type === "audio" ? addSound(m.src, m.name) : m.type === "image" ? put(clip({ kind: "image", src: m.src, name: m.name })) : addVideo(m.src, m.name), "text"), m.type === "image" ? button("Chồng lên", () => addLayer({ kind: "image", src: m.src, x: .5, y: .3, scale: .35, anim: "fade" }), "text") : null)));
function uploader(text, accept) {
  const input = el("input", { type: "file", accept, multiple: true, hidden: true, onchange: async () => {
    for (const f of input.files) {
      go.disabled = true; go.textContent = `Đang tải ${f.name.slice(0, 24)}…`;
      await attempt(async () => { const r = await api("/api/uploads?reference=true", { method: "POST", body: f }); P.media.unshift({ src: `up:${r.name}`, type: r.type, name: f.name.slice(0, 80) }); changed(); });
    }
    drawBin();
  } }), go = button(text, () => input.click(), "primary");
  return el("div", {}, input, go);
}
/** Độ dài thật của file, đọc từ chính file đó. */
function measure(src) {
  return new Promise((ok, no) => {
    const v = el("video", { preload: "metadata" }), late = setTimeout(() => no(new Error("Không đọc được file này.")), 15000);
    v.onloadedmetadata = () => { clearTimeout(late); ok(v.duration); v.removeAttribute("src"); v.load(); };
    v.onerror = () => { clearTimeout(late); if (v.getAttribute("src")) no(new Error("Trình duyệt không mở được file này.")); };
    v.src = urlOf(src);
  });
}
async function addVideo(src, name) { const full = await attempt(() => measure(src)); if (full && ui) { put(clip({ src, name, full, to: full })); hear(src); } }
/** Đặt đoạn mới ngay sau đoạn đang chọn, không có thì xếp cuối. */
function put(c) {
  const at = sel?.type === "clips" ? P.clips.findIndex((x) => x.id === sel.id) + 1 : P.clips.length;
  P.clips.splice(at || P.clips.length, 0, c);
  choose({ type: "clips", id: c.id });
  changed();
  player.seek(plan().at.get(c.id).start + .01);
}
/** Lớp và nhạc được gắn theo đoạn hình ở dưới nó: dời hay cắt đoạn trước thì nó đi theo. */
function anchorTo(x, t) { const r = plan().list.findLast((r) => r.start <= t + 1e-3); x.anchor = r && t < r.end ? r.c.id : null; x.start = x.anchor ? t - r.start : t; }
function addLayer(over) { const x = { id: id(), len: 3, ...over }; anchorTo(x, now()); P.layers.push(x); choose({ type: "layers", id: x.id }); changed(); player.seek(now() + .001); }
function addText(look, name) { const r = plan().list.findLast((r) => r.start <= now() + 1e-3); addLayer({ ...TEXT, ...look, text: name === "Phụ đề" ? "Nhập chữ ở đây" : name, len: r && now() < r.end ? Math.max(.6, r.end - now()) : 3 }); ui.side.querySelector("textarea")?.select(); }
async function addSound(src, name) {
  const full = await attempt(() => measure(src));
  if (!full || !ui) return;
  const s = { id: id(), src, name, full, from: 0, start: now(), anchor: null, len: Math.min(full, Math.max(1, plan().total - now() || full)), volume: .25, fadeIn: 1, fadeOut: 2, duck: true };
  P.sounds.push(s); choose({ type: "sounds", id: s.id }); changed(); hear(src);
}

// --- Nghe tiếng --------------------------------------------------------------------------------------------------

async function hear(src) { if (levels.has(src)) return levels.get(src); const sound = await listen(src).catch(() => null); levels.set(src, sound); if (ui) drawTimeline(); return sound; }
async function hearAll() { for (const src of new Set([...P.clips.filter((c) => c.kind === "video"), ...P.sounds].map((c) => c.src))) await hear(src); }

/** Tự nghe, bỏ chỗ lặng, mỗi câu thành một đoạn. Biết câu thoại từ mô tả của video thì gắn luôn phụ đề. */
async function autoCut() {
  const chosen = find(), targets = sel?.type === "clips" && chosen.kind === "video" ? [chosen] : P.clips.filter((c) => c.kind === "video");
  if (!targets.length) { toast("Hãy thêm video trước."); return; }
  const subs = el("input", { type: "checkbox", checked: true });
  let yes = false;
  await new Promise((ok) => {
    const box = openDialog("Tự cắt theo câu thoại", el("p", {}, targets.length === 1 ? "Nghe đoạn đang chọn, bỏ chỗ lặng và tách mỗi câu thành một đoạn riêng." : `Nghe ${targets.length} đoạn, bỏ chỗ lặng và tách mỗi câu thành một đoạn riêng. Muốn làm một đoạn thôi thì chọn đoạn đó trước.`),
      el("label", { className: "check" }, subs, el("span", {}, "Gắn phụ đề theo lời thoại đã viết trong mô tả")), el("p", { className: "hint" }, "Máy tìm câu theo chỗ lặng và độ dài câu, không hiểu lời nói. Hãy nghe lại sau khi cắt. Không ưng thì bấm Hoàn tác."),
      el("div", { className: "actions end" }, button("Thôi", () => box.close()), button("Cắt", () => { yes = true; box.close(); }, "primary")));
    box.addEventListener("close", ok, { once: true });
  });
  if (!yes) return;
  record();
  let made = 0, titled = 0, unsure = 0, silent = 0;
  for (const c of targets) {
    const sound = await hear(c.src), at = P.clips.findIndex((x) => x.id === c.id);
    if (at < 0) continue;
    const parts = sound ? spoken(sound, c.from, c.to) : [];
    if (!parts.length) { silent++; continue; }
    const job = library.find((j) => `job:${j.id}` === c.src), whole = c.from < .3 && c.to > c.full - .3, lines = job && whole ? linesOf(job.prompt) : [], matched = matchLines(parts, lines);
    if (lines.length && !matched) unsure++;
    const rows = padded(matched || parts.map(([from, to]) => ({ from, to, text: "" })), c.from, c.to);
    const pieces = rows.map((r, i) => clip({ ...c, id: id(), from: r.from, to: r.to, name: r.text || c.name, trans: i ? "" : c.trans }));
    P.clips.splice(at, 1, ...pieces);
    moveAlong(c, pieces);
    made += pieces.length;
    if (subs.checked) rows.forEach((r, i) => { if (r.text) { P.layers.push({ ...TEXT, id: id(), anchor: pieces[i].id, start: .05, len: lengthOf(pieces[i]) - .1, text: r.text }); titled++; } });
  }
  sel = null;
  changed(); record(); drawSide();
  toast(`Đã cắt thành ${made} đoạn${titled ? `, gắn ${titled} phụ đề` : ""}${unsure ? `. ${unsure} video không khớp được lời nên chưa có phụ đề` : ""}${silent ? `. ${silent} đoạn không có tiếng nói nên giữ nguyên` : ""}.`, unsure > 0);
}
/** Lớp và nhạc gắn vào một đoạn vừa bị chia: chuyển sang mảnh chứa nó. */
function moveAlong(old, pieces) {
  for (const x of [...P.layers, ...P.sounds]) {
    if (x.anchor !== old.id) continue;
    const at = old.kind === "video" ? old.from + x.start * old.speed : x.start;
    const into = old.kind === "video" ? pieces.find((p) => at < p.to) || pieces.at(-1) : pieces[0];
    x.anchor = into.id;
    x.start = old.kind === "video" ? Math.max(0, (at - into.from) / into.speed) : x.start;
  }
}

// --- Sửa trên dòng thời gian --------------------------------------------------------------------------------------

function choose(s) { sel = s; drawSide(); drawTimeline(); player.draw(); }
function split() {
  const t = now(), x = find();
  if (x && sel.type !== "clips") {
    const at = t - startOf(x, plan());
    if (at < .1 || at > x.len - .1) { toast("Đưa vạch vào giữa phần đang chọn rồi tách."); return; }
    const twin = { ...structuredClone(x), id: id(), len: x.len - at };
    anchorTo(twin, t);
    if (sel.type === "sounds") { twin.from = x.from + at; twin.fadeIn = 0; x.fadeOut = 0; }
    x.len = at;
    P[sel.type].push(twin); changed(); record(); return;
  }
  const r = plan().list.findLast((r) => r.start <= t && t < r.end);
  if (!r || t - r.start < .08 || r.end - t < .08) { toast("Đưa vạch vào giữa một đoạn rồi tách."); return; }
  const { c } = r, cut = t - r.start, next = { ...structuredClone(c), id: id(), trans: "" };
  const old = { ...c };
  if (c.kind === "video") { next.from = c.to = c.from + cut * c.speed; } else { next.hold = c.hold - cut; c.hold = cut; }
  P.clips.splice(P.clips.indexOf(c) + 1, 0, next);
  if (c.kind === "video") moveAlong(old, [c, next]); else for (const x of [...P.layers, ...P.sounds]) if (x.anchor === c.id && x.start >= cut) { x.anchor = next.id; x.start -= cut; }
  choose({ type: "clips", id: next.id }); changed(); record();
}
function freeze() {
  const t = now(), r = plan().list.findLast((r) => r.start <= t && t < r.end);
  if (!r || r.c.kind !== "video") { toast("Đưa vạch vào một đoạn video trước."); return; }
  const at = r.c.from + (t - r.start) * r.c.speed, still = clip({ ...structuredClone(r.c), id: id(), kind: "still", from: at, hold: 1.5, trans: "", name: "Đứng hình" });
  if (t - r.start > .08 && r.end - t > .08) { split(); P.clips.splice(P.clips.findIndex((c) => c.id === sel.id), 0, still); } else P.clips.splice(P.clips.indexOf(r.c) + (t - r.start > .08 ? 1 : 0), 0, still);
  choose({ type: "clips", id: still.id }); changed(); record();
}
function duplicate() {
  const x = find();
  if (!x) { toast("Hãy chọn một phần trước."); return; }
  const twin = { ...structuredClone(x), id: id() };
  if (sel.type === "clips") {
    P.clips.splice(P.clips.indexOf(x) + 1, 0, twin);
    for (const l of P.layers.filter((l) => l.anchor === x.id)) P.layers.push({ ...structuredClone(l), id: id(), anchor: twin.id });  // chữ gắn theo đoạn thì nhân bản cùng
  } else { anchorTo(twin, startOf(x, plan()) + x.len); P[sel.type].push(twin); }
  choose({ type: sel.type, id: twin.id }); changed(); record();
}
function remove() {
  const x = find();
  if (!x) { toast("Hãy chọn một phần trước."); return; }
  if (sel.type === "clips") {
    const r = plan().at.get(x.id);
    P.layers = P.layers.filter((l) => l.anchor !== x.id);
    for (const s of P.sounds) if (s.anchor === x.id) { s.start += r.start; s.anchor = null; }
  }
  P[sel.type].splice(P[sel.type].indexOf(x), 1);
  choose(null); changed(); record();
  player.seek(Math.min(now(), plan().total));
}
function zoom(k) { const t = now(), s = ui.scroll, at = t * px - s.scrollLeft; px = Math.min(260, Math.max(3, px * k)); drawTimeline(); s.scrollLeft = t * px - at; }

/** Xếp các phần chồng giờ nhau vào nhiều hàng. */
function rows(list, p) {
  const ends = [], out = new Map();
  for (const x of [...list].sort((a, b) => startOf(a, p) - startOf(b, p))) { const s = startOf(x, p); let i = ends.findIndex((e) => e <= s + .01); if (i < 0) i = ends.length; ends[i] = s + x.len; out.set(x.id, i); }
  return [out, Math.max(1, ends.length)];
}
function wave(c, width, height) {
  const sound = levels.get(c.src);
  if (!sound || width < 12) return null;
  const w = Math.min(2000, Math.round(width)), node = el("canvas", { className: "ed-wave", width: w, height }), pen = node.getContext("2d"), span = c.to === undefined ? c.len : c.to - c.from;
  pen.fillStyle = getComputedStyle(document.documentElement).getPropertyValue("--text"); pen.globalAlpha = .5;
  for (let x = 0; x < w; x += 2) { const h = Math.max(0, (sound.db[Math.floor((c.from + x / w * span) / .02)] + 55) / 50) * height; pen.fillRect(x, height - h, 1.4, h); }
  return node;
}
function drawTimeline() {
  if (!ui) return;
  const p = plan(), span = Math.max(p.total, ...P.sounds.map((s) => startOf(s, p) + s.len), ...P.layers.map((s) => startOf(s, p) + s.len), 5), width = Math.max(ui.scroll.clientWidth - 4, span * px + 200);
  const gap = [.5, 1, 2, 5, 10, 15, 30, 60, 120].find((g) => g * px >= 62) || 300, ruler = el("div", { className: "ed-ruler" });
  for (let t = 0; t * px < width; t += gap) { const n = el("span", {}, clock(t).replace(/\.0$/, "")); n.style.left = `${t * px}px`; ruler.append(n); }
  const block = (type, x, start, len, top, body, className = "") => {
    const on = sel?.type === type && sel.id === x.id, n = el("div", { className: `ed-block ${type} ${className}${on ? " on" : ""}` }, body, el("i", { className: "ed-grip a" }), el("i", { className: "ed-grip b" }));
    n.dataset.type = type; n.dataset.id = x.id;
    n.style.left = `${start * px}px`; n.style.width = `${Math.max(4, len * px - 1)}px`; n.style.top = `${top}px`;
    return n;
  };
  const [above, high] = rows(P.layers, p), [below, low] = rows(P.sounds, p);
  const top = el("div", { className: "ed-lane" }, P.layers.map((x) => block("layers", x, startOf(x, p), x.len, above.get(x.id) * 27, el("span", {}, x.kind === "image" ? "Ảnh" : x.text || "(chữ trống)"))));
  const mid = el("div", { className: "ed-lane films" }, p.list.map((r) => block("clips", r.c, r.start, r.len, 0, [el("span", {}, `${r.c.kind === "still" ? "❚❚ " : ""}${r.c.name || "Đoạn"}`), r.c.kind === "video" ? wave(r.c, r.len * px, 30) : null, r.lap ? el("b", { className: "ed-lap", title: "Chuyển cảnh" }, "⧓") : null], r.c.kind)));
  const bottom = el("div", { className: "ed-lane" }, P.sounds.map((x) => block("sounds", x, startOf(x, p), x.len, below.get(x.id) * 33, [el("span", {}, `♪ ${x.name}`), wave(x, x.len * px, 18)])));
  top.style.height = `${high * 27}px`; bottom.style.height = `${low * 33}px`;
  ui.line.style.width = `${width}px`;
  ui.line.replaceChildren(ruler, top, mid, bottom, ui.mark, ui.head, P.clips.length ? "" : el("p", { className: "ed-empty hint" }, "Bấm Thêm ở một video bên trái để bắt đầu."));
  ui.head.style.transform = `translateX(${now() * px}px)`;
}
function pressTimeline(e) {
  if (e.button || e.target === ui.scroll) return;
  const block = e.target.closest(".ed-block"), left = ui.line.getBoundingClientRect().left, timeAt = (ev) => (ev.clientX - ui.line.getBoundingClientRect().left) / px;
  const follow = (move, done) => {
    const stop = () => { document.removeEventListener("pointermove", move); document.removeEventListener("pointerup", stop); document.removeEventListener("pointercancel", stop); done?.(); };
    document.addEventListener("pointermove", move); document.addEventListener("pointerup", stop); document.addEventListener("pointercancel", stop);
  };
  e.preventDefault();
  document.activeElement?.blur?.();
  if (!block) {
    const was = player.playing;
    player.pause();
    if (!e.target.closest(".ed-ruler")) choose(null);
    const to = (ev) => player.seek((ev.clientX - ui.line.getBoundingClientRect().left) / px);
    to(e); follow(to, () => { if (was) player.play(); });
    return;
  }
  record();
  const { type } = block.dataset, grip = e.target.classList.contains("ed-grip") ? (e.target.classList.contains("a") ? "a" : "b") : null;
  choose({ type, id: block.dataset.id });
  const x = find(), before = structuredClone(x), x0 = e.clientX, p0 = plan(), start0 = type === "clips" ? p0.at.get(x.id).start : startOf(x, p0);
  const points = [0, now(), ...p0.list.flatMap((r) => [r.start, r.end]), ...P.layers.filter((l) => l !== x).flatMap((l) => [startOf(l, p0), startOf(l, p0) + l.len])];
  const snap = (t) => { const near = points.reduce((b, p) => Math.abs(p - t) < Math.abs(b - t) ? p : b, Infinity); return Math.abs(near - t) * px < 8 ? near : t; };
  const min = 2 / P.fps;
  let moved = false, drop = null;
  follow((ev) => {
    const d = (ev.clientX - x0) / px;
    if (!moved && Math.abs(ev.clientX - x0) < 4) return;
    moved = true;
    if (type === "clips" && !grip) {  // đổi thứ tự
      const t = timeAt(ev), others = p0.list.filter((r) => r.c !== x), n = others.filter((r) => (r.start + r.end) / 2 < t).length;
      drop = n;
      ui.mark.hidden = false;
      ui.mark.style.transform = `translateX(${(n < others.length ? others[n].start : others.at(-1)?.end ?? 0) * px}px)`;
      return;
    }
    if (type === "clips") {
      if (x.kind !== "video") { if (grip === "b") x.hold = Math.min(60, Math.max(min, before.hold + d)); else x.hold = Math.min(60, Math.max(min, before.hold - d)); } else if (grip === "b") x.to = Math.min(x.full, Math.max(x.from + min * x.speed, before.from + (snap(start0 + (before.to - before.from) / x.speed + d) - start0) * x.speed));
      else x.from = Math.max(0, Math.min(x.to - min * x.speed, before.from + d * x.speed));
    } else if (!grip) {
      let s = Math.max(0, start0 + d);
      const a = snap(s), b = snap(s + before.len) - before.len;
      s = a !== s ? a : Math.max(0, b);
      anchorTo(x, s);
    } else if (grip === "b") x.len = Math.max(min, Math.min(type === "sounds" ? x.full - x.from : 900, snap(start0 + before.len + d) - start0));
    else {
      const s = Math.min(start0 + before.len - min, Math.max(type === "sounds" ? start0 - before.from : 0, 0, snap(start0 + d)));
      x.len = before.len + start0 - s;
      if (type === "sounds") x.from = before.from + s - start0;
      anchorTo(x, s);
    }
    changed(true);
  }, () => {
    ui && (ui.mark.hidden = true);
    if (!ui) return;
    if (!moved) { const t = (e.clientX - left) / px; player.pause(); player.seek(t); return; }
    if (drop !== null) { P.clips.splice(P.clips.indexOf(x), 1); P.clips.splice(drop, 0, x); }
    changed(); record(); drawSide();
  });
}
/** Kéo ngay trên hình để dời chữ, ảnh chồng hoặc khung hình đang chọn. */
function dragStage(e) {
  const box = ui.canvas.getBoundingClientRect(), W = ui.canvas.width, H = ui.canvas.height, X = (e.clientX - box.left) / box.width, Y = (e.clientY - box.top) / box.height, p = plan();
  player.pause();
  const hit = P.layers.findLast((l) => { const s = startOf(l, p), shape = now() >= s && now() < s + l.len && shapeLayer(l, W, H, (src) => player.image(src)); return shape && Math.abs(X - l.x) * W < shape.w / 2 + 8 && Math.abs(Y - l.y) * H < shape.h / 2 + 8; });
  const under = p.list.findLast((r) => r.start <= now() && now() < r.end);
  if (hit) choose({ type: "layers", id: hit.id }); else if (under) choose({ type: "clips", id: under.c.id }); else return;
  record();
  const x = find(), from = { x: x.x, y: x.y };
  const move = (ev) => {
    const dx = (ev.clientX - e.clientX) / box.width, dy = (ev.clientY - e.clientY) / box.height, most = hit ? [0, 1] : [-1, 1];
    if (Math.abs(ev.clientX - e.clientX) + Math.abs(ev.clientY - e.clientY) < 4) return;
    const keep = (v) => Math.min(most[1], Math.max(most[0], v)), stick = (v, to) => Math.abs(v - to) < .012 ? to : v;
    x.x = stick(keep(from.x + dx), hit ? .5 : 0); x.y = hit ? keep(from.y + dy) : stick(keep(from.y + dy), 0);
    changed(true);
  };
  const stop = () => { document.removeEventListener("pointermove", move); document.removeEventListener("pointerup", stop); if (ui) { changed(); record(); } };
  document.addEventListener("pointermove", move); document.addEventListener("pointerup", stop);
}

// --- Bảng chỉnh bên phải -------------------------------------------------------------------------------------------

const slide = (x, key, label, min, max, step, show, set) => {
  const out = el("b", { className: "num" }, show(x[key])), input = el("input", { type: "range", min, max, step, value: x[key], oninput: () => { const v = Number(input.value); if (set) set(v); else x[key] = v; out.textContent = show(v); changed(); } });
  return el("label", { className: "ed-slide" }, el("span", {}, label, out), input);
};
const percent = (v) => `${Math.round(v * 100)}%`, secs = (v) => `${v.toFixed(1)} giây`;
const check = (x, key, label) => { const box = el("input", { type: "checkbox", checked: x[key], onchange: () => { x[key] = box.checked; changed(); drawSide(); } }); return el("label", { className: "check" }, box, el("span", {}, label)); };
const paint = (x, key, label) => { const c = el("input", { type: "color", value: x[key], oninput: () => { x[key] = c.value; changed(); } }); return el("label", { className: "ed-color" }, c, el("span", {}, label)); };
const number = (x, key, label, low, high) => { const n = el("input", { type: "number", step: .1, min: 0, value: x[key].toFixed(2), onchange: () => { x[key] = Math.min(high(), Math.max(low(), Number(n.value) || 0)); changed(); drawSide(); } }); return field(label, n); };
function drawSide() {
  if (!ui) return;
  const x = find();
  if (!x) {
    ui.side.replaceChildren(el("h2", {}, "Chỉnh sửa"), el("p", { className: "hint" }, "Bấm vào một đoạn, chữ hoặc nhạc để chỉnh."), el("ul", { className: "ed-help hint" }, ["Kéo đoạn hình để đổi thứ tự, kéo hai mép để cắt ngắn.", "Kéo ngay trên hình để dời chữ hoặc khung hình.", "Phím cách: phát. S: tách. Delete: xoá. Ctrl+Z: hoàn tác. Mũi tên: từng khung hình.", "Chữ gắn theo đoạn hình ở dưới nó, nên dời đoạn thì chữ đi theo."].map((t) => el("li", {}, t))));
    return;
  }
  ui.side.replaceChildren(...{ clips: sideClip, layers: sideLayer, sounds: sideSound }[sel.type](x).flat().filter(Boolean));
}
function sideClip(c) {
  const film = c.kind === "video", first = P.clips[0] === c, gap = 2 / P.fps;
  const look = COLORS.find(([, v]) => COLOR_KEYS.every((k) => ({ ...LOOK, ...v })[k] === c[k]));
  return [el("h2", {}, film ? "Đoạn video" : c.kind === "image" ? "Ảnh" : "Đứng hình"), el("p", { className: "hint two" }, c.name),
    film ? [el("div", { className: "ed-pair" }, number(c, "from", "Từ giây", () => 0, () => c.to - gap), number(c, "to", "Tới giây", () => c.from + gap, () => c.full)), slide(c, "speed", "Tốc độ", .25, 4, .05, (v) => `${v.toFixed(2)}x`), slide(c, "volume", "Âm lượng", 0, 3, .05, percent), button("Tách tiếng ra hàng riêng", () => { const r = plan().at.get(c.id); if (c.speed !== 1) { toast("Đưa tốc độ về 1x rồi mới tách tiếng được.", true); return; } P.sounds.push({ id: id(), src: c.src, name: `Tiếng: ${c.name}`, full: c.full, from: c.from, anchor: c.id, start: 0, len: r.len, volume: c.volume || 1, fadeIn: 0, fadeOut: 0, duck: false }); c.volume = 0; changed(); record(); drawSide(); })]
      : slide(c, "hold", "Hiện trong", .1, 20, .1, secs),
    first ? null : [el("h3", {}, "Chuyển từ đoạn trước"), select(TRANSITIONS, c.trans, (v) => { c.trans = v; changed(); drawSide(); }, { "aria-label": "Chuyển cảnh" }), c.trans ? slide(c, "transSec", "Kéo dài", .1, 2, .1, secs) : null],
    el("h3", {}, "Khung hình"), choices("Cách đặt hình", [["cover", "Lấp đầy"], ["contain", "Vừa khung"], ["blur", "Nền mờ"]], c.fit, (v) => { c.fit = v; changed(); drawSide(); }), slide(c, "zoom", "Phóng", .3, 3, .01, percent), check(c, "flip", "Lật ngang"),
    el("div", {}, button("Đặt lại khung hình", () => { Object.assign(c, { zoom: 1, x: 0, y: 0, flip: false, fit: "cover" }); changed(); drawSide(); }, "text")),
    el("h3", {}, "Màu"), el("div", { className: "ed-styles" }, COLORS.map(([name, v]) => button(name, () => { Object.assign(c, Object.fromEntries(COLOR_KEYS.map((k) => [k, { ...LOOK, ...v }[k]]))); changed(); drawSide(); }, "ghost", { "aria-pressed": String(look?.[0] === name) }))),
    slide(c, "light", "Sáng", -.3, .3, .01, percent), slide(c, "contrast", "Tương phản", .5, 1.6, .01, percent), slide(c, "color", "Đậm màu", 0, 2, .01, percent), slide(c, "warm", "Ấm", -.12, .12, .005, (v) => percent(v * 5)),
    button("Dùng màu này cho mọi đoạn", () => { for (const o of P.clips) for (const k of COLOR_KEYS) o[k] = c[k]; changed(); record(); toast("Đã áp dụng cho mọi đoạn."); })];
}
function sideLayer(x) {
  const common = [slide(x, "len", "Hiện trong", .2, 30, .1, secs), field("Kiểu hiện", select([["none", "Hiện ngay"], ["fade", "Mờ dần"], ["rise", "Trồi lên"]], x.anim, (v) => { x.anim = v; changed(); })), slide(x, "x", "Ngang", 0, 1, .005, percent), slide(x, "y", "Dọc", 0, 1, .005, percent)];
  if (x.kind === "image") return [el("h2", {}, "Ảnh chồng"), slide(x, "scale", "Cỡ", .05, 1.5, .01, percent), common];
  const text = el("textarea", { rows: 3, maxLength: 500, value: x.text, "aria-label": "Nội dung chữ", oninput: () => { x.text = text.value; changed(); } });
  return [el("h2", {}, "Chữ"), text, el("div", { className: "ed-styles" }, STYLES.map(([name, look]) => button(name, () => { const { text: t, ...base } = TEXT; Object.assign(x, base, look); changed(); drawSide(); }))), slide(x, "size", "Cỡ chữ", 20, 220, 1, String), field("Phông", select(FONTS.map((f) => [f, f]), x.font, (v) => { x.font = v; changed(); })),
    choices("Căn", [["left", "Trái"], ["center", "Giữa"], ["right", "Phải"]], x.align, (v) => { x.align = v; changed(); drawSide(); }), check(x, "bold", "Đậm"), paint(x, "color", "Màu chữ"), slide(x, "stroke", "Viền", 0, 20, 1, String), x.stroke ? paint(x, "strokeColor", "Màu viền") : null,
    check(x, "back", "Nền sau chữ"), x.back ? [paint(x, "backColor", "Màu nền"), slide(x, "backAlpha", "Độ đậm nền", .05, 1, .05, percent)] : null, slide(x, "width", "Bề ngang tối đa", .2, 1, .01, percent), common,
    button("Dùng kiểu này cho mọi chữ cùng chỗ", () => { const { id: a, text: b, anchor, start, len, ...look } = x, y = x.y; let n = 0; for (const o of P.layers) if (o !== x && o.kind === "text" && Math.abs(o.y - y) < .06) { Object.assign(o, look); n++; } changed(); record(); toast(`Đã đổi ${n} chữ.`); })];
}
function sideSound(s) {
  return [el("h2", {}, "Nhạc và tiếng"), el("p", { className: "hint two" }, s.name), slide(s, "volume", "Âm lượng", 0, 2, .01, percent), slide(s, "fadeIn", "To dần", 0, 8, .1, secs), slide(s, "fadeOut", "Nhỏ dần", 0, 8, .1, secs), check(s, "duck", "Tự nhỏ lại khi có lời nói"), number(s, "from", "Bắt đầu từ giây", () => 0, () => s.full - .1),
    button("Kéo dài tới hết video", () => { const end = plan().total - startOf(s, plan()); s.len = Math.max(.2, Math.min(s.full - s.from, end)); changed(); if (s.len < end - .1) toast("File ngắn hơn video. Nhân bản thêm một lần để nối tiếp."); drawSide(); })];
}

// --- Phụ đề SRT ------------------------------------------------------------------------------------------------------

const stamp = (t) => { const ms = Math.round(t * 1000), two = (n, w = 2) => String(n).padStart(w, "0"); return `${two(Math.floor(ms / 3600000))}:${two(Math.floor(ms / 60000) % 60)}:${two(Math.floor(ms / 1000) % 60)},${two(ms % 1000, 3)}`; };
function pasteSubs() {
  const text = el("textarea", { rows: 10, placeholder: "1\n00:00:00,500 --> 00:00:02,000\nXin chào" });
  const box = openDialog("Dán phụ đề SRT", text, el("div", { className: "actions end" }, button("Thôi", () => box.close()), button("Thêm phụ đề", () => {
    const seconds = (m, i) => Number(m[i]) * 3600 + Number(m[i + 1]) * 60 + Number(m[i + 2]) + Number(m[i + 3].padEnd(3, "0")) / 1000;
    let n = 0;
    record();
    for (const part of text.value.replace(/\r/g, "").split(/\n\s*\n/)) {
      const rows = part.trim().split("\n"), at = rows.findIndex((r) => r.includes("-->")), m = at >= 0 && rows[at].match(/(\d+):(\d+):(\d+)[,.](\d+)\s*-->\s*(\d+):(\d+):(\d+)[,.](\d+)/), words = rows.slice(at + 1).join("\n").slice(0, 500);
      if (!m || !words) continue;
      const x = { ...TEXT, id: id(), text: words, len: Math.max(.2, seconds(m, 5) - seconds(m, 1)) };
      anchorTo(x, seconds(m, 1)); P.layers.push(x); n++;
    }
    if (!n) { toast("Không thấy phụ đề nào đúng dạng SRT.", true); return; }
    box.close(); changed(); record(); toast(`Đã thêm ${n} phụ đề.`);
  }, "primary")));
}
function saveSubs() {
  const p = plan(), list = P.layers.filter((x) => x.kind === "text" && x.text.trim()).map((x) => [startOf(x, p), x]).sort((a, b) => a[0] - b[0]);
  if (!list.length) { toast("Chưa có chữ nào."); return; }
  const href = URL.createObjectURL(new Blob([list.map(([s, x], i) => `${i + 1}\n${stamp(s)} --> ${stamp(s + x.len)}\n${x.text}\n`).join("\n")], { type: "text/plain" }));
  el("a", { href, download: `${doc.name || "phu-de"}.srt` }).click();
  setTimeout(() => URL.revokeObjectURL(href), 5000);
}

// --- Dự án và xuất -----------------------------------------------------------------------------------------------------

function askText(title, label, value) {
  return new Promise((ok) => {
    let answer = null;
    const input = el("input", { type: "text", value, maxLength: 80 });
    const box = openDialog(title, el("form", { className: "form", onsubmit: (e) => { e.preventDefault(); if (input.value.trim()) { answer = input.value.trim(); box.close(); } } }, field(label, input), el("div", { className: "actions end" }, button("Thôi", () => box.close()), el("button", { type: "submit", className: "primary" }, "Lưu"))));
    box.addEventListener("close", () => ok(answer), { once: true });
    input.select();
  });
}
async function rename() { const name = await askText("Đổi tên dự án", "Tên dự án", doc.name || ""); if (!name) return; doc.name = name; saved = ""; drawState(); await flush(); }
async function showProjects() {
  record(); await flush();
  const list = await attempt(() => api("/api/edits/projects"));
  if (!list || !ui) return;
  const fetchOne = async (p) => await attempt(() => api(`/api/edits/projects/${p.id}`));
  const box = openDialog("Dự án", el("div", { className: "actions" }, button("Dự án mới", async () => { box.close(); await use(blank(), {}); }, "primary")), list === true || !list.length ? el("p", {}, "Chưa có dự án nào.") : el("ul", { className: "picks" }, list.map((p) => el("li", { className: "fl-saved" }, el("div", {}, el("b", {}, p.name), el("p", { className: "hint" }, `${p.clips} đoạn, lưu ${when(p.updated_at)}`)), el("div", { className: "tools" }, p.id === doc.id ? el("span", { className: "hint" }, "Đang mở") : button("Mở", async () => { const whole = await fetchOne(p); if (whole) { box.close(); await use(whole.data, { id: whole.id, name: whole.name, at: whole.updated_at }); } }, "text"),
    button("Nhân bản", async () => { const whole = await fetchOne(p); if (whole) { await attempt(() => api("/api/edits/projects", { json: { name: `${p.name.slice(0, 70)} (bản sao)`, data: whole.data } }), "Đã nhân bản."); showProjects(); } }, "text"),
    p.id === doc.id ? null : button("Xoá", async () => { if (await confirmBox("Xoá dự án này?", `"${p.name}" sẽ mất, không lấy lại được. Video gốc và bản đã xuất vẫn còn.`, "Xoá", true)) await attempt(() => api(`/api/edits/projects/${p.id}`, { method: "DELETE" }), "Đã xoá."); showProjects(); }, "text"))))));
}
function askExport() {
  if (!P.clips.length) { toast("Hãy thêm ít nhất một đoạn hình."); return; }
  const name = el("input", { type: "text", maxLength: 80, value: doc.name || "Video dựng" }), size = select([[1080, "1080p, nét nhất"], [720, "720p, nhẹ hơn"]], 1080), fps = select([[24, "24 (giống video AI)"], [30, "30"], [60, "60"]], P.fps);
  const box = openDialog("Xuất video", el("div", { className: "form" }, field("Tên", name), field("Cỡ", size, "Video AI gốc là 720p. Xuất 1080p giúp chữ nét hơn, hình không nét thêm."), field("Hình mỗi giây", fps)), el("p", { className: "hint" }, `Dài ${clock(plan().total)}. Dựng trên máy này, không mất tiền. Bạn vẫn dùng trang khác được trong lúc chờ.`), el("div", { className: "actions end" }, button("Thôi", () => box.close()), button("Xuất", async (e) => {
    e.target.disabled = true;
    if (Number(fps.value) !== P.fps) { P.fps = Number(fps.value); changed(); }
    const made = await attempt(async () => sendOrder(await orderOf(P, name.value.trim() || "Video dựng", Number(size.value), (src) => player.image(src))));
    if (!made) { e.target.disabled = false; return; }
    box.close(); exporting = made.id; watchExport();
  }, "primary")));
}
/** Theo dõi bản đang xuất, kể cả khi vừa mở lại trang. */
async function watchExport() {
  clearTimeout(pollTimer);
  const list = await api("/api/edits/exports").catch(() => null);
  if (!ui) return;
  const row = list?.find((r) => r.id === exporting) || list?.find((r) => r.status === "running");
  if (row?.status === "running") {
    exporting = row.id;
    const fill = el("i"); fill.style.width = `${row.progress}%`;
    ui.job.replaceChildren(`Đang xuất ${row.progress}%`, el("span", { className: "bar" }, fill), button("Huỷ", () => attempt(() => api(`/api/edits/exports/${row.id}/cancel`, { method: "POST" }), "Đã huỷ."), "text"));
  } else {
    ui.job.replaceChildren();
    if (row && exporting) { exporting = null; if (row.status === "completed") showExports(); else if (row.status === "failed") toast(row.error || "Không xuất được.", true); }
    return;
  }
  pollTimer = setTimeout(watchExport, 900);
}
async function showExports() {
  const list = await attempt(() => api("/api/edits/exports"));
  if (!list || !ui) return;
  player.pause();
  const mark = { completed: "", running: "đang xuất", failed: "lỗi", cancelled: "đã huỷ" };
  openDialog("Bản đã xuất", list === true || !list.length ? el("p", {}, "Chưa có bản nào. Bấm Xuất video khi dựng xong.") : el("ul", { className: "picks" }, list.map((r) => el("li", { className: "ed-made" }, r.status === "completed" ? el("video", { src: `/api/edits/exports/${r.id}/file`, controls: true, preload: "metadata", playsInline: true }) : "", el("div", {}, el("b", {}, r.name), el("p", { className: "hint" }, [clock(r.seconds), `${r.width}×${r.height}`, r.size ? `${(r.size / 1048576).toFixed(1)} MB` : null, when(r.created_at), mark[r.status]].filter(Boolean).join(" · ")), r.error ? el("p", { className: "error" }, r.error) : "",
    el("div", { className: "tools" }, r.status === "completed" ? el("a", { className: "text", href: `/api/edits/exports/${r.id}/file?download=true` }, "Tải MP4") : null, r.status === "running" ? null : button("Xoá", async () => { if (await confirmBox("Xoá bản này?", `"${r.name}" sẽ mất. Dự án vẫn còn nên xuất lại được.`, "Xoá", true)) await attempt(() => api(`/api/edits/exports/${r.id}`, { method: "DELETE" }), "Đã xoá."); showExports(); }, "text")))))));
}
