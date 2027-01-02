// Trang tạo video. Chỉ hiện những tuỳ chọn mà nhà cung cấp đang chọn thật sự làm được.
import { api, attempt, bytes, button, choices, clock, confirmBox, copy, el, empty, field, icon, isActive, jobLine, MODE, openDialog, progress, provider, providerTag,
  select, selectable, state, shapeOf, nearestRatio, ratioName, statusTag, toast, usable, usd, vnd, when, reason, splitSubtitles, subtitleField, withSubtitles } from "./ui.js";
import { argo, cancelJob, canFollow, confirmPaid, costLine, follow, priceText, refresh as refreshArgo, soundTag, stale } from "./argolink.js";
import * as apimax from "./apimax.js";
import { canShare, shareAsSample } from "./themmau.js";

const DRAFT = "studio-draft";
const SELECTED = "studio-selected";
const form = { mode: "text_to_video", prompt: "", negative: "", ratio: "", duration: 0, quality: "", seed: "", images: [], refs: [], audio: true, subs: false, subText: null, batch: false, outcome: "success", editing: null };
let ready = false;
let ui = null;
let selected = null;
let today = { estimated_usd: 0, charged_usd: 0 };

const read = (key) => { try { return localStorage.getItem(key); } catch { return null; } };
const write = (key, value) => { try { if (value) localStorage.setItem(key, value); else localStorage.removeItem(key); } catch { /* chỉ mất bản nháp */ } };
const engine = () => provider(state.settings.provider);
const image = () => form.mode === "image_to_video";
const cloud = () => engine().kind === "cloud";
/** Nguồn APIMax có số dư, giá và hộp xác nhận riêng. */
const second = () => engine().id === "apimax";
const refreshPaid = () => second() ? apimax.refresh() : refreshArgo();
const reference = () => form.mode === "reference_to_video";
const REF_LIMIT = { image: 20, video: 5, audio: 5 };
const maxImages = () => form.batch ? state.config.max_batch : engine().max_images;
/** Model chỉ nhận một ảnh làm khung hình đầu. Từ hai ảnh trở lên thì gửi làm ảnh mẫu. */
const manyImages = () => image() && cloud() && form.images.length > 1;
/** Lần thử ArgoLink đầu tiên chỉ có một cấu hình; backend cũng từ chối mọi cấu hình khác. */
const trial = () => cloud() && !second() && argo?.test.on;

function load() {
  if (ready) return;
  ready = true;
  const s = state.settings;
  Object.assign(form, { ratio: s.default_ratio, duration: s.default_duration, quality: s.default_quality });
  try {
    const d = JSON.parse(read(DRAFT)) || {};
    if (MODE[d.mode]) form.mode = d.mode;
    if (state.config.providers.some((p) => p.ratios.includes(d.ratio))) form.ratio = d.ratio;
    if (Array.isArray(d.refs)) form.refs = d.refs.filter((r) => typeof r?.name === "string" && r.type in REF_LIMIT);
    form.audio = d.audio !== false;
    form.subs = !!d.subs;
    if (typeof d.subText === "string") form.subText = d.subText;
    if (Number.isInteger(d.duration)) form.duration = d.duration;
    if (state.config.wan_quality[d.quality]) form.quality = d.quality;
    for (const k of ["prompt", "negative", "seed"]) if (typeof d[k] === "string") form[k] = d[k];
    // Bản nháp Phase 04 chỉ lưu tên file.
    if (Array.isArray(d.images)) form.images = d.images.map((i) => typeof i === "string" ? { name: i } : i).filter((i) => typeof i?.name === "string").slice(0, state.config.max_batch);
    form.batch = d.batch === true;
    form.editing = typeof d.editing === "string" ? d.editing : null;
  } catch { /* bản nháp hỏng thì bỏ qua */ }
}
const save = () => write(DRAFT, JSON.stringify(form));

function fill(job, editing) {
  load();
  const can = job.options;
  Object.assign(form, { mode: job.mode, ...splitSubtitles(job.prompt), negative: can.negative_prompt || "", ratio: job.ratio, duration: job.duration, quality: can.wan_quality || form.quality,
    seed: can.seed === null || can.seed === undefined ? "" : String(can.seed), audio: can.audio !== false,
    images: job.mode === "reference_to_video" ? [] : job.images.map((name) => ({ name })), batch: false, editing,
    refs: job.mode !== "reference_to_video" ? [] : [...job.images.map((name) => ({ name, type: "image" })), ...can.ref_videos.map((name) => ({ name, type: "video" })), ...can.ref_audios.map((name) => ({ name, type: "audio" }))] });
  save();
  location.hash = "create";
}
/** Chép cấu hình cũ vào form. Không tự tạo video. */
export const reuse = async (job) => {
  await useProvider(job.provider);
  fill(job, null);
};
/** Bắt đầu video mới từ một video đã xong: lấy cài đặt cũ, thay những phần trong change. */
export const startFrom = async (job, change) => {
  await useProvider(job.provider);
  fill({ ...job, mode: "text_to_video", images: [] }, null);
  Object.assign(form, { images: [], refs: [] }, change);
  save();
};
export const edit = async (job) => { await useProvider(job.provider); fill(job, job.id); };
export function usePrompt(prompt, negative) {
  load();
  prompt = splitSubtitles(prompt).prompt;  // prompt lấy từ lịch sử có thể kèm phần phụ đề cũ
  form.prompt = prompt;
  if (negative) form.negative = negative;
  save();
  location.hash = "create";
}
async function useProvider(id) {
  if (id === state.settings.provider || !selectable().some((p) => p.id === id && usable(p))) return;
  await attempt(async () => { state.settings = await api("/api/settings", { method: "PUT", json: { provider: id } }); });
  document.dispatchEvent(new Event("settings-changed"));
}

// --- Dựng trang -----------------------------------------------------------------------

export async function open(main) {
  load();
  const file = el("input", { type: "file", accept: "image/png,image/jpeg,image/webp", hidden: true });
  ui = {
    file, providers: el("div", { className: "engines" }), engineNote: el("p", { className: "hint" }), mode: el("div"), images: el("div", { className: "field" }),
    prompt: el("textarea", { id: "prompt", rows: 7, value: form.prompt }),
    count: el("span", { className: "hint num" }), batch: el("div"), options: el("div", { className: "stack" }), submit: el("div", { className: "submit" }), error: el("p", { className: "error", role: "alert", hidden: true }),
    stage: el("div", { className: "stack" }), recent: el("ul", { className: "rows" }),
  };
  ui.prompt.oninput = () => { form.prompt = ui.prompt.value; showError(); renderLive(); };
  const composer = el("form", { className: "composer", noValidate: true, onsubmit: submit },
    el("div", { className: "field" }, el("span", { className: "label" }, "Tạo bằng"), ui.providers, ui.engineNote), ui.mode, ui.images,
    el("div", { className: "field" }, el("div", { className: "between" }, el("label", { className: "label", htmlFor: "prompt" }, "Prompt"), ui.count), ui.prompt,
      el("div", { className: "tools" }, button("Mẫu", showTemplates, "text"), button("Đã dùng", showHistory, "text"), button("Đã lưu", showSaved, "text"), button("Lưu lại", saveCurrent, "text"),
        button("Sao chép", () => form.prompt ? copy(form.prompt) : toast("Chưa có prompt để chép."), "text"), button("Xoá", clearPrompt, "text"), button("Cách viết", showGuide, "text")), ui.batch),
    ui.options, ui.error, ui.submit, file);
  file.onchange = async () => { const files = [...file.files]; const at = file.dataset.at; file.value = ""; delete file.dataset.at; await addFiles(files, at); };
  main.append(el("h1", { className: "sr" }, "Tạo video"), composer,
    el("div", { className: "stage-col" }, ui.stage, el("section", { className: "panel" }, el("div", { className: "panel-head" }, el("h2", {}, "Đang chờ và gần đây"), el("a", { className: "link", href: "#library" }, "Mở thư viện")), ui.recent)));
  render();
  const again = () => { if (ui) render(); };
  if (provider("argolink").status !== "not_configured") refreshArgo().then(again).catch(() => {});
  if (provider("apimax").status !== "not_configured") apimax.refresh().then(again).catch(() => {});
  const id = read(SELECTED);
  if (id) selected = await api(`/api/jobs/${id}`).catch(() => null);
  if (selected?.deleted_at) selected = null;
  renderStage(true);
  await loadRecent();
}
export function leave() { ui = null; }
export async function update(changed) {
  if (!ui) return;
  if (cloud() && (changed || (second() ? apimax.stale() : stale()))) refreshPaid().then(() => { if (ui) { if (changed) render(); else { renderEngines(); renderLive(); } } }).catch(() => {});  // xong một video thì lượt thử và số dư đã đổi
  if (changed) {
    if (selected) selected = await api(`/api/jobs/${selected.id}`).catch(() => null);
    await loadRecent();
    renderStage(true);
    return;
  }
  const now = state.queue.jobs.find((j) => j.id === selected?.id);
  if (now) { selected = now; renderStage(false); }
}
async function loadRecent() {
  const [{ items: latest }, stats, queue] = await Promise.all([api("/api/library?limit=5"), api("/api/stats"), api("/api/queue")]);
  today = stats.today;
  // Video đang tạo luôn đứng đầu, kể cả khi đã có nhiều video thêm sau nó.
  const running = queue.jobs.filter((j) => j.status === "processing");
  const items = [...running, ...latest.filter((j) => !running.some((r) => r.id === j.id))].slice(0, 5);
  ui?.recent.replaceChildren(...(items.length ? items.map((j) => el("li", {}, el("button", { type: "button", className: "row", "aria-current": j.id === selected?.id ? "true" : null, onclick: () => pick(j) },
    statusTag(j.status), el("span", { className: "clip" }, j.prompt), el("span", { className: "hint nowrap" }, `${j.code} · ${j.duration} giây`)), j.status === "failed" ? el("div", { className: "row-reason" }, reason(j)) : null))
    : [el("li", {}, empty("Chưa có tác vụ nào", "Video bạn tạo sẽ hiện ở đây."))]));
}
function pick(job) {
  selected = job;
  write(SELECTED, job?.id);
  renderStage(true);
  for (const b of ui.recent.querySelectorAll(".row")) b.removeAttribute("aria-current");
}

function showError(message) {
  ui.error.textContent = message || "";
  ui.error.hidden = !message;
}

// --- Vẽ form ---------------------------------------------------------------------------

function render() {
  const e = engine();
  const can = e.capabilities;
  if (trial()) Object.assign(form, { mode: "text_to_video", ratio: "16:9", duration: 4, audio: true, batch: false });
  if (cloud()) form.batch = false;
  if (!can.modes.includes(form.mode)) form.mode = can.modes[0];
  if (!e.ratios.includes(form.ratio) || (form.ratio === "adaptive" && form.mode === "text_to_video")) form.ratio = e.ratios.includes(state.settings.default_ratio) ? state.settings.default_ratio : e.ratios[0];
  if (!e.durations.includes(form.duration)) form.duration = e.durations.includes(state.settings.default_duration) ? state.settings.default_duration : e.durations.includes(5) ? 5 : e.durations[0];
  const set = (change) => { Object.assign(form, change); showError(); render(); };

  renderEngines();
  const broken = selectable().find((p) => p.kind !== "cloud" && p.unavailable);
  ui.engineNote.textContent = [e.is_demo ? "Trả về video mẫu có sẵn để thử giao diện, không phải video AI." : e.limits_note, broken ? `${broken.name}: ${broken.unavailable}` : ""].filter(Boolean).join(" ");
  ui.mode.replaceChildren(el("div", { className: "tabs", role: "group", "aria-label": "Chế độ" }, trial() ? [] : can.modes.map((k) => el("button", { type: "button", "aria-pressed": String(k === form.mode), onclick: () => set({ mode: k }) }, MODE[k]))));
  ui.mode.hidden = trial();
  ui.mode.firstChild.classList.toggle("three", can.modes.length > 2);
  if (reference()) renderRefs(); else renderImages();
  ui.prompt.placeholder = example();

  ui.batch.replaceChildren();
  if (!form.editing && !cloud()) {
    const box = el("input", { type: "checkbox", checked: form.batch, onchange: () => set({ batch: box.checked }) });
    ui.batch.append(el("label", { className: "check" }, box, el("span", {}, image() ? "Mỗi ảnh là một video" : "Mỗi dòng là một video")));
    if (form.batch) ui.batch.append(el("p", { className: "hint" }, image() ? "Dùng chung một prompt, hoặc viết mỗi ảnh một dòng theo thứ tự ảnh." : "Dòng trống được bỏ qua."));
  }

  const shape = (r) => {
    const [w, h] = shapeOf(r);
    const box = el("span", { className: "shape", "aria-hidden": "true" });
    box.style.width = `${(15 * w) / Math.max(w, h)}px`;
    box.style.height = `${(15 * h) / Math.max(w, h)}px`;
    return [box, ratioName(r)];
  };
  const group = (label, control, hint) => el("div", { className: "field" }, el("span", { className: "label" }, label), control, hint ? el("p", { className: "hint" }, hint) : null);
  const size = can.resolutions[form.ratio];
  const parts = trial() ? [el("p", { className: "notice" }, argo.test.used ? "Lượt thử đã dùng. Muốn tạo thêm, tắt chế độ thử trong Cài đặt." : `Video thử đầu tiên: 4 giây, 16:9, 720p gốc, có tiếng. Tối đa ${usd(argo.test.limit_usd)}.`)] : [
    group("Tỷ lệ", choices("Tỷ lệ", e.ratios.filter((r) => r !== "adaptive" || form.mode !== "text_to_video").map((r) => [r, shape(r)]), form.ratio, (r) => { selected = isActive(selected || {}) ? selected : null; set({ ratio: r }); renderStage(true); })),
    cloud() ? group("Độ phân giải", el("p", { className: "fixed" }, second() ? "720p" : "720p, 24 fps"), second() ? "Studio luôn gửi mức 720p." : "Gốc từ model. Muse Video 2 không có 1080p, và Studio không tự phóng to.") : group("Độ phân giải", el("p", { className: "fixed" }, size ? `${size[0]}×${size[1]}` : "Theo video mẫu"), size
      ? `Gốc: model tạo đúng cỡ này. ${can.upscale ? "" : "Bản phóng to (upscaled) chưa được hỗ trợ."}` : "Demo không tạo hình, chỉ trả về file mẫu đã có."),
    cloud() ? durationSlider() : group("Thời lượng", choices("Thời lượng", e.durations.map((d) => [d, `${d} giây`]), form.duration, (d) => { set({ duration: d }); renderStage(false); })),
  ];
  if (can.audio && !trial()) {
    const sound = el("input", { type: "checkbox", checked: form.audio, onchange: () => { form.audio = sound.checked; save(); } });
    parts.push(el("div", { className: "field" }, el("label", { className: "check" }, sound, el("span", {}, "Tạo kèm âm thanh")), el("p", { className: "hint" }, "Có tiếng hay không thì giá như nhau. Model tự chọn âm thanh, không đảm bảo có lời thoại.")), subtitleField(form, () => { save(); showError(); }));
  }
  if (Object.keys(can.qualities).length) parts.push(group("Chất lượng", choices("Chất lượng", Object.entries(can.qualities).map(([k, q]) => [k, q.label]), form.quality, (q) => set({ quality: q })), can.qualities[form.quality]?.note));
  if (can.negative_prompt || can.seed) {
    const negative = el("textarea", { rows: 2, maxLength: 2000, value: form.negative, placeholder: "Thứ bạn không muốn thấy, ví dụ: crowd, rain" });
    negative.oninput = () => { form.negative = negative.value; save(); };
    const seed = el("input", { type: "text", inputMode: "numeric", value: form.seed, placeholder: "Ngẫu nhiên" });
    seed.oninput = () => { form.seed = seed.value.trim(); showError(); save(); };
    const more = el("details", { className: "more", open: !!(form.negative || form.seed) || ui.moreOpen }, el("summary", {}, "Nâng cao"),
      can.negative_prompt ? field("Negative prompt", negative, `Được nối thêm vào danh sách mặc định: ${can.default_negative_prompt}`) : null,
      can.seed ? field("Seed", seed, "Cùng seed và cùng cấu hình sẽ ra lại cùng một video.") : null);
    more.ontoggle = () => { if (ui) ui.moreOpen = more.open; };
    parts.push(more);
  }
  if (e.is_demo) parts.push(field("Kết quả mô phỏng", select([["success", "Thành công"], ["fail", "Thất bại"], ["random", "Ngẫu nhiên"]], form.outcome, (v) => { form.outcome = v; })));
  ui.options.replaceChildren(...parts);
  renderLive();
}

function renderEngines() {
  const e = engine();
  ui.providers.replaceChildren(...selectable().map((p) => el("button", { type: "button", className: "engine", disabled: p.kind !== "cloud" && !!p.unavailable, "aria-pressed": String(p.id === e.id),
    title: usable(p) ? null : p.kind === "cloud" ? "Mở Cài đặt để nhập key, kiểm tra và bật" : p.unavailable,
    onclick: async () => { if (!usable(p)) { location.hash = "settings"; return; } await useProvider(p.id); if (p.kind === "cloud") await attempt(refreshPaid); if (!ui) return; showError(); render(); renderStage(false); } }, el("b", {}, p.name), providerTag(p))));
}
function durationSlider() {
  const e = engine();
  const out = el("span", { className: "num" }, `${form.duration} giây`);
  const input = el("input", { type: "range", min: e.durations[0], max: e.durations.at(-1), step: 1, value: form.duration, "aria-valuetext": `${form.duration} giây` });
  input.oninput = () => { form.duration = Number(input.value); out.textContent = `${form.duration} giây`; input.setAttribute("aria-valuetext", out.textContent); renderLive(); };
  input.id = "duration";
  return el("div", { className: "field" }, el("div", { className: "between" }, el("label", { className: "label", htmlFor: "duration" }, "Thời lượng"), out), input);
}

/** Phần đổi theo từng phím gõ. */
function renderLive() {
  const e = engine();
  const limit = state.config.max_prompt_chars;
  ui.count.textContent = `${form.prompt.length.toLocaleString("vi-VN")} / ${limit.toLocaleString("vi-VN")}`;
  ui.count.classList.toggle("over", form.prompt.length > limit && !form.batch);
  let videos = 1;
  if (form.batch) try { videos = planned().length; } catch { videos = 0; }
  const live = second() ? e.usd_per_second : argo?.price.state === "unverified" ? null : argo?.price.usd_per_second;
  const cost = cloud() ? (live ? live * form.duration : null) : 0;
  const ref = provider(state.settings.reference_provider);
  const refCost = ref.usd_per_second * form.duration * videos;
  const minutes = e.capabilities.qualities[form.quality]?.minutes?.[form.duration];
  const s = state.settings;
  const counted = e.kind === "cloud" || (e.is_demo && s.limit_applies_to_demo);
  const planCost = cloud() ? cost || 0 : refCost;
  const blocked = cloud() && (!usable(e) || (trial() && argo.test.used) || state.queue.jobs.some((j) => j.provider === e.id));
  const over = counted && (planCost + (cloud() ? today.charged_usd : today.estimated_usd) > s.daily_limit_usd);
  ui.submit.replaceChildren(
    over ? el("p", { className: "notice" }, `Có thể vượt giới hạn ngày ${usd(s.daily_limit_usd)}. Studio sẽ từ chối nếu vượt.`) : null || "",
    el("button", { type: "submit", className: "primary big", disabled: blocked }, form.editing ? "Lưu thay đổi" : form.batch && videos !== 1 ? `Thêm ${videos || ""} video vào hàng đợi`.replace("  ", " ") : "Tạo video"),
    form.editing ? button("Thôi sửa", () => { form.editing = null; render(); }, "ghost") : "",
    el("p", { className: "hint" }, cloud() ? [cost === null ? null : el("b", {}, `Dự kiến ${usd(cost)} (${vnd(cost)}). `), second() ? apimax.priceText() : priceText(), second() ? (apimax.max?.balance ? ` Số dư ${apimax.credits(apimax.max.balance.available)}.` : "") : argo?.balance ? ` Khả dụng ${usd(argo.balance.available)}, đang giữ ${usd(argo.balance.held)}.` : "",
      state.queue.jobs.some((j) => j.provider === e.id) ? " Đang có một video chưa xong." : ""]
      : [minutes && videos ? `Khoảng ${minutes * videos} phút trên máy này, 0₫.` : "Chi phí 0₫.", `Nếu dùng ${ref.name}: khoảng ${usd(refCost)}.`].join(" ")));
  save();
}

/** Chữ mờ trong ô prompt, đổi theo cách tạo và số ảnh. */
const example = () => reference() || manyImages() ? "Ví dụ: Ảnh 1 là người mẫu, ảnh 2 là sản phẩm. Người mẫu ở ảnh 1 cầm sản phẩm ở ảnh 2, mỉm cười nhìn vào máy quay. Bối cảnh quán cà phê sáng, máy quay tiến chậm lại gần."
  : image() ? "Tả điều sẽ chuyển động trong ảnh. Ví dụ: cô gái quay đầu lại mỉm cười, tóc bay nhẹ trong gió, máy quay tiến chậm lại gần." : "Mô tả chủ thể, hành động, bối cảnh, ánh sáng và chuyển động máy quay…";
function renderImages() {
  ui.images.hidden = !image();
  if (!image()) return;
  const drop = el("button", { type: "button", className: "drop", onclick: () => choose() }, el("b", {}, "Chọn ảnh hoặc kéo thả vào đây"),
    el("span", {}, cloud() ? `PNG hoặc JPG. Tối đa ${second() ? 10 : 20} MB. Ảnh sẽ được gửi tới máy chủ tạo video.` : `PNG, JPG, WebP. Tối đa ${state.config.max_image_bytes / 1048576} MB.`));
  drop.ondragover = (e) => { e.preventDefault(); drop.classList.add("over"); };
  drop.ondragleave = () => drop.classList.remove("over");
  drop.ondrop = (e) => { e.preventDefault(); drop.classList.remove("over"); addFiles([...e.dataTransfer.files], form.images.length >= maxImages() && maxImages() === 1 ? 0 : undefined); };
  const extra = form.images.length > maxImages(), many = manyImages();
  ui.images.replaceChildren(el("div", { className: "between" }, el("span", { className: "label" }, "Ảnh đầu vào"), el("span", { className: `hint num ${extra ? "over" : ""}` }, `${form.images.length} / ${maxImages()}`)),
    form.images.length ? el("ul", { className: "files" }, form.images.map((item, i) => {
      const info = el("p", { className: "hint" });
      const describe = () => { info.textContent = [item.name.split(".")[1].toUpperCase(), item.width ? `${item.width}×${item.height}` : null, item.size ? bytes(item.size) : null].filter(Boolean).join(" · "); };
      const img = el("img", { src: `/media/uploads/${item.name}`, alt: `Ảnh ${i + 1}` });
      img.onload = () => { item.width = img.naturalWidth; item.height = img.naturalHeight; describe(); save(); };
      img.onerror = () => { form.images = form.images.filter((x) => x !== item); toast("Một ảnh không còn trên máy nên đã được bỏ ra.", true); if (ui) render(); };
      describe();
      return el("li", {}, img, el("div", {}, el("b", { className: "clip" }, many ? `Ảnh ${i + 1}` : item.label || (form.batch || form.images.length > 1 ? `Ảnh ${i + 1}` : "Khung hình đầu")), info, many ? button(`Chèn "ảnh ${i + 1}"`, () => insertTag(`ảnh ${i + 1}`), "text") : null),
        button("Thay", () => choose(i), "text"), button(icon("close"), () => { form.images.splice(i, 1); showError(); render(); }, "icon-button", { "aria-label": `Bỏ ảnh ${i + 1}` }));
    })) : "",
    form.images.length < maxImages() ? drop : "",
    cloud() ? el("p", { className: "hint" }, many ? "Hãy nói rõ từng ảnh trong mô tả, ví dụ: ảnh 1 là người mẫu, ảnh 2 là sản phẩm. Model dùng các ảnh làm mẫu, không chắc mở đầu đúng bằng ảnh nào. Giá không đổi."
      : `Một ảnh: video mở đầu ${second() ? "theo ảnh đó, có thể không giống hệt; khung hình tự chọn gần với ảnh nhất" : "đúng bằng ảnh đó"}. Thêm được tới ${maxImages()} ảnh để làm mẫu.`) : "");
}
function insertTag(tag) {
  form.prompt = `${form.prompt} ${tag}`.trim();
  ui.prompt.value = form.prompt;
  renderLive();
  ui.prompt.focus();
}
/** File tham chiếu cho ArgoLink, đánh số đúng như cách gọi trong prompt. */
function renderRefs() {
  ui.images.hidden = false;
  const drop = el("button", { type: "button", className: "drop", onclick: () => choose() }, el("b", {}, "Chọn hoặc kéo thả file tham chiếu"),
    el("span", {}, second() ? "Ảnh JPG, PNG 10 MB. Video MP4, MOV 40 MB. Âm thanh WAV, MP3 15 MB. Tổng 50 MB." : "Ảnh JPG, PNG 20 MB. Video MP4, MOV 100 MB. Âm thanh WAV, MP3 15 MB."), el("span", {}, "File sẽ được gửi tới máy chủ tạo video."));
  drop.ondragover = (e) => { e.preventDefault(); drop.classList.add("over"); };
  drop.ondragleave = () => drop.classList.remove("over");
  drop.ondrop = (e) => { e.preventDefault(); drop.classList.remove("over"); addFiles([...e.dataTransfer.files]); };
  const seen = { image: 0, video: 0, audio: 0 };
  const NAME = { image: "Image", video: "Video", audio: "Audio" };
  ui.images.replaceChildren(el("div", { className: "between" }, el("span", { className: "label" }, "File tham chiếu"), el("span", { className: "hint num" }, `${form.refs.length} / 30`)),
    form.refs.length ? el("ul", { className: "files" }, form.refs.map((r) => {
      const at = ++seen[r.type], tag = r.type === "image" ? `ảnh ${at}` : `@${NAME[r.type]} ${at}`;
      return el("li", {}, r.type === "image" ? el("img", { src: `/media/uploads/${r.name}`, alt: tag }) : el("span", { className: "file-kind" }, r.name.split(".")[1].toUpperCase()),
        el("div", {}, el("b", {}, r.type === "image" ? `Ảnh ${at}` : tag), el("p", { className: "hint clip" }, r.label || "")), button("Chèn vào prompt", () => insertTag(tag), "text"),
        button(icon("close"), () => { form.refs = form.refs.filter((x) => x !== r); showError(); render(); }, "icon-button", { "aria-label": `Bỏ ${tag}` }));
    })) : "", drop, el("p", { className: "hint" }, "Nói rõ từng file trong prompt, ví dụ: ảnh 1 là người mẫu, ảnh 2 là sản phẩm. Tối đa 20 ảnh, 5 video, 5 âm thanh. Cần ít nhất một ảnh hoặc video." + (second() ? "" : " Không tính thêm tiền.")));
}
function choose(at) {
  if (at === undefined) delete ui.file.dataset.at; else ui.file.dataset.at = at;
  ui.file.multiple = at === undefined && (reference() || maxImages() > 1);
  ui.file.accept = reference() ? "image/png,image/jpeg,video/mp4,video/quicktime,audio/wav,audio/mpeg" : cloud() ? "image/png,image/jpeg" : "image/png,image/jpeg,image/webp";
  ui.file.click();
}
async function addFiles(files, at) {
  showError();
  if (reference()) {
    for (const file of files) {
      if (form.refs.length >= 30) { showError("Tối đa 30 file tham chiếu."); break; }
      try {
        const saved = await api("/api/uploads?reference=true", { method: "POST", body: file });
        if (form.refs.filter((r) => r.type === saved.type).length >= REF_LIMIT[saved.type]) { showError("Đã đủ số file cho loại này: 20 ảnh, 5 video, 5 âm thanh."); continue; }
        form.refs.push({ name: saved.name, type: saved.type, label: file.name });
        if (ui) render(); else save();
      } catch (e) { if (ui) showError(`${file.name}: ${e.message}`); }
    }
    return;
  }
  for (const file of files) {
    const replace = at !== undefined && at !== null;
    if (!replace && form.images.length >= maxImages()) {
      showError(form.batch ? `Mỗi lần thêm tối đa ${maxImages()} ảnh.` : `${engine().name} dùng tối đa ${maxImages()} ảnh.${cloud() ? "" : ' Muốn tạo nhiều video, hãy chọn "Mỗi ảnh là một video".'}`);
      break;
    }
    if (!["image/png", "image/jpeg", ...(cloud() ? [] : ["image/webp"])].includes(file.type)) { showError(`${file.name}: chỉ nhận ảnh PNG${cloud() ? " hoặc JPG" : ", JPG hoặc WebP"}.`); continue; }
    if (!cloud() && file.size > state.config.max_image_bytes) { showError(`${file.name} lớn hơn ${state.config.max_image_bytes / 1048576} MB.`); continue; }
    try {
      const bitmap = await createImageBitmap(file).catch(() => { throw new Error("không mở được, ảnh có thể bị hỏng."); });
      const { width, height } = bitmap;
      bitmap.close();
      const saved = await api(`/api/uploads${cloud() ? "?reference=true" : ""}`, { method: "POST", body: file });
      const item = { name: saved.name, label: file.name, size: file.size, width, height };
      if (replace) { form.images[Number(at)] = item; at = undefined; } else form.images.push(item);
      if (second() && form.images[0] === item) form.ratio = nearestRatio(width, height, engine().ratios);  // nguồn này không có "Theo ảnh"
      if (ui) render(); else save();
    } catch (e) { if (ui) showError(`${file.name}: ${e.message}`); }
  }
}

// --- Gửi tác vụ --------------------------------------------------------------------------

/** Danh sách video sẽ tạo. Hàng loạt: mỗi dòng (hoặc mỗi ảnh) là một video. */
function planned() {
  const names = form.images.map((i) => i.name);
  if (reference()) return [{ prompt: form.prompt.trim(), ...Object.fromEntries([["images", "image"], ["ref_videos", "video"], ["ref_audios", "audio"]].map(([k, type]) => [k, form.refs.filter((r) => r.type === type).map((r) => r.name)])) }];
  if (!form.batch) return [{ prompt: form.prompt.trim(), images: image() ? names : [], ...(manyImages() ? { mode: "reference_to_video" } : {}) }];
  const lines = form.prompt.split("\n").map((l) => l.trim()).filter(Boolean);
  if (!image()) return lines.map((prompt) => ({ prompt, images: [] }));
  if (names.length && lines.length > 1 && lines.length !== names.length) throw new Error(`Có ${lines.length} dòng prompt nhưng ${names.length} ảnh. Hãy dùng một prompt chung, hoặc mỗi ảnh một dòng.`);
  return names.map((name, i) => ({ prompt: lines[i] ?? lines[0] ?? "", images: [name] }));
}
function check() {
  const e = engine();
  const limit = state.config.max_prompt_chars;
  if (!usable(e)) throw new Error(`${e.name} chưa sẵn sàng. ${e.kind === "cloud" ? "Mở Cài đặt để kiểm tra." : e.unavailable}`);
  if (reference() && !form.refs.some((r) => r.type !== "audio")) throw new Error("Cần ít nhất một ảnh hoặc video tham chiếu.");
  if (e.unavailable) throw new Error(`${e.name}: ${e.unavailable}`);
  if (!form.prompt.trim()) throw new Error("Hãy nhập prompt trước.");
  if (image() && !form.images.length) throw new Error("Tạo từ ảnh cần ít nhất một ảnh.");
  if (image() && form.images.length > maxImages()) throw new Error(`${e.name} chỉ dùng được ${maxImages()} ảnh. Hãy bỏ bớt ảnh${cloud() ? "" : ', hoặc chọn "Mỗi ảnh là một video"'}.`);
  if (e.capabilities.seed && form.seed && !(/^\d{1,10}$/.test(form.seed) && Number(form.seed) <= 4294967295)) throw new Error("Seed phải là số nguyên từ 0 tới 4294967295, hoặc để trống.");
  const items = planned().map((i) => ({ ...i, prompt: e.capabilities.audio && !trial() ? withSubtitles(i.prompt, form) : i.prompt }));  // Wan không có tiếng nên không có phụ đề
  if (items.length > state.config.max_batch) throw new Error(`Mỗi lần thêm tối đa ${state.config.max_batch} video, bạn đang có ${items.length}.`);
  if (items.some((i) => i.prompt.length > limit)) throw new Error(`Prompt dài hơn ${limit.toLocaleString("vi-VN")} ký tự.`);
  return items;
}
async function submit(event) {
  event.preventDefault();
  showError();
  let items;
  try { items = check(); } catch (e) { showError(e.message); if (!form.prompt.trim()) ui.prompt.focus(); return; }
  const e = engine();
  const can = e.capabilities;
  const main = ui.submit.querySelector(".primary");
  let each = null;
  if (cloud()) {
    main.disabled = true;
    try {
      const { warnings } = await api("/api/content-check", { json: { prompt: items[0].prompt } });
      if (image() || reference()) warnings.push("Máy không kiểm tra được ảnh và file bạn tải lên. Chỉ tiếp tục nếu không có nội dung bị cấm và bạn có quyền dùng chúng.");
      each = await (second() ? apimax.confirmPaid : confirmPaid)(form.duration, second() ? `${MODE[form.mode]}${manyImages() ? ` (${form.images.length} ảnh làm mẫu)` : ""}, ${form.duration} giây, ${ratioName(form.ratio)}, 720p` : `${MODE[form.mode]}${manyImages() ? ` (${form.images.length} ảnh làm mẫu)` : ""}, ${form.duration} giây, ${ratioName(form.ratio)}, 720p, ${form.audio ? "có tiếng" : "không tiếng"}, ${form.subs ? "có phụ đề" : "không phụ đề"}`, warnings);
    }
    catch (err) { if (ui) showError(err.message); }
    main.disabled = false;
    if (each === null || !ui) return;
  }
  const body = (i) => ({ request_id: crypto.randomUUID(), mode: form.mode, ...i, ratio: form.ratio, duration: form.duration, provider: e.id, mock_outcome: form.outcome, ...(can.audio ? { audio: form.audio } : {}), wan_quality: form.quality,
    negative_prompt: can.negative_prompt ? form.negative : "", seed: can.seed && form.seed ? Number(form.seed) : null, ...(each !== null ? { confirmed_cost_usd: each } : {}) });
  main.disabled = true;
  try {
    if (form.editing) {
      const job = await api(`/api/jobs/${form.editing}`, { method: "PUT", json: body(items[0]) });
      form.editing = null;
      save();
      pick(job);
      toast("Đã lưu thay đổi.");
      location.hash = "queue";
      return;
    }
    const added = await api("/api/jobs/batch", { json: { jobs: items.map(body) } });
    pick(added[0]);
    if (added.length > 1) { toast(`Đã thêm ${added.length} video.`); location.hash = "queue"; }
    document.dispatchEvent(new Event("jobs-changed"));
  } catch (err) { if (ui) showError(err.message); } finally { main.disabled = false; }
}

// --- Khung xem trước ------------------------------------------------------------------------

let shown = null;
function renderStage(full) {
  const job = selected;
  const [w, h] = job?.video_url && job.metadata.width ? [job.metadata.width, job.metadata.height] : shapeOf(job?.ratio || form.ratio);  // xong rồi thì theo hình thật, không thêm viền đen
  const kind = job ? `${job.id}${job.status}` : `${form.ratio}${form.duration}${engine().id}`;
  if (!full && job?.status !== "processing" && kind === shown) return;
  shown = kind;
  let inside;
  if (!job) inside = el("div", { className: "stage-msg" }, el("p", { className: "big" }, `${ratioName(form.ratio)}, ${form.duration} giây`), el("p", { className: "hint" }, engine().is_demo
    ? "Video mẫu sẽ hiện ở đây." : `Video do ${engine().name} tạo sẽ hiện ở đây.`));
  else if (job.video_url) inside = el("video", { src: job.video_url, controls: true, loop: true, preload: "metadata" });
  else if (isActive(job)) inside = el("div", { className: "stage-msg" }, statusTag(job.status), job.status === "processing" ? progress(job)
    : el("p", { className: "hint" }, state.queue.paused ? "Hàng đợi đang tạm dừng." : "Đang chờ tới lượt."));
  else inside = el("div", { className: "stage-msg" }, statusTag(job.status), job.status === "failed" ? reason(job) : el("p", { className: "hint" }, job.error));
  const frame = el("div", { className: "frame" }, inside);
  frame.style.setProperty("--rw", w);
  frame.style.setProperty("--rh", h);
  ui.stage.replaceChildren(el("div", { className: "stage" }, frame), job ? el("div", { className: "stage-meta" },
    el("div", {}, el("p", { className: "two" }, job.prompt), el("p", { className: "hint" }, [`mã ${job.code}`, jobLine(job), when(job.created_at), job.metadata.render_seconds ? `tạo trong ${clock(job.metadata.render_seconds)}` : null, soundTag(job), costLine(job)].filter(Boolean).join(" · ")),
      ...(job.cloud?.warnings || []).map((w) => el("p", { className: "error" }, w))),
    el("div", { className: "actions" }, isActive(job) ? button(job.cloud && job.submitted_at ? "Ngừng theo dõi" : "Huỷ", () => cancelJob(job)) : null, canFollow(job) ? button("Tải lại video", () => follow(job)) : null, job.video_url ? el("a", { className: "ghost", href: `${job.video_url}?download=true` }, "Tải MP4") : null, canShare(job) ? button("Thêm vào mẫu", () => shareAsSample(job)) : null,
      el("a", { className: "ghost", href: `#video/${job.id}` }, "Chi tiết"))) : "");
}

// --- Prompt --------------------------------------------------------------------------------

function setPrompt(text, negative) {
  document.getElementById("dialog").close();
  text = splitSubtitles(text).prompt;
  form.prompt = text;
  if (negative) form.negative = negative;
  ui.prompt.value = text;
  render();
  ui.prompt.focus();
}
async function clearPrompt() {
  if (!form.prompt || (form.prompt.length > 80 && !await confirmBox("Xoá prompt đang viết?", "Nội dung trong ô nhập sẽ mất.", "Xoá", true))) return;
  setPrompt("");
}
const promptRow = (title, text, note, negative) => el("li", {}, el("button", { type: "button", className: "pick", onclick: () => setPrompt(text, negative) }, el("b", {}, title), el("span", { className: "two" }, text), note ? el("span", { className: "hint" }, note) : null));
async function showTemplates() {
  const data = await attempt(() => api("/api/prompts"));
  if (data) openDialog("Mẫu prompt", el("p", { className: "hint" }, "Bấm một mẫu để chép vào ô nhập, rồi thay phần trong [ngoặc vuông]."), el("ul", { className: "picks" }, data.templates.map((t) => promptRow(`${data.categories[t.category]}: ${t.title}`, t.prompt))));
}
async function showHistory() {
  const items = await attempt(() => api("/api/prompts/history"));
  if (items) openDialog("Prompt đã dùng", items.length ? el("ul", { className: "picks" }, items.map((h) => promptRow(when(h.used_at), h.prompt, h.times > 1 ? `Đã dùng ${h.times} lần` : null, h.negative_prompt)))
    : empty("Chưa có prompt nào", "Prompt của mỗi video bạn tạo sẽ nằm ở đây."));
}
async function showSaved() {
  const data = await attempt(() => api("/api/prompts"));
  if (data) openDialog("Prompt đã lưu", data.items.length ? el("ul", { className: "picks" }, data.items.map((p) => promptRow((p.favorite ? "★ " : "") + p.title, p.prompt, [data.categories[p.category], ...p.tags].filter(Boolean).join(", "), p.negative_prompt)))
    : empty("Chưa lưu prompt nào", "Bấm \"Lưu lại\" dưới ô nhập, hoặc thêm ở trang Prompt."));
}
async function saveCurrent() {
  if (!form.prompt.trim()) { toast("Chưa có prompt để lưu."); return; }
  const { editPrompt } = await import("./prompts.js");
  editPrompt({ prompt: form.prompt.trim(), negative_prompt: form.negative.trim(), favorite: true });
}
function showGuide() {
  openDialog("Cách viết prompt", el("div", { className: "prose" },
    el("p", {}, "Viết 2 tới 4 câu, theo thứ tự: chủ thể, hành động, bối cảnh, ánh sáng, chuyển động máy quay, phong cách."),
    el("ul", { className: "bullets" }, ["Wan 2.2 hiểu tiếng Anh tốt hơn tiếng Việt.", "Mỗi video 3 hoặc 5 giây nên chỉ cần một hành động chính.",
      "Nói rõ máy quay: slowly pushes forward, pans left, static camera.", "Khi tạo từ ảnh, tả điều sẽ chuyển động, không cần tả lại ảnh.",
      "Tránh yêu cầu chữ trong video; model viết chữ thường sai.", "Khi ưng một kết quả, giữ seed đó rồi đổi từng phần của prompt."].map((t) => el("li", {}, t))),
    el("p", { className: "hint" }, "Ví dụ: A lone lighthouse on a cliff at dusk, waves crash below, the lamp slowly rotates, warm light through the mist, the camera glides forward.")));
}
