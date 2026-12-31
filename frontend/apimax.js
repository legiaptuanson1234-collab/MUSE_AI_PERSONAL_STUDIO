// APIMax (nguồn của Muse 2.0 Flash): API Key, số dư và xác nhận trả tiền. Chỉ trang của chủ dùng.
import { api, attempt, button, confirmBox, el, field, leaveDemo, openDialog, provider, providerTag, state, toast, usd, vnd, when } from "./ui.js";

export let max = null;
let asked = 0;

export async function refresh(force = false) {
  asked = Date.now();
  max = await api(`/api/apimax/refresh${force ? "?force=true" : ""}`, { method: "POST" });
  await reload();
  return max;
}
export const stale = () => Date.now() - asked > 45000;
async function reload() {
  [state.config, state.settings] = await Promise.all([api("/api/config"), api("/api/settings")]);
  await leaveDemo();
  document.dispatchEvent(new Event("settings-changed"));
}
async function change(path, options) {
  max = await api(path, options);
  await reload();
  return max;
}

export const credits = (n) => `${n.toLocaleString("vi-VN", { maximumFractionDigits: 4 })} credit`;
export function priceText() {
  const p = max?.price;
  if (!p) return "Đang đọc trạng thái…";
  return `Trang APIMax ghi ${usd(p.listed)} mỗi giây (đọc ngày ${p.checked_on}). Video thật ngày 31/12/2026 bị trừ 0,00214, nên Studio tính ${usd(p.usd_per_second)}.`;
}
const row = (label, value, note) => el("div", { className: "between" }, el("span", {}, label), el("span", { className: "num" }, value, note ? el("p", { className: "hint" }, note) : null));

/** Hộp xác nhận. Trả về số USD người dùng đồng ý, hoặc null. */
export async function confirmPaid(duration, summary, notes = []) {
  const q = await api(`/api/apimax/quote?duration=${duration}`, { method: "POST" });
  const yes = await new Promise((resolve) => {
    let answer = false;
    const box = openDialog("Tạo video trả phí bằng APIMax?", el("div", { className: "stack tight" },
      el("p", {}, `Một video: ${summary}.`), ...notes.map((n) => el("p", { className: "notice" }, n)),
      row("Giá mỗi giây", usd(q.usd_per_second)), row("Thời lượng", `${duration} giây`),
      el("div", { className: "total" }, row("Chi phí ước tính", usd(q.cost_usd), vnd(q.cost_usd))),
      row("Số dư", credits(q.balance.available)),
      el("p", { className: "hint" }, `${priceText()} APIMax tính theo số giây thật của video. Video hỏng không bị trừ tiền, theo tài liệu của họ. Đã gửi thì không huỷ được.`)),
    el("div", { className: "actions end" }, button("Không", () => box.close()), button(`Trả khoảng ${usd(q.cost_usd)} và tạo video`, () => { answer = true; box.close(); }, "primary")));
    box.addEventListener("close", () => resolve(answer), { once: true });
  });
  return yes ? q.cost_usd : null;
}

// --- Cài đặt -----------------------------------------------------------------------------------

let box = null;
export function panel() {
  box = el("div", { className: "stack tight" });
  const section = el("section", { className: "panel form", id: "apimax" }, box);
  draw();
  attempt(() => refresh()).then(draw);
  return section;
}
export function leave() { box = null; }
const act = (work) => async (event) => {
  const b = event.currentTarget;
  b.disabled = true;
  const result = await attempt(work);
  b.disabled = false;
  if (result) draw();
};
const link = (href, text) => el("a", { href, target: "_blank", rel: "noopener noreferrer" }, text);

function draw() {
  if (!box) return;
  const p = provider("apimax");
  if (!max) { box.replaceChildren(el("h2", {}, p.name), el("p", { className: "hint" }, "Đang đọc trạng thái…")); return; }
  const a = max, b = a.balance;
  const missing = a.blockers.filter((x) => x !== "Bạn chưa bật");
  const fine = ["connected", "not_checked"].includes(a.connection.state);
  box.replaceChildren(...[
    el("div", { className: "between" }, el("h2", {}, p.name), providerTag(p)),
    el("p", { className: "hint" }, "Nguồn thứ hai, rẻ hơn. Khách không thấy tên này. Mở bán cho khách dưới tên Muse 2.0 Flash ở trang Giá và nhận tiền. ", link(a.keys_url, "Trang tạo key"), " · ", link(a.model_url, "Trang model")),
    keyForm(a),
    a.has_key ? el("div", { className: "stack tight" },
      el("div", { className: "between" }, el("p", { className: fine ? "" : "error" }, a.connection.message), button("Kiểm tra kết nối", act(() => refresh(true)))),
      b ? el("p", {}, `Số dư: ${credits(b.available)}`, el("span", { className: "hint" }, `, đọc lúc ${when(b.checked_at)}. Kiểm tra kết nối không mất tiền.`)) : null) : null,
    el("div", {}, el("b", {}, "Giá"), el("p", { className: "hint" }, priceText())),
    el("div", { className: "between" }, el("div", {}, el("b", {}, "Cho phép tạo video trả tiền"), el("p", { className: "hint" }, a.enabled ? "Đang bật. Mỗi video vẫn hỏi lại chi phí trước khi gửi."
      : missing.length ? `Chưa bật được. Còn thiếu: ${missing.join("; ")}.` : "Đang tắt.")),
    el("button", { type: "button", className: "switch", role: "switch", "aria-checked": String(a.enabled), "aria-label": "Cho phép tạo video trả tiền bằng APIMax",
      onclick: act(async () => { await api("/api/providers/apimax/enabled", { json: { enabled: !a.enabled } }); return refresh(); }) }, el("i"))),
    el("p", { className: "notice" }, "Nên nạp ít để thử: trang APIMax không nêu tên đơn vị vận hành, và tiền đã nạp hầu như không được hoàn. Nếu mạng đứt đúng lúc gửi, Studio không gửi lại; bạn cần xem lịch sử trên trang APIMax."),
  ].filter(Boolean));
}

function keyForm(a) {
  const input = el("input", { type: "password", autocomplete: "off", spellcheck: false, required: true, placeholder: a.has_key ? "Dán key mới để thay" : "Dán API Key của APIMax vào đây" });
  return el("form", { className: "key-form", onsubmit: async (e) => {
    e.preventDefault();
    const key = input.value;
    input.value = "";
    if (a.has_key && a.active.length && !await confirmBox("Thay key khi video đang tạo?", "Video đang tạo cần key của đúng tài khoản đã gửi nó. Nếu key mới thuộc tài khoản khác, Studio sẽ không tải được video đó.", "Thay key", true)) return;
    if (!await attempt(() => change("/api/apimax/key", { method: "PUT", json: { api_key: key } }))) return;
    toast("Đã lưu key. Đang kiểm tra kết nối…");
    await attempt(() => refresh(true));
    draw();
  } }, field("API Key", input, a.has_key ? `Đã lưu một key trong ${a.key_store}. Studio không hiện lại key.` : `Key được mã hoá và cất trong ${a.key_store}, không nằm trong database của Studio.`),
  el("div", { className: "actions" }, el("button", { type: "submit", className: "primary" }, a.has_key ? "Thay key" : "Lưu key"),
    a.has_key ? button("Xoá key", async () => {
      if (!await confirmBox("Xoá API Key khỏi máy?", a.active.length ? "Đang có video chưa xong. Không có key, Studio không tải được video đó về." : "Video đã tải về không bị ảnh hưởng. Key trên trang APIMax vẫn còn cho tới khi bạn xoá ở đó.", "Xoá key", true)) return;
      if (await attempt(() => change("/api/apimax/key", { method: "DELETE" }), "Đã xoá key khỏi máy.")) draw();
    }, "danger") : null));
}
