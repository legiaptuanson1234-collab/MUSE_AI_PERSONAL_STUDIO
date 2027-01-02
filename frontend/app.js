// Khung ứng dụng: thanh bên, chuyển trang và vòng cập nhật chung.
import { api, attempt, confirmBox, el, icon, isActive, leaveDemo, provider, providerTag, state, masked, tell } from "./ui.js";
import * as costs from "./costs.js";
import * as create from "./create.js";
import * as dashboard from "./dashboard.js";
import * as flow from "./flow.js";
import * as edit from "./dungphim.js";
import * as library from "./library.js";
import * as prompts from "./prompts.js";
import * as queue from "./queue.js";
import * as settings from "./settings.js";
import * as shop from "./shop.js";
import * as stats from "./stats.js";
import * as guide from "./guide.js";
import * as video from "./video.js";

// Mỗi trang có open(main, arg) để dựng, và tuỳ chọn update(changed), leave().
const PAGES = {
  dashboard: ["Tổng quan", dashboard], stats: ["Thống kê", stats], create: ["Tạo video", create], flow: ["Quy trình", flow], queue: ["Hàng đợi", queue], edit: ["Dựng video", edit], library: ["Thư viện", library.gallery],
  history: ["Lịch sử", library.history], prompts: ["Prompt", prompts], costs: ["Chi phí", costs], settings: ["Cài đặt", settings], guide: ["Hướng dẫn", guide],
  inbox: ["Việc cần xử lý", shop.inbox], customers: ["Khách hàng", shop.customers], samples: ["Video mẫu", shop.samples], shop: ["Giá và nhận tiền", shop.shop],
};
const GROUPS = [["Làm video", ["dashboard", "create", "queue", "library", "edit"]], ["Quy trình", ["flow"]], ["Khách hàng", ["inbox", "customers", "samples", "shop"]], ["Quản lý", ["stats", "history", "prompts", "costs", "settings", "guide"]]];
const PICTURE = { customers: "users", samples: "star" };
const OLD_LINKS = { studio: "create", provider: "settings" };
const main = document.getElementById("main");
let page = null;
let signature = null;
let timer = null;

function buildNav() {
  const item = (id) => el("a", { href: `#${id}`, title: PAGES[id][0], "aria-label": PAGES[id][0] }, icon(PICTURE[id] || id), el("span", {}, PAGES[id][0]), ["queue", "inbox"].includes(id) ? el("b", { className: "count", id: `${id}-count`, hidden: true }) : null);
  document.getElementById("nav").replaceChildren(...GROUPS.flatMap(([title, ids]) => [el("span", { className: "nav-title" }, title), ...ids.map(item)]));
  const { user } = state.auth;
  document.getElementById("view-switch").replaceChildren(...(user ? [el("a", { className: "text", href: "/app.html", title: "Trang của khách" }, icon("swap"), el("span", {}, "Trang của khách")),
    el("button", { type: "button", className: "text", title: "Đăng xuất", onclick: logout }, icon("exit"), el("span", {}, `Đăng xuất (${masked(user.username)})`))] : [el("a", { className: "text", href: "/login.html", title: "Tạo tài khoản chủ" }, icon("users"), el("span", {}, "Tạo tài khoản chủ"))]));
}
async function logout() {
  if (!await confirmBox("Đăng xuất?", "Video đang tạo vẫn chạy tiếp.", "Đăng xuất")) return;
  await attempt(() => api("/api/auth/logout", { method: "POST" }));
  location.replace("/login.html");
}
function badge(id, n) {
  const node = document.getElementById(`${id}-count`);
  node.textContent = n;
  node.hidden = !n;
}
let counted = 0, todo = 0;
/** Số việc chờ chủ xử lý. Hiện cả trên tiêu đề tab để thấy khi đang ở trang khác. */
async function countTodo() {
  if (!state.auth.accounts_on || Date.now() - counted < 8000) return;
  counted = Date.now();
  const now = (await api("/api/admin/count")).todo;
  todo = now;
  badge("inbox", todo);
  document.title = `${todo ? `(${todo}) ` : ""}${state.settings.studio_name}`;
}

export function applySettings() {
  const { theme, studio_name } = state.settings;
  try { localStorage.setItem("studio-theme", theme); } catch { /* chỉ là bản nhớ tạm */ }
  const light = theme === "light" || (theme === "system" && matchMedia("(prefers-color-scheme: light)").matches);
  document.documentElement.dataset.theme = light ? "light" : "dark";
  document.getElementById("studio-name").textContent = studio_name;
  document.title = studio_name;
}

function renderEngine() {
  const p = provider(state.settings.provider);
  document.getElementById("engine-card").replaceChildren(el("span", { className: "hint" }, "Đang tạo bằng"), el("b", {}, p.name), providerTag(p));
}

async function route() {
  let [name, arg] = location.hash.slice(1).split("/");
  name = OLD_LINKS[name] || name;
  const target = name === "video" && /^[0-9a-f]{32}$/.test(arg) ? video : (PAGES[name] ||= PAGES.dashboard)[1];
  if (page === target && page.stay?.()) return;
  page?.leave?.();
  page = target;
  main.replaceChildren();
  main.className = `page page-${name || "dashboard"}`;
  for (const a of document.querySelectorAll("#nav a")) {
    if (a.hash === `#${name || "dashboard"}`) a.setAttribute("aria-current", "page"); else a.removeAttribute("aria-current");
  }
  window.scrollTo(0, 0);
  renderEngine();
  await attempt(() => target.open(main, arg));
  refresh();
}

let running = null;
/** Báo khi video của chủ rời hàng đợi. Video của khách thì khách tự được báo. */
async function announce() {
  const now = new Map(state.queue.jobs.filter((j) => isActive(j) && !j.user_name).map((j) => [j.id, j.code])), gone = [...(running || [])].filter(([id]) => !now.has(id));
  running = now;
  const done = (await Promise.all(gone.map(([id]) => api(`/api/jobs/${id}`).catch(() => null)))).filter((j) => j && ["completed", "failed"].includes(j.status));
  if (done.length === 1) tell(done[0].status === "completed" ? `Video ${done[0].code} đã xong.` : `Video ${done[0].code} bị lỗi.`, done[0].status === "failed");
  else if (done.length) { const bad = done.filter((j) => j.status === "failed").length; tell(`${done.length - bad} video đã xong${bad ? `, ${bad} video bị lỗi` : ""}.`, bad === done.length); }
}

/** Lấy hàng đợi rồi báo cho trang đang mở. changed = có tác vụ mới, đổi trạng thái hoặc vừa xong. */
export async function refresh() {
  clearTimeout(timer);
  let delay = 3000;
  try {
    state.queue = await api("/api/queue");
    const now = JSON.stringify([state.queue.paused, state.queue.note, state.queue.jobs.map((j) => [j.id, j.status])]);
    const changed = signature !== null && now !== signature;
    signature = now;
    await announce();
    badge("queue", state.queue.jobs.length);
    await countTodo();
    await page?.update?.(changed);
    if (state.queue.jobs.some(isActive) && !state.queue.paused || state.queue.running.length) delay = 1000;
  } catch { /* thông báo mất kết nối đã hiện; lần sau thử lại */ }
  clearTimeout(timer);
  timer = setTimeout(refresh, document.hidden ? 10000 : delay);
}

async function start() {
  try {
    [state.config, state.settings, state.auth] = await Promise.all([api("/api/config"), api("/api/settings"), api("/api/auth/state")]);
  } catch {
    setTimeout(start, 2000);
    return;
  }
  await attempt(leaveDemo);
  buildNav();
  applySettings();
  document.addEventListener("settings-changed", () => { applySettings(); renderEngine(); });
  document.addEventListener("jobs-changed", refresh);
  document.addEventListener("visibilitychange", () => { if (!document.hidden) refresh(); });
  window.addEventListener("hashchange", route);
  matchMedia("(prefers-color-scheme: light)").addEventListener("change", applySettings);
  await route();
}
start();
