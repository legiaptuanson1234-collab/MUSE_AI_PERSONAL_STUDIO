// Ứng dụng của khách: tạo video, video của tôi, video mẫu, ví tiền, trợ giúp.
import { LOCALE, srv, tr } from "./lang.js";
import { alertSwitch, api, askChange, attempt, BANNED, bonusOf, button, choices, confirmBox, copy, count, draft, el, empty, field, head, icon, joinBox, lastFrame, masked, openDialog, select, shapeOf, shownName, splitSubtitles, subtitleField, tell, toast, tokens, when, withSubtitles } from "./ui.js";
import { simulation } from "./demo.js";
import { bulkPage, modelPicker } from "./hangloat.js";
import * as flowBoard from "./quytrinh.js";

const main = document.getElementById("main");
const FORM = "customer-form";
const MODES = { text_to_video: tr("Viết mô tả"), image_to_video: tr("Từ ảnh"), reference_to_video: tr("Theo mẫu") };
const fit = (seconds) => Math.min(30, Math.max(4, Math.round(seconds)));
const RATIOS = [["9:16", tr("Dọc 9:16")], ["16:9", tr("Ngang 16:9")], ["1:1", tr("Vuông 1:1")]];
const STATUS = { waiting: tr("Đang chờ"), processing: tr("Đang tạo"), completed: tr("Xong"), failed: tr("Lỗi"), cancelled: tr("Đã huỷ") };
const TOPUP = { waiting: tr("Chờ xác nhận"), done: tr("Đã cộng tiền"), rejected: tr("Không nhận"), cancelled: tr("Đã huỷ") };
const ENTRY = { topup: tr("Nạp tiền"), hold: tr("Tạo video"), refund: tr("Hoàn token"), adjust: tr("Điều chỉnh") };
const money = (v) => `${count(v)}₫`;  // tiền thật khách chuyển
const token = (v) => tokens(v, home.token_vnd);  // số trong ví, giá video
const dot = (status, text) => el("span", { className: `status ${status}` }, text);
const active = (j) => j.status === "waiting" || j.status === "processing";

let home = null, page = null, timer = null, signature = "", shownModels = "";
let form = { model: "main", mode: "text_to_video", prompt: "", ratio: "9:16", duration: 4, audio: true, subs: false, subText: null, files: [] };
/** Nháp để riêng từng tài khoản, vì nhiều người có thể đăng nhập trên cùng một máy. */
function loadDraft() {
  form = { ...form, ...draft(FORM, home.user) };
  if (!MODES[form.mode]) form.mode = "reference_to_video";  // nháp cũ còn ghi cách đã bỏ
}
const keep = () => { try { localStorage.setItem(`${FORM}-${home.user.id}`, JSON.stringify(form)); } catch { /* chỉ mất bản nháp */ } };

// --- Ưu đãi ------------------------------------------------------------------------------------------

/** Ba điều khách cần thấy ngay: video hỏng không mất tiền, lượt miễn phí, thưởng nạp. Số nào cũng là cài đặt và ví thật. */
function perks() {
  const f = home.free, best = home.bonus_tiers.at(-1), into = f.missing ? f.min_topup - f.missing : f.every - (f.next ?? f.every), goal = f.missing ? f.min_topup : f.every;
  const fill = el("i");
  if (f.every) fill.style.width = `${Math.min(100, (into / goal) * 100)}%`;
  return [
    f.every ? el("section", { className: `perk gift-perk ${f.left ? "lit" : ""}` }, el("p", { className: "perk-big" }, f.left ? tr`${f.left} video Muse 2.0 miễn phí` : tr("Tặng video Muse 2.0 miễn phí")),
      el("p", {}, f.left ? tr`Dùng ngay cho video tới ${f.seconds} giây, ví không bị trừ.` : f.missing ? tr`Nạp tổng từ ${money(f.min_topup)}, rồi cứ tiêu ${token(f.every)} là có 1 video tới ${f.seconds} giây.` : tr`Tiêu thêm ${token(f.next)} là có 1 video tới ${f.seconds} giây.`),
      f.left ? null : el("div", { className: "bar", role: "progressbar", "aria-label": f.missing ? tr("Đã nạp") : tr("Đã tiêu"), "aria-valuemin": 0, "aria-valuemax": goal, "aria-valuenow": into }, fill), f.left ? null : el("p", { className: "hint" }, tr`${f.missing ? tr("Đã nạp") : tr("Đã tiêu")} ${(f.missing ? money : token)(into)} trên ${(f.missing ? money : token)(goal)}`)) : null,
    best ? el("section", { className: "perk" }, el("p", { className: "perk-big" }, tr`Nạp được tặng tới ${best.percent}%`), el("p", {}, tr("Token tặng vào ví cùng lúc với token nạp.")),
      el("div", { className: "perk-tiers" }, home.bonus_tiers.map((t) => el("button", { type: "button", onclick: () => { wallet.want = t.amount; if (page === wallet) wallet.update(true); else location.hash = "vi"; } }, el("b", {}, money(t.amount)), el("span", {}, `+${token(bonusOf(home.bonus_tiers, t.amount).extra)}`))))) : null,
    el("section", { className: "perk safe-perk" }, el("p", { className: "perk-big" }, tr("Video hỏng, không mất token")), el("p", {}, tr("Video không tạo được thì token tự về ví. Trường hợp chưa rõ, quản trị viên kiểm tra rồi hoàn cho bạn."))),
  ].filter(Boolean);
}

// --- Tạo video -------------------------------------------------------------------------------------

const TYPES = { png: "image", jpg: "image", mp4: "video", mov: "video", wav: "audio", mp3: "audio" };
const LABEL = { image: "Image", video: "Video", audio: "Audio" };
const MAX_PICTURES = 20;
/** Flash chỉ tạo từ mô tả. Ảnh đã chọn vẫn giữ trong nháp để đổi sang Plus là dùng lại được. */
const wordsOnly = () => !model().files;
const mode = () => wordsOnly() ? "text_to_video" : form.mode;
const usedFiles = () => mode() === "text_to_video" ? [] : mode() === "image_to_video" ? form.files.filter((f) => f.type === "image").slice(0, MAX_PICTURES) : form.files;
const names = (type) => usedFiles().filter((f) => f.type === type).map((f) => f.name);
/** Mô hình đang chọn. Mô hình đã nghỉ thì lấy cái đầu tiên còn bán. */
const model = () => home.models.find((m) => m.id === form.model) || home.models[0];
/** Chỉ một ảnh mới làm khung hình đầu được. Từ hai ảnh thì gửi làm ảnh mẫu. */
const manyPictures = () => mode() === "image_to_video" && usedFiles().length > 1;
const order = () => ({ model: model().id, mode: manyPictures() ? "reference_to_video" : mode(), prompt: withSubtitles(form.prompt.trim(), form), ratio: form.ratio, duration: form.duration, audio: form.audio, images: names("image"), ref_videos: names("video"), ref_audios: names("audio") });

/** Chữ mờ trong ô mô tả, đổi theo cách tạo và số ảnh. */
const example = () => mode() === "reference_to_video" || manyPictures() ? tr("Ví dụ: Ảnh 1 là người mẫu, ảnh 2 là sản phẩm. Người mẫu ở ảnh 1 cầm sản phẩm ở ảnh 2, mỉm cười nhìn vào máy quay. Bối cảnh quán cà phê sáng, máy quay tiến chậm lại gần.")
  : mode() === "image_to_video" ? tr("Tả điều sẽ chuyển động trong ảnh. Ví dụ: cô gái quay đầu lại mỉm cười, tóc bay nhẹ trong gió, máy quay tiến chậm lại gần.") : tr("Ví dụ: một chú mèo con nằm bên cửa sổ nắng, vươn vai rồi nhìn vào máy quay. Âm thanh: tiếng mèo kêu khẽ.");

const create = {
  async open() {
    const prompt = el("textarea", { id: "prompt", rows: 6, value: form.prompt, maxLength: home.max_prompt_chars });
    prompt.oninput = () => { form.prompt = prompt.value; keep(); this.error(); };
    this.prompt = prompt;
    this.mode = el("div", { className: "tabs", role: "group", "aria-label": tr("Cách tạo") });
    this.files = el("div", { className: "field" });
    this.options = el("div", { className: "stack" });
    this.foot = el("div", { className: "submit" });
    this.problem = el("p", { className: "error", role: "alert", hidden: true });
    this.list = el("div", { className: "job-grid" });
    this.pick = el("input", { type: "file", hidden: true });
    this.pick.onchange = async () => { const files = [...this.pick.files]; this.pick.value = ""; await this.add(files); };
    main.append(el("header", { className: "hello" }, el("h1", {}, tr("Hôm nay bạn muốn làm video gì?")), this.wait = el("p", { className: "hint" })), this.perks = el("div", { className: "perks" }),
      el("form", { className: "composer", noValidate: true, onsubmit: (e) => { e.preventDefault(); this.submit(); } }, this.mode, this.files,
        el("div", { className: "field" }, el("label", { className: "label", htmlFor: "prompt" }, tr("Mô tả video")), prompt,
          el("div", { className: "tools" }, el("a", { className: "text", href: "#mau" }, tr("Chọn từ mẫu")), button(tr("Giúp tôi viết"), compose, "text"), button(tr("Viết sao cho hay?"), tips, "text"), button(tr("Xoá"), () => { form.prompt = prompt.value = ""; keep(); prompt.focus(); }, "text"))),
        this.options, this.problem, this.foot, this.pick),
      el("div", { className: "stage-col" }, el("div", { className: "between" }, el("h2", {}, tr("Đang chờ và gần đây")), el("a", { className: "link", href: "#video" }, tr("Xem tất cả"))), this.list));
    this.render();
    await this.update();
  },
  error(text = "") { this.problem.textContent = text; this.problem.hidden = !text; },
  set(change) { Object.assign(form, change); keep(); this.error(); this.render(); },
  render() {
    this.wait.textContent = model().first_frame ? tr("Viết ý tưởng, chọn khung hình, bấm tạo. Video ngắn thường xong sau 1 tới 2 phút.") : tr("Viết ý tưởng, chọn khung hình, bấm tạo. Video thường xong sau vài phút.");
    if (!model().first_frame && form.ratio === "adaptive") form.ratio = "9:16";
    this.mode.replaceChildren(...Object.entries(MODES).map(([k, t]) => el("button", { type: "button", "aria-pressed": String(k === form.mode), onclick: () => this.set({ mode: k, ratio: k === "text_to_video" && form.ratio === "adaptive" ? "9:16" : form.ratio }) }, t)));
    this.mode.hidden = wordsOnly();
    this.renderFiles();
    const ratios = mode() === "text_to_video" || !model().first_frame ? RATIOS : [...RATIOS, ["adaptive", tr("Theo ảnh")]];
    const seconds = el("input", { type: "range", id: "seconds", min: 4, max: 30, step: 1, value: form.duration });
    const shown = el("span", { className: "num" }, tr`${form.duration} giây`);
    const quick = el("div", { className: "choices small", role: "group", "aria-label": tr("Độ dài hay dùng") });
    const drawQuick = () => quick.replaceChildren(...[4, 5, 8, 10, 15, 30].map((n) => button(tr`${n} giây`, () => { seconds.value = n; seconds.oninput(); }, "", { "aria-pressed": String(n === form.duration) })));
    seconds.oninput = () => { form.duration = Number(seconds.value); shown.textContent = tr`${form.duration} giây`; keep(); drawQuick(); this.renderFoot(); };
    drawQuick();
    const sound = el("input", { type: "checkbox", checked: form.audio, onchange: () => { form.audio = sound.checked; keep(); } });
    const main = home.models.find((m) => m.id === "main");
    this.options.replaceChildren(modelPicker(home.models, model(), token, (v) => this.set({ model: v })),
      model().id === "lite" && main ? el("p", { className: "hint" }, tr`Nếu video không tạo được hoặc chờ quá lâu, bạn hãy dùng ${main.name}.`) : "",
      el("div", { className: "field" }, el("span", { className: "label" }, tr("Khung hình")), choices(tr("Khung hình"), ratios.map(([v, t]) => [v, [shape(v), t]]), form.ratio, (ratio) => this.set({ ratio }))),
      el("div", { className: "field" }, el("div", { className: "between" }, el("label", { className: "label", htmlFor: "seconds" }, tr("Độ dài")), shown), seconds, quick),
      model().sound_choice ? el("label", { className: "check" }, sound, el("span", {}, tr("Có tiếng (giá như nhau)"))) : "",
      subtitleField(form, () => { keep(); this.error(); }));
    this.renderFoot();
  },
  renderFiles() {
    this.prompt.placeholder = example();
    this.files.hidden = mode() === "text_to_video";
    if (this.files.hidden) return;
    const pictures = form.mode === "image_to_video", many = manyPictures(), one = pictures && !many, full = pictures && usedFiles().length >= MAX_PICTURES;
    this.pick.accept = pictures ? "image/png,image/jpeg" : "image/png,image/jpeg,video/mp4,video/quicktime,audio/wav,audio/mpeg";
    this.pick.multiple = true;
    const n = { image: 0, video: 0, audio: 0 };
    const drop = el("button", { type: "button", className: "drop", onclick: () => this.pick.click() }, el("b", {}, pictures ? (usedFiles().length ? tr("Thêm ảnh") : tr("Chọn một hoặc nhiều ảnh")) : tr("Chọn ảnh, video hoặc âm thanh mẫu")),
      el("span", {}, pictures ? tr`JPG hoặc PNG, mỗi ảnh tới ${model().first_frame ? 20 : 10} MB, tối đa ${MAX_PICTURES} ảnh` : model().first_frame ? tr("Ảnh 20 MB, video MP4/MOV 100 MB, âm thanh 15 MB") : tr("Ảnh 10 MB, video MP4/MOV 40 MB, âm thanh 15 MB, tổng tối đa 50 MB")));
    drop.ondragover = (e) => { e.preventDefault(); drop.classList.add("over"); };
    drop.ondragleave = () => drop.classList.remove("over");
    drop.ondrop = (e) => { e.preventDefault(); drop.classList.remove("over"); this.add([...e.dataTransfer.files]); };
    const rows = usedFiles().map((f) => {
      const at = ++n[f.type], tag = f.type === "image" ? tr`ảnh ${at}` : `@${LABEL[f.type]} ${at}`;
      return el("li", {}, f.type === "image" ? el("img", { src: `/media/uploads/${f.name}`, alt: "" }) : el("span", { className: "kind" }, f.type === "video" ? "Video" : tr("Tiếng")),
        el("div", {}, one ? null : el("b", {}, f.type === "image" ? tr`Ảnh ${at}` : tag), el("p", { className: "hint clip" }, f.label)),
        one ? el("span") : button(tr("Chèn"), () => { const from = this.prompt.selectionStart; form.prompt = this.prompt.value = `${form.prompt.slice(0, from)}${tag} ${form.prompt.slice(from)}`; keep(); this.prompt.focus(); }, "text"),
        button(icon("close"), () => { form.files = form.files.filter((x) => x !== f); this.set({}); }, "icon-button", { "aria-label": tr`Bỏ ${f.label}` }));
    });
    this.files.replaceChildren(...[rows.length ? el("ul", { className: "files" }, rows) : null, full ? null : drop,
      pictures ? el("p", { className: "hint" }, many ? tr("Hãy nói rõ từng ảnh trong mô tả, ví dụ: ảnh 1 là người mẫu, ảnh 2 là sản phẩm. Máy dùng các ảnh làm mẫu, không chắc mở đầu đúng bằng ảnh nào. Giá không đổi.") : model().first_frame ? tr("Một ảnh: video mở đầu đúng bằng ảnh đó. Nhiều ảnh: máy lấy các ảnh làm mẫu.") : tr("Một ảnh: video mở đầu theo ảnh đó, có thể không giống hệt. Nhiều ảnh: máy lấy các ảnh làm mẫu.")) : el("p", { className: "hint" }, tr("Bấm Chèn để nhắc tới file trong mô tả, ví dụ: ảnh 1 là người mẫu, ảnh 2 là sản phẩm. Cần ít nhất một ảnh hoặc video."))].filter(Boolean));
  },
  renderFoot() {
    const price = model().price_per_second * form.duration, free = home.free.ready && home.free.left > 0 && form.duration <= home.free.seconds && !usedFiles().length, short = price > home.balance && !free, full = home.active >= home.max_active, paused = home.user.status !== "active";
    this.foot.replaceChildren(...[
      home.problem && !free ? el("p", { className: "notice" }, srv(home.problem)) : paused ? el("p", { className: "notice" }, tr`Tài khoản đang bị tạm dừng tạo video. ${srv(home.user.status_note)} Hãy liên hệ quản trị viên.`)
        : full ? el("p", { className: "notice" }, tr`Bạn đang có ${home.active} video chưa xong. Chờ một video xong rồi tạo tiếp nhé.`)
          : short ? el("p", { className: "notice" }, tr`Ví còn ${token(home.balance)}, thiếu ${token(price - home.balance)}.`) : null,
      short && !home.problem && !paused ? el("a", { className: "primary big", href: "#vi" }, tr("Nạp tiền")) : el("button", { type: "submit", className: "primary big", disabled: !!home.problem && !free || full || paused }, model().price_per_second && !free ? tr`Tạo video, ${token(price)}` : tr("Tạo video")),
      home.free.left ? el("p", { className: "notice" }, !home.free.ready ? tr("Video miễn phí đang tạm nghỉ. Lượt của bạn vẫn còn, bạn quay lại sau nhé.") : free ? tr`Bạn có ${home.free.left} lượt miễn phí. Video này dùng được, kéo dài tới ${home.free.seconds} giây vẫn tính 1 lượt.` : usedFiles().length ? tr("Video miễn phí chỉ tạo từ mô tả, không dùng ảnh.") : tr`Bạn có ${home.free.left} lượt miễn phí cho video tới ${home.free.seconds} giây.`) : null,
      model().price_per_second ? el("p", { className: "hint" }, tr`Trong ví ${token(home.balance)}. `, el("span", { className: "safe" }, tr("Video hỏng không mất token."))) : null].filter(Boolean));
  },
  async add(files) {
    this.error();
    if (form.mode === "image_to_video") {
      const room = MAX_PICTURES - usedFiles().length, pictures = files.filter((f) => ["image/png", "image/jpeg"].includes(f.type));
      if (pictures.length < files.length) this.error(tr("Mục này chỉ nhận ảnh JPG hoặc PNG."));
      if (pictures.length > room) this.error(tr`Tối đa ${MAX_PICTURES} ảnh cho một video, các ảnh dư đã được bỏ qua.`);
      files = pictures.slice(0, room);
    }
    for (const f of files) {
      toast(tr`Đang tải lên ${f.name}…`);
      try {
        const r = await api("/api/my/uploads", { method: "POST", body: f });
        const type = TYPES[r.name.split(".").pop()];
        form.files.push({ name: r.name, type, label: f.name, ...(type === "video" ? { seconds: await videoLength(`/media/uploads/${r.name}`) } : {}) });
      } catch (e) { this.error(`${f.name}: ${e.message}`); }
    }
    keep();
    if (page === this) this.render();
  },
  async submit() {
    this.error();
    if (!form.prompt.trim()) { this.error(tr("Hãy viết mô tả trước.")); this.prompt.focus(); return; }
    if (mode() === "image_to_video" && !names("image").length) { this.error(tr("Hãy chọn ít nhất một ảnh.")); return; }
    if (mode() === "reference_to_video" && !names("image").length && !names("video").length) { this.error(tr("Cần ít nhất một ảnh hoặc video mẫu.")); return; }
    // Mô tả nhắc tới file chưa thêm thì dừng lại, để khách không mất tiền cho một video lệch.
    if (mode() === "reference_to_video" && /@video1\b/i.test(form.prompt) && !names("video").length) { this.error(tr("Mô tả nhắc tới @video1: bạn hãy thêm video mẫu.")); return; }
    const pictures = Math.max(0, ...[...form.prompt.matchAll(/@image(\d+)/gi)].map((m) => Number(m[1])));
    if (mode() === "reference_to_video" && names("image").length < pictures) { this.error(tr`Mô tả cần ${pictures} ảnh, bạn hãy thêm cho đủ.`); return; }
    const go = this.foot.querySelector("button.primary");
    go.disabled = true;
    try {
      const body = order();
      if (body.prompt.length > home.max_prompt_chars) throw new Error(tr`Mô tả và phần phụ đề cộng lại dài quá ${count(home.max_prompt_chars)} ký tự. Hãy viết ngắn bớt.`);
      const seen = await api("/api/my/check", { json: body });
      const how = await confirmOrder(seen);
      if (how === "match") { form.duration = fit(usedFiles().find((f) => f.type === "video").seconds); keep(); this.render(); await this.submit(); return; }
      if (how) {
        const free = how === "free";
        const job = await api("/api/my/jobs", { json: { ...body, request_id: crypto.randomUUID(), free, confirmed_vnd: free ? 0 : seen.price } });
        toast(tr`Đã nhận video ${job.code}.`);
        await refresh();
      }
    } catch (e) { this.error(e.message); await refresh(); }
    if (page === this) this.renderFoot();
  },
  async update() {
    this.renderFoot();
    this.perks.replaceChildren(...perks());
    const { items } = await api("/api/my/jobs?limit=6");
    paint(this.list, items, () => empty(tr("Video của bạn sẽ hiện ở đây"), tr("Chưa biết làm gì? Bấm một ý để điền sẵn vào ô mô tả."), el("div", { className: "ideas" }, IDEAS.map(([title, text]) => el("button", { type: "button", className: "idea", onclick: () => { form.prompt = this.prompt.value = text; keep(); this.error(); this.prompt.focus(); } }, el("b", {}, title), el("span", { className: "hint two" }, text)))), el("a", { className: "ghost", href: "#mau" }, tr("Xem thêm mẫu"))));
  },
};
const IDEAS = [[tr("Món ăn"), tr("Cận cảnh bát phở bò nóng, khói bốc lên trong ánh sáng ấm, đũa gắp bánh phở lên chậm rãi. Máy quay tiến chậm lại gần. Âm thanh: tiếng xì xụp nhẹ, tiếng quán xá xa xa.")],
  [tr("Phong cảnh"), tr("Ruộng bậc thang Mù Cang Chải lúa chín vàng lúc bình minh, sương trôi trong thung lũng. Máy quay bay chậm từ trên cao. Âm thanh: tiếng gió, tiếng chim.")],
  [tr("Sản phẩm"), tr("Lọ nước hoa thuỷ tinh đứng trên mặt đá đen ướt, ánh sáng vàng lướt qua thân lọ, giọt nước lăn chậm. Máy quay xoay quanh lọ. Âm thanh: tiếng nước nhỏ giọt.")]];
function shape(ratio) {
  const [w, h] = shapeOf(ratio), box = el("span", { className: "shape", "aria-hidden": "true" });
  box.style.width = `${(15 * w) / Math.max(w, h)}px`;
  box.style.height = `${(15 * h) / Math.max(w, h)}px`;
  return box;
}
/** Số giây của video mẫu, đọc từ chính file đã tải lên. Trình duyệt không mở được thì là null. */
function videoLength(src) {
  return new Promise((resolve) => {
    const video = document.createElement("video");
    const done = (s) => { clearTimeout(timer); resolve(Number.isFinite(s) && s > 0 ? Math.round(s * 10) / 10 : null); };
    const timer = setTimeout(done, 5000);
    video.onloadedmetadata = () => done(video.duration);
    video.onerror = () => done();
    video.preload = "metadata";
    video.src = src;
  });
}
function confirmOrder(seen) {
  return new Promise((resolve) => {
    let how = null;
    const free = seen.free.ready && seen.free.left > 0 && form.duration <= seen.free.seconds && !usedFiles().length, pick = (v) => () => { how = v; box.close(); };
    const row = (a, b) => el("div", { className: "between" }, el("span", {}, a), el("b", { className: "num" }, b));
    const enough = seen.balance >= seen.price;
    // Có video mẫu: hỏi lại độ dài (khách tự quyết), và xác nhận quyền dùng hình người.
    const clip = mode() === "reference_to_video" ? usedFiles().find((f) => f.type === "video") : null, sec = clip?.seconds, want = sec ? fit(sec) : null;
    const agree = el("input", { type: "checkbox", onchange: () => { paid.disabled = !agree.checked || !enough || !!seen.problem; } });
    const paid = button(tr`Tạo video, ${token(seen.price)}`, pick("paid"), free ? "ghost" : "primary", { disabled: !!clip || !enough || !!seen.problem });
    const asks = !clip ? [] : [
      el("p", { className: "notice" }, !sec ? tr("Bạn đã chỉnh thời lượng khớp video mẫu chưa?") : want !== form.duration ? tr`Bạn đã chỉnh thời lượng khớp video mẫu chưa? Video mẫu dài ${sec} giây, bạn đang chọn ${form.duration} giây.` : tr`Video mẫu dài ${sec} giây, bạn chọn ${form.duration} giây: đã khớp.`),
      el("label", { className: "check" }, agree, el("span", {}, tr("Tôi có quyền dùng ảnh và video này. Người trong đó từ 18 tuổi, đã đồng ý, và tôi không giả mạo ai.")))];
    const box = openDialog(tr("Tạo video này?"), ...asks, el("p", { className: "two" }, form.prompt), el("p", { className: "hint" }, tr`${MODES[mode()]}${manyPictures() ? tr` (${usedFiles().length} ảnh làm mẫu)` : ""}, ${form.duration} giây, ${!model().sound_choice ? tr("tiếng do máy tự chọn") : form.audio ? tr("có tiếng") : tr("không tiếng")}${form.subs ? tr(", có phụ đề") : tr(", không phụ đề")}`),
      seen.warnings.map((w) => el("p", { className: "notice" }, srv(w))), el("div", { className: "total" }, home.models.length > 1 || model().id !== "main" ? row(tr("Mô hình"), model().name) : "", row(tr("Giá"), token(seen.price)), row(tr("Còn lại trong ví"), enough ? token(seen.balance - seen.price) : tr("Không đủ"))),
      el("p", { className: "hint" }, free ? tr`Bạn còn ${seen.free.left} lượt miễn phí. Dùng lượt thì ví không bị trừ. Khi đã bắt đầu tạo thì không huỷ được.` : tr("Video lỗi thì token tự về ví. Khi đã bắt đầu tạo thì không huỷ được.")),
      free && model().sound_choice ? el("p", { className: "hint" }, tr("Video miễn phí: thường chờ vài phút, tiếng do máy tự chọn.")) : "",
      home.keep_minutes ? el("p", { className: "notice" }, tr`Video tự xoá ${span(home.keep_minutes)} sau khi tạo xong. Hãy giữ trang mở và tải về máy ngay.`) : "",
      el("div", { className: "actions end" }, button(tr("Thôi"), () => box.close()), want && want !== form.duration ? button(tr`Chỉnh thành ${want} giây`, pick("match"), "ghost") : null, paid, free ? button(tr("Dùng 1 video Muse 2.0 miễn phí"), pick("free"), "primary") : null));
    box.addEventListener("close", () => resolve(how), { once: true });
  });
}
/** Khách chọn từng ý, trang ghép thành một mô tả đủ ý. Chỉ điền khi khách bấm dùng. */
const PARTS = [[tr("Máy quay"), [tr("Đứng yên"), tr("Tiến chậm lại gần"), tr("Lùi dần ra xa"), tr("Đi theo nhân vật"), tr("Bay từ trên cao"), tr("Xoay quanh chủ thể")]],
  [tr("Ánh sáng"), [tr("Nắng sớm dịu"), tr("Hoàng hôn vàng"), tr("Đèn neon ban đêm"), tr("Trời mưa âm u"), tr("Đèn phòng chụp sản phẩm")]],
  [tr("Phong cách"), [tr("Như phim điện ảnh"), tr("Quảng cáo sang trọng"), tr("Đời thường chân thật"), tr("Hoạt hình 3D"), tr("Hoạt hình vẽ tay")]]];
const FULL = { [tr("Máy quay")]: (v) => tr`Máy quay ${v}`, [tr("Ánh sáng")]: (v) => tr`Ánh sáng: ${v}`, [tr("Phong cách")]: (v) => tr`Phong cách: ${v}` };
function compose() {
  const line = (label, placeholder) => { const i = el("input", { type: "text", maxLength: 300, placeholder }); i.oninput = draw; return [i, field(label, i)]; };
  const chosen = {}, preview = el("p", { className: "preview" });
  const [who, whoBox] = line(tr("Ai hoặc cái gì?"), tr("một ly cà phê sữa đá")), [does, doesBox] = line(tr("Đang làm gì? Một hành động thôi"), tr("đá tan chậm, sữa loang dần xuống")), [where, whereBox] = line(tr("Ở đâu?"), tr("trên bàn gỗ cạnh cửa sổ quán nhỏ")), [sound, soundBox] = line(tr("Âm thanh"), tr("tiếng đá chạm ly, tiếng quán xá nhẹ"));
  const clean = (i) => i.value.trim().replace(/[.\s]+$/, ""), upper = (t) => t.charAt(0).toUpperCase() + t.slice(1);
  const result = () => {
    const scene = [[clean(who), clean(does)].filter(Boolean).join(" "), clean(where)].filter(Boolean).join(", ");
    return scene ? [upper(scene), ...PARTS.filter(([k]) => chosen[k]).map(([k]) => FULL[k](chosen[k].charAt(0).toLowerCase() + chosen[k].slice(1))), form.audio && clean(sound) ? tr`Âm thanh: ${clean(sound)}` : ""].filter(Boolean).join(". ") + "." : "";
  };
  const use = button(tr("Dùng mô tả này"), () => { form.prompt = create.prompt.value = result(); keep(); create.error(); box.close(); create.prompt.focus(); }, "primary");
  function draw() { preview.textContent = result() || tr("Mô tả ghép lại sẽ hiện ở đây."); use.disabled = !clean(who) || !clean(does); }
  const picks = PARTS.map(([label, options]) => el("div", { className: "field" }, el("label", { className: "label" }, label, select([["", tr("Để máy tự chọn")], ...options.map((o) => [o, o])], "", (v) => { chosen[label] = v; draw(); }))));
  const box = openDialog(tr("Giúp tôi viết"), el("div", { className: "form" }, whoBox, doesBox, whereBox, el("div", { className: "trio" }, picks), form.audio ? soundBox : null, preview,
    form.prompt.trim() ? el("p", { className: "hint" }, tr("Mô tả này sẽ thay cho mô tả bạn đang viết.")) : null), el("div", { className: "actions end" }, button(tr("Thôi"), () => box.close()), use));
  draw();
  who.focus();
}
async function nextScene(j) {
  toast(tr("Đang lấy khung hình cuối…"));
  const r = await attempt(async () => api("/api/my/uploads", { method: "POST", body: await lastFrame(j.video_url) }));
  if (!r) return;
  Object.assign(form, { model: "main", mode: "image_to_video", prompt: "", ratio: RATIOS.some(([v]) => v === j.ratio) ? j.ratio : "adaptive", duration: j.duration, audio: j.audio, files: [{ name: r.name, type: "image", label: tr`Cảnh cuối của ${j.code}` }] });
  keep();
  if (page === create) { create.prompt.value = ""; create.set({}); create.prompt.focus(); window.scrollTo(0, 0); } else location.hash = "tao";
  toast(tr("Viết chuyện xảy ra tiếp theo rồi bấm Tạo video."));
}
/** Đưa video cũ vào làm mẫu và điền sẵn yêu cầu sửa. Khách vẫn phải xem giá rồi mới tạo. */
async function change(j) {
  const prompt = await askChange();
  if (!prompt) return;
  toast(tr("Đang chuẩn bị video…"));
  const r = await attempt(async () => { const file = await fetch(j.video_url); if (!file.ok) throw new Error(tr("Không đọc được video này.")); return api("/api/my/uploads", { method: "POST", body: await file.blob() }); });
  if (!r) return;
  const { subs, subText } = splitSubtitles(j.prompt);
  Object.assign(form, { model: "main", mode: "reference_to_video", prompt, subs: !!subs, subText: subText ?? form.subText, ratio: j.ratio, duration: j.duration, audio: j.audio, files: [{ name: r.name, type: "video", label: tr`Video ${j.code}` }] });
  showForm();
  toast(tr("Đã điền sẵn. Xem lại rồi bấm Tạo video."));
}
const showForm = () => { keep(); if (page === create) { create.prompt.value = form.prompt; create.set({}); create.prompt.focus(); window.scrollTo(0, 0); } else location.hash = "tao"; };
/** Vài bản khác nhau của cùng một ý. Chỉ điền sẵn vào trang Hàng loạt; tổng tiền được xác nhận ở đó. */
function variants(j) {
  const { prompt, ...subs } = splitSubtitles(j.prompt), base = prompt.replace(/\s*\n\s*/g, " ").trim();
  let kind = "", many = 3;
  const same = tr("Giữ nguyên mô tả"), box = openDialog(tr("Tạo biến thể"), el("div", { className: "form" }, el("p", { className: "two" }, base),
    field(tr("Các bản khác nhau ở"), select([["", same], ...PARTS.map(([k]) => [k, k])], kind, (v) => { kind = v; }), tr("Giữ nguyên mô tả thì máy vẫn cho ra các bản khác nhau.")),
    field(tr("Số bản"), select([2, 3, 4, 5].map((n) => [n, tr`${n} video`]), many, (v) => { many = Number(v); })),
    j.images.length ? el("p", { className: "hint" }, tr("Ảnh của video này được dùng làm mẫu cho mọi bản.")) : null, el("p", { className: "hint" }, tr("Mỗi bản là một video, tính giá riêng. Bước sau bạn xem từng mô tả và tổng giá rồi mới tạo. Kịch bản đang viết dở ở trang Hàng loạt sẽ được thay."))),
  el("div", { className: "actions end" }, button(tr("Thôi"), () => box.close()), button(tr("Xem trước"), () => {
    const looks = kind ? PARTS.find(([k]) => k === kind)[1] : [], end = /[.!?。！？]$/.test(base) ? " " : ". ";
    const texts = Array.from({ length: many }, (_, i) => kind ? `${base}${end}${FULL[kind](looks[i].charAt(0).toLowerCase() + looks[i].slice(1))}.` : base);
    bulk.fill({ engine: j.model, model: j.images.map((name, i) => ({ name, label: tr`Ảnh ${i + 1}` })), products: [], text: texts.join("\n\n"), perLine: false, lead: "", duration: j.duration, audio: j.audio, ...subs, ...(RATIOS.some(([v]) => v === j.ratio) ? { ratio: j.ratio } : {}) });
    box.close();
    location.hash = "hang-loat";
  }, "primary")));
}
function tips() {
  openDialog(tr("Viết mô tả sao cho hay"), el("p", {}, tr("Viết như đang kể lại một cảnh phim ngắn. Đủ 5 ý này là tốt:")),
    el("ul", { className: "banned" }, [tr("Ai hoặc cái gì: một bát phở, một chú mèo, một cô gái áo đỏ."), tr("Đang làm gì: một hành động thôi, đừng nhồi nhiều."), tr("Ở đâu, lúc nào: chợ đêm, bờ biển lúc bình minh."), tr("Máy quay: đứng yên, tiến chậm lại gần, bay từ trên cao."), tr("Âm thanh: tiếng mưa, tiếng xèo xèo, không có nhạc.")].map((t) => el("li", {}, t))),
    el("p", { className: "hint" }, tr("Lời thoại tiếng Việt hiện chưa ổn định, nên thêm lời đọc sau bằng ứng dụng dựng phim. Chữ trong video cũng hay sai.")));
}

// --- Thẻ video ------------------------------------------------------------------------------------------

/** Vẽ lại chỉ những thẻ đã đổi, để video đang phát không bị ngắt. */
function paint(box, items, none) {
  const old = new Map([...box.children].map((c) => [c.dataset.key, c]));
  const nodes = items.map((j) => {
    const key = `${j.id}|${j.status}|${j.stage}|${j.progress}|${j.refunded}|${j.keep_until}|${j.keep_flow}`;
    const node = old.get(key) || card(j);
    node.dataset.key = key;
    return node;
  });
  if (!nodes.length || nodes.length !== box.children.length || nodes.some((n, i) => n !== box.children[i])) box.replaceChildren(...(nodes.length ? nodes : [none()]));
}
/** Video Flash hỏng hay chờ lâu thì chỉ khách sang mô hình chính. Video tặng và video đã xong không cần nhắc. */
function otherModel(j) {
  const main = home.models.find((m) => m.id === "main");
  if (j.model !== "lite" || !main || !(active(j) || j.status === "failed")) return null;
  return el("p", { className: "hint" }, j.status === "failed" ? tr`Video không tạo được. Bạn thử tạo bằng ${main.name} nhé.` : j.can_cancel ? tr`Chờ quá lâu? Bạn huỷ video này để nhận lại token, rồi tạo bằng ${main.name}.` : tr`Chờ quá lâu? Bạn có thể tạo bằng ${main.name}. Video này vẫn chạy tiếp và vẫn tính token, trừ khi nó bị lỗi.`);
}
function card(j) {
  let bar = null;
  if (active(j)) {
    const fill = el("i");
    if (j.progress) fill.style.width = `${j.progress}%`;
    bar = el("div", {}, el("p", {}, srv(j.stage), j.progress ? ` · ${j.progress}%` : ""), j.progress ? el("div", { className: "bar" }, fill) : null);
  }
  const video = j.video_url ? el("video", { src: j.video_url, controls: true, preload: "metadata", poster: j.thumb_url || "", playsInline: true }) : null;
  return el("article", { className: "panel job-card" },
    el("div", { className: "between" }, dot(j.status, STATUS[j.status]), button(tr`Mã ${j.code}`, () => copy(j.code), "text code", { title: tr("Bấm để chép mã") })),
    el("p", { className: "two" }, j.prompt), video, bar,
    j.reason ? el("div", { className: "notice" }, el("b", {}, `${srv(j.reason.title)} (${j.reason.code})`), el("p", {}, srv(j.reason.customer)), el("p", {}, j.refunded ? j.price_vnd ? tr`Đã hoàn ${token(j.price_vnd)} vào ví.` : tr("Lượt miễn phí đã được trả lại.") : j.price_vnd ? tr("Token đang được giữ, quản trị viên sẽ kiểm tra và hoàn lại nếu không có video.") : "")) : null, otherModel(j),
    el("p", { className: "hint" }, [j.model_name, tr`${j.duration} giây`, j.price_vnd ? (j.refunded ? tr("đã hoàn token") : token(j.price_vnd)) : j.price_vnd === 0 ? tr("miễn phí") : null, when(j.created_at)].filter(Boolean).join(" · ")),
    home.keep_minutes ? keepLine(j) : j.keep_until ? el("p", { className: "hint" }, el("b", {}, tr`Tự xoá sau ${new Date(j.keep_until * 1000).toLocaleString(LOCALE, { hour: "2-digit", minute: "2-digit", day: "2-digit", month: "2-digit" })}. Hãy tải về máy trước.`)) : null,
    el("div", { className: "actions" }, j.video_url ? el("a", { className: "primary", href: `${j.video_url}?download=true` }, tr("Tải về máy")) : null,
      j.video_url ? button(tr("Nối dài"), () => nextScene(j), "ghost", { title: tr("Làm cảnh tiếp theo, bắt đầu từ khung hình cuối của video này") }) : null,
      j.video_url ? button(tr("Sửa video"), () => change(j)) : null, j.video_url && !j.ref_videos.length && !j.ref_audios.length ? button(tr("Tạo biến thể"), () => variants(j)) : null,
      active(j) ? null : button(j.video_url ? tr("Nhân bản") : tr("Thử lại"), () => reuse(j), "ghost", { title: tr("Điền lại đúng mô tả và cài đặt cũ. Bạn xem giá rồi mới tạo.") }),
      j.can_cancel ? button(tr("Huỷ"), async () => { if (await confirmBox(tr("Huỷ video này?"), tr("Token sẽ về lại ví ngay."), tr("Huỷ video"))) { await attempt(() => api(`/api/my/jobs/${j.id}/cancel`, { method: "POST" }), tr("Đã huỷ, token đã về ví.")); refresh(); } }) : null,
      button(tr("Báo lỗi"), () => report(j), "text"),
      active(j) ? null : button(tr("Xoá"), async () => {
        if (!await confirmBox(tr("Xoá video này?"), tr("Video sẽ biến mất khỏi danh sách của bạn. Hãy tải về trước nếu còn cần."), tr("Xoá"), true)) return;
        for (const v of document.querySelectorAll("main video")) { v.pause(); v.removeAttribute("src"); v.load(); }
        await new Promise((r) => setTimeout(r, 300));
        await attempt(() => api(`/api/my/jobs/${j.id}`, { method: "DELETE" }), tr("Đã xoá."));
        page.update?.();
      }, "text")));
}
function reuse(j) {
  const file = (type) => (name, i) => ({ name, type, label: `${LABEL[type]} ${i + 1}` });
  Object.assign(form, { model: j.model, mode: j.mode, ...splitSubtitles(j.prompt), ratio: j.ratio, duration: j.duration, audio: j.audio,
    files: [...j.images.map(file("image")), ...j.ref_videos.map(file("video")), ...j.ref_audios.map(file("audio"))] });
  keep();
  if (page === create) { create.prompt.value = form.prompt; create.set({}); create.prompt.focus(); } else location.hash = "tao";
}
function report(j) {
  const text = el("textarea", { rows: 4, maxLength: 1000, placeholder: j ? tr("Video bị làm sao? Ví dụ: hình bị giật, không có tiếng, không đúng mô tả.") : tr("Bạn cần giúp gì?") });
  const box = openDialog(j ? tr`Báo lỗi video ${j.code}` : tr("Nhắn quản trị viên"), field(tr("Nội dung"), text), el("div", { className: "actions end" }, button(tr("Thôi"), () => box.close()), button(tr("Gửi"), async () => {
    const r = await attempt(() => api("/api/my/tickets", { json: { message: text.value, ...(j ? { job_id: j.id } : {}) } }));
    if (r) { box.close(); toast(tr`Đã gửi. Mã phiếu ${r.code}.`); if (page === help) help.update(true); }
  }, "primary")));
  text.focus();
}

// --- Video của tôi --------------------------------------------------------------------------------------------

let clockAhead = 0;  // đồng hồ máy khách chạy trước máy chủ bao nhiêu giây
/** Lưu lần lượt từng video về máy khách. */
async function saveVideos(rows) {
  for (const j of rows) { el("a", { href: `/media/videos/${j.id}?download=true`, download: `${j.code}.mp4` }).click(); await new Promise((r) => setTimeout(r, 900)); }
}
const span = (m) => m % 60 ? tr`${m} phút` : tr`${m / 60} giờ`;
const flowNote = () => tr`Video làm ở trang Quy trình được giữ tới khi mọi video của bạn chạy xong, rồi thêm ${span(Math.max(home.keep_minutes, home.flow_keep_minutes))}.`;
/** Còn bao lâu thì video bị xoá. Hết giờ thì hỏi lại máy chủ cho tới khi thẻ được gỡ. */
function keepLine(j) {
  if (j.keep_flow) return el("p", { className: "hint" }, tr("Đang được giữ cho các cảnh sau. Mọi video chạy xong mới bắt đầu đếm giờ xoá."));
  if (!j.keep_until) return null;
  const box = el("p", { className: "keep-left", role: "timer" });
  const tick = () => {
    const left = Math.ceil(j.keep_until + clockAhead - Date.now() / 1000), two = (n) => String(n).padStart(2, "0"), h = Math.floor(left / 3600);
    box.textContent = left <= 0 ? tr("Đã hết hạn giữ, video đang được xoá.") : tr`Còn ${h ? `${h}:${two(Math.floor(left / 60) % 60)}` : Math.floor(left / 60)}:${two(left % 60)} là tự xoá hẳn. Hãy tải về máy ngay.`;
    box.classList.toggle("soon", left <= 60);
    setTimeout(() => { if (!box.isConnected) return; if (left <= 0) page?.update?.()?.catch?.(() => {}); tick(); }, left <= 0 ? 6000 : 1000);
  };
  tick();
  return box;
}
const keepNote = () => home.keep_minutes ? el("p", { className: "notice" }, el("b", {}, tr`Video chỉ nằm trong thư viện ${span(home.keep_minutes)} kể từ lúc tạo xong, rồi tự xoá hẳn.`), " ", tr("Hãy giữ trang mở và tải về máy ngay khi xong."), " ", flowNote()) : home.keep_days ? el("p", { className: "notice" }, tr`Video chỉ được giữ ${home.keep_days} ngày rồi tự xoá hẳn. Tạo xong bạn hãy tải về máy.`) : null;
const autoKey = () => `auto-save-${home.user.id}`;
const autoOn = () => { try { return localStorage.getItem(autoKey()) === "1"; } catch { return false; } };
function autoSave() {
  const box = el("input", { type: "checkbox", checked: autoOn() });
  box.onchange = () => { try { localStorage.setItem(autoKey(), box.checked ? "1" : "0"); } catch { /* trình duyệt không cho nhớ */ } if (box.checked) toast(tr("Đã bật. Trình duyệt có thể hỏi cho phép tải nhiều file, bạn chọn Cho phép.")); };
  return el("label", { className: "check" }, box, el("span", {}, tr("Tự tải về máy khi video xong (cần mở trang này)")));
}
const videos = {
  filter: { status: "", q: "" }, size: 24,
  async open() {
    this.size = 24;
    const tabs = el("div"), q = el("input", { type: "search", value: this.filter.q, placeholder: tr("Tìm theo mã hoặc mô tả"), "aria-label": tr("Tìm video") });
    let wait;
    q.oninput = () => { clearTimeout(wait); wait = setTimeout(() => { this.filter.q = q.value; this.update(); }, 250); };
    const draw = () => tabs.replaceChildren(choices(tr("Lọc"), [["", tr("Tất cả")], ["active", tr("Đang chờ")], ["completed", tr("Xong")], ["failed", tr("Lỗi, đã huỷ")]], this.filter.status, (v) => { this.filter.status = v; draw(); this.update(); }));
    draw();
    this.list = el("div", { className: "cards" });
    this.more = el("div", { className: "more-row" });
    main.append(head(tr("Video của tôi"), null, button(tr("Huỷ video chờ"), cancelWaiting), button(tr("Tải tất cả"), () => this.saveAll()), button(tr("Ghép video"), joinVideos), el("a", { className: "primary", href: "#tao" }, tr("Tạo video"))), el("div", { className: "filters" }, q, tabs), keepNote() || "", autoSave(), alertSwitch() || "", this.list, this.more);
    await this.update();
  },
  /** Tải lần lượt những video xong đang hiện. Trình duyệt có thể hỏi cho phép tải nhiều file một lần. */
  async saveAll() {
    const rows = (this.items || []).filter((j) => j.video_url);
    if (!rows.length) { toast(tr("Chưa có video nào xong trong danh sách này.")); return; }
    if (!await confirmBox(tr`Tải ${rows.length} video về máy?`, tr("Trình duyệt có thể hỏi cho phép tải nhiều file, bạn chọn Cho phép."), tr`Tải ${rows.length} video`)) return;
    await saveVideos(rows);
  },
  async update() {
    const p = new URLSearchParams({ limit: Math.min(60, this.size), q: this.filter.q });
    if (this.filter.status) p.set("status", this.filter.status);
    const { items, total } = await api(`/api/my/jobs?${p}`);
    if (page !== this) return;
    this.items = items;
    paint(this.list, items, () => this.filter.q || this.filter.status ? empty(tr("Không có video nào khớp"), tr("Thử bỏ bộ lọc.")) : empty(tr("Chưa có video nào"), tr("Video bạn tạo sẽ nằm ở đây."), el("a", { className: "primary", href: "#tao" }, tr("Tạo video đầu tiên"))));
    this.more.replaceChildren(total > items.length && this.size < 60 ? button(tr("Xem thêm"), () => { this.size += 24; this.update(); }) : total > items.length ? el("p", { className: "hint" }, tr("Tìm theo mã hoặc mô tả để thấy video cũ hơn.")) : "");
  },
};

async function joinVideos() {
  const data = await attempt(() => api("/api/my/jobs?status=completed&limit=60"));
  if (data) joinBox(data.items, "/api/my/join", home.max_join, home.max_join_seconds);
}
async function cancelWaiting() {
  const { items } = await api("/api/my/jobs?status=active&limit=60"), rows = items.filter((j) => j.can_cancel);
  if (!rows.length) { toast(tr("Không có video nào đang chờ.")); return; }
  if (!await confirmBox(tr`Huỷ ${rows.length} video đang chờ?`, tr("Token của các video này về ví ngay. Video đã bắt đầu tạo vẫn chạy tiếp."), tr`Huỷ ${rows.length} video`)) return;
  let n = 0;
  for (const j of rows) try { await api(`/api/my/jobs/${j.id}/cancel`, { method: "POST" }); n++; } catch { /* vừa kịp gửi đi */ }
  toast(tr`Đã huỷ ${n} video, token đã về ví.`);
  refresh();
}

// Mở đúng cách đã tạo ra video mẫu. Mẫu cũ chưa ghi cách tạo thì đoán: có nhắc @image1 hay @video1 là "Theo mẫu" (chỉ Plus), còn lại là "Viết mô tả".
const wayOf = (sample) => sample.setup?.mode || (/@(image|video)1\b/i.test(sample.prompt) ? "reference_to_video" : "text_to_video");
const needText = ({ need }) => [[need.image, tr`${need.image} ảnh`], [need.video, tr`${need.video} video`], [need.audio, tr`${need.audio} file giọng`]].filter(([n]) => n).map(([, t]) => t).join(", ");
const sampleModel = (sample) => home.models.find((m) => m.id === (sample.setup?.model || "main")) || home.models[0];
const useSample = async (sample) => {
  const way = wayOf(sample);
  const { prompt, subs, subText } = splitSubtitles(sample.prompt);
  Object.assign(form, { mode: way, prompt, subs: !!subs, subText: subText ?? form.subText, ratio: sample.ratio, duration: sample.duration, model: sample.setup?.model || "main" });  // mẫu cũ đều tạo bằng Muse 2.0 Plus
  const { setup } = sample;
  form.files = form.files.filter((f) => !f.sample);  // file của mẫu chọn trước đó; file khách tự tải lên thì giữ
  if (setup) {
    form.audio = setup.audio;
    if (setup.files.length) {
      const n = { image: 0, video: 0, audio: 0 }, label = { image: (i) => tr`Ảnh ${i} của mẫu`, video: (i) => tr`Video ${i} của mẫu`, audio: (i) => tr`Giọng ${i} của mẫu` };
      form.files = await Promise.all(setup.files.map(async (f) => ({ ...f, sample: true, label: label[f.type](++n[f.type]), ...(f.type === "video" ? { seconds: await videoLength(`/media/uploads/${f.name}`) } : {}) })));
    } else if (needText(setup)) toast(tr`Mẫu này cần ${needText(setup)}. Hãy thêm file của bạn theo đúng thứ tự.`);
  }
  keep(); location.hash = "tao";
};

// --- Video mẫu --------------------------------------------------------------------------------------------------

const gallery = {
  tab: "video",
  async open() {
    const body = el("div", { className: "stack" }), tabs = el("div", { className: "filters" });
    const draw = async () => {
      tabs.replaceChildren(choices(tr("Loại mẫu"), [["video", tr("Mẫu video")], ["flow", tr("Mẫu quy trình")]], this.tab, (v) => { this.tab = v; draw(); }));
      const tab = this.tab, cards = await attempt(() => tab === "flow" ? this.flows() : this.videos());
      if (page === this && tab === this.tab && cards) body.replaceChildren(...cards);
    };
    main.append(head(tr("Video mẫu"), tr("Chọn một mẫu gần với ý bạn. Bấm vào là có sẵn mọi cài đặt, bạn chỉ việc sửa lại cho đúng.")), tabs, body);
    await draw();
  },
  async flows() {
    const items = await api("/api/my/flow-samples");
    return [el("p", { className: "hint" }, tr("Nhiều cảnh nối với nhau thành một video dài. Mở ra là thấy đủ ảnh, mô tả, số giây và video của từng cảnh. Mở mẫu không mất tiền.")),
      items.length ? el("div", { className: "cards" }, items.map((f) => {
        const films = f.graph.nodes.filter((n) => n.type === "video"), end = f.graph.nodes.find((n) => n.type === "join" && n.sample) || films.find((n) => n.sample);
        return el("article", { className: "panel job-card flow-card" }, sampleMedia({ ratio: films[0].ratio, video_url: end && `/media/uploads/${end.sample}` }), el("h2", {}, srv(f.name)), el("p", { className: "hint" }, srv(f.note)),
          el("p", { className: "hint" }, tr`${films.length} cảnh · ${films.reduce((a, n) => a + n.duration, 0)} giây · ${films[0].ratio} · Muse 2.0 Plus`),
          el("div", { className: "actions" }, button(tr("Mở quy trình này"), () => { flowBoard.openNext(f); location.hash = "quy-trinh"; }, "primary")));
      })) : empty(tr("Chưa có mẫu nào"), "")];
  },
  async videos() {
    const items = (await api("/api/samples")).filter((s) => !s.is_guide && !s.hidden).map((s) => ({ ...s, title: srv(s.title), note: srv(s.note), prompt: srv(s.prompt) }));
    return [items.length ? el("div", { className: "cards" }, items.map((s) => el("article", { className: "panel job-card" }, sampleMedia(s), el("h2", {}, s.title), el("p", { className: "hint" }, s.note), el("p", { className: "four" }, s.prompt), el("p", { className: "hint" }, [sampleModel(s).name, MODES[wayOf(s)], tr`${s.duration} giây`, s.ratio].join(" · ")), s.setup && needText(s.setup) ? el("p", { className: "hint" }, s.setup.files.length ? tr`Có sẵn ${needText(s.setup)}.` : tr`Bạn cần thêm ${needText(s.setup)}.`) : null,
        el("div", { className: "actions" }, button(tr("Dùng mẫu này"), () => useSample(s), "primary"))))) : empty(tr("Chưa có mẫu nào"), "")];
  },
};
export function sampleMedia(s) {
  const box = el("div", { className: "sample" }, s.video_url ? el("video", { src: s.video_url, controls: true, preload: "metadata", playsInline: true, loop: true }) : el("p", { className: "hint" }, tr("Video mẫu sẽ có sau")));
  box.dataset.ratio = s.ratio;
  return box;
}

// --- Ví ------------------------------------------------------------------------------------------------------------

const wallet = {
  async open() { this.box = el("div", { className: "stack" }); main.append(this.box); await this.update(true); },
  async update(force) {
    const { now, ...w } = await api("/api/my/wallet"), before = this.paid, key = JSON.stringify([w, home.bank, home.bonus_tiers, home.free, home.max_active]);
    if (page !== this || (key === this.key && !force)) return;
    this.key = key;
    this.paid = new Map(w.topups.map((t) => [t.id, t.status]));
    for (const t of w.topups) if (t.status === "done" && before?.get(t.id) === "waiting") toast(tr`Đã nhận ${money(t.received)}. Token đã vào ví.`);
    const ahead = Date.now() / 1000 - now, fresh = (t) => t.phase !== "expired" || t.created_at > now - 86400;
    const waiting = w.topups.filter((t) => t.status === "waiting" && fresh(t)), live = waiting.filter((t) => t.phase !== "expired").length, old = w.topups.filter((t) => !waiting.includes(t)), late = waiting.filter((t) => t.phase === "expired");
    let amount = this.want || 50000;
    const packs = [...new Set([50000, ...home.bonus_tiers.map((t) => t.amount)])].sort((a, b) => a - b);
    const own = el("input", { type: "text", inputMode: "numeric", placeholder: tr("Số khác, ví dụ 75000"), "aria-label": tr("Số tiền khác") });
    const picks = el("div");
    const about = el("p", { className: "hint" });
    const draw = () => { picks.replaceChildren(el("div", { className: "amounts", role: "group", "aria-label": tr("Số tiền") }, packs.map((v) => { const b = bonusOf(home.bonus_tiers, v); return el("button", { type: "button", "aria-pressed": String(!own.value && v === amount), onclick: () => { amount = v; own.value = ""; draw(); } }, el("b", {}, token(v + b.extra)), el("span", {}, money(v)), b.extra ? el("span", { className: "gift" }, tr`Đã gồm ${token(b.extra)} tặng`) : null); }))); const b = bonusOf(home.bonus_tiers, amount); about.textContent = tr`Ví được cộng ${token(amount + b.extra)}${b.extra ? tr`, trong đó tặng ${token(b.extra)}` : ""}.`; };
    own.oninput = () => { amount = Number(own.value.replace(/\D/g, "")) || 0; draw(); };
    draw();
    /** Đang có mã chờ chuyển thì phần chọn số tiền gập lại, để khách không tạo thêm mã vì nhầm. */
    const fold = (node) => { if (!live) return node; node.classList.remove("panel"); return el("details", { className: "panel more-topup" }, el("summary", {}, tr("Nạp số tiền khác")), node); };
    this.box.replaceChildren(...[
      head(tr("Ví tiền"), null), el("section", { className: "panel balance" }, el("p", { className: "hint" }, tr("Số dư")), el("p", { className: "big-money" }, token(w.balance)), ...(home.models.length > 1 || home.models[0].id !== "main" ? home.models.map((m) => el("p", { className: "hint" }, tr`${m.name}: ${token(m.price_per_second)} mỗi giây video.`))
        : [el("p", { className: "hint" }, home.price_per_second ? tr`Giá ${token(home.price_per_second)} mỗi giây video.` : tr("Quản trị viên chưa đặt giá."))])),
      ...waiting.filter((t) => t.phase !== "expired").map((t) => transfer(t, ahead, w.auto)),
      late.length ? el("details", {}, el("summary", {}, w.auto ? tr`Mã đã hết hạn (${late.length})` : tr`Mã đã hết hạn (${late.length}). Đã chuyển tiền rồi thì mở ra để báo`), el("div", { className: "stack tight" }, late.map((t) => transfer(t, ahead, w.auto)))) : null,
      el("div", { className: "wallet-main" }, live < 3 ? fold(el("section", { className: "panel form" }, el("h2", {}, tr("Nạp tiền")), home.active_tiers.length ? el("p", { className: "hint" }, tr`Bạn đang được tạo cùng lúc ${home.max_active} video.`, " ", home.active_tiers.filter((t) => t.limit > home.max_active).map((t) => tr`Nạp tổng từ ${money(t.amount)} được ${t.limit} video. `)) : null, home.bonus_tiers.length ? el("p", { className: "hint" }, tr`Nạp từ ${money(home.bonus_tiers[0].amount)} một lần được tặng thêm vào ví, nạp càng nhiều tặng càng cao.`) : null, picks, own, about, el("div", {}, button(tr("Tạo mã QR chuyển tiền"), async () => {
        if (amount < home.min_topup) { toast(tr`Nạp ít nhất ${money(home.min_topup)}.`, true); return; }
        if (amount % 1000) { toast(tr("Số tiền phải tròn nghìn đồng."), true); return; }
        if (await attempt(() => api("/api/my/topups", { json: { amount } }))) this.update(true);
      }, "primary big")))) : null,
      el("section", { className: "panel" }, el("h2", {}, tr("Lịch sử token")), w.entries.length ? el("div", { className: "table-wrap" }, el("table", {}, el("tbody", {}, w.entries.map((e) => el("tr", {}, el("td", {}, e.kind === "adjust" && e.note.startsWith("Thưởng nạp ") ? tr("Token tặng") : ENTRY[e.kind], el("p", { className: "hint" }, [e.job_code ? tr`Video ${e.job_code}` : srv(e.note), when(e.created_at)].filter(Boolean).join(" · "))), el("td", { className: `num ${e.amount > 0 ? "plus" : ""}` }, `${e.amount > 0 ? "+" : ""}${token(e.amount)}`)))))) : el("p", { className: "hint" }, tr("Chưa có giao dịch nào.")))),
      el("div", { className: "perks" }, perks()),
      old.length ? el("details", {}, el("summary", {}, tr("Các lần nạp trước")), el("ul", { className: "rows-plain" }, old.map((t) => el("li", {}, `${t.code}: ${money(t.received || t.amount)}, ${t.phase === "expired" ? tr("mã hết hạn") : TOPUP[t.status].toLowerCase()}${t.note ? `. ${srv(t.note)}` : ""}`)))) : null].filter(Boolean));
  },
};
/** Đếm ngược theo giờ máy chủ. Tự dừng khi thẻ rời trang. */
function countdown(t, ahead) {
  const box = el("p", { className: "countdown", role: "timer" });
  const tick = () => {
    const left = Math.ceil(t.expires_at + ahead - Date.now() / 1000);
    if (left <= 0) { box.textContent = tr("Mã vừa hết hạn"); setTimeout(() => { if (page === wallet) wallet.update(true).catch(() => {}); }, 800); return; }
    box.textContent = tr`Mã còn hạn ${Math.floor(left / 60)}:${String(left % 60).padStart(2, "0")}`;
    box.classList.toggle("soon", left <= 60);
    setTimeout(() => { if (box.isConnected) tick(); }, 1000);
  };
  tick();
  return box;
}
/** Ứng dụng ngân hàng chỉ nhận ảnh PNG/JPG, còn mã trên trang là SVG. */
async function saveQr(url, name) {
  const image = new Image();
  image.src = url;
  await image.decode();
  const canvas = el("canvas", { width: 848, height: 848 }), pen = canvas.getContext("2d");
  pen.imageSmoothingEnabled = false;
  pen.drawImage(image, 0, 0, 848, 848);
  const file = await new Promise((done) => canvas.toBlob(done, "image/png")), link = el("a", { href: URL.createObjectURL(file), download: `${name}.png` });
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 10000);
}
function transfer(t, ahead, auto) {
  const b = home.bank, line = (label, value) => value ? el("div", { className: "between" }, el("span", { className: "hint" }, label), el("span", { className: "between" }, el("b", {}, value), button(tr("Chép"), () => copy(value), "text"))) : null;
  const act = (path, done) => async () => { await attempt(() => api(`/api/my/topups/${t.id}${path}`, { method: path ? "POST" : "DELETE" }), done); wallet.update(true); };
  const sent = act("/sent", auto ? tr("Đang chờ ngân hàng báo tiền về.") : tr("Đã báo quản trị viên."));
  const top = (kind, label) => el("div", { className: "between" }, el("h2", {}, tr`Chuyển ${money(t.amount)}`), dot(kind, label));
  const cancel = button(tr("Huỷ yêu cầu này"), async () => { if (await confirmBox(tr("Huỷ yêu cầu nạp?"), tr("Chỉ huỷ nếu bạn chưa chuyển tiền."), tr("Huỷ yêu cầu"))) await act("")(); }, "text");
  const lost = auto ? el("p", { className: "hint" }, tr("Chuyển xong quá 5 phút mà token chưa vào ví? "), button(tr("Nhắn quản trị viên"), () => report(null), "text strong")) : null;
  if (t.phase === "expired") return el("section", { className: "panel form topup" }, top("cancelled", tr("Mã hết hạn")),
    el("p", {}, auto ? tr("Chưa chuyển thì hiện lại mã. Đã chuyển rồi thì không cần làm gì, tiền về là token tự vào ví.") : tr("Chưa chuyển thì hiện lại mã. Đã chuyển rồi thì bấm nút báo, tiền của bạn không mất.")),
    el("div", { className: "actions" }, button(tr("Hiện lại mã QR"), act("/renew"), "primary"), auto ? null : button(tr("Tôi đã chuyển tiền"), sent), cancel), lost);
  if (t.phase === "sent") return el("section", { className: "panel form topup" }, top("processing", tr("Chờ xác nhận")),
    el("p", {}, auto ? tr`Đang chờ ngân hàng báo có khoản ${money(t.amount)}, nội dung ${t.code}. Tiền về là token tự vào ví, bạn không cần làm gì thêm.` : tr`Đã báo quản trị viên. Tiền vào ví sau khi quản trị viên thấy khoản chuyển có nội dung ${t.code}.`), home.contact ? el("p", { className: "hint" }, tr`Chờ lâu thì liên hệ ${home.contact}.`) : null);
  const image = t.qr_url || b.qr_url;
  if (!image && !b.account) return el("section", { className: "panel form topup" }, top("processing", TOPUP.waiting),
    el("p", { className: "notice" }, tr`Quản trị viên chưa thêm tài khoản nhận tiền. Hãy liên hệ${home.contact ? ` ${home.contact}` : tr(" trực tiếp")} và đọc mã ${t.code}.`), home.user.role === "owner" ? el("div", {}, el("p", {}, tr("Bạn là chủ Studio: nhập số tài khoản xong thì mã QR tự hiện ở đây.")), el("a", { className: "primary", href: "/#shop" }, tr("Nhập tài khoản nhận tiền"))) : null, el("div", {}, cancel));
  return el("section", { className: "panel form topup" }, top("processing", tr("Chờ bạn chuyển")),
    el("div", { className: "bank" }, image ? el("div", { className: "qr-box" }, el("img", { src: image, alt: tr`Mã QR chuyển ${money(t.amount)}, nội dung ${t.code}`, className: "qr" }), t.expires_at ? countdown(t, ahead) : null, t.qr_url ? button(tr("Lưu ảnh QR"), () => attempt(() => saveQr(t.qr_url, t.code), tr("Đã lưu ảnh QR.")), "ghost") : null) : null,
      el("div", { className: "stack tight" }, t.qr_url ? el("ol", { className: "numbered" }, [tr`Mở ứng dụng ngân hàng và quét mã. Trên điện thoại thì bấm Lưu ảnh QR, rồi chọn ảnh đó trong mục quét mã.`, b.holder ? tr`Kiểm tra tên người nhận đúng là ${b.holder} rồi chuyển. Khác tên thì đừng chuyển.` : tr("Kiểm tra số tài khoản khớp bên dưới rồi chuyển."), auto ? tr("Chuyển xong thì chờ ở đây. Ngân hàng báo tiền về là token tự vào ví.") : tr("Quay lại đây bấm Tôi đã chuyển tiền. Quản trị viên thấy tiền về thì cộng vào ví của bạn.")].map((x) => el("li", {}, x))) : el("p", {}, tr("Chuyển đúng số tiền và nội dung bên dưới.")),
        line(tr("Ngân hàng"), b.name), line(tr("Số tài khoản"), b.account), line(tr("Chủ tài khoản"), b.holder), line(tr("Số tiền"), String(t.amount)), line(tr("Nội dung chuyển khoản"), t.code), !image && t.expires_at ? countdown(t, ahead) : null)),
    el("p", { className: "hint" }, auto ? tr`Đừng sửa số tiền và nội dung ${t.code}, sai thì token không tự vào ví được.` : tr`Đừng sửa nội dung ${t.code}. Chuyển xong thì bấm nút dưới đây.`),
    auto ? el("div", { className: "pay-wait" }, el("span", { className: "pulse", "aria-hidden": "true" }), el("div", {}, el("b", {}, tr("Đang chờ tiền về")), el("p", { className: "hint" }, tr("Trang tự cập nhật. Bạn không cần bấm gì, đóng trang token vẫn vào ví.")))) : null,
    el("div", { className: "between" }, lost, el("div", { className: "actions" }, auto ? null : button(tr("Tôi đã chuyển tiền"), sent, "primary"), cancel)));
}

// --- Trợ giúp và tài khoản ------------------------------------------------------------------------------------------------

const QUESTIONS = [
  [tr("Video lỗi có mất token không?"), tr("Không. Token tự về ví. Nếu hệ thống chưa chắc kết quả, quản trị viên kiểm tra rồi hoàn cho bạn.")],
  [tr("Phải chờ bao lâu?"), tr("Video ngắn thường mất khoảng 1 tới 2 phút sau khi tới lượt. Danh sách cho biết trước bạn còn mấy video.")],
  [tr("Tắt trang có mất video không?"), tr("Không. Video vẫn được tạo tiếp và nằm trong Video của tôi.")],
  [tr("Làm sao báo đúng video bị lỗi?"), tr("Bấm Báo lỗi ngay trên thẻ video. Mã video được gửi kèm tự động.")],
  [tr("Video có nói tiếng Việt không?"), tr("Chưa ổn định. Nên để tiếng động nền, rồi thêm lời đọc bằng ứng dụng dựng phim.")],
];
/** Khách tự thêm hoặc đổi email, để quản trị viên tìm đúng tài khoản. */
function editEmail(done) {
  const mail = el("input", { type: "email", autocomplete: "email", maxLength: 120, value: home.user.email });
  const dialog = openDialog(tr("Email của bạn"), el("div", { className: "form" }, field("Email", mail, tr("Để quản trị viên tìm đúng tài khoản của bạn khi cần hỗ trợ."))),
    el("div", { className: "actions end" }, button(tr("Thôi"), () => dialog.close()), button(tr("Lưu"), async () => {
      if (!mail.value.trim()) { toast(tr("Hãy nhập email của bạn."), true); return; }
      const user = await attempt(() => api("/api/my/email", { method: "PUT", json: { email: mail.value } }), tr("Đã lưu email."));
      if (user) { home.user.email = user.email; dialog.close(); done(); }
    }, "primary")));
}
/** Link nhóm do chủ dán ở trang quản lý. Chưa dán thì không hiện gì. */
const groupLink = (className, text) => home.group_url ? el("a", { className, href: home.group_url, target: "_blank", rel: "noopener noreferrer" }, icon("users"), el("span", {}, text)) : null;
const help = {
  async open() {
    const guide = (await api("/api/samples")).find((s) => s.is_guide && s.video_url);
    this.tickets = el("div");
    const mail = el("p", { className: "hint" }), mailButton = button("", () => editEmail(showMail));
    const showMail = () => { mail.textContent = home.user.email ? `Email: ${home.user.email.replace(/^[^@]+/, masked)}` : tr("Chưa có email. Hãy thêm để quản trị viên tìm đúng tài khoản của bạn."); mailButton.textContent = home.user.email ? tr("Đổi email") : tr("Thêm email"); };
    showMail();
    main.append(head(tr("Trợ giúp"), home.contact ? tr`Liên hệ quản trị viên: ${home.contact}` : null, button(tr("Nhắn quản trị viên"), () => report(null), "primary")),
      home.group_url ? el("section", { className: "panel group-card" }, el("div", {}, el("h2", {}, tr("Nhóm Zalo của khách hàng")), el("p", { className: "hint" }, tr("Nhận thông báo, ưu đãi, mẹo viết mô tả và hỏi đáp nhanh với quản trị viên."))), groupLink("primary", tr("Vào nhóm"))) : "",
      guide ? el("section", { className: "panel" }, el("h2", {}, tr("Video hướng dẫn")), sampleMedia(guide)) : "",
      el("section", { className: "panel section" }, simulation(home.auto_topup)),
      el("section", { className: "panel section" }, el("h2", {}, tr("Hỏi nhanh")), QUESTIONS.map(([q, a]) => el("details", {}, el("summary", {}, q), el("p", {}, a)))),
      el("section", { className: "panel section" }, el("h2", {}, tr("Không được tạo")), el("ul", { className: "banned" }, BANNED.map((t) => el("li", {}, t))), el("p", { className: "hint" }, tr("Mô tả vi phạm bị chặn ngay và không mất token. Lặp lại nhiều lần thì tài khoản bị tạm dừng."))),
      el("section", { className: "panel section" }, el("h2", {}, tr("Tin đã gửi")), this.tickets),
      el("section", { className: "panel section" }, el("h2", {}, tr("Tài khoản")), el("p", { className: "hint" }, tr`${shownName(home.user)}, tên đăng nhập ${masked(home.user.username)}`), mail,
        el("div", { className: "actions" }, mailButton, el("a", { className: "ghost", href: "login.html#password" }, tr("Đổi mật khẩu")), home.user.role === "owner" ? el("a", { className: "ghost", href: "/" }, tr("Về trang quản lý")) : null, button(tr("Đổi nền sáng hoặc tối"), swapTheme), button(tr("Đăng xuất"), logout))));
    this.key = null;
    await this.update(true);
  },
  async update() {
    const rows = await api("/api/my/tickets"), key = JSON.stringify(rows);
    if (page !== this || key === this.key) return;
    this.key = key;
    this.tickets.replaceChildren(rows.length ? el("ul", { className: "rows-plain" }, rows.map((t) => el("li", {}, el("div", { className: "between" }, el("b", {}, `${t.code}${t.job_code ? tr`, video ${t.job_code}` : ""}`), dot(t.status === "open" ? "processing" : "completed", t.status === "open" ? tr("Đang xem") : tr("Đã xử lý"))),
      el("p", {}, t.message), t.reply ? el("p", { className: "notice" }, tr`Trả lời: ${t.reply}`) : null))) : el("p", { className: "hint" }, tr("Chưa có tin nào.")));
  },
};
function swapTheme() {
  const theme = document.documentElement.dataset.theme === "light" ? "dark" : "light";
  document.documentElement.dataset.theme = theme;
  try { localStorage.setItem("studio-theme", theme); } catch { /* lần sau về nền mặc định */ }
}
async function logout() {
  if (!await confirmBox(tr("Đăng xuất?"), tr("Video đang tạo vẫn chạy tiếp. Nháp của bạn vẫn còn khi đăng nhập lại."), tr("Đăng xuất"))) return;
  await attempt(() => api("/api/auth/logout", { method: "POST" }));
  location.replace("/login.html");
}

// --- Khung ----------------------------------------------------------------------------------------------------------------------

const bulk = bulkPage({ main, home: () => home, refresh: () => refresh(), isOpen: () => page === bulk, done: () => { videos.filter = { status: "", q: "" }; location.hash = "video"; refresh(); } });
// --- Quy trình ----------------------------------------------------------------------------------------------------------------------

/** Bảng kéo thả nối nhiều cảnh. Chỉ dùng Muse 2.0 Plus: nối cảnh cần ảnh nhân vật và ảnh cảnh trước (chủ chốt ngày 01/01/2027). */
const plus = () => home.models.find((m) => m.id === "main" && !m.problem);
const refused = new Map();  // mô tả đã bị từ chối: không gửi xét lại, để một mô tả không bị tính vi phạm nhiều lần
const lookAgain = async () => { await reload(); frame(); };
const flowHost = {
  flows: "/api/my/flows", uploads: "/api/my/uploads", jobs: "/api/my/jobs", join: "/api/my/join", first: "main", pickModel: false,
  none: tr("Muse 2.0 Plus đang bảo trì. Bạn quay lại sau nhé."), consent: tr("Tôi có quyền dùng ảnh, video và giọng nói này. Người trong đó từ 18 tuổi, đã đồng ý, và tôi không giả mạo ai."),
  maxPrompt: () => home.max_prompt_chars,
  engines: () => plus() ? [{ id: "main", name: plus().name, durations: Array.from({ length: 27 }, (_, i) => i + 4), ratios: RATIOS.map(([v]) => v), modes: Object.keys(MODES), audio: plus().sound_choice }] : [],
  price: (_, seconds) => plus() ? `, ${token(plus().price_per_second * seconds)}` : "",
  status: (j) => active(j) ? el("p", { className: "hint" }, srv(j.stage)) : j.reason ? el("div", { className: "notice" }, el("b", {}, srv(j.reason.title)), el("p", {}, srv(j.reason.customer)), j.refunded ? el("p", {}, tr`Đã hoàn ${token(j.price_vnd)} vào ví.`) : null) : null,
  async rules({ body, images }) {
    if (refused.has(body.prompt)) throw new Error(refused.get(body.prompt));
    const { provider, ...rest } = body;
    try {
      const seen = await api("/api/my/check", { json: { ...rest, images: images.filter(Boolean), model: "main" } });
      if (seen.problem) throw new Error(srv(seen.problem));
      return seen.warnings.map(srv);
    } catch (e) { if (e.status === 422) refused.set(body.prompt, e.message); throw e; }
  },
  quote: async (_, seconds) => ({ cost: plus().price_per_second * seconds, pool: "wallet", name: tr("Ví tiền"), have: home.balance }),
  money: (v) => token(v), total: (v) => token(v),
  limit: (_, scenes) => scenes > home.max_active ? tr`Bạn được tạo cùng lúc ${home.max_active} video. Cảnh còn lại tự gửi khi có chỗ.` : null,
  async confirm(n, order, summary, notes) {
    await lookAgain();
    const price = plus().price_per_second * n.duration, enough = home.balance >= price, files = order.images.length + order.body.ref_videos.length > 0;
    return new Promise((resolve) => {
      let answer = null;
      const row = (a, b) => el("div", { className: "between" }, el("span", {}, a), el("b", { className: "num" }, b));
      const agree = el("input", { type: "checkbox", onchange: () => { go.disabled = !enough || !agree.checked; } });
      const go = button(tr`Tạo video, ${token(price)}`, () => { answer = price; box.close(); }, "primary", { disabled: !enough || files });
      const box = openDialog(tr("Tạo video này?"), el("p", {}, summary), notes.map((w) => el("p", { className: "notice" }, w)), files ? el("label", { className: "check" }, agree, el("span", {}, flowHost.consent)) : null,
        el("div", { className: "total" }, row(tr("Giá"), token(price)), row(tr("Còn lại trong ví"), enough ? token(home.balance - price) : tr("Không đủ"))), el("p", { className: "hint" }, tr("Video lỗi thì token tự về ví. Khi đã bắt đầu tạo thì không huỷ được.")),
        el("div", { className: "actions end" }, button(tr("Thôi"), () => box.close()), go));
      box.addEventListener("close", () => resolve(answer), { once: true });
    });
  },
  async submit({ provider, ...body }, cost) {
    const job = await api("/api/my/jobs", { json: { ...body, model: "main", flow: true, confirmed_vnd: cost } });
    refresh();
    return job;
  },
  kept: (j) => home.keep_minutes ? keepLine(j) : null,
  ready: lookAgain, today: lookAgain,
  async room() { await lookAgain(); return home.max_active - home.active; },
};
const flowPage = {
  open: () => { if (home.keep_minutes) main.append(el("p", { className: "notice" }, flowNote(), " ", tr("Xong thì tải về máy ngay."))); return flowBoard.open(main, { ...flowHost, key: `customer-flow-${home.user.id}`, before: `customer-flow-before-${home.user.id}` }); },
  update: () => flowBoard.update(), leave: () => flowBoard.leave(),
};

const PAGES = { tao: [tr("Tạo video"), create, "create"], "hang-loat": [tr("Hàng loạt"), bulk, "queue"], "quy-trinh": [tr("Quy trình"), flowPage, "flow"], video: [tr("Video của tôi"), videos, "library"], mau: [tr("Video mẫu"), gallery, "star"], vi: [tr("Ví tiền"), wallet, "costs"], "tro-giup": [tr("Trợ giúp"), help, "guide"] };

function frame() {
  document.getElementById("wallet-card").replaceChildren(el("span", { className: "hint" }, tr("Trong ví")), el("b", {}, token(home.balance)), el("span", { className: "hint clip" }, shownName(home.user)), el("span", { className: "go" }, tr("Nạp tiền")));
  const note = document.getElementById("notice");
  note.hidden = home.user.role !== "owner";
  if (!note.hidden && !note.childElementCount) note.append(tr("Bạn đang xem trang của khách bằng tài khoản chủ. "), el("a", { href: "/" }, tr("Về trang quản lý")));
  const n = document.getElementById("active-count");
  n.textContent = home.active;
  n.hidden = !home.active;
}
async function route() {
  const name = PAGES[location.hash.slice(1)] ? location.hash.slice(1) : "tao";
  page?.leave?.();
  page = PAGES[name][1];
  main.replaceChildren();
  main.className = `page page-${name === "tao" || name === "hang-loat" ? "create" : name === "quy-trinh" ? "flow" : name}`;
  for (const a of document.querySelectorAll("#nav a")) if (a.hash === `#${name}`) a.setAttribute("aria-current", "page"); else a.removeAttribute("aria-current");
  window.scrollTo(0, 0);
  await attempt(() => page.open());
}
/** Báo những video vừa xong kể từ lần xem trước, kể cả lúc khách đã đóng trang. */
const SEEN = "customer-seen";
function announce() {
  const key = `${SEEN}-${home.user.id}`, newest = Math.max(0, ...home.finished.map((j) => j.finished_at));
  let last = null;
  try { last = localStorage.getItem(key); localStorage.setItem(key, String(Math.max(newest, Number(last)))); } catch { return; }
  if (last === null) return;  // lần đầu mở trên máy này: chưa biết khách đã xem gì
  const fresh = home.finished.filter((j) => j.finished_at > Number(last)), good = fresh.filter((j) => j.status === "completed"), bad = fresh.length - good.length;
  if (good.length && autoOn()) saveVideos(good);
  if (fresh.length === 1) tell(good.length ? tr`Video ${good[0].code} đã xong.` : tr`Video ${fresh[0].code} bị lỗi. Mở Video của tôi để xem lý do.`, !good.length);
  else if (fresh.length) tell(bad ? tr`${good.length} video đã xong, ${bad} video bị lỗi.` : tr`${good.length} video đã xong.`, !good.length);
}
/** Tab khác vừa đăng nhập tài khoản khác: mở lại trang, để nháp người trước không lẫn sang người sau. */
async function reload() {
  const now = await api("/api/my");
  if (now.user.id !== home.user.id) { location.reload(); await new Promise(() => {}); }
  home = now;
  clockAhead = Date.now() / 1000 - home.now;
}
async function refresh() {
  clearTimeout(timer);
  try {
    await reload();
    frame();
    announce();
    const now = JSON.stringify([home.balance, home.active, home.problem, home.user.status, home.free]), offered = JSON.stringify(home.models);
    if (offered !== shownModels && page === create) create.render();
    shownModels = offered;
    if (home.active || now !== signature || page === help || page === wallet) await page?.update?.();
    signature = now;
  } catch { /* thông báo mất kết nối đã hiện */ }
  clearTimeout(timer);
  timer = setTimeout(refresh, document.hidden ? 15000 : home?.active ? 2500 : 8000);
}
async function start() {
  try { home = await api("/api/my"); } catch (e) {
    if ((await api("/api/auth/state").catch(() => null))?.accounts_on === false) { location.replace("/login.html"); return; }
    setTimeout(start, 2000);
    return;
  }
  clockAhead = Date.now() / 1000 - home.now;
  loadDraft();
  const group = groupLink("group-link", tr("Nhóm Zalo"));
  if (group) document.querySelector(".lang-bar")?.prepend(group);
  document.querySelector(".lang-bar")?.append(button([icon("exit"), tr("Đăng xuất")], logout, "log-out"));
  document.title = document.getElementById("studio-name").textContent = home.studio_name;
  document.getElementById("nav").replaceChildren(...Object.entries(PAGES).map(([id, [label, , pic]]) => el("a", { href: `#${id}`, title: label }, icon(pic), el("span", {}, label), id === "video" ? el("b", { className: "count", id: "active-count", hidden: true }) : null)));
  frame();
  window.addEventListener("hashchange", route);
  document.addEventListener("visibilitychange", () => { if (!document.hidden) refresh(); });
  await route();
  refresh();
}
start();
