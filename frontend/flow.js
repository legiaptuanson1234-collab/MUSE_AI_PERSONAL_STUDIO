// Quy trình (chỉ trang của chủ): bảng kéo thả, nối dây giữa các khối, đầu ra là video.
// Bấm ở từng khối thì hỏi giá từng video. Nút "Chạy" gửi nhiều cảnh sau khi chủ chọn cảnh và đồng ý tổng tiền.
// Mở trang không bao giờ tự chạy tiếp: tải lại trang thì các cảnh chưa gửi dừng ở đó, chưa mất tiền.
import { api, attempt, button, confirmBox, el, field, icon, isActive, lastFrame, openDialog, progress, provider, reason, select, selectable, state, statusTag, toast, usable, usd, vnd, when } from "./ui.js";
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
let run = null;  // lượt chạy nhiều cảnh: { orders: [{n, order, cost, prev, state}] }
const jobs = new Map(), boxes = new Map(), errors = new Map();
const jobOf = (n) => n.job ? jobs.get(n.job) : null;
const label = (n) => `Cảnh ${videos().indexOf(n) + 1}`;
const live = (o) => o.state === "wait" || o.state === "sent";
/** Cảnh nối sau một cảnh đã được tạo lại (hoặc mới nối vào) thì video đang có là bản cũ, không còn khớp. */
function stale(n) {
  const prev = inputs(n).find((x) => x.type === "video"), job = jobOf(n);
  if (!prev?.job || !job?.video_url) return false;
  return stale(prev) || (n.after === undefined ? jobOf(prev)?.created_at > job.created_at : n.after !== prev.job);
}
const waits = (n) => run?.orders.find((o) => o.n === n && o.state === "wait");
/** Đã đồng ý trả tiền nhưng trang bị tải lại trước khi gửi. Không tự gửi: chủ bấm "Chạy tiếp". */
const lost = (n) => !!n.pending && !waits(n);
const unsent = () => run?.orders.filter((o) => o.state === "wait").length || 0;
window.addEventListener("beforeunload", (e) => { if (unsent()) e.preventDefault(); });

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
  const mine = ui = { board, world, wires, run: el("span", { className: "fl-run", role: "status" }), links: new Map(), loose: null, sizes: new ResizeObserver(() => drawWires()) };
  const add = (type) => button(`+ ${TYPES[type].name}`, () => {
    const { x, y, z } = graph.view, n = node(type, Math.round((board.clientWidth / 2 - x) / z - 150), Math.round((board.clientHeight / 2 - y) / z - 120));
    graph.nodes.push(n); keep(); mount(n);
  });
  main.append(el("h1", { className: "sr" }, "Quy trình"),
    el("div", { className: "fl-bar" }, Object.keys(TYPES).map(add), el("span", { className: "fl-gap" }), button("−", () => zoom(1 / 1.2), "ghost", { "aria-label": "Thu nhỏ" }), button("+", () => zoom(1.2), "ghost", { "aria-label": "Phóng to" }), button("Vừa màn hình", fit),
      button("Mẫu của tôi", showFlows), button("Lưu thành mẫu", saveFlow), mine.run),
    el("p", { className: "hint" }, "Kéo chấm bên phải khối này thả vào khối kia để nối. Bấm vào dây để gỡ. Kéo nền để di chuyển, lăn chuột để phóng to."), board);
  board.addEventListener("pointerdown", pan);
  board.addEventListener("wheel", (e) => { if (e.target.closest("textarea, select")) return; e.preventDefault(); zoom(e.deltaY < 0 ? 1.1 : 1 / 1.1, e); }, { passive: false });
  drawAll();
  drawRun();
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
const bare = () => ({ ...graph, nodes: graph.nodes.map(({ request, dragged, after, pending, ...n }) => n.type === "video" ? { ...n, job: null } : n) });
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
  if (busy || unsent()) { toast("Còn cảnh đang chờ gửi. Chờ gửi xong, hoặc bấm Dừng, rồi mở mẫu nhé.", true); return; }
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
    if (!moved && Math.hypot(m.clientX - e.clientX, m.clientY - e.clientY) > 5) { moved = true; invite(n); }
    if (moved) drawWires({ from: n, x: (m.clientX - r.left - graph.view.x) / graph.view.z, y: (m.clientY - r.top - graph.view.y) / graph.view.z });
  }, (up) => {
    if (!moved) return;
    invite(null);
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
  invite(n);
}
/** Sáng chấm vào của những khối nhận được dây đang cầm. */
function invite(n) {
  for (const x of graph.nodes) boxes.get(x.id)?.classList.toggle("welcome", !!n && x !== n && !!TYPES[x.type].takes?.includes(n.type) && !leads(x.id, n.id));
}
const leads = (from, to) => from === to || graph.wires.some((w) => w.from === from && leads(w.to, to));
function connect(from, to) {
  arm(null);
  if (from !== to) {
    if (!TYPES[to.type].takes?.includes(from.type)) toast(`Không nối được "${TYPES[from.type].name}" vào "${TYPES[to.type].name}".`, true);
    else if (leads(to.id, from.id)) toast("Nối như vậy sẽ thành vòng lặp.", true);
    else if (!graph.wires.some((w) => w.from === from.id && w.to === to.id)) { graph.wires.push({ from: from.id, to: to.id }); keep(); }
  }
  drawWires(); drawJoins(); videos().forEach(drawResult);
}
function port(n, side) {
  const box = boxes.get(n.id), dot = box.querySelector(`.fl-port.${side}`);
  return [n.x + (side === "out" ? box.offsetWidth : 0), n.y + dot.offsetTop + dot.offsetHeight / 2];
}
const SVG = "http://www.w3.org/2000/svg";
const curve = ([x1, y1], [x2, y2]) => { const bend = Math.max(50, Math.abs(x2 - x1) / 2); return `M${x1} ${y1}C${x1 + bend} ${y1} ${x2 - bend} ${y2} ${x2} ${y2}`; };
/** Một dây: nét để bấm, nét chính, quầng sáng và đốm sáng chạy dọc dây (hai nét sau chỉ hiện khi đang tạo). */
function link(type) {
  const g = document.createElementNS(SVG, "g");
  g.setAttribute("class", `fl-link t-${type}`);
  for (const name of ["fl-hit", "fl-wire", "fl-halo", "fl-spark"]) { const p = document.createElementNS(SVG, "path"); p.setAttribute("class", name); if (name === "fl-spark") p.setAttribute("pathLength", "100"); g.append(p); }
  return g;
}
const bendTo = (g, d) => { for (const p of g.children) p.setAttribute("d", d); };
function drawWires(loose) {
  if (!ui) return;
  // Giữ nguyên dây cũ và chỉ uốn lại, để đốm sáng không giật về đầu dây mỗi lần kéo khối.
  for (const [w, g] of ui.links) if (!graph.wires.includes(w)) { g.remove(); ui.links.delete(w); }
  for (const w of graph.wires) {
    let g = ui.links.get(w);
    if (!g) {
      g = link(find(w.from).type);
      g.firstChild.addEventListener("click", () => { graph.wires = graph.wires.filter((x) => x !== w); keep(); drawWires(); drawJoins(); videos().forEach(drawResult); });
      ui.links.set(w, g);
      ui.wires.append(g);
    }
    bendTo(g, curve(port(find(w.from), "out"), port(find(w.to), "in")));
  }
  ui.loose?.remove();
  ui.loose = loose ? link(loose.from.type) : null;
  if (loose) { bendTo(ui.loose, curve(port(loose.from, "out"), [loose.x, loose.y])); ui.wires.append(ui.loose); }
  glow();
}

// --- Hiệu ứng theo trạng thái thật ------------------------------------------------------------------

/** wait: chờ tới lượt, live: đang tạo, feed: đang góp vào cảnh đang tạo, done, fail, hoặc rỗng. */
function mood(n) {
  if (n.type === "join") return joining.has(n.id) ? "live" : boxes.get(n.id)?.querySelector(".fl-result video") ? "done" : inputs(n).some((v) => ["wait", "live"].includes(mood(v))) ? "feed" : "";
  if (n.type !== "video") return graph.wires.some((w) => w.from === n.id && find(w.to).type === "video" && mood(find(w.to)) === "live") ? "feed" : "";
  const job = jobOf(n), order = run?.orders.find((o) => o.n === n);
  if (order?.state === "wait" || order?.sending || job?.status === "waiting") return "wait";
  if (job && isActive(job)) return "live";
  if (job?.status === "failed" || errors.has(n.id) && order?.state !== "skipped") return "fail";
  return job?.video_url && !stale(n) ? "done" : "";
}
function glow() {
  if (!ui) return;
  const moods = new Map(graph.nodes.map((n) => [n.id, mood(n)]));
  for (const [id, box] of boxes) {
    const now = moods.get(id) || "", old = box.dataset.mood || "";
    if (now === old) continue;
    box.dataset.mood = now;
    // Vừa xong thì loé sáng một lần. Mở lại trang thấy video cũ thì không loé.
    if (now === "done" && ["wait", "live"].includes(old)) { box.classList.add("burst"); setTimeout(() => box.classList.remove("burst"), 1400); }
  }
  for (const [w, g] of ui.links) {
    const to = moods.get(w.to), from = moods.get(w.from);
    const now = ["wait", "live"].includes(to) ? to : find(w.to)?.type === "join" ? from === "done" ? "ready" : from === "live" ? "wait" : "" : "";
    if (g.dataset.mood !== now) g.dataset.mood = now;
  }
  ui.board.classList.toggle("running", [...moods.values()].some((m) => m === "wait" || m === "live"));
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
  const waiting = waits(n);
  if (waiting) waiting.state = "skipped";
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
  const mark = JSON.stringify([job?.id, job?.status, job?.progress, job?.stage, busy, n.duration, each, error, !!waits(n), stale(n), lost(n)]);
  if (slot.dataset.mark === mark) return;
  slot.dataset.mark = mark;
  const price = each === 0 ? ", 0₫" : each ? `, khoảng ${vnd(each * n.duration)}` : "";
  const film = job?.video_url && slot.querySelector("video")?.dataset.job === job.id ? slot.querySelector("video") : job?.video_url ? el("video", { src: job.video_url, controls: true, preload: "metadata", playsInline: true }) : null;
  if (film) film.dataset.job = job.id;
  const make = button(busy === n.id ? "Đang chuẩn bị…" : `${job ? "Tạo lại" : "Tạo video"}${price}`, () => create(n), job?.video_url ? "ghost" : "primary", { disabled: !!busy || !!waits(n) || !!job && isActive(job) });
  const queued = waits(n);
  const old = !queued && stale(n) ? el("p", { className: "notice" }, `Bản cũ: ${label(inputs(n).find((x) => x.type === "video"))} đã đổi nên cảnh này không còn nối khớp. Tạo lại để khớp.`) : null;
  const left = lost(n) ? el("p", { className: "notice" }, "Cảnh này đang chờ gửi thì trang bị tải lại, nên chưa gửi và chưa mất tiền. Bấm Chạy tiếp ở góc trên.") : null;
  const parts = [left, old, queued ? el("p", { className: "notice" }, queued.prev ? `Chờ ${label(queued.prev)} xong rồi tự gửi.` : "Sắp gửi…") : null, job && !film && !queued ? statusTag(job.status) : null, job?.status === "processing" ? progress(job) : null, job?.status === "failed" ? reason(job) : null, error ? el("p", { className: "error", role: "alert" }, error) : null, make].filter(Boolean);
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
      before.push(x);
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

/** Chốt lại mọi thứ của một cảnh lúc chủ xem giá. Sửa bảng sau đó không làm đổi thứ đã đồng ý trả tiền. */
function orderOf(n) {
  const p = engine(n);
  if (!p) throw new Error("Chưa có model nào sẵn sàng. Mở Cài đặt để nhập key và bật.");
  const { mode, images, clips, before, prompt } = plan(n, p);
  if (prompt.length > state.config.max_prompt_chars) throw new Error(`Các phần chữ cộng lại dài hơn ${state.config.max_prompt_chars.toLocaleString("vi-VN")} ký tự.`);
  return { p, before, images, body: { mode, prompt, ratio: n.ratio, duration: n.duration, provider: p.id, ref_videos: clips, ...(p.capabilities.audio ? { audio: n.audio } : {}) } };
}
async function rulesOf(order) {
  if (order.p.kind !== "cloud") return [];
  const { warnings } = await api("/api/content-check", { json: { prompt: order.body.prompt } });
  if (order.images.length || order.body.ref_videos.length) warnings.push("Máy không kiểm tra được ảnh và file bạn tải lên. Chỉ tiếp tục nếu không có nội dung bị cấm và bạn có quyền dùng chúng.");
  return warnings;
}
/** Gửi một cảnh đã được đồng ý giá. */
async function send(n, order, cost) {
  const images = [...order.images];
  if (order.before) images[images.indexOf(null)] = (await api("/api/uploads?reference=true", { method: "POST", body: await lastFrame(jobOf(order.before).video_url) })).name;
  // Giữ mã chống trùng tới khi máy chủ nhận: bấm lại sau khi đứt mạng không tạo thêm video thứ hai.
  n.request ||= crypto.randomUUID();
  keep();
  const job = await api("/api/jobs", { json: { request_id: n.request, ...order.body, images, ...(order.p.kind === "cloud" ? { confirmed_cost_usd: cost } : {}) } });
  delete n.request;
  n.job = job.id;
  n.after = order.before?.job || null;  // video này nối theo bản nào của cảnh trước
  jobs.set(job.id, job);
  keep();
  document.dispatchEvent(new Event("jobs-changed"));
}

async function create(n) {
  errors.delete(n.id);
  busy = n.id;
  videos().forEach(drawResult);
  try {
    const order = orderOf(n), { p } = order;
    const prev = order.before, later = !!prev && (!!waits(prev) || !!jobOf(prev) && isActive(jobOf(prev)));
    if (prev && !later && !jobOf(prev)?.video_url) throw new Error(`${label(prev)} nối vào đây chưa có video. Tạo ${label(prev)} trước.`);
    let cost = null;
    if (p.kind === "cloud") {
      cost = await (p.id === "apimax" ? apimax.confirmPaid : confirmPaid)(n.duration, `${label(n)}, ${p.name}, ${n.duration} giây, ${n.ratio}, ${order.images.length} ảnh, ${order.body.ref_videos.length} video mẫu${later ? `. Tự gửi khi ${label(prev)} xong, nhớ giữ trang mở` : ""}`, await rulesOf(order));
      if (cost === null) return;
    }
    if (later) { queue({ n, order, cost: cost ?? 0 }); return; }
    if (run) run.orders = run.orders.filter((o) => o.n !== n || live(o));
    delete n.pending;
    await send(n, order, cost);
  } catch (e) { errors.set(n.id, e.message); } finally {
    busy = null;
    redraw();
  }
}
function redraw() {
  if (!ui) return;
  videos().forEach(drawResult);
  drawJoins(); drawRun();
}

// --- Chạy nhiều cảnh ----------------------------------------------------------------------------------

function drawRun() {
  if (!ui) return;
  const left = unsent(), sent = run?.orders.filter((o) => o.state === "sent").length || 0, done = run?.orders.filter((o) => o.state === "done").length || 0;
  const mark = JSON.stringify([left, sent, done, run?.orders.length, busy, videos().filter(lost).length]);
  if (ui.run.dataset.mark === mark) return;
  ui.run.dataset.mark = mark;
  ui.run.replaceChildren(...(left || sent ? [el("span", { className: "hint" }, `Xong ${done}/${run.orders.length}, đang tạo ${sent}${left ? `, chờ gửi ${left}` : ""}`), left ? button("Dừng phần chưa gửi", () => { settleWaiting("Đã dừng trước khi gửi, chưa mất tiền."); }, "danger") : null].filter(Boolean)
    : [button(videos().some(lost) ? `Chạy tiếp ${videos().filter(lost).length} cảnh` : "Chạy", chooseRun, "primary", { disabled: !!busy })]));
}
function settleWaiting(why) {
  for (const o of run.orders.filter((x) => x.state === "wait")) { o.state = "skipped"; delete o.n.pending; errors.set(o.n.id, why); }
  keep();
  redraw();
}

/** Bảng chọn cảnh: tích cảnh muốn chạy, xem tổng tiền rồi mới gửi. */
async function chooseRun() {
  if (!videos().length) { toast("Chưa có khối Tạo video nào.", true); return; }
  busy = "run";
  redraw();
  const rows = [], notes = new Set(), quotes = new Map(), balances = new Map();
  let spent = 0;
  try {
    await load(true);
    spent = (await api("/api/stats")).today.charged_usd;
    for (const n of videos()) {
      const row = { n, job: jobOf(n), problem: "", cost: 0, on: false };
      rows.push(row);
      if (row.job && isActive(row.job)) { row.problem = "đang tạo"; continue; }
      try {
        row.order = orderOf(n);
        (await rulesOf(row.order)).forEach((w) => notes.add(w));
        const { p } = row.order, key = `${p.id}/${n.duration}`;
        if (p.kind === "cloud") {
          if (!quotes.has(key)) quotes.set(key, await api(`/api/${p.id}/quote?duration=${n.duration}`, { method: "POST" }));
          row.cost = quotes.get(key).cost_usd;
          balances.set(p.id, quotes.get(key).balance.available);
        }
        row.on = videos().some(lost) ? lost(n) : !row.job;  // cảnh đã có video hoặc lần trước bị lỗi thì chủ tự tích nếu muốn tạo lại
      } catch (e) { row.problem = e.message; }
    }
  } catch (e) { toast(e.message, true); return; } finally { busy = null; redraw(); }
  if (!ui) return;

  const list = el("ul", { className: "picks fl-choose" }), sum = el("div", { className: "total" }), warn = el("div", { className: "stack tight" });
  const rowOf = (n) => rows.find((r) => r.n === n);
  /** Vì sao chưa chạy được theo các dấu tích hiện tại. Rỗng là chạy được. */
  const stuck = (r) => {
    if (r.problem) return r.problem;
    const prev = r.order.before, from = prev && rowOf(prev);
    return !prev || from.on || jobOf(prev)?.video_url || jobOf(prev) && isActive(jobOf(prev)) ? "" : `cần ${label(prev)} trước`;
  };
  const chosen = () => rows.filter((r) => r.on);
  const prune = () => { for (let changed = true; changed;) { changed = false; for (const r of rows) if (r.on && stuck(r)) { r.on = false; changed = true; } } };  // bỏ một cảnh thì các cảnh nối sau nó cũng bỏ
  const pickAll = () => { for (const r of rows) r.on = !r.problem; prune(); return chosen().length; };
  const first = rows.map((r) => r.on), can = pickAll();  // số cảnh chạy được nếu chọn hết
  rows.forEach((r, i) => { r.on = first[i]; });
  const every = el("input", { type: "checkbox", onchange: () => { if (every.checked) pickAll(); else rows.forEach((r) => { r.on = false; }); draw(); } }), everyText = el("b");
  const go = button("", () => { const picked = chosen(); box.close(); start(picked); }, "primary");
  const draw = () => {
    prune();
    list.replaceChildren(...rows.map((r) => {
      const why = stuck(r), prev = r.order?.before, tick = el("input", { type: "checkbox", checked: r.on, disabled: !!why, onchange: () => { r.on = tick.checked; draw(); } });
      const note = why ? `Chưa chạy được: ${why}` : prev && (rowOf(prev).on || !jobOf(prev)?.video_url) ? `Tự gửi sau khi ${label(prev)} xong` : r.job?.video_url ? "Đã có video, tích để tạo lại" : r.job ? "Lần trước chưa thành công, tích để tạo lại" : "Chưa tạo";
      return el("li", {}, el("label", { className: "fl-pick" }, tick, el("span", {}, el("b", {}, `${label(r.n)}. `), r.n.text.trim().slice(0, 70) || "(chưa viết hành động)", el("span", { className: "hint" }, `${r.order ? `${r.order.p.name}, ${r.n.duration} giây. ` : ""}${note}`)), el("b", { className: "num" }, r.order ? vnd(r.cost) : "")));
    }));
    const on = chosen().length;
    every.checked = on > 0 && on === can;
    every.indeterminate = on > 0 && on < can;
    every.disabled = !can;
    everyText.textContent = `Chọn hết (${on}/${rows.length} cảnh)`;
    const picked = chosen(), total = picked.reduce((t, r) => t + r.cost, 0), seconds = picked.reduce((t, r) => t + r.n.duration, 0);
    const short = [...balances].filter(([id, have]) => picked.filter((r) => r.order.p.id === id).reduce((t, r) => t + r.cost, 0) > have + 1e-9);
    const joins = graph.nodes.filter((x) => x.type === "join"), loose = joins.length ? rows.filter((r) => !graph.wires.some((w) => w.from === r.n.id && joins.some((j) => j.id === w.to))) : [];
    sum.replaceChildren(el("div", { className: "between" }, el("span", {}, `Tổng ${picked.length} cảnh, ${seconds} giây`), el("b", { className: "num" }, `${vnd(total)} (${usd(total)})`)));
    warn.replaceChildren(...[...notes, ...short.map(([id, have]) => `${provider(id).name} còn ${usd(have)}, không đủ cho các cảnh đã chọn. Bỏ bớt hoặc nạp thêm.`),
      total && spent + total > state.settings.daily_limit_usd ? `Có thể vượt giới hạn ngày ${usd(state.settings.daily_limit_usd)} (hôm nay đã dùng ${usd(spent)}). Cảnh nào vượt sẽ bị từ chối và không mất tiền.` : null,
      loose.length ? `${loose.map((r) => label(r.n)).join(", ")} chưa nối vào khối Ghép video nên sẽ không có trong video cuối.` : null].filter(Boolean).map((t) => el("p", { className: "notice" }, t)));
    go.textContent = total ? `Trả khoảng ${vnd(total)} và chạy ${picked.length} cảnh` : `Chạy ${picked.length} cảnh`;
    go.disabled = !picked.length || short.length > 0;
  };
  const box = openDialog("Chạy các cảnh", el("p", { className: "hint" }, "Bỏ dấu cảnh chưa muốn chạy; sau này vẫn bấm riêng ở khối đó được."), el("label", { className: "fl-pick fl-every" }, every, everyText), list, sum, warn,
    el("p", { className: "hint" }, "Các cảnh rời chạy cùng lúc. Giữ trang mở tới khi gửi hết. Video hỏng không tự chạy lại. Đã gửi thì không huỷ được."), el("div", { className: "actions end" }, button("Thôi", () => box.close()), go));
  draw();
}

/** Thêm một cảnh vào lượt đang chạy, hoặc mở lượt mới nếu không có. */
function queue(row) {
  if (!run?.orders.some(live)) { start([row]); return; }
  errors.delete(row.n.id);
  row.n.pending = true;
  keep();
  run.orders = [...run.orders.filter((o) => o.n !== row.n), { ...row, prev: row.order.before, state: "wait" }];
}
async function start(rows) {
  if (unsent()) return;
  const mine = run = { orders: rows.map((r) => ({ n: r.n, order: r.order, cost: r.cost, prev: r.order.before, state: "wait" })) };
  for (const n of videos()) delete n.pending;
  for (const r of rows) { errors.delete(r.n.id); r.n.pending = true; }
  keep();
  redraw();
  while (mine.orders.some(live)) {
    for (const o of mine.orders) {
      if (o.state !== "wait") continue;
      if (o.prev) {
        const from = mine.orders.find((x) => x.n === o.prev);
        if (from && live(from) || jobOf(o.prev) && isActive(jobOf(o.prev))) continue;
        if (from && from.state !== "done" || !jobOf(o.prev)?.video_url) { o.state = "skipped"; delete o.n.pending; keep(); errors.set(o.n.id, "Cảnh trước chưa thành công nên cảnh này chưa gửi, chưa mất tiền."); continue; }
      }
      o.state = "sent";  // từ đây không dừng được nữa
      o.sending = true;
      delete o.n.pending;
      keep();
      try { await send(o.n, o.order, o.cost); } catch (e) { o.state = "failed"; errors.set(o.n.id, e.message); }
      o.sending = false;
      redraw();
    }
    await new Promise((ok) => setTimeout(ok, 1500));
    const watch = mine.orders.filter(live).flatMap((o) => o.state === "sent" ? [o.n] : o.prev && !mine.orders.some((x) => x.n === o.prev) ? [o.prev] : []);
    await Promise.all(watch.map(async (n) => { const job = await api(`/api/jobs/${n.job}`).catch(() => null); if (job) jobs.set(job.id, job); }));
    for (const o of mine.orders) if (o.state === "sent" && !isActive(jobOf(o.n))) o.state = jobOf(o.n).video_url ? "done" : "failed";
    redraw();
  }
  const good = mine.orders.filter((o) => o.state === "done").length;
  toast(good === mine.orders.length ? `Đã chạy xong ${good} cảnh.` : `Xong ${good} trên ${mine.orders.length} cảnh. Xem lý do ở từng khối.`, good < mine.orders.length);
  // Đủ mọi cảnh thì ghép luôn, vì ghép không mất tiền. Thiếu cảnh thì để đó, xong nốt rồi bấm ghép.
  for (const j of graph.nodes.filter((x) => x.type === "join" && inputs(x).some((v) => mine.orders.some((o) => o.n === v && o.state === "done")))) if (ui) await joiners.get(j.id)?.();
}

// --- Ghép ---------------------------------------------------------------------------------------------

const joiners = new Map();  // khối ghép đã đủ cảnh -> hàm ghép
const joining = new Set();  // khối đang ghép
const drawJoins = () => { graph.nodes.filter((n) => n.type === "join").forEach(drawJoin); glow(); };
function drawJoin(n) {
  const slot = boxes.get(n.id)?.querySelector(".fl-result");
  if (!slot) return;
  const parts = inputs(n), coming = (x) => !!waits(x) || !!jobOf(x) && isActive(jobOf(x)), ready = parts.filter((x) => jobOf(x)?.video_url && !coming(x)), all = parts.length > 1 && ready.length === parts.length;
  const old = ready.filter(stale), says = (x) => waits(x) ? "chờ tới lượt" : coming(x) ? "đang tạo" : old.includes(x) ? "bản cũ, nên tạo lại" : ready.includes(x) ? "xong" : "chưa có video";
  const mark = JSON.stringify(parts.map((x) => [x.id, x.job, label(x), says(x)]));
  if (slot.dataset.mark === mark) return;
  slot.dataset.mark = mark;
  const problem = el("p", { className: "error", role: "alert", hidden: true }), film = el("div");
  const join = async () => {
    go.disabled = true;
    problem.hidden = true;
    joining.add(n.id); glow();
    try {
      const r = await fetch("/api/library/join", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ ids: parts.map((x) => x.job) }) });
      if (!r.ok) { const { detail } = await r.json().catch(() => ({})); throw new Error(typeof detail === "string" ? detail : `Lỗi ${r.status}`); }
      const src = URL.createObjectURL(await r.blob());
      film.replaceChildren(el("video", { src, controls: true, playsInline: true }), el("a", { className: "ghost", href: src, download: `quy-trinh-${parts.length}-canh.mp4` }, "Tải MP4"));
    } catch (e) { problem.textContent = e.message; problem.hidden = false; }
    go.disabled = false;
    joining.delete(n.id); glow();
  };
  const go = button(old.length ? "Vẫn ghép với bản cũ" : "Ghép thành một video", join, "primary", { disabled: !all });
  if (all && !old.length) joiners.set(n.id, join); else joiners.delete(n.id);
  slot.replaceChildren(parts.length ? el("ol", { className: "fl-order" }, parts.map((x, i) => el("li", {}, `${i + 1}. Cảnh ${videos().indexOf(x) + 1}: ${says(x)}`))) : el("p", { className: "hint" }, "Nối các cảnh vào đây theo thứ tự muốn ghép."),
    el("p", { className: "hint" }, parts.length > 1 && !all ? `Còn thiếu ${parts.length - ready.length} cảnh. Đủ cảnh thì ghép được, không mất tiền.` : "Ghép không mất tiền. Cảnh nối vào trước đứng trước."), go, problem, film);
}
