// Bảng quy trình kéo thả, dùng chung cho trang của chủ (flow.js) và trang của khách (khach.js).
// Khách cũng tải file này: không viết tên nhà cung cấp hay giá gốc vào đây. Giá, model và cách gửi đều do "host" đưa vào.
// Bấm ở từng khối thì hỏi giá từng video. Nút "Chạy" gửi nhiều cảnh sau khi người dùng chọn cảnh và đồng ý tổng tiền.
// Mở trang không bao giờ tự chạy tiếp: tải lại trang thì các cảnh chưa gửi dừng ở đó, chưa mất tiền.
import { LOCALE, srv, tr } from "./lang.js";
import { api, attempt, button, confirmBox, el, field, icon, isActive, lastFrame, openDialog, select, soundOf, statusTag, toast, when } from "./ui.js";

/** Nơi đặt bảng:
 *  key, before: chỗ lưu trong trình duyệt; flows, uploads, jobs, join: đường gọi máy chủ; maxPrompt()
 *  engines(): model dùng được [{id, name, durations, ratios, modes, audio}]; pickModel: có ô chọn model không; first: model mặc định; none: lời khi chưa có model
 *  price(p, seconds): chữ giá trên nút; status(job): tiến trình và lý do lỗi; rules(order): lời nhắc về nội dung
 *  quote(p, seconds): {cost, pool, name, have}; money(cost), total(cost); limit(total, số cảnh): lời nhắc về giới hạn
 *  confirm(n, order, summary, notes): số tiền đã đồng ý hoặc null; submit(body, cost): tác vụ mới
 *  ready(), today(): làm mới giá, số dư lúc mở trang và trước khi xem tổng tiền; room(): còn gửi được mấy video lúc này; consent: câu phải tích khi có ảnh hay video mẫu */
let host = null;
const TYPES = {
  character: { name: tr("Nhân vật"), out: tr("ảnh"), make: () => ({ file: null, title: "", text: "" }) },
  image: { name: tr("Ảnh khác"), out: tr("ảnh"), make: () => ({ file: null, text: "" }) },
  clip: { name: tr("Video mẫu"), out: tr("video mẫu"), make: () => ({ file: null }) },
  voice: { name: tr("Giọng nói"), out: tr("giọng nói"), make: () => ({ file: null, title: "", exact: false }) },
  text: { name: tr("Bối cảnh"), out: tr("bối cảnh"), make: () => ({ file: null, text: "" }) },
  video: { name: tr("Tạo video"), out: "video", takes: ["character", "image", "clip", "voice", "text", "video"], make: () => ({ text: "", provider: host.first, duration: 8, ratio: "9:16", audio: true, voice: false, job: null }) },
  join: { name: tr("Ghép video"), takes: ["video"], make: () => ({}) },
};
const node = (type, x, y, more = {}) => ({ id: crypto.randomUUID(), type, x, y, ...TYPES[type].make(), ...more });

let graph = null;  // { nodes, wires: [{from, to}], view: {x, y, z}, doc: {id, name, at, dirty} } — doc: bảng này trên máy chủ, at: lần lưu cuối
/** Gọi sau mỗi thay đổi: ghi vào trình duyệt ngay, rồi lên máy chủ sau khi ngừng tay một lát. */
function keep() { record(); store(); if (full() !== savedAs) later(); drawState(); }
function store() { try { localStorage.setItem(host.key, JSON.stringify({ ...graph, doc: { ...graph.doc, dirty: full() !== savedAs } })); } catch { /* chỉ mất bản trong trình duyệt */ } }
const find = (id) => graph.nodes.find((n) => n.id === id);
const inputs = (n) => graph.wires.filter((w) => w.to === n.id).map((w) => find(w.from));
const videos = () => graph.nodes.filter((n) => n.type === "video");

let ui = null, busy = null, armed = null;
let run = null;  // lượt chạy nhiều cảnh: { orders: [{n, order, cost, prev, state}] }
const jobs = new Map(), boxes = new Map(), errors = new Map();
const jobOf = (n) => n.job ? jobs.get(n.job) : null;
const label = (n) => tr`Cảnh ${videos().indexOf(n) + 1}`;
const live = (o) => o.state === "wait" || o.state === "sent";
/** Cảnh nối sau một cảnh đã được tạo lại (hoặc mới nối vào) thì video đang có là bản cũ, không còn khớp. */
function stale(n) {
  const prev = inputs(n).find((x) => x.type === "video"), job = jobOf(n);
  if (!prev?.job || !job?.video_url) return false;
  return stale(prev) || (n.after === undefined ? jobOf(prev)?.created_at > job.created_at : n.after !== prev.job);
}
const before = (n) => inputs(n).find((x) => x.type === "video");
/** Cảnh cho mượn giọng khi tích "Giữ giọng". Cả chuỗi lấy từ một cảnh gốc, để giọng không lệch dần qua từng cảnh. Có khối Giọng nói thì khối đó được dùng. */
const speaker = (n) => n.voice && before(n) && !inputs(n).some((x) => x.type === "voice") ? speaker(before(n)) || before(n) : null;
const waits = (n) => run?.orders.find((o) => o.n === n && o.state === "wait");
/** Đã đồng ý trả tiền nhưng trang bị tải lại trước khi gửi. Không tự gửi: chủ bấm "Chạy tiếp". */
const lost = (n) => !!n.pending && !waits(n);
const unsent = () => run?.orders.filter((o) => o.state === "wait").length || 0;
/** Đang gửi hoặc còn cảnh chờ gửi: không đổi bảng, không hoàn tác, để video không bị lạc khỏi khối của nó. */
const running = () => !!busy || unsent() > 0 || !!run?.orders.some((o) => o.sending);
const held = () => { if (running()) toast(tr("Còn cảnh đang chờ gửi. Chờ gửi xong, hoặc bấm Dừng, rồi làm lại nhé."), true); return running(); };
window.addEventListener("beforeunload", (e) => { if (unsent()) e.preventDefault(); });

/** Bảng mẫu: một nhân vật và một bối cảnh đi vào hai cảnh, cảnh 2 nối cảnh 1, rồi ghép. */
function sample() {
  const who = node("character", 40, 40), where = node("text", 40, 580), one = node("video", 420, 40), two = node("video", 800, 200), end = node("join", 1180, 40);
  const wire = (a, b) => ({ from: a.id, to: b.id });
  return { nodes: [who, where, one, two, end], wires: [wire(who, one), wire(where, one), wire(who, two), wire(where, two), wire(one, two), wire(one, end), wire(two, end)], view: { x: 0, y: 0, z: .8 } };
}
function restore() {
  try {
    const saved = JSON.parse(localStorage.getItem(host.key));
    const nodes = saved.nodes.filter((n) => TYPES[n.type] && Number.isFinite(n.x) && Number.isFinite(n.y)), has = (id) => nodes.some((n) => n.id === id);
    return { nodes, wires: saved.wires.filter((w) => has(w.from) && has(w.to)), view: saved.view, doc: saved.doc || {} };
  } catch { return { ...sample(), doc: {} }; }
}

/** Mẫu có sẵn được chọn ở trang Video mẫu: mở ra ngay khi vào trang Quy trình. */
let wanted = null;
export const openNext = (flow) => { wanted = flow; };
/** Bản riêng của người mở, dùng model của trang này. Video kết quả của mẫu hiện sẵn cho tới khi họ tạo bản của mình. */
const ready = (flow) => { const g = structuredClone(flow.graph); for (const n of g.nodes) if (n.type === "video") n.provider = host.first; return g; };

export async function open(main, where) {
  host = where;
  const first = !graph, fresh = first && !kept();
  graph ||= restore();
  boxes.clear();
  const wires = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  wires.setAttribute("class", "fl-wires");
  const world = el("div", { className: "fl-world" }), board = el("div", { className: "fl-board" }, world);
  world.append(wires);
  const mine = ui = { board, world, wires, run: el("span", { className: "fl-run", role: "status" }), name: button("", rename, "fl-name", { title: tr("Đổi tên bảng") }), state: el("span", { className: "hint fl-state" }),
    undo: button(icon("undo"), () => step(past, future), "ghost", { "aria-label": tr("Hoàn tác"), title: tr("Hoàn tác (Ctrl+Z)") }), redo: button(icon("redo"), () => step(future, past), "ghost", { "aria-label": tr("Làm lại"), title: tr("Làm lại (Ctrl+Y)") }),
    empty: el("p", { className: "fl-empty hint" }, tr("Bảng trống. Bấm một nút có dấu + ở trên để thêm khối đầu tiên.")), links: new Map(), loose: null, sizes: new ResizeObserver(() => drawWires()) };
  const add = (type) => button(`+ ${TYPES[type].name}`, () => {
    const { x, y, z } = graph.view, n = node(type, Math.round((board.clientWidth / 2 - x) / z - 150), Math.round((board.clientHeight / 2 - y) / z - 120));
    graph.nodes.push(n); keep(); mount(n); drawEmpty();
  });
  main.append(el("h1", { className: "sr" }, tr("Quy trình")),
    el("div", { className: "fl-bar" }, mine.name, mine.state, el("span", { className: "fl-gap" }), button(tr("Bảng mới"), fresher), button(tr("Bảng của tôi"), showFlows), button(tr("Lưu nháp"), saveNow, "ghost", { title: "Ctrl+S" }), button(tr("Lưu thành bản mới"), saveAs), button(tr("Lưu thành mẫu"), saveFlow), mine.run),
    el("div", { className: "fl-bar" }, Object.keys(TYPES).map(add), el("span", { className: "fl-gap" }), mine.undo, mine.redo, button("−", () => zoom(1 / 1.2), "ghost", { "aria-label": tr("Thu nhỏ") }), button("+", () => zoom(1.2), "ghost", { "aria-label": tr("Phóng to") }), button(tr("Vừa màn hình"), fit)),
    el("p", { className: "hint" }, tr("Kéo chấm bên phải khối này thả vào khối kia để nối. Bấm vào dây để gỡ. Kéo nền để di chuyển, lăn chuột để phóng to.")), board);
  board.append(mine.empty);
  document.addEventListener("keydown", keys);
  board.addEventListener("pointerdown", pan);
  board.addEventListener("wheel", (e) => { if (e.target.closest("textarea, select")) return; e.preventDefault(); zoom(e.deltaY < 0 ? 1.1 : 1 / 1.1, e); }, { passive: false });
  drawAll();
  if (first) begin(graph.doc.id ? !graph.doc.dirty : !worth());
  drawRun(); drawState();
  if (wanted) {
    const next = wanted;
    wanted = null;
    if (!held() && await replace(ready(next), { name: srv(next.name) })) toast(tr("Đã mở. Bảng trước đó nằm trong Bảng của tôi."));
  } else await sync(mine, fresh);
  if (ui !== mine) return;
  await load(true);
  if (ui !== mine) return;
  videos().forEach(drawResult);
  await attempt(() => host.ready());
  if (ui === mine) videos().forEach(drawResult);
}
export function leave() { ui?.sizes.disconnect(); document.removeEventListener("keydown", keys); if (graph) flush(); ui = null; armed = null; }
export async function update() {
  if (!ui || !videos().some(moving)) return;
  await load(false);
  if (ui) { videos().forEach(drawResult); drawJoins(); }
}
/** Video còn có thể đổi: đang chạy, đang được giữ cho cảnh sau, hoặc tới giờ bị xoá. */
const moving = (n) => !!n.job && (!jobOf(n) || isActive(jobOf(n)) || !!jobOf(n).keep_flow || !!jobOf(n).keep_until && jobOf(n).keep_until * 1000 < Date.now());
async function load(all) {
  await Promise.all(videos().filter((n) => n.job && (all || moving(n))).map(async (n) => {
    const job = await api(`${host.jobs}/${n.job}`).catch((e) => e.status === 404 ? { deleted_at: 1 } : null);
    if (job?.deleted_at) { n.job = null; n.gone = true; keep(); } else if (job) jobs.set(job.id, job);
  }));
  if (ui) drawJoins();
}

// --- Lưu bảng ----------------------------------------------------------------------------------------

let savedAs = null, timer = 0, saving = false, trouble = "", chain = Promise.resolve();
const content = () => JSON.stringify([graph.nodes.map(({ dragged, ...n }) => n), graph.wires]);
/** Mọi thứ đáng lưu, trừ chỗ đang nhìn. So với savedAs để biết còn gì chưa lên máy chủ. */
const full = () => `${graph.doc.name || ""}\n${content()}`;
const worth = () => graph.nodes.some((n) => n.file || n.text || n.title || n.job);
const kept = () => { try { return !!localStorage.getItem(host.key); } catch { return false; } };
const later = (wait = 1500) => { clearTimeout(timer); timer = setTimeout(() => flush(), wait); };
/** Các lần lưu nối đuôi nhau, không bao giờ gửi chồng. force: lưu cả khi chưa sửa gì. */
const flush = (force) => chain = chain.then(() => write(force));
async function write(force) {
  clearTimeout(timer);
  const board = graph, { doc } = board, name = doc.name;
  if (!board.nodes.length || full() === savedAs && (doc.id || !force)) return;
  const part = content(), body = { graph: { nodes: JSON.parse(part)[0], wires: board.wires, view: board.view } };
  let title = name || tr`Bảng ${when(Date.now() / 1000)}`, done = null;
  saving = true; trouble = ""; drawState();
  try {
    if (doc.id) done = await api(`${host.flows}/${doc.id}`, { method: "PUT", json: { ...body, name: title, base: doc.at } }).catch((e) => {
      if (e.status === 409) { title = `${title.slice(0, 60)} (${tr("bản ở máy này")})`; toast(tr("Bảng này vừa được sửa ở nơi khác, nên phần của bạn được lưu thành bảng riêng."), true); }
      else if (e.status !== 404) throw e;
      return null;
    });
    done ||= await api(host.flows, { json: { ...body, name: title, draft: true } });
    Object.assign(doc, { id: done.id, at: done.updated_at });
    if (doc.name === name) doc.name = done.name;  // đang lưu mà người dùng đổi tên thì giữ tên mới
    if (board === graph) { savedAs = `${done.name}\n${part}`; store(); if (full() !== savedAs) later(); }
  } catch (e) { trouble = e.message; if (!e.status) later(30000); }
  saving = false; drawState();
}
function drawState() {
  if (!ui) return;
  const { doc } = graph, clean = full() === savedAs;
  ui.name.textContent = doc.name || tr("Bảng chưa đặt tên");
  ui.state.textContent = saving ? tr("Đang lưu…") : !graph.nodes.length ? "" : clean ? doc.id ? tr`Đã lưu ${new Date(doc.at * 1000).toLocaleTimeString(LOCALE, { hour: "2-digit", minute: "2-digit" })}` : tr("Chưa sửa gì")
    : trouble ? tr`Chưa lưu lên máy chủ được, bảng vẫn còn trong trình duyệt này. ${trouble}` : tr("Chưa lưu");
  ui.state.classList.toggle("error", !saving && !clean && !!trouble);
  ui.undo.disabled = !past.length || running();
  ui.redo.disabled = !future.length || running();
}
/** Mở trang: lấy bản mới hơn nếu bảng này đã được sửa ở máy khác; máy chưa có gì thì mở bảng làm gần nhất. */
async function sync(mine, fresh) {
  const { id, at } = graph.doc, seen = full();
  if (seen !== savedAs) { later(0); return; }
  if (!id && !fresh) return;
  const last = id || (await api(host.flows).catch(() => [])).find((f) => f.draft)?.id;
  const f = last && await api(`${host.flows}/${last}`).catch((e) => e.status === 404 && id ? "gone" : null);
  if (!f || ui !== mine || full() !== seen || running() || run?.orders.some(live)) return;
  if (f === "gone") { graph.doc = { name: graph.doc.name }; store(); drawState(); } else if (f.updated_at !== at) show(f.graph, docOf(f), true);
}
const docOf = (f) => ({ id: f.id, name: f.name, at: f.updated_at });
function show(next, doc, clean) {
  graph = { ...next, doc };
  errors.clear();
  if (!run?.orders.some(live)) run = null;
  drawAll(); begin(clean); fit(); store(); drawRun(); drawState();
  if (!clean) later();
  load(true).then(() => { if (ui) videos().forEach(drawResult); });
}
async function saveNow() {
  if (!graph.nodes.length) { toast(tr("Bảng đang trống."), true); return; }
  await flush(true);
  if (full() === savedAs) toast(tr`Đã lưu "${graph.doc.name}". Mở lại trong Bảng của tôi.`); else if (trouble) toast(trouble, true);
}
async function rename() {
  const name = await askName(tr("Đổi tên bảng"), graph.doc.name || "", tr("Tên bảng"));
  if (!name) return;
  graph.doc.name = name;
  keep();
}
async function fresher() {
  if (held()) return;
  if (await replace({ nodes: [], wires: [], view: { x: 0, y: 0, z: .8 } })) toast(tr("Đã mở bảng mới. Bảng trước đó nằm trong Bảng của tôi."));
}
/** "Lan" -> "Lan (bản 2)" -> "Lan (bản 3)". */
function nextName() {
  const name = graph.doc.name || tr("Bảng chưa đặt tên"), at = / \((?:bản|copy|副本) (\d+)\)$/.exec(name);
  return tr`${name.slice(0, at ? at.index : 65)} (bản ${at ? Number(at[1]) + 1 : 2})`;
}
/** Bản cũ giữ nguyên như lúc này, từ đây sửa trên bản mới. Bản mới không mang theo lệnh gửi dở của bản cũ. */
async function saveAs() {
  if (held()) return;
  if (!graph.nodes.length) { toast(tr("Bảng đang trống."), true); return; }
  const name = await askName(tr("Lưu thành bản mới"), nextName(), tr("Tên bản mới"));
  if (!name || !ui || held()) return;
  await flush(true);
  if (full() !== savedAs || held()) { toast(trouble || tr("Chưa lưu được bản cũ nên chưa tạo bản mới. Thử lại nhé."), true); return; }
  graph.doc = { name };
  for (const n of graph.nodes) { delete n.request; delete n.pending; }
  savedAs = null;
  await flush();
  if (full() === savedAs) toast(tr`Bạn đang sửa "${name}". Bản cũ vẫn còn trong Bảng của tôi.`);
  drawRun(); videos().forEach(drawResult);
}

// --- Hoàn tác ----------------------------------------------------------------------------------------

const LIVE = ["job", "gone", "after", "request", "pending", "dragged"];  // gắn với video đã trả tiền: hoàn tác không đụng tới
const known = new Map();  // khối từng có trong bảng này: hoàn tác trả lại đúng khối cũ, còn cả video
let past = [], future = [], last = "", changed = 0;
function snap() {
  for (const n of graph.nodes) known.set(n.id, n);
  return JSON.stringify([graph.nodes.map((n) => Object.fromEntries(Object.entries(n).filter(([k]) => !LIVE.includes(k)))), graph.wires]);
}
/** Bắt đầu với một bảng. clean: máy chủ đã có đúng bản này, hoặc chưa có gì đáng lưu. */
function begin(clean) { known.clear(); past = []; future = []; last = snap(); changed = 0; trouble = ""; savedAs = clean ? full() : null; }
const shape = (s) => { const [nodes, wires] = JSON.parse(s); return `${nodes.length}/${wires.length}`; };
function record() {
  const now = snap(), t = Date.now();
  if (now === last) return;
  // Gõ liền một mạch là một bước, không phải mỗi chữ một bước.
  if (!past.length || t - changed > 800 || shape(now) !== shape(last)) past = [...past, last].slice(-100);
  future = []; last = now; changed = t;
}
function step(from, to) {
  if (!from.length || held()) return;
  to.push(last);
  last = from.pop();
  changed = 0;
  const [nodes, wires] = JSON.parse(last);
  graph.nodes = nodes.map((s) => { const n = known.get(s.id); for (const k of Object.keys(n)) if (!LIVE.includes(k) && !(k in s)) delete n[k]; return Object.assign(n, s); });
  graph.wires = wires;
  armed = null;
  drawAll(); last = snap(); drawRun(); keep();
}
function keys(e) {
  if (!(e.ctrlKey || e.metaKey) || e.altKey || document.querySelector("dialog[open]")) return;
  const key = e.key.toLowerCase();
  if (key === "s") { e.preventDefault(); saveNow(); return; }
  if (e.target.closest?.("textarea, input, select")) return;  // trong ô chữ thì để trình duyệt hoàn tác chữ
  if (key === "z" || key === "y") { e.preventDefault(); if (key === "y" || e.shiftKey) step(future, past); else step(past, future); }
}

// --- Bảng của tôi và mẫu ------------------------------------------------------------------------------

const stash = () => { try { return JSON.parse(localStorage.getItem(host.before)) || []; } catch { return []; } };
/** Đổi sang bảng khác. Bảng đang làm được lưu lên máy chủ trước, không được thì cất trong trình duyệt; cả hai đều không được thì không đổi. */
async function replace(next, doc = {}, clean = true) {
  await flush();
  if (!ui || held()) return false;
  if (graph.nodes.length && full() !== savedAs) {
    const now = JSON.stringify(graph), old = stash().filter((s) => JSON.stringify(s.graph) !== now);
    try { localStorage.setItem(host.before, JSON.stringify([{ at: Date.now() / 1000, graph }, ...old].slice(0, 10))); }
    catch { toast(tr("Trình duyệt hết chỗ nên chưa cất được bảng đang làm. Hãy bấm Lưu thành mẫu trước."), true); return false; }
  }
  show(next, doc, clean);
  return true;
}
/** Mẫu giữ mọi thứ trừ video đã tạo, để mở ra là tạo video mới. */
const bare = () => ({ wires: graph.wires, view: graph.view, nodes: graph.nodes.map(({ gone, request, dragged, after, pending, ...n }) => n.type === "video" ? { ...n, job: null } : n) });
const scenes = (n) => tr`${n} cảnh`;
function askName(title, value, what = tr("Tên mẫu")) {
  return new Promise((resolve) => {
    let name = null;
    const input = el("input", { type: "text", value, maxLength: 80, placeholder: tr("Ví dụ: Lan, quán cà phê 2 cảnh") });
    const box = openDialog(title, el("form", { className: "form", onsubmit: (e) => { e.preventDefault(); if (!input.value.trim()) { input.focus(); return; } name = input.value.trim(); box.close(); } },
      field(what, input), el("div", { className: "actions end" }, button(tr("Thôi"), () => box.close()), el("button", { type: "submit", className: "primary" }, tr("Lưu")))));
    box.addEventListener("close", () => resolve(name), { once: true });
    input.select();
  });
}
async function saveFlow() {
  if (!graph.nodes.length) { toast(tr("Bảng đang trống."), true); return; }
  const name = await askName(tr("Lưu thành mẫu"), "");
  if (name) await attempt(() => api(host.flows, { json: { name, graph: bare() } }), tr("Đã lưu mẫu. Bảng đang làm giữ nguyên."));
}
async function showFlows() {
  if (held()) return;
  await flush();
  const [saved, given] = await attempt(() => Promise.all([api(host.flows), api("/api/my/flow-samples")])) || [];
  if (!saved || !ui) return;
  const drafts = saved.filter((f) => f.draft), templates = saved.filter((f) => !f.draft);
  let box = null;
  const row = (name, note, ...actions) => el("li", { className: "fl-saved" }, el("div", {}, el("b", {}, name), el("p", { className: "hint" }, note)), el("div", { className: "tools" }, actions));
  const use = async (next, doc, clean) => { box.close(); if (!held() && await replace(next, doc, clean)) toast(tr("Đã mở. Bảng trước đó nằm trong Bảng của tôi.")); };
  const fetchOne = (f, then) => async () => { const whole = await attempt(() => api(`${host.flows}/${f.id}`)); if (whole && ui) then(whole); };
  const change = (f, json, done) => attempt(() => api(`${host.flows}/${f.id}`, { method: "PUT", json }), done);
  const shared = given.map((f) => row(srv(f.name), srv(f.note), button(tr("Mở"), () => use(ready(f), { name: srv(f.name) }), "text")));
  box = openDialog(tr("Bảng của tôi"), el("p", { className: "hint" }, tr("Mở bảng hay mẫu không tạo video, không mất tiền. Bảng đang mở được lưu lại trước.")),
    el("h3", {}, tr("Bảng đã lưu")), el("p", { className: "hint" }, tr("Còn cả video đã tạo. Mở được trên máy khác khi đăng nhập cùng tài khoản.")),
    drafts.length ? el("ul", { className: "picks" }, drafts.map((f) => row(f.name, tr`${scenes(f.scenes)}, lưu ${when(f.updated_at)}`, ...(f.id === graph.doc.id ? [el("span", { className: "hint" }, tr("Đang mở"))] : [
      button(tr("Mở"), fetchOne(f, (b) => use(b.graph, docOf(b))), "text"),
      button(tr("Đổi tên"), async () => { const name = await askName(tr("Đổi tên bảng"), f.name, tr("Tên bảng")); if (name) await change(f, { name }, tr("Đã đổi tên.")); showFlows(); }, "text"),
      button(tr("Xoá"), async () => { if (await confirmBox(tr("Xoá bảng này?"), tr`Bảng "${f.name}" sẽ mất, không lấy lại được. Video đã tạo vẫn còn.`, tr("Xoá"), true)) await attempt(() => api(`${host.flows}/${f.id}`, { method: "DELETE" }), tr("Đã xoá bảng.")); showFlows(); }, "text")])))) : el("p", {}, tr("Chưa có bảng nào. Bảng được tự lưu ngay khi bạn bắt đầu sửa.")),
    el("h3", {}, tr("Mẫu")), el("p", { className: "hint" }, tr("Mở mẫu là có một bảng mới để làm lại từ đầu, mẫu không đổi.")),
    el("ul", { className: "picks" }, shared, templates.map((f) => row(f.name, tr`${scenes(f.scenes)}, lưu ${when(f.updated_at)}`,
      button(tr("Mở"), fetchOne(f, (b) => use(b.graph, { name: b.name })), "text"),
      button(tr("Lưu đè"), async () => { if (await confirmBox(tr("Lưu đè mẫu này?"), tr`Nội dung mẫu "${f.name}" sẽ được thay bằng bảng đang mở.`, tr("Lưu đè"), true)) await change(f, { graph: bare() }, tr("Đã lưu đè.")); showFlows(); }, "text"),
      button(tr("Đổi tên"), async () => { const name = await askName(tr("Đổi tên mẫu"), f.name); if (name) await change(f, { name }, tr("Đã đổi tên.")); showFlows(); }, "text"),
      button(tr("Xoá"), async () => { if (await confirmBox(tr("Xoá mẫu này?"), tr`Mẫu "${f.name}" sẽ mất. Video đã tạo và bảng đang mở không bị ảnh hưởng.`, tr("Xoá"), true)) await attempt(() => api(`${host.flows}/${f.id}`, { method: "DELETE" }), tr("Đã xoá mẫu.")); showFlows(); }, "text"))),
      row(tr("Ví dụ có sẵn"), tr("2 cảnh, một nhân vật, ghép lại"), button(tr("Mở"), () => use(sample()), "text"))),
    ...(stash().length ? [el("h3", {}, tr("Bảng đã làm trước đó")), el("p", { className: "hint" }, tr("10 bảng gần nhất, còn cả video. Chỉ có trong trình duyệt này.")),
      el("ul", { className: "picks" }, stash().map((s) => row(scenes(s.graph.nodes.filter((n) => n.type === "video").length), tr`cất ${when(s.at)}`, button(tr("Mở lại"), () => use(s.graph, s.graph.doc, false), "text"))))] : []));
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
    if (!TYPES[to.type].takes?.includes(from.type)) toast(tr`Không nối được "${TYPES[from.type].name}" vào "${TYPES[to.type].name}".`, true);
    else if (leads(to.id, from.id)) toast(tr("Nối như vậy sẽ thành vòng lặp."), true);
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
  return job?.video_url && !stale(n) || !job && n.sample ? "done" : "";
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
  if (!graph.nodes.length) drawWires();  // gỡ dây của bảng trước
  place(); drawEmpty();
}
function drawEmpty() { ui.empty.hidden = graph.nodes.length > 0; }
/** Khối y hệt đặt cạnh khối cũ, nối sẵn cùng ảnh, giọng, bối cảnh. Không mang theo video và không nối cảnh trước. */
function duplicate(n) {
  const twin = structuredClone(Object.fromEntries(Object.entries(n).filter(([k]) => ![...LIVE, "sample"].includes(k))));
  Object.assign(twin, { id: crypto.randomUUID(), x: n.x + 40, y: n.y + 60 }, n.type === "video" ? { job: null, voice: false } : {});
  graph.nodes.push(twin);
  for (const w of graph.wires.filter((w) => w.to === n.id && (n.type === "join" || find(w.from).type !== "video"))) graph.wires.push({ from: w.from, to: twin.id });
  keep(); mount(twin); drawJoins();
}
function mount(n) {
  const type = TYPES[n.type], old = boxes.get(n.id);
  const box = el("section", { className: `fl-node t-${n.type}`, "aria-label": type.name },
    el("header", { onpointerdown: (e) => moveNode(e, n) }, el("b", {}, n.type === "video" ? label(n) : type.name), el("span", { className: "fl-tools" }, button(icon("duplicate"), () => duplicate(n), "icon-button", { "aria-label": tr`Nhân bản khối ${type.name}`, title: tr("Nhân bản") }), button(icon("close"), () => remove(n), "icon-button", { "aria-label": tr`Xoá khối ${type.name}` }))),
    el("div", { className: "fl-body" }, BODY[n.type](n)),
    type.takes ? el("button", { type: "button", className: "fl-port in", "aria-label": tr("Đầu vào"), title: tr("Thả dây vào đây"), onclick: () => { if (armed) connect(armed, n); } }) : null,
    type.out ? el("button", { type: "button", className: "fl-port out", "aria-label": tr`Đầu ra: ${type.out}`, title: tr`Ra ${type.out}. Kéo tới khối cần nối`, onpointerdown: (e) => startWire(e, n), onclick: () => { if (!n.dragged) arm(armed === n ? null : n); } }) : null);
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
  if ((n.file || n.text || n.job) && !await confirmBox(tr("Xoá khối này?"), n.job ? tr("Video đã tạo vẫn được giữ lại.") : tr("Nội dung trong khối sẽ mất."), tr("Xoá"), true)) return;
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
    toast(tr`Đang tải lên ${file.name}…`);
    const saved = await attempt(() => api(host.uploads, { method: "POST", body: file }), tr("Đã tải lên."));
    if (!saved) return;
    if (saved.type !== (n.type === "clip" ? "video" : "image")) { toast(tr("File không đúng loại của khối này."), true); return; }
    n.file = { name: saved.name, label: file.name };
    keep();
    if (ui && find(n.id)) mount(n);
  };
  const src = n.file && `/media/uploads/${n.file.name}`;
  return [input, n.file && n.type === "clip" ? el("video", { src, controls: true, preload: "metadata", playsInline: true }) : null,
    el("button", { type: "button", className: "drop", onclick: () => input.click() }, n.file && n.type !== "clip" ? el("img", { src, alt: n.file.label }) : el("b", {}, n.file ? tr("Đổi file") : label), n.file ? el("span", { className: "clip" }, n.file.label) : null)];
}
/** Nhận âm thanh, hoặc video thì chỉ lấy phần tiếng. Đọc thử trên máy trước, file hỏng hay im lặng thì không tải lên. */
function voicePick(n) {
  const input = el("input", { type: "file", accept: "audio/wav,audio/mpeg,video/mp4,video/quicktime", hidden: true });
  input.onchange = async () => {
    const file = input.files[0];
    if (!file) return;
    toast(tr`Đang tải lên ${file.name}…`);
    const done = await attempt(async () => {
      const sound = await soundOf(file), whole = /\.(mp3|wav)$/i.test(file.name);
      return { ...await api(host.uploads, { method: "POST", body: whole ? file : sound.blob }), seconds: whole ? sound.full : sound.seconds };
    }, tr("Đã tải lên."));
    if (!done) return;
    if (done.type !== "audio") { toast(tr("File không đúng loại của khối này."), true); return; }
    n.file = { name: done.name, label: file.name, seconds: Math.round(done.seconds * 10) / 10 };
    keep();
    if (ui && find(n.id)) mount(n);
  };
  return [input, n.file ? el("audio", { src: `/media/uploads/${n.file.name}`, controls: true, preload: "metadata" }) : null,
    el("button", { type: "button", className: "drop", onclick: () => input.click() }, el("b", {}, n.file ? tr("Đổi file") : tr("Chọn file giọng nói")), el("span", { className: "clip" }, n.file ? tr`${n.file.label}, ${n.file.seconds} giây` : tr("MP3, WAV, hoặc video để lấy tiếng")))];
}
const BODY = {
  character: (n) => { const name = el("input", { type: "text", value: n.title, maxLength: 40, placeholder: tr("Tên, ví dụ: Lan"), "aria-label": tr("Tên nhân vật") }); name.oninput = () => { n.title = name.value; keep(); };
    return [filePick(n, "image/png,image/jpeg", tr("Chọn ảnh nhân vật 6 góc")), name, area(n, 3, tr("Đặc điểm phải giữ: tóc nâu dài buộc thấp, áo sơ mi trắng, quần jean xanh…"))]; },
  image: (n) => [filePick(n, "image/png,image/jpeg", tr("Chọn ảnh")), area(n, 2, tr("Ảnh này là gì? Ví dụ: thỏi son cô ấy cầm trên tay"))],
  clip: (n) => [filePick(n, "video/mp4,video/quicktime", tr("Chọn video mẫu")), el("p", { className: "hint" }, tr("Video tạo ra làm theo động tác và góc máy của file này."))],
  voice: (n) => { const name = el("input", { type: "text", value: n.title, maxLength: 40, placeholder: tr("Giọng của ai, ví dụ: Lan (không bắt buộc)"), "aria-label": tr("Giọng của ai") }); name.oninput = () => { n.title = name.value; keep(); };
    return [voicePick(n), name, field(tr("Dùng file này để"), select([["", tr("Lấy giọng, nói lời mới")], ["1", tr("Nói đúng lời trong file")]], n.exact ? "1" : "", (v) => { n.exact = !!v; keep(); mount(n); })),
      el("p", { className: "hint" }, n.exact ? tr("Mỗi cảnh một file, ngắn hơn số giây của cảnh.") : tr("Nên dài 5 tới 15 giây, chỉ có tiếng nói. Viết lời mới trong ngoặc kép ở khối Tạo video.")), el("p", { className: "hint" }, tr("Máy cố theo giọng này nhưng không chắc giống hoàn toàn. Nên thử một cảnh ngắn trước."))]; },
  text: (n) => [filePick(n, "image/png,image/jpeg", tr("Thêm ảnh bối cảnh (không bắt buộc)")), n.file ? button(tr("Bỏ ảnh"), () => { n.file = null; keep(); mount(n); }, "text") : null, area(n, 5, tr("Bối cảnh, ánh sáng, phong cách dùng chung. Ví dụ: quán cà phê sáng, nắng dịu, quay bằng điện thoại thật."))],
  video: (n) => {
    const p = engine(n);
    if (!p) return el("p", { className: "notice" }, host.none);
    const { ratios } = p;
    if (!ratios.includes(n.ratio)) n.ratio = ratios[0];
    if (!p.durations.includes(n.duration)) n.duration = p.durations.reduce((a, b) => Math.abs(b - n.duration) < Math.abs(a - n.duration) ? b : a);
    const sound = el("input", { type: "checkbox", checked: n.audio, onchange: () => { n.audio = sound.checked; keep(); } });
    return [area(n, 4, tr("Hành động trong cảnh này. Ví dụ: cô ấy ngồi xuống cạnh cửa sổ, cầm ly cà phê lên và mỉm cười.")),
      !host.pickModel ? el("p", { className: "hint" }, tr`Mô hình: ${p.name}`) : field(tr("Mô hình"), select(engines().map((x) => [x.id, x.name]), p.id, (v) => { n.provider = v; keep(); mount(n); })),
      el("div", { className: "fl-pair" }, field(tr("Số giây"), select(p.durations.map((d) => [d, tr`${d} giây`]), n.duration, (v) => { n.duration = Number(v); keep(); drawResult(n); })), field(tr("Khung hình"), select(ratios.map((r) => [r, r]), n.ratio, (v) => { n.ratio = v; keep(); }))),
      p.audio ? el("label", { className: "check" }, sound, el("span", {}, tr("Có tiếng"))) : null, el("div", { className: "fl-result" })];
  },
  join: () => el("div", { className: "fl-result" }),
};

// --- Tạo video ----------------------------------------------------------------------------------------

const engines = () => host.engines();
const engine = (n) => engines().find((p) => p.id === n.provider) || engines()[0];

/** Đổi khi cảnh cho mượn giọng đổi, để dòng "Giữ giọng" được vẽ lại. */
const voiceMark = (n) => [!!n.voice, inputs(n).some((x) => x.type === "voice"), speaker({ id: n.id, voice: true })?.id];

function drawResult(n) {
  const slot = boxes.get(n.id)?.querySelector(".fl-result"), p = engine(n);
  if (!slot || !p) return;
  const job = jobOf(n), price = host.price(p, n.duration), error = errors.get(n.id) || "";
  // Chỉ vẽ lại khi có gì đổi, để video đang xem không bị ngắt.
  const shown = job?.video_url ? { id: job.id, src: job.video_url } : !job && n.sample ? { id: n.sample, src: `/media/uploads/${n.sample}` } : null;
  const mark = JSON.stringify([n.gone, job?.keep_until, job?.keep_flow, n.sample, job?.id, job?.status, job?.progress, job?.stage, busy, price, error, !!waits(n), stale(n), lost(n), before(n)?.id, voiceMark(n)]);
  if (slot.dataset.mark === mark) return;
  slot.dataset.mark = mark;
  const film = !shown ? null : slot.querySelector("video")?.dataset.job === shown.id ? slot.querySelector("video") : el("video", { src: shown.src, controls: true, preload: "metadata", playsInline: true });
  if (film) film.dataset.job = shown.id;
  const from = speaker({ id: n.id, voice: true });  // cảnh sẽ cho mượn giọng nếu tích
  const same = from && el("input", { type: "checkbox", checked: !!n.voice, disabled: !!waits(n), onchange: () => { n.voice = same.checked; keep(); videos().forEach(drawResult); } });
  const keepVoice = from ? el("label", { className: "check", title: tr("Lấy tiếng trong video của cảnh đó gửi kèm làm giọng mẫu. Máy cố theo nhưng không chắc giống hoàn toàn.") }, same, el("span", {}, tr`Giữ giọng của ${label(from)}`)) : null;
  const make = button(busy === n.id ? tr("Đang chuẩn bị…") : `${job ? tr("Tạo lại") : tr("Tạo video")}${price}`, () => create(n), job?.video_url ? "ghost" : "primary", { disabled: !!busy || !!waits(n) || !!job && isActive(job) });
  const queued = waits(n);
  const old = !queued && stale(n) ? el("p", { className: "notice" }, tr`Bản cũ: ${label(inputs(n).find((x) => x.type === "video"))} đã đổi nên cảnh này không còn nối khớp. Tạo lại để khớp.`) : null;
  const left = lost(n) ? el("p", { className: "notice" }, tr("Cảnh này đang chờ gửi thì trang bị tải lại, nên chưa gửi và chưa mất tiền. Bấm Chạy tiếp ở góc trên.")) : null;
  const given = film && !job ? el("p", { className: "hint" }, tr("Video của mẫu. Bấm Tạo video để có bản của bạn.")) : null;
  const gone = n.gone && !job && !queued ? el("p", { className: "notice" }, tr("Video của cảnh này đã bị xoá khỏi máy chủ. Muốn có lại thì phải tạo mới và trả tiền.")) : null;
  const parts = [film && job ? host.kept?.(job) : null, gone, given, left, old, queued ? el("p", { className: "notice" }, queued.prev ? tr`Chờ ${label(queued.prev)} xong rồi tự gửi.` : tr("Sắp gửi…")) : null, job && !film && !queued ? statusTag(job.status) : null, job && !film && !queued ? host.status(job) : null, error ? el("p", { className: "error", role: "alert" }, error) : null, keepVoice, make].filter(Boolean);
  if (film && film.parentNode === slot) { while (slot.lastChild !== film) slot.lastChild.remove(); while (slot.firstChild !== film) slot.firstChild.remove(); slot.append(...parts); }
  else slot.replaceChildren(...[film, ...parts].filter(Boolean));
}

const VOICE = () => tr("chỉ để tham khảo tông giọng, ví dụ trầm hay cao, ấm hay sáng. Không lấy lời, ngôn ngữ, tốc độ hay cách đọc trong file. Lời nói và nhịp nói theo phần Hành động.");
/** Gom mọi thứ nối vào khối thành một yêu cầu. Chưa gọi máy chủ. */
function plan(n, p) {
  const from = inputs(n), images = [], clips = [], sounds = [], lines = [], traits = [], modes = p.modes, before = [], lender = speaker(n);
  if (!n.text.trim()) throw new Error(tr("Viết hành động cho cảnh này trước."));
  for (const x of from) {
    if (["character", "image", "clip", "voice"].includes(x.type) && !x.file) throw new Error(tr`Khối "${TYPES[x.type].name}" đang nối vào chưa có file.`);
    if (x.type === "character") {
      const name = x.title.trim();
      images.push(x.file.name);
      lines.push(tr`@image${images.length} là ảnh tham chiếu của nhân vật${name && ` "${name}"`}; mọi góc trong ảnh đều là cùng một người. Giữ đúng khuôn mặt, tóc, dáng người và trang phục này trong suốt video.`);
      if (x.text.trim()) traits.push(name ? tr`Đặc điểm phải giữ của ${name}: ${x.text.trim()}` : tr`Đặc điểm phải giữ: ${x.text.trim()}`);
    } else if (x.type === "image") {
      images.push(x.file.name);
      lines.push(tr`@image${images.length} là ${x.text.trim() || tr("ảnh tham chiếu")}. Giữ đúng hình dáng và màu sắc.`);
    } else if (x.type === "clip") {
      clips.push(x.file.name);
      lines.push(tr`@video${clips.length} là video mẫu: làm theo động tác, góc máy và nhịp của video này, không lấy khuôn mặt hay trang phục của người trong đó.`);
    } else if (x.type === "voice") {
      const who = x.title.trim();
      if (x.exact && x.file.seconds > n.duration) throw new Error(tr`File giọng dài ${x.file.seconds} giây, cảnh này chỉ ${n.duration} giây. Tăng số giây hoặc cắt ngắn file.`);
      sounds.push(x.file.name);
      lines.push(x.exact ? tr`@Audio ${sounds.length} là lời thoại${who && ` "${who}"`}: nhân vật nói đúng nguyên văn lời và giọng trong file này, miệng khớp theo từng chữ.` : tr`@Audio ${sounds.length} là giọng nói mẫu${who && ` "${who}"`}: ${VOICE()}`);
    } else if (x.type === "text") {
      if (x.file) {
        images.push(x.file.name);
        lines.push(tr`@image${images.length} là ảnh bối cảnh: giữ đúng địa điểm, cách bày trí và ánh sáng. Không lấy người có trong ảnh này.`);
      }
      if (x.text.trim()) traits.push(tr`Bối cảnh và phong cách: ${x.text.trim()}`);
    } else {
      before.push(x);
      images.push(null);  // khung hình cuối, lấy sau
      lines.push(tr`@image${images.length} là khung hình cuối của cảnh trước: bắt đầu tiếp từ đó, giữ bối cảnh, ánh sáng và vị trí.`);
    }
  }
  if (lender) lines.push(tr`@Audio ${sounds.length + 1} là giọng nói mẫu${""}: ${VOICE()}`);  // tiếng của cảnh đó, lấy lúc gửi
  const talks = !!lender || sounds.length > 0;
  if (talks && p.audio && !n.audio) throw new Error(tr("Cảnh này đang tắt tiếng nên không dùng được giọng nói. Tích Có tiếng trước."));
  if (talks && !images.length && !clips.length) throw new Error(tr("Giọng nói phải đi kèm ít nhất một ảnh hoặc video mẫu. Nối thêm khối Nhân vật."));
  if (talks && clips.length) lines.push(tr("Không lấy giọng nói trong video mẫu."));
  if (before.length > 1) throw new Error(tr("Chỉ nối được một cảnh trước vào mỗi cảnh."));
  let mode = !images.length && !clips.length ? "text_to_video" : images.length === 1 && before.length && !clips.length && !talks ? "image_to_video" : "reference_to_video";
  if (!modes.includes(mode)) mode = images.length === 1 && !clips.length && !talks && modes.includes("image_to_video") ? "image_to_video" : null;
  if (!mode) throw new Error(tr`${p.name} không nhận kiểu nối này. Hãy chọn model khác hoặc gỡ bớt dây.`);
  // Tạo từ một ảnh thì ảnh đó là khung hình đầu, không cần gọi tên từng ảnh.
  return { mode, images, clips, sounds, lender, before: before[0], prompt: [...(mode === "reference_to_video" ? lines : []), ...traits, traits.length || lines.length ? tr`Hành động: ${n.text.trim()}` : n.text.trim()].join("\n") };
}

/** Chốt lại mọi thứ của một cảnh lúc chủ xem giá. Sửa bảng sau đó không làm đổi thứ đã đồng ý trả tiền. */
function orderOf(n) {
  const p = engine(n);
  if (!p) throw new Error(host.none);
  const { mode, images, clips, sounds, lender, before, prompt } = plan(n, p);
  if (prompt.length > host.maxPrompt()) throw new Error(tr`Các phần chữ cộng lại dài hơn ${host.maxPrompt().toLocaleString(LOCALE)} ký tự.`);
  return { p, before, lender, images, body: { mode, prompt, ratio: n.ratio, duration: n.duration, provider: p.id, ref_videos: clips, ref_audios: sounds, ...(p.audio ? { audio: n.audio } : {}) } };
}
/** Tối đa 15 giây tiếng của một cảnh đã xong, làm giọng mẫu cho cảnh sau. Lỗi ở đây là trước khi gửi, chưa mất tiền. */
async function voiceFrom(n) {
  const url = jobOf(n)?.video_url;
  if (!url) throw new Error(tr`${label(n)} chưa có video để lấy giọng.`);
  const file = await fetch(url);
  if (!file.ok) throw new Error(tr`${label(n)} chưa có video để lấy giọng.`);
  return (await soundOf(await file.blob(), 15).catch(() => { throw new Error(tr`${label(n)} không có tiếng để lấy giọng. Bỏ tích Giữ giọng rồi chạy lại.`); })).blob;
}
/** Gửi một cảnh đã được đồng ý giá. */
async function send(n, order, cost) {
  const images = [...order.images];
  if (order.before) images[images.indexOf(null)] = (await api(host.uploads, { method: "POST", body: await lastFrame(jobOf(order.before).video_url) })).name;
  const ref_audios = [...order.body.ref_audios];
  if (order.lender) ref_audios.push((await api(host.uploads, { method: "POST", body: await voiceFrom(order.lender) })).name);
  // Giữ mã chống trùng tới khi máy chủ nhận: bấm lại sau khi đứt mạng không tạo thêm video thứ hai.
  n.request ||= crypto.randomUUID();
  keep();
  const job = await host.submit({ request_id: n.request, ...order.body, images, ref_audios }, cost);
  delete n.request;
  n.job = job.id;
  delete n.gone;
  n.after = order.before?.job || null;  // video này nối theo bản nào của cảnh trước
  jobs.set(job.id, job);
  keep();
}

async function create(n) {
  errors.delete(n.id);
  busy = n.id;
  videos().forEach(drawResult);
  try {
    const order = orderOf(n), { p } = order;
    const prev = order.before, later = !!prev && (!!waits(prev) || !!jobOf(prev) && isActive(jobOf(prev)));
    if (prev && !later && !jobOf(prev)?.video_url) throw new Error(tr`${label(prev)} nối vào đây chưa có video. Tạo ${label(prev)} trước.`);
    const about = [label(n), p.name, tr`${n.duration} giây`, n.ratio, tr`${order.images.length} ảnh`, ...(order.body.ref_videos.length ? [tr`${order.body.ref_videos.length} video mẫu`] : []), ...(order.lender || order.body.ref_audios.length ? [tr("có giọng mẫu")] : [])].join(", ");
    const cost = await host.confirm(n, order, later ? tr`${about}. Tự gửi khi ${label(prev)} xong, nhớ giữ trang mở` : about, await host.rules(order));
    if (cost === null) return;
    if (later) { queue({ n, order, cost }); return; }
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
  drawJoins(); drawRun(); drawState();
}

// --- Chạy nhiều cảnh ----------------------------------------------------------------------------------

function drawRun() {
  if (!ui) return;
  const left = unsent(), sent = run?.orders.filter((o) => o.state === "sent").length || 0, done = run?.orders.filter((o) => o.state === "done").length || 0;
  const mark = JSON.stringify([left, sent, done, run?.orders.length, busy, videos().filter(lost).length]);
  if (ui.run.dataset.mark === mark) return;
  ui.run.dataset.mark = mark;
  ui.run.replaceChildren(...(left || sent ? [el("span", { className: "hint" }, [tr`Đã xong ${done}/${run.orders.length}`, tr`đang tạo ${sent}`, left ? tr`chờ gửi ${left}` : null].filter(Boolean).join(", ")), left ? button(tr("Dừng phần chưa gửi"), () => { settleWaiting(tr("Đã dừng trước khi gửi, chưa mất tiền.")); }, "danger") : null].filter(Boolean)
    : [button(videos().some(lost) ? tr`Chạy tiếp ${videos().filter(lost).length} cảnh` : tr("Chạy"), chooseRun, "primary", { disabled: !!busy })]));
}
function settleWaiting(why) {
  for (const o of run.orders.filter((x) => x.state === "wait")) { o.state = "skipped"; delete o.n.pending; errors.set(o.n.id, why); }
  keep();
  redraw();
}

/** Bảng chọn cảnh: tích cảnh muốn chạy, xem tổng tiền rồi mới gửi. */
async function chooseRun() {
  if (!videos().length) { toast(tr("Chưa có khối Tạo video nào."), true); return; }
  busy = "run";
  redraw();
  const rows = [], notes = new Set(), quotes = new Map(), balances = new Map();
  let halt = false;
  try {
    await load(true);
    await host.today();
    for (const n of videos()) {
      const row = { n, job: jobOf(n), problem: "", cost: 0, on: false };
      rows.push(row);
      if (row.job && isActive(row.job)) { row.problem = tr("đang tạo"); continue; }
      try {
        row.order = orderOf(n);
        // Bảng dùng chung một đoạn chữ cho mọi cảnh: một cảnh bị chặn thì dừng xét, để không tính thành nhiều lần vi phạm.
        if (halt) throw new Error(tr("chưa kiểm tra, sửa cảnh bị lỗi ở trên trước"));
        try { (await host.rules(row.order)).forEach((w) => notes.add(w)); } catch (e) { halt = true; throw e; }
        const { p } = row.order, key = `${p.id}/${n.duration}`;
        if (!quotes.has(key)) quotes.set(key, await host.quote(p, n.duration));
        const q = quotes.get(key);
        row.cost = q.cost;
        row.pool = q.pool;
        if (q.pool) balances.set(q.pool, q);
        row.on = videos().some(lost) ? lost(n) : !row.job && !n.gone;  // cảnh đã có video, đã bị xoá hoặc lần trước bị lỗi thì chủ tự tích nếu muốn tạo lại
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
    return !prev || from.on || jobOf(prev)?.video_url || jobOf(prev) && isActive(jobOf(prev)) ? "" : tr`cần ${label(prev)} trước`;
  };
  const chosen = () => rows.filter((r) => r.on);
  const prune = () => { for (let changed = true; changed;) { changed = false; for (const r of rows) if (r.on && stuck(r)) { r.on = false; changed = true; } } };  // bỏ một cảnh thì các cảnh nối sau nó cũng bỏ
  const pickAll = () => { for (const r of rows) r.on = !r.problem; prune(); return chosen().length; };
  const first = rows.map((r) => r.on), can = pickAll();  // số cảnh chạy được nếu chọn hết
  rows.forEach((r, i) => { r.on = first[i]; });
  const every = el("input", { type: "checkbox", onchange: () => { if (every.checked) pickAll(); else rows.forEach((r) => { r.on = false; }); draw(); } }), everyText = el("b");
  const agree = el("input", { type: "checkbox", onchange: () => draw() }), rights = el("label", { className: "check", hidden: true }, agree, el("span", {}, host.consent || ""));
  const go = button("", () => { const picked = chosen(); box.close(); start(picked); }, "primary");
  const draw = () => {
    prune();
    list.replaceChildren(...rows.map((r) => {
      const why = stuck(r), prev = r.order?.before, tick = el("input", { type: "checkbox", checked: r.on, disabled: !!why, onchange: () => { r.on = tick.checked; draw(); } });
      const note = why ? tr`Chưa chạy được: ${why}` : prev && (rowOf(prev).on || !jobOf(prev)?.video_url) ? tr`Tự gửi sau khi ${label(prev)} xong` : r.job?.video_url ? tr("Đã có video, tích để tạo lại") : r.job ? tr("Lần trước chưa thành công, tích để tạo lại") : r.n.gone ? tr("Video đã bị xoá, tích để tạo lại") : tr("Chưa tạo");
      return el("li", {}, el("label", { className: "fl-pick" }, tick, el("span", {}, el("b", {}, `${label(r.n)}. `), r.n.text.trim().slice(0, 70) || tr("(chưa viết hành động)"), el("span", { className: "hint" }, `${r.order ? tr`${r.order.p.name}, ${r.n.duration} giây. ` : ""}${note}`)), el("b", { className: "num" }, r.order ? host.money(r.cost) : "")));
    }));
    const on = chosen().length;
    every.checked = on > 0 && on === can;
    every.indeterminate = on > 0 && on < can;
    every.disabled = !can;
    everyText.textContent = tr`Chọn hết (${on}/${rows.length} cảnh)`;
    const picked = chosen(), total = picked.reduce((t, r) => t + r.cost, 0), seconds = picked.reduce((t, r) => t + r.n.duration, 0);
    const short = [...balances.values()].filter((b) => picked.filter((r) => r.pool === b.pool).reduce((t, r) => t + r.cost, 0) > b.have + 1e-9);
    const joins = graph.nodes.filter((x) => x.type === "join"), loose = joins.length ? rows.filter((r) => !graph.wires.some((w) => w.from === r.n.id && joins.some((j) => j.id === w.to))) : [];
    sum.replaceChildren(el("div", { className: "between" }, el("span", {}, tr`Tổng ${picked.length} cảnh, ${seconds} giây`), el("b", { className: "num" }, host.total(total))));
    warn.replaceChildren(...[...notes, ...short.map((b) => tr`${b.name} còn ${host.money(b.have)}, không đủ cho các cảnh đã chọn. Bỏ bớt hoặc nạp thêm.`),
      total ? host.limit(total, picked.length) : null,
      loose.length ? tr`${loose.map((r) => label(r.n)).join(", ")} chưa nối vào khối Ghép video nên sẽ không có trong video cuối.` : null].filter(Boolean).map((t) => el("p", { className: "notice" }, t)));
    go.textContent = total ? tr`Trả ${(host.approx || "") + host.money(total)} và chạy ${picked.length} cảnh` : tr`Chạy ${picked.length} cảnh`;
    const files = !!host.consent && picked.some((r) => r.order.images.length || r.order.body.ref_videos.length || r.order.body.ref_audios.length);
    rights.hidden = !files;
    go.disabled = !picked.length || short.length > 0 || files && !agree.checked;
  };
  const box = openDialog(tr("Chạy các cảnh"), el("p", { className: "hint" }, tr("Bỏ dấu cảnh chưa muốn chạy; sau này vẫn bấm riêng ở khối đó được.")), el("label", { className: "fl-pick fl-every" }, every, everyText), list, sum, warn, rights,
    el("p", { className: "hint" }, tr("Các cảnh rời chạy cùng lúc. Giữ trang mở tới khi gửi hết. Video hỏng không tự chạy lại. Đã gửi thì không huỷ được.")), el("div", { className: "actions end" }, button(tr("Thôi"), () => box.close()), go));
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
    let room = mine.orders.some((o) => o.state === "wait") ? await host.room().catch(() => 0) : 0;
    for (const o of mine.orders) {
      if (o.state !== "wait" || room < 1) continue;
      if (o.prev) {
        const from = mine.orders.find((x) => x.n === o.prev);
        if (from && live(from) || jobOf(o.prev) && isActive(jobOf(o.prev))) continue;
        if (from && from.state !== "done" || !jobOf(o.prev)?.video_url) { o.state = "skipped"; delete o.n.pending; keep(); errors.set(o.n.id, tr("Cảnh trước chưa thành công nên cảnh này chưa gửi, chưa mất tiền.")); continue; }
      }
      room--;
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
    await Promise.all(watch.map(async (n) => { const job = await api(`${host.jobs}/${n.job}`).catch(() => null); if (job) jobs.set(job.id, job); }));
    for (const o of mine.orders) if (o.state === "sent" && !isActive(jobOf(o.n))) o.state = jobOf(o.n).video_url ? "done" : "failed";
    redraw();
  }
  const good = mine.orders.filter((o) => o.state === "done").length;
  toast(good === mine.orders.length ? tr`Đã chạy xong ${good} cảnh.` : tr`Xong ${good} trên ${mine.orders.length} cảnh. Xem lý do ở từng khối.`, good < mine.orders.length);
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
  const old = ready.filter(stale), says = (x) => waits(x) ? tr("chờ tới lượt") : coming(x) ? tr("đang tạo") : old.includes(x) ? tr("bản cũ, nên tạo lại") : ready.includes(x) ? "xong" : tr("chưa có video");
  const mark = JSON.stringify(parts.map((x) => [x.id, x.job, label(x), says(x)]));
  if (slot.dataset.mark === mark) return;
  slot.dataset.mark = mark;
  const problem = el("p", { className: "error", role: "alert", hidden: true }), film = el("div");
  if (n.sample && !parts.some((x) => x.job)) film.append(el("video", { src: `/media/uploads/${n.sample}`, controls: true, preload: "metadata", playsInline: true }), el("p", { className: "hint" }, tr("Video ghép của mẫu.")));
  const join = async () => {
    go.disabled = true;
    problem.hidden = true;
    joining.add(n.id); glow();
    try {
      const r = await fetch(host.join, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ ids: parts.map((x) => x.job) }) });
      if (!r.ok) { const { detail } = await r.json().catch(() => ({})); throw new Error(typeof detail === "string" ? srv(detail) : tr`Lỗi ${r.status}`); }
      const src = URL.createObjectURL(await r.blob());
      film.replaceChildren(el("video", { src, controls: true, playsInline: true }), el("a", { className: "ghost", href: src, download: `quy-trinh-${parts.length}.mp4` }, tr("Tải MP4")));
    } catch (e) { problem.textContent = e.message; problem.hidden = false; }
    go.disabled = false;
    joining.delete(n.id); glow();
  };
  const go = button(old.length ? tr("Vẫn ghép với bản cũ") : tr("Ghép thành một video"), join, "primary", { disabled: !all });
  if (all && !old.length) joiners.set(n.id, join); else joiners.delete(n.id);
  slot.replaceChildren(parts.length ? el("ol", { className: "fl-order" }, parts.map((x, i) => el("li", {}, `${i + 1}. ${label(x)}: ${says(x)}`))) : el("p", { className: "hint" }, tr("Nối các cảnh vào đây theo thứ tự muốn ghép.")),
    el("p", { className: "hint" }, parts.length > 1 && !all ? tr`Còn thiếu ${parts.length - ready.length} cảnh. Đủ cảnh thì ghép được, không mất tiền.` : tr("Ghép không mất tiền. Cảnh nối vào trước đứng trước.")), go, problem, film);
}
