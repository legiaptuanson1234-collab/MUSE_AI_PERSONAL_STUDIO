// Tiện ích dùng chung: dựng phần tử, gọi API, định dạng, hộp thoại.

import { LOCALE, srv, tr } from "./lang.js";

export const state = { config: null, settings: null, auth: null, jobs: [], queue: { paused: false, note: "", running: [], pending: [], jobs: [] } };

export const BANNED = [tr("Nội dung tình dục, khoả thân, gợi dục"), tr("Trẻ em trong cảnh nhạy cảm"), tr("Máu me như thật, tự hại, tự tử"), tr("Biểu tượng thù ghét, cực đoan, hạ thấp người khác"), tr("Cách làm vũ khí, chất nổ, ma tuý"), tr("Ghép mặt, giả giọng, giả mạo người thật")];
export const STATUS = { waiting: tr("Đang chờ"), processing: tr("Đang tạo"), completed: tr("Xong"), failed: tr("Lỗi"), cancelled: tr("Đã huỷ") };
export const MODE = { text_to_video: tr("Từ mô tả"), image_to_video: tr("Từ ảnh"), reference_to_video: tr("Theo mẫu") };
export const KIND = { demo: tr("Demo, video mẫu"), local: tr("Chạy trên máy này, 0₫"), cloud: tr("Cloud API, trả tiền") };
export const STAGE = {
  loading: tr("Khởi động"), preparing: tr("Chuẩn bị"), loading_model: tr("Nạp model"), generating: tr("Tạo hình"),
  decoding: tr("Giải mã"), encoding: tr("Ghép video"), saving: tr("Lưu"),
  submitting: tr("Gửi đi"), pending: tr("Chờ máy chủ"), downloading: tr("Tải về"), validating: tr("Kiểm tra"),
};
const PROVIDER_STATUS = { ready: tr("Sẵn sàng"), unavailable: tr("Chưa sẵn sàng"), not_configured: tr("Chưa cài"),
  connected: tr("Đã kết nối"), disabled: tr("Đang tắt"), not_checked: tr("Chưa kiểm tra"), auth_failed: tr("Sai key"), insufficient_balance: tr("Hết số dư"),
  model_unavailable: tr("Model không dùng được"), config_error: tr("Cấu hình sai") };

const ICONS = {
  dashboard: "M4 13h6V4H4zM14 20h6v-9h-6zM4 20h6v-4H4zM14 8h6V4h-6z", create: "M12 5v14M5 12h14", queue: "M4 6h16M4 12h16M4 18h10",
  library: "M4 5h16v14H4zM10 9l5 3-5 3z", history: "M12 7v5l3 2M4 12a8 8 0 1 0 2.4-5.7M4 4v4h4", prompts: "M5 4h14v16l-7-4-7 4z",
  costs: "M4 19V5M4 19h16M8 15v-4M12 15V8M16 15v-6", settings: "M4 7h10M18 7h2M4 17h2M10 17h10M16 5v4M8 15v4",
  flow: "M4 4h6v5H4zM14 15h6v5h-6zM7 9v4h10v2",
  edit: "M6 9a3 3 0 1 0 0-6 3 3 0 0 0 0 6M6 21a3 3 0 1 0 0-6 3 3 0 0 0 0 6M20 4L8.3 15.7M14.5 14.500L20 20M8.300 8.300L12 12",
  play: "M8 5l11 7-11 7z", pause: "M8 5v14M16 5v14", star: "M12 4l2.4 5 5.6.7-4.1 3.8 1.1 5.5-5-2.8-5 2.8 1.1-5.5L4 9.7 9.6 9z",
  guide: "M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18M9.5 9.5a2.5 2.5 0 1 1 3.6 2.2c-.8.4-1.1.9-1.1 1.8M12 16.6v.1", swap: "M4 8h13l-3-3M20 16H7l3 3",
  users: "M9 11a3.5 3.5 0 1 0 0-7 3.5 3.5 0 0 0 0 7M3 20c0-3.5 2.7-6 6-6s6 2.5 6 6M16 4.5a3.5 3.5 0 0 1 0 6M18 14.5c1.900 .8 3 2.800 3 5.500", inbox: "M4 13l3-8h10l3 8v6H4zM4 13h5l1.500 3h3L15 13h5", shop: "M4 9l1.500-5h13L20 9M5 9v11h14V9M4 9h16M10 20v-6h4v6",
  stats: "M4 4v16h16M7.5 15l3.5-4.5 3 2.5 5-7",
  exit: "M10 4H5v16h5M14 8l4 4-4 4M18 12H9",
  close: "M6 6l12 12M18 6L6 18", undo: "M9 14L4 9l5-5M4 9h10a6 6 0 0 1 0 12h-3", redo: "M15 14l5-5-5-5M20 9H10a6 6 0 0 0 0 12h3", duplicate: "M9 9h11v11H9zM5 15H4V4h11v1",
};
export function icon(name) {
  const ns = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(ns, "svg");
  svg.setAttribute("viewBox", "0 0 24 24");
  svg.setAttribute("aria-hidden", "true");
  svg.setAttribute("class", "icon");
  const path = document.createElementNS(ns, "path");
  path.setAttribute("d", ICONS[name]);
  svg.append(path);
  return svg;
}

export function el(tag, props = {}, ...children) {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(props)) {
    if (v === null || v === undefined) continue;
    if (k in node) node[k] = v;
    else node.setAttribute(k, v);
  }
  node.append(...children.flat(Infinity).filter((c) => c !== null && c !== undefined && c !== false));
  return node;
}
export const button = (label, onclick, className = "ghost", props = {}) => el("button", { type: "button", className, onclick, ...props }, label);
export const field = (label, control, hint) => {
  control.id ||= `f-${Math.random().toString(36).slice(2, 9)}`;
  return el("div", { className: "field" }, el("label", { className: "label", htmlFor: control.id }, label), control, hint ? el("p", { className: "hint" }, hint) : null);
};
export const select = (options, value, onchange, props = {}) => {
  const node = el("select", { ...props, onchange: () => onchange?.(node.value) }, options.map(([v, text]) => el("option", { value: v }, text)));
  node.value = value;
  return node;
};
/** Nhóm nút chọn một. */
export const choices = (label, options, value, onpick) => el("div", { className: "choices", role: "group", "aria-label": label },
  options.map(([v, content, extra = {}]) => button(content, () => onpick(v), "", { "aria-pressed": String(String(v) === String(value)), ...extra })));
/** Phụ đề do chính model vẽ vào hình. Người dùng tự sửa phần này ở ô riêng, rồi nó được nối vào cuối mô tả thành một prompt.
    Không tích thì luôn nối câu cấm phụ đề, vì model hay tự thêm khi trong mô tả có câu dịch. */
const SUB_MARK = "\n\n[PHỤ ĐỀ]\n";
const SUB_SAMPLE = "Có phụ đề hai dòng cho mọi câu thoại. Dòng trên: bản dịch tiếng Việt, chữ vàng. Dòng dưới: đúng câu tiếng Anh nhân vật nói, chữ trắng. Hiện đúng lúc nhân vật nói, ở phía dưới khung hình, chữ rõ có viền đen, viết đúng chính tả và đủ dấu. Không thêm chữ nào khác.";
const subSample = tr(SUB_SAMPLE);  // khách nước ngoài thấy và dùng mẫu bằng tiếng của họ
const NO_SUBS = "No subtitles, no captions, no overlaid text anywhere in the video. Translations or text in parentheses in this prompt are notes only, never show them on screen. Text printed on real objects may stay.";
/** Tách phần phụ đề khỏi một prompt cũ. Prompt chưa từng có phần này thì không đụng tới lựa chọn hiện tại. */
export const splitSubtitles = (full) => {
  if (full.endsWith(NO_SUBS)) return { prompt: full.slice(0, -NO_SUBS.length).trimEnd(), subs: false };
  const at = full.lastIndexOf(SUB_MARK);
  if (at >= 0) return { prompt: full.slice(0, at), subs: true, subText: full.slice(at + SUB_MARK.length) };
  const old = full.search(/\n\nBurned-in (bilingual )?subtitles: /);
  return old >= 0 ? { prompt: full.slice(0, old), subs: true } : { prompt: full };
};
export const withSubtitles = (text, form) => {
  const { prompt } = splitSubtitles(text);
  if (!prompt) return prompt;
  if (!form.subs) return `${prompt}\n\n${NO_SUBS}`;
  if (/\b(no|without)\b[^.\n]{0,40}\bsubtitles?\b|không (có |chèn |hiện )?phụ đề|(不要|没有|无)字幕/i.test(prompt)) throw new Error(tr("Mô tả đang ghi là không có phụ đề. Hãy xoá câu đó, hoặc bỏ tích Phụ đề."));
  const wish = (form.subText || "").trim() || subSample;  // để trống thì dùng đúng mẫu đang hiện mờ trong ô
  return `${prompt}${SUB_MARK}${wish}`;
};
/** Ô tích và khung nhập phụ đề. Ghi thẳng vào form.subs và form.subText. */
export const subtitleField = (form, changed) => {
  const text = el("textarea", { rows: 5, maxLength: 1000, value: form.subText === subSample ? "" : form.subText || "", placeholder: subSample, "aria-label": tr("Yêu cầu phụ đề") });
  text.oninput = () => { form.subText = text.value; changed(); };
  const more = el("div", { className: "subs", hidden: !form.subs }, text, el("p", { className: "hint" }, tr("Để trống thì dùng mẫu trên. Phần này tự gộp vào cuối mô tả khi gửi.")));
  const off = el("p", { className: "hint", hidden: !!form.subs }, tr("Đang khoá: video không có phụ đề."));
  const tick = el("input", { type: "checkbox", checked: !!form.subs, onchange: () => { form.subs = tick.checked; more.hidden = !tick.checked; off.hidden = tick.checked; changed(); } });
  return el("div", { className: "field" }, el("label", { className: "check" }, tick, el("span", {}, tr("Phụ đề"))), off, more);
};
export const empty = (title, text, action) => el("div", { className: "empty" }, el("p", { className: "empty-title" }, title), text ? el("p", { className: "hint" }, text) : null, action);
export const head = (title, sub, ...actions) => el("header", { className: "page-head" },
  el("div", {}, el("h1", {}, title), sub ? el("p", { className: "hint" }, sub) : null), actions.length ? el("div", { className: "actions" }, actions) : null);
export const statusTag = (s) => el("span", { className: `status ${s}` }, STATUS[s]);
export const providerTag = (p) => el("span", { className: `state ${p.status}` }, PROVIDER_STATUS[p.status]);

export async function api(path, options = {}) {
  const init = { ...options };
  if (options.json !== undefined) {
    init.body = JSON.stringify(options.json);
    init.headers = { "Content-Type": "application/json" };
    init.method ||= "POST";
  }
  let response;
  try {
    response = await fetch(path, init);
  } catch {
    document.getElementById("offline").hidden = false;
    throw new Error(tr("Không kết nối được với Studio."));
  }
  document.getElementById("offline").hidden = true;
  const data = await response.json().catch(() => ({}));
  if (response.status === 401 && !path.startsWith("/api/auth")) location.replace("/login.html");
  if (!response.ok) {
    const detail = Array.isArray(data.detail) ? data.detail.map((d) => d.msg.replace(/^Value error, /, "")).join(" ") : data.detail;
    throw Object.assign(new Error(srv(detail) || tr`Lỗi ${response.status}`), { status: response.status });
  }
  return data;
}

const num = (v, digits = 2) => v.toLocaleString(LOCALE, { minimumFractionDigits: digits, maximumFractionDigits: digits });
export const gb = (v) => num(v);
/** Tới 5 chữ số, nếu không 0,03024 sẽ thành 0,03. */
export const usd = (v) => `${v.toLocaleString(LOCALE, { minimumFractionDigits: 2, maximumFractionDigits: 5 })} USD`;
/** Tỷ lệ để vẽ khung. "adaptive" chưa biết trước nên tạm vẽ 16:9. */
export const shapeOf = (ratio) => (/^\d+:\d+$/.test(ratio) ? ratio : "16:9").split(":").map(Number);
/** Tỷ lệ gần với ảnh nhất, cho nguồn không có lựa chọn "Theo ảnh". */
export const nearestRatio = (width, height, ratios) => ratios.map((r) => [r, Math.abs(Math.log(width / height * shapeOf(r)[1] / shapeOf(r)[0]))]).sort((a, b) => a[1] - b[1])[0][0];
export const ratioName = (ratio) => ratio === "adaptive" ? tr("Theo ảnh") : ratio;
export const vnd = (v) => `${Math.round(v * state.settings.usd_vnd).toLocaleString(LOCALE)}₫`;
export const count = (v) => v.toLocaleString(LOCALE);
export const bytes = (v) => v >= 1024 ** 3 ? `${num(v / 1024 ** 3)} GB` : v >= 1024 ** 2 ? `${num(v / 1024 ** 2, 1)} MB` : `${Math.ceil(v / 1024)} KB`;
export const when = (t) => new Date(t * 1000).toLocaleString(LOCALE, { dateStyle: "short", timeStyle: "short" });
export const clock = (s) => s < 60 ? tr`${num(s, s < 10 && s % 1 ? 1 : 0)} giây` : tr`${Math.floor(s / 60)} phút ${Math.floor(s % 60)} giây`;
export const provider = (id) => state.config.providers.find((p) => p.id === id);
export const providerName = (id) => provider(id)?.name || id;
/** Demo chỉ còn trong backend để kiểm thử, không hiện để chọn. */
export const selectable = () => state.config.providers.filter((p) => !p.is_demo && (p.kind !== "cloud" || !p.locked));
/** Nhận cài đặt từ máy chủ. Nơi không chạy được Wan (Docker) thì trang hiện máy trả tiền thay cho Demo:
 * chỉ để hiển thị, không lưu, và muốn tạo video vẫn phải bật và xác nhận giá như thường. */
export const adopt = (saved) => state.settings = provider(saved.provider)?.is_demo && provider("wan")?.unavailable ? { ...saved, provider: selectable().findLast((p) => p.kind === "cloud")?.id || saved.provider } : saved;
/** Cấu hình cũ còn chọn Demo thì chuyển sang Wan (0₫), không tự chuyển sang máy trả tiền. */
export async function leaveDemo() {
  if (!provider(state.settings.provider)?.is_demo) return;
  if (provider("wan")?.unavailable) adopt(state.settings);
  else state.settings = await api("/api/settings", { method: "PUT", json: { provider: "wan" } });
}
/** Dùng được ngay. API trả tiền chỉ được khi đã xác minh key và bạn đã bật. */
export const usable = (p) => p.kind === "cloud" ? p.status === "connected" : !p.unavailable;
export const isActive = (j) => j.status === "waiting" || j.status === "processing";
export const quality = (key) => provider("wan")?.capabilities.qualities[key];

let toastTimer;
export function toast(text, bad = false) {
  const box = document.getElementById("toast");
  box.textContent = text;
  box.className = bad ? "show bad" : "show";
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { box.className = ""; }, bad ? 6000 : 2600);
}
export async function copy(text) {
  try { await navigator.clipboard.writeText(text); toast(tr("Đã sao chép.")); } catch { toast(tr("Trình duyệt không cho sao chép."), true); }
}
/** Chạy một việc, báo lỗi bằng toast. Trả về undefined nếu lỗi. */
export async function attempt(work, done) {
  try {
    const result = await work();
    if (done) toast(done);
    return result ?? true;
  } catch (e) { toast(e.message, true); }
}

export function openDialog(title, ...body) {
  const box = document.getElementById("dialog");
  const close = button(icon("close"), () => box.close(), "icon-button", { "aria-label": tr("Đóng") });
  box.replaceChildren(el("div", { className: "dialog-head" }, el("h2", {}, title), close), el("div", { className: "dialog-body" }, body));
  box.onclick = (e) => { if (e.target === box) box.close(); };
  if (!box.open) box.showModal();
  return box;
}
export function confirmBox(title, text, yes, danger = false) {
  return new Promise((resolve) => {
    let answer = false;
    const box = openDialog(title, el("p", {}, text), el("div", { className: "actions end" },
      button(tr("Không"), () => box.close()), button(yes, () => { answer = true; box.close(); }, danger ? "danger" : "primary")));
    box.addEventListener("close", () => resolve(answer), { once: true });
  });
}

/** Video chỉ tải khi cuộn tới, để thư viện dài không tải hết một lúc. */
const seen = new IntersectionObserver((entries) => {
  for (const { isIntersecting, target } of entries) {
    if (!isIntersecting) continue;
    target.src = target.dataset.src;
    seen.unobserve(target);
  }
}, { rootMargin: "200px" });
export function lazyVideo(job, props = {}) {
  const video = el("video", { preload: "metadata", muted: true, playsInline: true, loop: true, tabIndex: -1, poster: job.thumb_url || "", ...props });
  video.dataset.src = `${job.video_url}#t=0.5`;
  seen.observe(video);
  return video;
}

/** Lỗi cho chủ Studio: tên lỗi, lời gốc, rồi việc nên làm. */
export const reason = (j) => el("div", { className: "stack tight" }, el("p", { className: "error" }, j.reason ? el("b", {}, `${j.reason.title} (${j.reason.code}). `) : "", j.error), j.reason?.fix ? el("p", { className: "hint" }, tr`Nên làm: ${j.reason.fix}`) : null);
export const jobLine = (j) => [providerName(j.provider), MODE[j.mode], j.metadata.width ? tr`${j.metadata.width}×${j.metadata.height}` : ratioName(j.ratio), tr`${j.duration} giây`].join(" · ");

/** Tiến trình thật của một tác vụ: các bước provider báo được, và số bước tạo hình đã xong. */
export function progress(job) {
  const stages = provider(job.provider)?.capabilities.stages || [];
  const [, step, steps] = job.stage?.match(/bước (\d+)\/(\d+)/) || [];
  const box = el("div", { className: "progress" });
  if (stages.length) {
    const now = [...stages, "saving"].indexOf(job.stage_key);
    box.append(el("ol", { className: "stages" }, [...stages, "saving"].map((s, i) => el("li", {
      className: i < now ? "done" : i === now ? "now" : "", "aria-current": i === now ? "step" : null }, STAGE[s]))));
  }
  const value = steps ? (100 * step) / steps : stages.length && !job.cloud ? null : job.progress;
  if (value !== null && value !== undefined) {
    const fill = el("i");
    fill.style.width = `${value}%`;
    box.append(el("div", { className: "bar", role: "progressbar", "aria-label": tr("Tiến trình"), "aria-valuenow": Math.round(value), "aria-valuemin": 0, "aria-valuemax": 100 }, fill));
  }
  box.append(el("p", { className: "hint" }, [job.stage || tr("Đang xử lý"), job.submitted_at ? tr`đã chạy ${clock(Date.now() / 1000 - job.submitted_at)}` : null].filter(Boolean).join(" · ")));
  return box;
}

export async function removeJobs(jobs, after) {
  const videos = jobs.filter((j) => j.video_url).length;
  const ok = await confirmBox(tr`Xoá ${jobs.length} mục?`, videos
    ? tr`${videos} video sẽ chuyển vào thùng rác và khôi phục được ở Thư viện. Thống kê chi phí vẫn giữ nguyên.`
    : tr("Các mục này sẽ biến mất khỏi lịch sử. Thống kê vẫn giữ nguyên."), tr("Xoá"), true);
  if (!ok) return;
  // Thả các video đang mở, nếu không Windows không cho dời file.
  for (const v of document.querySelectorAll("main video")) { v.pause(); v.removeAttribute("src"); v.load(); }
  await new Promise((r) => setTimeout(r, 300));
  const result = await attempt(() => api("/api/library/delete", { json: { ids: jobs.map((j) => j.id) } }));
  if (!result) return;
  toast(result.skipped.length ? tr`Đã xoá ${result.done.length}. Giữ lại ${result.skipped.length}: ${result.skipped[0].reason}` : tr`Đã xoá ${result.done.length} mục.`, result.skipped.length > 0);
  after();
}

/** Tiền thưởng khi nạp. Máy chủ tính lại theo cùng cách lúc cộng tiền. */
export function bonusOf(tiers, amount) {
  const percent = Math.max(0, ...tiers.filter((t) => amount >= t.amount).map((t) => t.percent));
  return { percent, extra: Math.floor(amount * percent / 100) };
}

/** Token chỉ là cách hiện số tiền trong ví. Máy chủ gửi kèm tỷ lệ, và vẫn tính bằng đồng. */
export const tokens = (value, rate) => tr`${count(Math.trunc(value / rate))} token`;

// --- Báo khi video xong ---------------------------------------------------------------------------------

const ALERT = "studio-alert";
const allowed = () => { try { return "Notification" in window && Notification.permission === "granted" && localStorage.getItem(ALERT) === "1"; } catch { return false; } };
/** Hiện dòng báo trong trang; nếu người dùng đã bật và đang ở cửa sổ khác thì báo cả ngoài màn hình. */
export function tell(text, bad = false) {
  toast(text, bad);
  if (allowed() && (document.hidden || !document.hasFocus())) new Notification(document.getElementById("studio-name")?.textContent || document.title, { body: text, icon: "icon.svg", tag: text });
}
/** Ô bật tắt báo ngoài màn hình. Trình duyệt chỉ hỏi quyền khi người dùng tự bấm. */
export function alertSwitch() {
  if (!("Notification" in window)) return null;
  const tick = el("input", { type: "checkbox", checked: allowed(), onchange: async () => {
    if (tick.checked && await Notification.requestPermission() !== "granted") { tick.checked = false; toast(tr("Trình duyệt đang chặn thông báo. Hãy cho phép ở biểu tượng cạnh địa chỉ trang."), true); return; }
    try { localStorage.setItem(ALERT, tick.checked ? "1" : "0"); } catch { /* chỉ mất lựa chọn */ }
  } });
  return el("label", { className: "check alert-switch" }, tick, el("span", {}, tr("Báo ra màn hình khi video xong (cần để trang này mở)")));
}

// --- Làm tiếp từ một video đã xong ------------------------------------------------------------------------

/** Lấy khung hình cuối làm ảnh mở đầu cho video sau, để ghép nhiều cảnh thành một video dài. */
export async function lastFrame(url) {
  const video = el("video", { src: url, muted: true, preload: "auto" });
  const wait = (name) => new Promise((ok, no) => { const late = setTimeout(() => no(new Error(tr("Không đọc được video này. Bạn thử lại nhé."))), 20000); video.addEventListener(name, () => { clearTimeout(late); ok(); }, { once: true }); video.addEventListener("error", () => { clearTimeout(late); no(new Error(tr("Không đọc được video này."))); }, { once: true }); });
  const loaded = wait("loadeddata");
  video.load();
  await loaded;
  const there = wait("seeked");
  video.currentTime = Math.max(0, video.duration - 0.05);
  await there;
  const canvas = el("canvas", { width: video.videoWidth, height: video.videoHeight });
  canvas.getContext("2d").drawImage(video, 0, 0);
  video.removeAttribute("src");
  video.load();
  return new Promise((ok) => canvas.toBlob(ok, "image/jpeg", 0.95));
}
/** Lấy tiếng trong một file âm thanh hoặc video, ngay trên máy người dùng: WAV một kênh, bỏ đoạn im lặng ở đầu. seconds là độ dài của phần tiếng đó. */
export async function soundOf(data, most = 60) {
  const rate = 24000;
  let heard;
  try { heard = await new OfflineAudioContext(1, 1, rate).decodeAudioData(await data.arrayBuffer()); } catch { throw new Error(tr("Không lấy được tiếng trong file này.")); }
  const all = Array.from({ length: heard.numberOfChannels }, (_, i) => heard.getChannelData(i));
  const mono = all[0].map((v, i) => all.reduce((t, c) => t + c[i], 0) / all.length);
  const first = mono.findIndex((v) => Math.abs(v) > .02);
  if (first < 0) throw new Error(tr("File này không có tiếng."));
  const part = mono.subarray(Math.max(0, first - rate / 10), Math.max(0, first - rate / 10) + most * rate), out = new DataView(new ArrayBuffer(44 + part.length * 2));
  const word = (at, text) => [...text].forEach((c, i) => out.setUint8(at + i, c.charCodeAt(0)));
  word(0, "RIFF"); out.setUint32(4, 36 + part.length * 2, true); word(8, "WAVEfmt "); out.setUint32(16, 16, true); out.setUint16(20, 1, true); out.setUint16(22, 1, true);
  out.setUint32(24, rate, true); out.setUint32(28, rate * 2, true); out.setUint16(32, 2, true); out.setUint16(34, 16, true); word(36, "data"); out.setUint32(40, part.length * 2, true);
  part.forEach((v, i) => out.setInt16(44 + i * 2, Math.max(-1, Math.min(1, v)) * 32767, true));
  return { blob: new Blob([out], { type: "audio/wav" }), seconds: part.length / rate, full: heard.duration };
}
/** Hỏi muốn đổi gì trong video. Trả về mô tả mới, hoặc null nếu thôi. Chưa tạo gì cả. */
export function askChange() {
  return new Promise((resolve) => {
    let answer = null;
    const wish = el("textarea", { rows: 3, maxLength: 1000, placeholder: tr("Ví dụ: đổi áo sang màu đỏ, trời chuyển thành hoàng hôn.") });
    const box = openDialog(tr("Sửa video"), el("div", { className: "form" }, field(tr("Bạn muốn đổi gì?"), wish), el("p", { className: "notice" }, tr("Máy tạo một video mới dựa theo video này, nên những chỗ khác cũng có thể lệch đôi chút. Giá như tạo video mới. Video cũ vẫn giữ nguyên."))),
      el("div", { className: "actions end" }, button(tr("Thôi"), () => box.close()), button(tr("Tiếp tục"), () => {
        if (!wish.value.trim()) { wish.focus(); return; }
        answer = tr`Dựa theo @Video 1. Giữ nguyên nhân vật, bối cảnh, hành động và góc máy. Chỉ thay đổi: ${wish.value.trim()}`;
        box.close();
      }, "primary")));
    box.addEventListener("close", () => resolve(answer), { once: true });
    wish.focus();
  });
}
/** Chọn các đoạn theo thứ tự rồi ghép thành một file tải về. jobs: những video đã xong. */
export function joinBox(jobs, path, limit, seconds) {
  if (jobs.length < 2) { toast(tr("Cần ít nhất 2 video đã xong để ghép."), true); return; }
  const chosen = [], list = el("ul", { className: "picks" }), note = el("p", { className: "hint", role: "status" }), problem = el("p", { className: "error", role: "alert", hidden: true });
  let busy = false;
  const draw = () => {
    const total = chosen.reduce((sum, j) => sum + j.duration, 0), mixed = new Set(chosen.map((j) => j.ratio)).size > 1;
    list.replaceChildren(...jobs.map((j) => el("li", {}, el("button", { type: "button", className: "pick", disabled: busy, "aria-pressed": String(chosen.includes(j)), onclick: () => {
      if (chosen.includes(j)) chosen.splice(chosen.indexOf(j), 1); else if (chosen.length < limit) chosen.push(j);
      problem.hidden = true;
      draw();
    } }, el("b", {}, chosen.includes(j) ? tr`Đoạn ${chosen.indexOf(j) + 1}. ` : "", tr`Mã ${j.code}, ${j.duration} giây, ${ratioName(j.ratio)}`), el("span", { className: "two" }, splitSubtitles(j.prompt).prompt)))));
    note.textContent = busy ? tr("Đang ghép, có thể mất vài phút. Đừng đóng trang.") : mixed ? tr("Các đoạn phải cùng khung hình.") : total > seconds ? tr`Tổng độ dài tối đa ${seconds} giây.` : chosen.length ? tr`${chosen.length} đoạn, tổng ${total} giây.` : tr("Bấm các đoạn theo đúng thứ tự muốn ghép.");
    go.disabled = busy || chosen.length < 2 || mixed || total > seconds;
  };
  const go = button(tr("Ghép và tải về"), async () => {
    busy = true;
    draw();
    try {
      const r = await fetch(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ ids: chosen.map((j) => j.id) }) });
      if (!r.ok) { const { detail } = await r.json().catch(() => ({})); throw new Error(typeof detail === "string" ? srv(detail) : tr`Lỗi ${r.status}`); }
      const link = el("a", { href: URL.createObjectURL(await r.blob()), download: `${chosen[0].code}-${chosen.length}.mp4` });
      link.click();
      setTimeout(() => URL.revokeObjectURL(link.href), 60000);
      box.close();
      tell(tr("Đã ghép xong, file đang tải về."));
    } catch (e) { problem.textContent = e.message; problem.hidden = false; }
    busy = false;
    draw();
  }, "primary");
  const box = openDialog(tr("Ghép thành một video dài"), el("p", {}, tr("Ghép miễn phí. Các video gốc vẫn giữ nguyên.")), note, list, problem, el("div", { className: "actions end" }, button(tr("Thôi"), () => box.close()), go));
  draw();
}

/** Nháp của riêng một tài khoản. Bản cũ lưu chung cho cả máy, không ghi của ai: chỉ chủ nhận lại, khách không thấy. */
export function draft(key, user) {
  try {
    const own = localStorage.getItem(`${key}-${user.id}`), old = user.role === "owner" ? localStorage.getItem(key) : null;
    if (old) { localStorage.removeItem(key); if (!own) { localStorage.setItem(`${key}-${user.id}`, old); return JSON.parse(old); } }
    return JSON.parse(own) || {};
  } catch { return {}; }
}
/** Che tên đăng nhập, chỉ chừa vài ký tự cuối. */
export const masked = (text) => `****${text.slice(text.length < 8 ? -2 : -4)}`;
/** Người không đặt tên hiển thị thì tên chính là tên đăng nhập, nên cũng che. */
export const shownName = (user) => user.name === user.username ? masked(user.username) : user.name;
