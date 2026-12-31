// Quy trình (chỉ trang của chủ): bảng kéo thả, nối dây giữa các khối, đầu ra là video.
// Khối "Tạo video" gửi từng video một, sau khi chủ xem giá và đồng ý. Không có nút chạy trả tiền cả bảng.
import { api, attempt, button, confirmBox, el, field, icon, isActive, lastFrame, openDialog, progress, provider, reason, select, selectable, state, statusTag, toast, usable, vnd, when } from "./ui.js";
import { argo, confirmPaid, refresh as refreshArgo } from "./argolink.js";
import * as apimax from "./apimax.js";

const KEY = "studio-flow";
const BEFORE = "studio-flow-before";  // các bảng bị thay, để lấy lại được
const TYPES = {
  character: { name: "Nhân vật", out: "ảnh", make: () => ({ file: null, title: "", text: "" }) },
  image: { name: "Ảnh khác", out: "ảnh", make: () => ({ file: null, text: "" }) },
  clip: { name: "Video mẫu", out: "video mẫu", make: () => ({ file: null }) },
  text: { name: "Bối cảnh", out: "bối cảnh", make: () => ({ file: null, text: "" }) },
  video: { name: "Tạo video", out: "video", takes: ["character", "image", "clip", "text", "video"], make: () => ({ text: "", provider: state.settings.provider, duration: 8, ratio: "9:16", audio: true, job: null }) },
  join: { name: "Ghép video", takes: ["video"], make: () => ({}) },
};
const node = (type, x, y, more = {}) => ({ id: crypto.randomUUID(), type, x, y, ...TYPES[type].make(), ...more });

let graph = null;  // { nodes, wires: [{from, to}], view: {x, y, z} }
const keep = () => { try { localStorage.setItem(KEY, JSON.stringify(graph)); } catch { /* chỉ mất bản lưu */ } };
const find = (id) => graph.nodes.find((n) => n.id === id);
const inputs = (n) => graph.wires.filter((w) => w.to === n.id).map((w) => find(w.from));
const videos = () => graph.nodes.filter((n) => n.type === "video");

let ui = null, busy = null, armed = null;
const jobs = new Map(), boxes = new Map(), errors = new Map();
const jobOf = (n) => n.job ? jobs.get(n.job) : null;

/** Bảng mẫu: một nhân vật và một bối cảnh đi vào hai cảnh, cảnh 2 nối cảnh 1, rồi ghép. */
function sample() {
  const who = node("character", 40, 40), where = node("text", 40, 580), one = node("video", 420, 40), two = node("video", 800, 200), end = node("join", 1180, 40);
  const wire = (a, b) => ({ from: a.id, to: b.id });
  return { nodes: [who, where, one, two, end], wires: [wire(who, one), wire(where, one), wire(who, two), wire(where, two), wire(one, two), wire(one, end), wire(two, end)], view: { x: 0, y: 0, z: .8 } };
}
function restore() {
  try {
    const saved = JSON.parse(localStorage.getItem(KEY));
    const nodes = saved.nodes.filter((n) => TYPES[n.type] && Number.isFinite(n.x) && Number.isFinite(n.y)), has = (id) => nodes.some((n) => n.id === id);
    return { nodes, wires: saved.wires.filter((w) => has(w.from) && has(w.to)), view: saved.view };
  } catch { return sample(); }
}

export async function open(main) {
  graph ||= restore();
  boxes.clear();
  const wires = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  wires.setAttribute("class", "fl-wires");
  const world = el("div", { className: "fl-world" }), board = el("div", { className: "fl-board" }, world);
  world.append(wires);
  const mine = ui = { board, world, wires, sizes: new ResizeObserver(() => drawWires()) };
  const add = (type) => button(`+ ${TYPES[type].name}`, () => {
    const { x, y, z } = graph.view, n = node(type, Math.round((board.clientWidth / 2 - x) / z - 150), Math.round((board.clientHeight / 2 - y) / z - 120));
    graph.nodes.push(n); keep(); mount(n);
  });
  main.append(el("h1", { className: "sr" }, "Quy trình"),
    el("div", { className: "fl-bar" }, Object.keys(TYPES).map(add), el("span", { className: "fl-gap" }), button("−", () => zoom(1 / 1.2), "ghost", { "aria-label": "Thu nhỏ" }), button("+", () => zoom(1.2), "ghost", { "aria-label": "Phóng to" }), button("Vừa màn hình", fit),
      button("Mẫu của tôi", showFlows), button("Lưu thành mẫu", saveFlow, "primary")),
    el("p", { className: "hint" }, "Kéo chấm bên phải khối này thả vào khối kia để nối. Bấm vào dây để gỡ. Kéo nền để di chuyển, lăn chuột để phóng to."), board);
  board.addEventListener("pointerdown", pan);
  board.addEventListener("wheel", (e) => { if (e.target.closest("textarea, select")) return; e.preventDefault(); zoom(e.deltaY < 0 ? 1.1 : 1 / 1.1, e); }, { passive: false });
  drawAll();
  await load(true);
  if (ui !== mine) return;
  videos().forEach(drawResult);
  for (const [id, refresh] of [["argolink", refreshArgo], ["apimax", apimax.refresh]]) if (provider(id).status !== "not_configured") await attempt(() => refresh());
  if (ui === mine) videos().forEach(drawResult);
}
export function leave() { ui?.sizes.disconnect(); ui = null; armed = null; }
export async function update() {
  if (!ui || !videos().some((n) => n.job && (!jobOf(n) || isActive(jobOf(n))))) return;
  await load(false);
  if (ui) { videos().forEach(drawResult); drawJoins(); }
}
async function load(all) {
  await Promise.all(videos().filter((n) => n.job && (all || !jobOf(n) || isActive(jobOf(n)))).map(async (n) => {
    const job = await api(`/api/jobs/${n.job}`).catch(() => null);
    if (job?.deleted_at) { n.job = null; keep(); } else if (job) jobs.set(job.id, job);
  }));
  if (ui) drawJoins();
}

// --- Mẫu quy trình -----------------------------------------------------------------------------------

const stash = () => { try { return JSON.parse(localStorage.getItem(BEFORE)) || []; } catch { return []; } };
/** Đổi sang bảng khác. Bảng đang làm được cất lại trước, kể cả video đã tạo; không cất được thì không đổi. */
function replace(next) {
  if (graph.nodes.length) {
    const now = JSON.stringify(graph), old = stash().filter((s) => JSON.stringify(s.graph) !== now);
    try { localStorage.setItem(BEFORE, JSON.stringify([{ at: Date.now() / 1000, graph }, ...old].slice(0, 10))); }
    catch { toast("Trình duyệt hết chỗ nên chưa cất được bảng đang làm. Hãy bấm Lưu thành mẫu trước.", true); return; }
  }
  graph = next;
  errors.clear();
  keep(); drawAll(); fit();
  load(true).then(() => { if (ui) videos().forEach(drawResult); });
}
/** Mẫu giữ mọi thứ trừ video đã tạo, để mở ra là tạo video mới. */
const bare = () => ({ ...graph, nodes: graph.nodes.map(({ request, dragged, ...n }) => n.type === "video" ? { ...n, job: null } : n) });
const scenes = (n) => `${n} cảnh`;
function askName(title, value) {
  return new Promise((resolve) => {
    let name = null;
    const input = el("input", { type: "text", value, maxLength: 80, placeholder: "Ví dụ: Lan, quán cà phê 2 cảnh" });
    const box = openDialog(title, el("form", { className: "form", onsubmit: (e) => { e.preventDefault(); if (!input.value.trim()) { input.focus(); return; } name = input.value.trim(); box.close(); } },
      field("Tên mẫu", input), el("div", { className: "actions end" }, button("Thôi", () => box.close()), el("button", { type: "submit", className: "primary" }, "Lưu"))));
    box.addEventListener("close", () => resolve(name), { once: true });
    input.select();
  });
}
async function saveFlow() {
  if (!graph.nodes.length) { toast("Bảng đang trống.", true); return; }
  const name = await askName("Lưu thành mẫu", "");
  if (name) await attempt(() => api("/api/flows", { json: { name, graph: bare() } }), "Đã lưu mẫu. Bảng đang làm giữ nguyên.");
}
async function showFlows() {
  if (busy) { toast("Đang gửi một video. Chờ gửi xong rồi mở mẫu nhé.", true); return; }
  const saved = await attempt(() => api("/api/flows"));
  if (!saved || !ui) return;
  let box = null;
  const row = (name, note, ...actions) => el("li", { className: "fl-saved" }, el("div", {}, el("b", {}, name), el("p", { className: "hint" }, note)), el("div", { className: "tools" }, actions));
  const use = (next) => { box.close(); replace(next); toast("Đã mở. Bảng trước đó nằm trong Mẫu của tôi."); };
  const change = (f, json, done) => attempt(() => api(`/api/flows/${f.id}`, { method: "PUT", json }), done);
  box = openDialog("Mẫu của tôi", el("p", { className: "hint" }, "Mở mẫu không tạo video. Bảng đang làm được cất lại bên dưới."),
    el("ul", { className: "picks" }, saved.map((f) => row(f.name, `${scenes(f.scenes)}, lưu ${when(f.updated_at)}`,
      button("Mở", async () => { const full = await attempt(() => api(`/api/flows/${f.id}`)); if (full && ui) use(full.graph); }, "text"),
      button("Lưu đè", async () => { if (await confirmBox("Lưu đè mẫu này?", `Nội dung mẫu "${f.name}" sẽ được thay bằng bảng đang mở.`, "Lưu đè", true)) await change(f, { graph: bare() }, "Đã lưu đè."); showFlows(); }, "text"),
      button("Đổi tên", async () => { const name = await askName("Đổi tên mẫu", f.name); if (name) await change(f, { name }, "Đã đổi tên."); showFlows(); }, "text"),
      button("Xoá", async () => { if (await confirmBox("Xoá mẫu này?", `Mẫu "${f.name}" sẽ mất. Video đã tạo và bảng đang mở không bị ảnh hưởng.`, "Xoá", true)) await attempt(() => api(`/api/flows/${f.id}`, { method: "DELETE" }), "Đã xoá mẫu."); showFlows(); }, "text"))),
      row("Ví dụ có sẵn", "2 cảnh, một nhân vật, ghép lại", button("Mở", () => use(sample()), "text"))),
    ...(stash().length ? [el("h3", {}, "Bảng đã làm trước đó"), el("p", { className: "hint" }, "10 bảng gần nhất, còn cả video. Chỉ có trong trình duyệt này."),
      el("ul", { className: "picks" }, stash().map((s) => row(scenes(s.graph.nodes.filter((n) => n.type === "video").length), `cất ${when(s.at)}`, button("Mở lại", () => use(s.graph), "text"))))] : []));
}

// --- Bảng: kéo, phóng, nối dây ----------------------------------------------------------------------

function place() {
  const { x, y, z } = graph.view;
  ui.world.style.transform = `translate(${x}px, ${y}px) scale(${z})`;
  ui.board.style.backgroundPosition = `${x}px ${y}px`;
  ui.board.style.backgroundSize = `${24 * z}px ${24 * z}px`;
}
function zoom(by, at) {
  const v = graph.view, r = ui.board.getBoundingClientRect(), z = Math.min(1.6, Math.max(.25, v.z * by));
  const px = at ? at.clientX - r.left : r.width / 2, py = at ? at.clientY - r.top : r.height / 2;
  v.x = px - (px - v.x) * z / v.z; v.y = py - (py - v.y) * z / v.z; v.z = z;
  place(); keep();
}
function fit() {
  if (!graph.nodes.length) return;
  const all = graph.nodes.map((n) => ({ ...n, w: boxes.get(n.id).offsetWidth, h: boxes.get(n.id).offsetHeight }));
  const left = Math.min(...all.map((n) => n.x)), top = Math.min(...all.map((n) => n.y)), w = Math.max(...all.map((n) => n.x + n.w)) - left, h = Math.max(...all.map((n) => n.y + n.h)) - top;
  const z = Math.min(1, Math.max(.25, Math.min((ui.board.clientWidth - 48) / w, (ui.board.clientHeight - 48) / h)));
  graph.view = { x: 24 - left * z, y: 24 - top * z, z };
  place(); keep();
}
/** Theo con trỏ tới khi thả. */
function drag(e, move, end) {
  const target = e.currentTarget;
  target.setPointerCapture(e.pointerId);
  const stop = (up) => { target.removeEventListener("pointermove", move); target.removeEventListener("pointerup", stop); target.removeEventListener("pointercancel", stop); end?.(up); };
  target.addEventListener("pointermove", move);
  target.addEventListener("pointerup", stop);
  target.addEventListener("pointercancel", stop);
}
function pan(e) {
  if (e.button || !(e.target === ui.board || e.target === ui.world || e.target === ui.wires)) return;
  arm(null);
  const { x, y } = graph.view;
  drag(e, (m) => { graph.view.x = x + m.clientX - e.clientX; graph.view.y = y + m.clientY - e.clientY; place(); }, keep);
}
function moveNode(e, n) {
  if (e.button || e.target.closest("button")) return;
  const { x, y } = n, box = boxes.get(n.id);
  ui.world.append(box);  // khối đang kéo nằm trên cùng
  drag(e, (m) => { n.x = Math.round(x + (m.clientX - e.clientX) / graph.view.z); n.y = Math.round(y + (m.clientY - e.clientY) / graph.view.z); box.style.left = `${n.x}px`; box.style.top = `${n.y}px`; drawWires(); }, keep);
}
function startWire(e, n) {
  if (e.button) return;
  const r = ui.board.getBoundingClientRect();
  let moved = false;
  drag(e, (m) => {
    moved ||= Math.hypot(m.clientX - e.clientX, m.clientY - e.clientY) > 5;
    if (moved) drawWires({ from: n, x: (m.clientX - r.left - graph.view.x) / graph.view.z, y: (m.clientY - r.top - graph.view.y) / graph.view.z });
  }, (up) => {
    if (!moved) return;
    n.dragged = true;  // cú bấm đi kèm lần kéo này không tính là bấm chọn
    setTimeout(() => { delete n.dragged; });
    const id = document.elementFromPoint(up.clientX, up.clientY)?.closest(".fl-node")?.dataset.id;
    if (id) connect(n, find(id)); else drawWires();
  });
}
/** Cách nối không cần kéo: bấm chấm ra, rồi bấm chấm vào. */
function arm(n) {
  armed = n;
  for (const [id, box] of boxes) box.classList.toggle("armed", id === n?.id);
}
const leads = (from, to) => from === to || graph.wires.some((w) => w.from === from && leads(w.to, to));
function connect(from, to) {
  arm(null);
  if (from !== to) {
    if (!TYPES[to.type].takes?.includes(from.type)) toast(`Không nối được "${TYPES[from.type].name}" vào "${TYPES[to.type].name}".`, true);
    else if (leads(to.id, from.id)) toast("Nối như vậy sẽ thành vòng lặp.", true);
    else if (!graph.wires.some((w) => w.from === from.id && w.to === to.id)) { graph.wires.push({ from: from.id, to: to.id }); keep(); }
  }
  drawWires(); drawJoins();
}
function port(n, side) {
  const box = boxes.get(n.id), dot = box.querySelector(`.fl-port.${side}`);
  return [n.x + (side === "out" ? box.offsetWidth : 0), n.y + dot.offsetTop + dot.offsetHeight / 2];
}
function drawWires(loose) {
  if (!ui) return;
  const curve = ([x1, y1], [x2, y2]) => { const bend = Math.max(50, Math.abs(x2 - x1) / 2); return `M${x1} ${y1}C${x1 + bend} ${y1} ${x2 - bend} ${y2} ${x2} ${y2}`; };
  const path = (d, className) => { const p = document.createElementNS("http://www.w3.org/2000/svg", "path"); p.setAttribute("d", d); p.setAttribute("class", className); return p; };
  const parts = graph.wires.flatMap((w) => {
    const from = find(w.from), d = curve(port(from, "out"), port(find(w.to), "in")), hit = path(d, "fl-hit");
    hit.addEventListener("click", () => { graph.wires = graph.wires.filter((x) => x !== w); keep(); drawWires(); drawJoins(); });
    return [hit, path(d, `fl-wire t-${from.type}`)];
  });
  if (loose) parts.push(path(curve(port(loose.from, "out"), [loose.x, loose.y]), `fl-wire t-${loose.from.type}`));
  ui.wires.replaceChildren(...parts);
}

// --- Khối -------------------------------------------------------------------------------------------

function drawAll() {
  ui.sizes.disconnect();
  for (const box of boxes.values()) box.remove();
  boxes.clear();
  graph.nodes.forEach(mount);
  place();
}
function mount(n) {
  const type = TYPES[n.type], old = boxes.get(n.id);
  const box = el("section", { className: `fl-node t-${n.type}`, "aria-label": type.name },
    el("header", { onpointerdown: (e) => moveNode(e, n) }, el("b", {}, n.type === "video" ? `Cảnh ${videos().indexOf(n) + 1}` : type.name), button(icon("close"), () => remove(n), "icon-button", { "aria-label": `Xoá khối ${type.name}` })),
    el("div", { className: "fl-body" }, BODY[n.type](n)),
    type.takes ? el("button", { type: "button", className: "fl-port in", "aria-label": "Đầu vào", title: "Thả dây vào đây", onclick: () => { if (armed) connect(armed, n); } }) : null,
    type.out ? el("button", { type: "button", className: "fl-port out", "aria-label": `Đầu ra: ${type.out}`, title: `Ra ${type.out}. Kéo tới khối cần nối`, onpointerdown: (e) => startWire(e, n), onclick: () => { if (!n.dragged) arm(armed === n ? null : n); } }) : null);
  box.dataset.id = n.id;
  box.style.left = `${n.x}px`;
  box.style.top = `${n.y}px`;
  if (old) { ui.sizes.unobserve(old); old.replaceWith(box); } else ui.world.append(box);
  boxes.set(n.id, box);
  ui.sizes.observe(box);
  if (n.type === "video") drawResult(n);
  if (n.type === "join") drawJoin(n);
  if (boxes.size === graph.nodes.length) drawWires();
}
async function remove(n) {
  if ((n.file || n.text || n.job) && !await confirmBox("Xoá khối này?", n.job ? "Video đã tạo vẫn còn trong Thư viện." : "Nội dung trong khối sẽ mất.", "Xoá", true)) return;
  if (!ui) return;
  graph.nodes = graph.nodes.filter((x) => x !== n);
  graph.wires = graph.wires.filter((w) => w.from !== n.id && w.to !== n.id);
  keep(); drawAll();
}

const area = (n, rows, placeholder) => { const t = el("textarea", { rows, value: n.text, placeholder, maxLength: 5000 }); t.oninput = () => { n.text = t.value; keep(); }; return t; };
function filePick(n, accept, label) {
  const input = el("input", { type: "file", accept, hidden: true });
  input.onchange = async () => {
    const file = input.files[0];
    if (!file) return;
    toast(`Đang tải lên ${file.name}…`);
    const saved = await attempt(() => api("/api/uploads?reference=true", { method: "POST", body: file }), "Đã tải lên.");
    if (!saved) return;
    if (saved.type !== (n.type === "clip" ? "video" : "image")) { toast("File không đúng loại của khối này.", true); return; }
    n.file = { name: saved.name, label: file.name };
    keep();
    if (ui && find(n.id)) mount(n);
  };
  const src = n.file && `/media/uploads/${n.file.name}`;
  return [input, n.file && n.type === "clip" ? el("video", { src, controls: true, preload: "metadata", playsInline: true }) : null,
    el("button", { type: "button", className: "drop", onclick: () => input.click() }, n.file && n.type !== "clip" ? el("img", { src, alt: n.file.label }) : el("b", {}, n.file ? "Đổi file" : label), n.file ? el("span", { className: "clip" }, n.file.label) : null)];
}
const BODY = {
  character: (n) => { const name = el("input", { type: "text", value: n.title, maxLength: 40, placeholder: "Tên, ví dụ: Lan", "aria-label": "Tên nhân vật" }); name.oninput = () => { n.title = name.value; keep(); };
    return [filePick(n, "image/png,image/jpeg", "Chọn ảnh nhân vật 6 góc"), name, area(n, 3, "Đặc điểm phải giữ: tóc nâu dài buộc thấp, áo sơ mi trắng, quần jean xanh…")]; },
  image: (n) => [filePick(n, "image/png,image/jpeg", "Chọn ảnh"), area(n, 2, "Ảnh này là gì? Ví dụ: thỏi son cô ấy cầm trên tay")],
  clip: (n) => [filePick(n, "video/mp4,video/quicktime", "Chọn video mẫu"), el("p", { className: "hint" }, "Video tạo ra làm theo động tác và góc máy của file này.")],
  text: (n) => [filePick(n, "image/png,image/jpeg", "Thêm ảnh bối cảnh (không bắt buộc)"), n.file ? button("Bỏ ảnh", () => { n.file = null; keep(); mount(n); }, "text") : null, area(n, 5, "Bối cảnh, ánh sáng, phong cách dùng chung. Ví dụ: quán cà phê sáng, nắng dịu, quay bằng điện thoại thật.")],
  video: (n) => {
    const p = engine(n);
    if (!p) return el("p", { className: "notice" }, "Chưa có model nào sẵn sàng. Mở Cài đặt để nhập key và bật.");
    const ratios = p.ratios.filter((r) => r !== "adaptive");
    if (!ratios.includes(n.ratio)) n.ratio = ratios[0];
    if (!p.durations.includes(n.duration)) n.duration = p.durations.reduce((a, b) => Math.abs(b - n.duration) < Math.abs(a - n.duration) ? b : a);
    const sound = el("input", { type: "checkbox", checked: n.audio, onchange: () => { n.audio = sound.checked; keep(); } });
    return [area(n, 4, "Hành động trong cảnh này. Ví dụ: cô ấy ngồi xuống cạnh cửa sổ, cầm ly cà phê lên và mỉm cười."),
      field("Model", select(engines().map((x) => [x.id, x.name]), p.id, (v) => { n.provider = v; keep(); mount(n); })),
      el("div", { className: "fl-pair" }, field("Số giây", select(p.durations.map((d) => [d, `${d} giây`]), n.duration, (v) => { n.duration = Number(v); keep(); drawResult(n); })), field("Khung hình", select(ratios.map((r) => [r, r]), n.ratio, (v) => { n.ratio = v; keep(); }))),
      p.capabilities.audio ? el("label", { className: "check" }, sound, el("span", {}, "Có tiếng")) : null, el("div", { className: "fl-result" })];
  },
  join: () => el("div", { className: "fl-result" }),
};

// --- Tạo video ----------------------------------------------------------------------------------------

const engines = () => selectable().filter(usable);
const engine = (n) => engines().find((p) => p.id === n.provider) || engines()[0];
const rate = (p) => p.kind !== "cloud" ? 0 : p.id === "apimax" ? p.usd_per_second : argo?.price.usd_per_second;

function drawResult(n) {
  const slot = boxes.get(n.id)?.querySelector(".fl-result"), p = engine(n);
  if (!slot || !p) return;
  const job = jobOf(n), each = rate(p), error = errors.get(n.id) || "";
  // Chỉ vẽ lại khi có gì đổi, để video đang xem không bị ngắt.
  const mark = JSON.stringify([job?.id, job?.status, job?.progress, job?.stage, busy, n.duration, each, error]);
  if (slot.dataset.mark === mark) return;
  slot.dataset.mark = mark;
  const price = each === 0 ? ", 0₫" : each ? `, khoảng ${vnd(each * n.duration)}` : "";
  const film = job?.video_url && slot.querySelector("video")?.dataset.job === job.id ? slot.querySelector("video") : job?.video_url ? el("video", { src: job.video_url, controls: true, preload: "metadata", playsInline: true }) : null;
  if (film) film.dataset.job = job.id;
  const make = button(busy === n.id ? "Đang chuẩn bị…" : `${job ? "Tạo lại" : "Tạo video"}${price}`, () => create(n), job?.video_url ? "ghost" : "primary", { disabled: !!busy || !!job && isActive(job) });
  const parts = [job && !film ? statusTag(job.status) : null, job?.status === "processing" ? progress(job) : null, job?.status === "failed" ? reason(job) : null, error ? el("p", { className: "error", role: "alert" }, error) : null, make].filter(Boolean);
  if (film && film.parentNode === slot) { while (slot.lastChild !== film) slot.lastChild.remove(); while (slot.firstChild !== film) slot.firstChild.remove(); slot.append(...parts); }
  else slot.replaceChildren(...[film, ...parts].filter(Boolean));
}

/** Gom mọi thứ nối vào khối thành một yêu cầu. Chưa gọi máy chủ. */
function plan(n, p) {
  const from = inputs(n), images = [], clips = [], lines = [], traits = [], modes = p.capabilities.modes, before = [];
  if (!n.text.trim()) throw new Error("Viết hành động cho cảnh này trước.");
  for (const x of from) {
    if (["character", "image", "clip"].includes(x.type) && !x.file) throw new Error(`Khối "${TYPES[x.type].name}" đang nối vào chưa có file.`);
    if (x.type === "character") {
      images.push(x.file.name);
      lines.push(`@image${images.length} là ảnh tham chiếu của nhân vật${x.title.trim() ? ` "${x.title.trim()}"` : ""}; mọi góc trong ảnh đều là cùng một người. Giữ đúng khuôn mặt, tóc, dáng người và trang phục này trong suốt video.`);
      if (x.text.trim()) traits.push(`Đặc điểm phải giữ${x.title.trim() ? ` của ${x.title.trim()}` : ""}: ${x.text.trim()}`);
    } else if (x.type === "image") {
      images.push(x.file.name);
      lines.push(`@image${images.length} là ${x.text.trim() || "ảnh tham chiếu"}. Giữ đúng hình dáng và màu sắc.`);
    } else if (x.type === "clip") {
      clips.push(x.file.name);
      lines.push(`@video${clips.length} là video mẫu: làm theo động tác, góc máy và nhịp của video này, không lấy khuôn mặt hay trang phục của người trong đó.`);
    } else if (x.type === "text") {
      if (x.file) {
        images.push(x.file.name);
        lines.push(`@image${images.length} là ảnh bối cảnh: giữ đúng địa điểm, cách bày trí và ánh sáng. Không lấy người có trong ảnh này.`);
      }
      if (x.text.trim()) traits.push(`Bối cảnh và phong cách: ${x.text.trim()}`);
    } else {
      if (!jobOf(x)?.video_url) throw new Error(`Cảnh ${videos().indexOf(x) + 1} nối vào đây chưa xong.`);
      before.push(jobOf(x));
      images.push(null);  // khung hình cuối, lấy sau
      lines.push(`@image${images.length} là khung hình cuối của cảnh trước: bắt đầu tiếp từ đó, giữ bối cảnh, ánh sáng và vị trí.`);
    }
  }
  if (before.length > 1) throw new Error("Chỉ nối được một cảnh trước vào mỗi cảnh.");
  let mode = !images.length && !clips.length ? "text_to_video" : images.length === 1 && before.length && !clips.length ? "image_to_video" : "reference_to_video";
  if (!modes.includes(mode)) mode = images.length === 1 && !clips.length && modes.includes("image_to_video") ? "image_to_video" : null;
  if (!mode) throw new Error(`${p.name} không nhận kiểu nối này. Hãy chọn model khác hoặc gỡ bớt dây.`);
  // Tạo từ một ảnh thì ảnh đó là khung hình đầu, không cần gọi tên từng ảnh.
  return { mode, images, clips, before: before[0], prompt: [...(mode === "reference_to_video" ? lines : []), ...traits, traits.length || lines.length ? `Hành động: ${n.text.trim()}` : n.text.trim()].join("\n") };
}

async function create(n) {
  const p = engine(n), paid = p.kind === "cloud";
  errors.delete(n.id);
  busy = n.id;
  videos().forEach(drawResult);
  try {
    const { mode, images, clips, before, prompt } = plan(n, p);
    if (prompt.length > state.config.max_prompt_chars) throw new Error(`Các phần chữ cộng lại dài hơn ${state.config.max_prompt_chars.toLocaleString("vi-VN")} ký tự.`);
    if (before) images[images.indexOf(null)] = (await api("/api/uploads?reference=true", { method: "POST", body: await lastFrame(before.video_url) })).name;
    let cost = null;
    if (paid) {
      const { warnings } = await api("/api/content-check", { json: { prompt } });
      if (images.length || clips.length) warnings.push("Máy không kiểm tra được ảnh và file bạn tải lên. Chỉ tiếp tục nếu không có nội dung bị cấm và bạn có quyền dùng chúng.");
      cost = await (p.id === "apimax" ? apimax.confirmPaid : confirmPaid)(n.duration, `Cảnh ${videos().indexOf(n) + 1}, ${p.name}, ${n.duration} giây, ${n.ratio}, ${images.length} ảnh, ${clips.length} video mẫu`, warnings);
      if (cost === null) return;
    }
    // Giữ mã chống trùng tới khi máy chủ trả lời: bấm lại sau khi đứt mạng không tạo thêm video thứ hai.
    n.request ||= crypto.randomUUID();
    keep();
    const job = await api("/api/jobs", { json: { request_id: n.request, mode, prompt, ratio: n.ratio, duration: n.duration, provider: p.id, images, ref_videos: clips, ...(p.capabilities.audio ? { audio: n.audio } : {}), ...(paid ? { confirmed_cost_usd: cost } : {}) } });
    delete n.request;
    n.job = job.id;
    jobs.set(job.id, job);
    keep();
    document.dispatchEvent(new Event("jobs-changed"));
  } catch (e) { errors.set(n.id, e.message); } finally {
    busy = null;
    if (ui) { videos().forEach(drawResult); drawJoins(); }
  }
}

// --- Ghép ---------------------------------------------------------------------------------------------

const drawJoins = () => graph.nodes.filter((n) => n.type === "join").forEach(drawJoin);
function drawJoin(n) {
  const slot = boxes.get(n.id)?.querySelector(".fl-result");
  if (!slot) return;
  const parts = inputs(n), ready = parts.filter((x) => jobOf(x)?.video_url), all = parts.length > 1 && ready.length === parts.length;
  const mark = JSON.stringify(parts.map((x) => [x.id, x.job, !!jobOf(x)?.video_url]));
  if (slot.dataset.mark === mark) return;
  slot.dataset.mark = mark;
  const problem = el("p", { className: "error", role: "alert", hidden: true }), film = el("div");
  const go = button("Ghép thành một video", async () => {
    go.disabled = true;
    problem.hidden = true;
    try {
      const r = await fetch("/api/library/join", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ ids: parts.map((x) => x.job) }) });
      if (!r.ok) { const { detail } = await r.json().catch(() => ({})); throw new Error(typeof detail === "string" ? detail : `Lỗi ${r.status}`); }
      const src = URL.createObjectURL(await r.blob());
      film.replaceChildren(el("video", { src, controls: true, playsInline: true }), el("a", { className: "ghost", href: src, download: `quy-trinh-${parts.length}-canh.mp4` }, "Tải MP4"));
    } catch (e) { problem.textContent = e.message; problem.hidden = false; }
    go.disabled = false;
  }, "primary", { disabled: !all });
  slot.replaceChildren(parts.length ? el("ol", { className: "fl-order" }, parts.map((x, i) => el("li", {}, `${i + 1}. Cảnh ${videos().indexOf(x) + 1}: ${jobOf(x)?.video_url ? "xong" : "chưa xong"}`))) : el("p", { className: "hint" }, "Nối các cảnh vào đây theo thứ tự muốn ghép."),
    el("p", { className: "hint" }, "Ghép không mất tiền. Cảnh nối vào trước đứng trước."), go, problem, film);
}
