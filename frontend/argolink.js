// ArgoLink (Muse Video 2): trạng thái, API Key, giá và xác nhận trả tiền. Key chỉ đi một chiều từ ô nhập tới Studio.
import { api, attempt, button, confirmBox, el, field, leaveDemo, openDialog, provider, providerTag, state, toast, usd, vnd, when } from "./ui.js";

export let argo = null;
let asked = 0;

/** Đọc giá và số dư. Studio tự giới hạn, không gọi ArgoLink quá 30 giây một lần trừ khi force. */
export async function refresh(force = false) {
  asked = Date.now();
  argo = await api(`/api/argolink/refresh${force ? "?force=true" : ""}`, { method: "POST" });
  await reload();
  return argo;
}
export const stale = () => Date.now() - asked > 45000;
async function reload() {
  [state.config, state.settings] = await Promise.all([api("/api/config"), api("/api/settings")]);
  await leaveDemo();
  document.dispatchEvent(new Event("settings-changed"));
}
async function change(path, options) {
  argo = await api(path, options);
  await reload();
  return argo;
}

const PRICE = { verified: "đúng giá đã công bố", changed: "ĐÃ ĐỔI so với giá Studio biết", unverified: "chưa xác minh" };
export function priceText() {
  const p = argo?.price;
  if (!p) return "Đang đọc giá…";
  if (p.state === "unverified") return `Chưa đọc được giá hiện tại nên chưa tạo được. ${p.problem || ""} Giá đọc ngày 30/12/2026 là ${usd(p.expected_usd_per_second)} mỗi giây, có thể đã cũ.`;
  return `${usd(p.usd_per_second)} mỗi giây, ${PRICE[p.state]}. Đọc lúc ${when(p.checked_at)}.`;
}

const row = (label, value, note) => el("div", { className: "between" }, el("span", {}, label), el("span", { className: "num" }, value, note ? el("p", { className: "hint" }, note) : null));

/** Hộp xác nhận với giá và số dư vừa đọc. Trả về số USD người dùng đồng ý, hoặc null. */
export async function confirmPaid(duration, summary, notes = []) {
  const q = await api(`/api/argolink/quote?duration=${duration}`, { method: "POST" });
  const yes = await new Promise((resolve) => {
    let answer = false;
    const box = openDialog("Tạo video trả phí?", el("div", { className: "stack tight" },
      el("p", {}, `Một video: ${summary}.`), ...notes.map((n) => el("p", { className: "notice" }, n)),
      q.price_state === "changed" ? el("p", { className: "notice" }, `Giá đã đổi: hiện là ${usd(q.usd_per_second)} mỗi giây, trước đây ${usd(argo.price.expected_usd_per_second)}. Chi phí bên dưới tính theo giá mới.`) : null,
      row("Giá mỗi giây", usd(q.usd_per_second)), row("Thời lượng", `${duration} giây`),
      el("div", { className: "total" }, row("Chi phí dự kiến", usd(q.cost_usd), vnd(q.cost_usd))),
      row("Tỷ giá", `1 USD = ${vnd(1)}`), row("Số dư khả dụng", usd(q.balance.available), q.balance.held ? `đang giữ ${usd(q.balance.held)}` : null),
      el("p", { className: "hint" }, `Giá đọc lúc ${when(q.price_checked_at)}, bản ${q.revision}. Tiền được giữ khi gửi, trừ khi video xong, và trả lại nếu video hỏng. Đã gửi thì không huỷ được.`)),
    el("div", { className: "actions end" }, button("Không", () => box.close()), button(`Trả ${usd(q.cost_usd)} và tạo video`, () => { answer = true; box.close(); }, "primary")));
    box.addEventListener("close", () => resolve(answer), { once: true });
  });
  return yes ? q.cost_usd : null;
}

const CHARGE = {
  none: "Không mất tiền", unknown: "Chưa rõ, hãy xem mục Requests ở trang nhà cung cấp", held: "Đang giữ tiền, chưa trừ", pending: "Đang đối chiếu với số dư ví",
  confirmed: "Đã xác nhận bằng số dư ví", estimated: "Ước tính theo bảng giá, APIMax không báo số tiền từng video", released: "0 USD, tiền giữ đã được trả lại", unmatched: "Chưa khớp với số dư ví",
};
const SOUND = { ok: "Có, đã kiểm tra", off: "Tắt theo lựa chọn", absent: "Không có tiếng", missing: "THIẾU: file không có tiếng", silent: "Có đường tiếng nhưng gần như im lặng", unchecked: "Có đường tiếng, chưa giải mã được", unexpected: "Có, dù bạn đã tắt" };
/** Các dòng chi tiết chỉ có ở video trả tiền. */
export function facts(job) {
  const c = job.cloud;
  if (!c) return [];
  const charge = c.charge || {};
  const a = c.audio;
  const actual = charge.state === "confirmed" ? usd(charge.billed_usd) : charge.state === "unmatched"
    ? [charge.billed_usd === null ? "Không rõ" : usd(charge.billed_usd), el("p", { className: "error" }, `Ví giảm ${charge.wallet_usd === undefined ? "không đọc được" : usd(charge.wallet_usd)}. ${charge.note}`)] : null;
  return [
    ["Âm thanh", a ? [SOUND[a.state], a.codec ? el("p", { className: "hint" }, `${a.codec.toUpperCase()}, ${a.sample_rate / 1000} kHz, ${a.channels} kênh${a.peak_db === null ? "" : `, đỉnh ${a.peak_db.toLocaleString("vi-VN")} dB`}`) : null] : job.provider === "apimax" ? "Chưa rõ, xem khi video xong" : job.options.audio === false ? "Tắt" : "Đã yêu cầu"],
    ["Chi phí dự kiến", [usd(c.estimate_usd ?? job.est_cost_usd), el("p", { className: "hint" }, vnd(c.estimate_usd ?? job.est_cost_usd))]],
    ["Tiền thật", charge.state === "estimated" ? [`khoảng ${usd(charge.billed_usd)}`, el("p", { className: "hint" }, charge.note || CHARGE.estimated)] : [actual, el("p", { className: actual ? "hint" : "" }, CHARGE[charge.state] || "Chưa gửi")]],
    ["Đã giữ", c.held_usd !== undefined ? usd(c.held_usd) : null],
    ["Credit đã giảm", charge.wallet_credits !== undefined ? charge.wallet_credits.toLocaleString("vi-VN", { maximumFractionDigits: 6 }) : null],
    ["Ví sau đó", charge.balance_after && charge.balance_after.held !== undefined ? `${usd(charge.balance_after.available)}, giữ ${usd(charge.balance_after.held)}` : null],
    ["Request ID", job.provider_job_id],
  ];
}
export const soundTag = (job) => job.cloud?.audio ? { ok: "có tiếng", off: "không tiếng", absent: "không tiếng", missing: "thiếu tiếng", silent: "tiếng im lặng", unchecked: "có tiếng", unexpected: "có tiếng" }[job.cloud.audio.state] : null;
/** Chi phí ngắn gọn cho hàng đợi và thư viện: không bao giờ gọi số ước tính là tiền đã trả. */
export function costLine(job) {
  if (!job.cloud && provider(job.provider)?.kind !== "cloud") return null;
  const charge = job.cloud?.charge || {};
  if (charge.state === "confirmed") return `đã trả ${usd(charge.billed_usd)}`;
  if (charge.state === "none" || charge.state === "released") return "không mất tiền";
  return `dự kiến ${usd(job.est_cost_usd)}`;
}
/** Huỷ một tác vụ, có cảnh báo riêng khi video trả tiền đã được gửi. */
export async function cancelJob(job) {
  const sent = job.cloud && job.submitted_at;
  if (sent && !await confirmBox("Ngừng theo dõi video này?", "Video đã gửi thì không huỷ được. Nó vẫn được tạo và vẫn bị tính tiền, chỉ là Studio không tự tải về nữa.", "Ngừng theo dõi", true)) return;
  await attempt(() => api(`/api/jobs/${job.id}/cancel${sent ? "?abandon=true" : ""}`, { method: "POST" }));
  document.dispatchEvent(new Event("jobs-changed"));
}
export const canFollow = (job) => !!job.cloud && !!job.provider_job_id && ["failed", "cancelled"].includes(job.status) && !["failed", "expired"].includes(job.cloud.remote_status);
export async function follow(job) {
  await attempt(() => api(`/api/jobs/${job.id}/follow`, { method: "POST" }), "Đang lấy lại video, không mất thêm tiền.");
  document.dispatchEvent(new Event("jobs-changed"));
}

// --- Cài đặt -----------------------------------------------------------------------------------

let box = null;
export function panel() {
  box = el("div", { className: "stack tight" });
  const section = el("section", { className: "panel form", id: "cloud-api" }, box);
  draw();
  attempt(() => refresh()).then(draw);
  return section;
}
const act = (work, done) => async (event) => {
  const b = event?.currentTarget;
  if (b) b.disabled = true;
  const result = await attempt(work, done);
  if (b) b.disabled = false;
  if (result) draw();
};

function draw() {
  if (!box) return;
  if (!argo) { box.replaceChildren(el("h2", {}, "Muse Video 2"), el("p", { className: "hint" }, "Đang đọc trạng thái…")); return; }
  const a = argo;
  const p = provider("argolink");
  const b = a.balance;
  box.replaceChildren(...[
    el("div", { className: "between" }, el("h2", {}, "Muse Video 2"), providerTag(p)),
    el("p", { className: "hint" }, "Video 720p gốc, 24 fps, 4 tới 30 giây, có tiếng. Trả tiền theo giây từ ví ArgoLink của bạn. Tên nhà cung cấp chỉ hiện ở mục này. ", el("a", { href: a.model_url, target: "_blank", rel: "noopener noreferrer" }, "Trang model và nơi tạo key")),
    keyForm(a),
    a.has_key ? el("div", { className: "stack tight" },
      el("div", { className: "between" }, el("p", { className: a.connection.state === "connected" || a.connection.state === "not_checked" ? "" : "error" }, a.connection.message), button("Kiểm tra kết nối", act(() => refresh(true)))),
      b ? el("dl", { className: "tiles" }, [["Khả dụng", b.available], ["Đang giữ", b.held], ["Tổng", b.total]].map(([k, v]) => el("div", { className: "tile" }, el("dt", {}, k), el("dd", {}, usd(v)), el("p", { className: "hint" }, vnd(v))))) : null,
      b ? el("p", { className: "hint" }, `Số dư đọc lúc ${when(b.checked_at)}. Kiểm tra kết nối không tạo video và không mất tiền.`) : null) : null,
    el("div", {}, el("b", {}, "Giá hiện tại"), el("p", { className: a.price.state === "verified" ? "hint" : "notice" }, priceText())),
    el("div", { className: "between" }, el("div", {}, el("b", {}, "Cho phép tạo video trả tiền"), el("p", { className: "hint" }, a.enabled ? "Đang bật. Mỗi video vẫn hỏi lại chi phí trước khi gửi."
      : a.blockers.length > 1 ? `Chưa bật được. Còn thiếu: ${a.blockers.filter((x) => x !== "Bạn chưa bật").join("; ")}.` : "Đang tắt.")),
    toggle("Cho phép tạo video trả tiền", a.enabled, act(async () => { await api("/api/providers/argolink/enabled", { json: { enabled: !a.enabled } }); await refresh(); return true; }))),
    el("div", { className: "between" }, el("div", {}, el("b", {}, "Chế độ thử"), el("p", { className: "hint" }, !a.test.on ? "Đã tắt. Được dùng ảnh, file tham chiếu và mọi thời lượng, vẫn từng video một."
      : a.test.used ? (a.test.passed ? "Video thử đã xong. Bạn có thể tắt chế độ này để tạo thêm." : "Lượt thử đã gửi, đang chờ kết quả.")
        : `Chỉ cho một video: từ mô tả, 4 giây, 16:9, 720p, có tiếng, tối đa ${usd(a.test.limit_usd)}. Đang bật thì khách chưa tạo được bằng Muse 2.0 Plus.`)),
    toggle("Chế độ thử", a.test.on, act(() => switchTrial(a)))),
    a.has_key && a.test.on && !a.test.used ? el("p", { className: "hint" }, "Thử lần đầu: kiểm tra kết nối, bật công tắc trả tiền, mở trang Tạo video, chọn Muse Video 2, viết prompt rồi bấm Generate Video. Studio hỏi lại giá trước khi gửi.") : null,
    el("p", { className: "hint" }, "Hạn mức của key và nạp tiền chỉ chỉnh được trên trang ArgoLink; Studio không đụng tới. Tạo hàng loạt trả tiền đang bị khoá.")].filter(Boolean));
}
/** Bật tắt lúc nào cũng được, chỉ hỏi lại khi việc đó ảnh hưởng tới tiền hoặc khách. */
async function switchTrial(a) {
  const on = !a.test.on;
  if (on && !await confirmBox("Bật chế độ thử?", "Khách sẽ thấy hệ thống đang bảo trì và không tạo được bằng Muse 2.0 Plus cho tới khi bạn tắt.", "Bật")) return null;
  if (!on && !a.test.passed && !await confirmBox("Tắt chế độ thử?", "Chưa có video thử nào tạo xong trên máy này, nên chưa chắc tạo được video thật. Tắt rồi thì bạn và khách tạo được video trả tiền bình thường. Nên tự tạo một video ngắn để kiểm tra trước khi gửi link cho khách.", "Tắt chế độ thử")) return null;
  return change("/api/argolink/test-mode", { json: { enabled: on, confirmed: true } });
}
const toggle = (label, on, onclick, disabled = false) => el("button", { type: "button", className: "switch", role: "switch", "aria-checked": String(on), "aria-label": label, disabled, onclick }, el("i"));

function keyForm(a) {
  const input = el("input", { type: "password", autocomplete: "off", spellcheck: false, required: true, placeholder: a.has_key ? "Dán key mới để thay" : "Dán Standard Key vào đây" });
  return el("form", { className: "key-form", onsubmit: async (e) => {
    e.preventDefault();
    const key = input.value;
    input.value = "";
    if (a.has_key && a.active.length && !await confirmBox("Thay key khi video đang tạo?", "Video đang tạo cần key của đúng tài khoản đã gửi nó. Nếu key mới thuộc tài khoản khác, Studio sẽ không tải được video đó.", "Thay key", true)) return;
    if (!await attempt(() => change("/api/argolink/key", { method: "PUT", json: { api_key: key } }))) return;
    toast("Đã lưu key. Đang kiểm tra kết nối…");
    await attempt(() => refresh(true));
    draw();
  } }, field("API Key", input, a.has_key ? `Đã lưu một key trong ${a.key_store}. Studio không hiện lại key.` : `Dùng Standard Key, không phải key chỉ đọc. Key được mã hoá và cất trong ${a.key_store}, không nằm trong database của Studio.`),
  el("div", { className: "actions" }, el("button", { type: "submit", className: "primary" }, a.has_key ? "Thay key" : "Lưu key"),
    a.has_key ? button("Xoá key", async () => {
      if (!await confirmBox("Xoá API Key khỏi máy?", a.active.length ? "Đang có video chưa xong. Không có key, Studio không tải được video đó về." : "Video đã tải về không bị ảnh hưởng. Key trên trang ArgoLink vẫn còn cho tới khi bạn xoá ở đó.", "Xoá key", true)) return;
      if (await attempt(() => change("/api/argolink/key", { method: "DELETE" }), "Đã xoá key khỏi máy.")) draw();
    }, "danger") : null));
}
export function leave() { box = null; }
