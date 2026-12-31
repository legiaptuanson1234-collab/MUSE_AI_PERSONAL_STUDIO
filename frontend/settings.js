// Cài đặt: chung, GPU, lưu trữ, nhà cung cấp.
import { adopt, api, attempt, button, bytes, el, field, gb, head, KIND, provider, providerTag, select, selectable, state, usable } from "./ui.js";
import { meter } from "./dashboard.js";
import { leave as leaveArgo, panel as argolink } from "./argolink.js";
import { leave as leaveMax, panel as apimax } from "./apimax.js";
export const leave = () => { leaveArgo(); leaveMax(); };

const WORKER = { busy: "Đang tạo video", idle: "Đã nạp, đang chờ việc kế tiếp", stopped: "Chưa nạp, không giữ VRAM" };
let gpuBox, storageBox;
const put = async (json, done = "Đã lưu.") => {
  const saved = await attempt(() => api("/api/settings", { method: "PUT", json }), done);
  if (saved) { adopt(saved); document.dispatchEvent(new Event("settings-changed")); }
  return saved;
};

export async function open(main) {
  gpuBox = el("div", { className: "stack tight" });
  storageBox = el("div", { className: "stack tight" });
  const refresh = button("Làm mới", async () => { refresh.disabled = true; await attempt(system); refresh.disabled = false; });
  main.append(head("Cài đặt"), argolink(), apimax(), general(),
    el("section", { className: "panel form" }, el("div", { className: "panel-head" }, el("h2", {}, "GPU và model"), refresh), gpuBox),
    el("section", { className: "panel form" }, el("div", { className: "panel-head" }, el("h2", {}, "Lưu trữ"), button("Mở thư mục video", () => attempt(() => api("/api/storage/open", { method: "POST" })))), storageBox), providers());
  await system();
}

function general() {
  const s = state.settings;
  const name = el("input", { type: "text", maxLength: 60, required: true, value: s.studio_name });
  const theme = select([["dark", "Tối"], ["light", "Sáng"], ["system", "Theo Windows"]], s.theme);
  const engine = select(selectable().filter((p) => usable(p) || p.id === s.provider).map((p) => [p.id, p.name]), s.provider);
  const ratio = select(state.config.ratios.map((r) => [r, r]), s.default_ratio);
  const duration = select([], "");
  const quality = select(Object.entries(state.config.wan_quality), s.default_quality);
  const fill = () => {
    const list = provider(engine.value).durations.filter((d) => state.config.durations.includes(d));
    duration.replaceChildren(...list.map((d) => el("option", { value: d }, `${d} giây`)));
    duration.value = list.includes(s.default_duration) ? s.default_duration : list[0];
  };
  engine.onchange = fill;
  fill();
  return el("form", { className: "panel form", onsubmit: (e) => {
    e.preventDefault();
    put({ studio_name: name.value, theme: theme.value, ...(engine.value === s.provider ? {} : { provider: engine.value }), default_ratio: ratio.value, default_duration: Number(duration.value), default_quality: quality.value });
  } }, el("h2", {}, "Chung"), el("div", { className: "fields" }, field("Tên Studio", name), field("Giao diện", theme), field("Ngôn ngữ", select([["vi", "Tiếng Việt"]], "vi", null, { disabled: true }), "Hiện chỉ có tiếng Việt."),
    field("Nhà cung cấp mặc định", engine), field("Tỷ lệ mặc định", ratio), field("Thời lượng mặc định", duration), field("Chất lượng Wan mặc định", quality)),
  el("div", {}, el("button", { type: "submit", className: "primary" }, "Lưu")));
}

async function system() {
  const s = await api("/api/system");
  const g = s.gpu;
  gpuBox.replaceChildren(...(g.available ? [el("b", {}, g.name), meter("VRAM", g.used_gb, g.total_gb), el("p", { className: "hint" }, `Tải ${g.utilization}%, ${g.temperature}°C`)]
    : [el("p", { className: "error" }, "Không đọc được GPU. Kiểm tra driver NVIDIA.")]),
  s.memory.available ? meter("RAM", s.memory.total_gb - s.memory.free_gb, s.memory.total_gb) : "",
  ...(s.wan ? [el("div", { className: "between" }, el("span", {}, "Wan 2.2"), el("span", {}, s.wan.unavailable || WORKER[s.wan.worker])),
    el("ul", { className: "model-files" }, s.wan.files.map((f) => el("li", { className: "between" }, el("span", { className: "clip" }, f.name), el("span", { className: f.ok ? "hint nowrap" : "error" }, f.ok ? `${gb(f.size_gb)} GB, đủ` : "Thiếu hoặc hỏng"))))] : []));
  const d = s.storage;
  const row = (label, value) => el("div", { className: "between" }, el("span", {}, label), el("span", { className: "num" }, value));
  storageBox.replaceChildren(el("p", { className: "path" }, d.videos_path), row("Video", `${d.videos.files} file, ${bytes(d.videos.bytes)}`), row("Thùng rác", `${d.trash.files} file, ${bytes(d.trash.bytes)}`),
    row("Ảnh đầu vào", `${d.uploads.files} file, ${bytes(d.uploads.bytes)}`), row("Database và bản sao lưu", bytes(d.database_bytes)), row("Ổ đĩa còn trống", `${bytes(d.disk_free_bytes)} / ${bytes(d.disk_total_bytes)}`),
    field("Tự xoá hẳn video trong thùng rác", select([["0", "Không bao giờ"], ["7", "Sau 7 ngày"], ["30", "Sau 30 ngày"], ["90", "Sau 90 ngày"]], String(state.settings.trash_days), (v) => put({ trash_days: Number(v) })), "Chỉ áp dụng cho video bạn đã xoá, kiểm tra mỗi lần mở Studio. Video trong thư viện không bao giờ tự mất."));
}

function providers() {
  return el("section", { className: "panel form" }, el("h2", {}, "Nhà cung cấp khác"), el("ul", { className: "providers" }, state.config.providers.filter((p) => !p.is_demo && !["argolink", "apimax"].includes(p.id)).map((p) => el("li", {},
    el("div", {}, el("b", {}, p.name), el("p", { className: "hint" }, KIND[p.kind])),
    el("div", {}, el("p", {}, p.description), p.fee_note ? el("p", { className: "hint" }, p.fee_note) : null, p.limits_note ? el("p", { className: "hint" }, p.limits_note) : null,
      p.kind === "cloud" ? el("p", { className: "hint" }, `Còn thiếu: ${p.blockers.join("; ")}. Số dư: không có dữ liệu.`) : null, p.unavailable ? el("p", { className: "error" }, p.unavailable) : null,
      p.docs_url ? el("a", { className: "link", href: p.docs_url, target: "_blank", rel: "noopener noreferrer" }, "Tài liệu") : null), providerTag(p)))),
  el("p", { className: "hint" }, "Meta, fal.ai và OpenRouter chưa được nối và bị khoá trong mã nguồn."));
}
