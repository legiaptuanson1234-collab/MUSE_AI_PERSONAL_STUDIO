// Ứng dụng của khách: tạo video, video của tôi, video mẫu, ví tiền, trợ giúp.
import { api, attempt, BANNED, bonusOf, button, choices, confirmBox, copy, count, el, empty, field, head, icon, masked, openDialog, select, shapeOf, shownName, splitSubtitles, subtitleField, toast, when, withSubtitles } from "./ui.js";
import { simulation } from "./demo.js";
import { bulkPage } from "./hangloat.js";

const main = document.getElementById("main");
const FORM = "customer-form";
const MODES = { text_to_video: "Viết mô tả", image_to_video: "Từ ảnh", reference_to_video: "Theo mẫu" };
const RATIOS = [["9:16", "Dọc 9:16"], ["16:9", "Ngang 16:9"], ["1:1", "Vuông 1:1"]];
const STATUS = { waiting: "Đang chờ", processing: "Đang tạo", completed: "Xong", failed: "Lỗi", cancelled: "Đã huỷ" };
const TOPUP = { waiting: "Chờ xác nhận", done: "Đã cộng tiền", rejected: "Không nhận", cancelled: "Đã huỷ" };
const ENTRY = { topup: "Nạp tiền", hold: "Tạo video", refund: "Hoàn tiền", adjust: "Điều chỉnh" };
const money = (v) => `${count(v)}₫`;
const dot = (status, text) => el("span", { className: `status ${status}` }, text);
const active = (j) => j.status === "waiting" || j.status === "processing";

let home = null, page = null, timer = null, signature = "";
let form = { mode: "text_to_video", prompt: "", ratio: "9:16", duration: 4, audio: true, subs: false, subText: null, files: [] };
try { form = { ...form, ...JSON.parse(localStorage.getItem(FORM)) }; } catch { /* dùng mặc định */ }
const keep = () => { try { localStorage.setItem(FORM, JSON.stringify(form)); } catch { /* chỉ mất bản nháp */ } };

// --- Ưu đãi ------------------------------------------------------------------------------------------

/** Ba điều khách cần thấy ngay: video hỏng không mất tiền, lượt miễn phí, thưởng nạp. Số nào cũng là cài đặt và ví thật. */
function perks() {
  const f = home.free, best = home.bonus_tiers.at(-1), into = f.missing ? f.min_topup - f.missing : f.every - (f.next ?? f.every), goal = f.missing ? f.min_topup : f.every;
  const fill = el("i");
  if (f.every) fill.style.width = `${Math.min(100, (into / goal) * 100)}%`;
  return [
    f.every ? el("section", { className: `perk gift-perk ${f.left ? "lit" : ""}` }, el("p", { className: "perk-big" }, f.left ? `${f.left} lượt miễn phí` : "Tặng lượt miễn phí"),
      el("p", {}, f.left ? `Dùng ngay cho video tới ${f.seconds} giây, ví không bị trừ.` : f.missing ? `Nạp tổng từ ${money(f.min_topup)}, rồi cứ tiêu ${money(f.every)} là có 1 video tới ${f.seconds} giây.` : `Tiêu thêm ${money(f.next)} là có 1 video tới ${f.seconds} giây.`),
      f.left ? null : el("div", { className: "bar", role: "progressbar", "aria-label": f.missing ? "Đã nạp" : "Đã tiêu", "aria-valuemin": 0, "aria-valuemax": goal, "aria-valuenow": into }, fill), f.left ? null : el("p", { className: "hint" }, `${f.missing ? "Đã nạp" : "Đã tiêu"} ${money(into)} trên ${money(goal)}`)) : null,
    best ? el("section", { className: "perk" }, el("p", { className: "perk-big" }, `Nạp được tặng tới ${best.percent}%`), el("p", {}, "Tiền tặng vào ví cùng lúc với tiền nạp."),
      el("div", { className: "perk-tiers" }, home.bonus_tiers.map((t) => el("button", { type: "button", onclick: () => { wallet.want = t.amount; if (page === wallet) wallet.update(true); else location.hash = "vi"; } }, el("b", {}, money(t.amount)), el("span", {}, `+${money(bonusOf(home.bonus_tiers, t.amount).extra)}`))))) : null,
    el("section", { className: "perk safe-perk" }, el("p", { className: "perk-big" }, "Video hỏng, không mất tiền"), el("p", {}, "Video không tạo được thì tiền tự về ví. Trường hợp chưa rõ, quản trị viên kiểm tra rồi hoàn cho bạn.")),
  ].filter(Boolean);
}

// --- Tạo video -------------------------------------------------------------------------------------

const TYPES = { png: "image", jpg: "image", mp4: "video", mov: "video", wav: "audio", mp3: "audio" };
const LABEL = { image: "Image", video: "Video", audio: "Audio" };
const MAX_PICTURES = 20;
const usedFiles = () => form.mode === "text_to_video" ? [] : form.mode === "image_to_video" ? form.files.filter((f) => f.type === "image").slice(0, MAX_PICTURES) : form.files;
const names = (type) => usedFiles().filter((f) => f.type === type).map((f) => f.name);
/** Chỉ một ảnh mới làm khung hình đầu được. Từ hai ảnh trở lên thì gửi làm ảnh mẫu. */
const manyPictures = () => form.mode === "image_to_video" && usedFiles().length > 1;
const order = () => ({ mode: manyPictures() ? "reference_to_video" : form.mode, prompt: withSubtitles(form.prompt.trim(), form), ratio: form.ratio, duration: form.duration, audio: form.audio, images: names("image"), ref_videos: names("video"), ref_audios: names("audio") });

/** Chữ mờ trong ô mô tả, đổi theo cách tạo và số ảnh. */
const example = () => form.mode === "reference_to_video" || manyPictures() ? "Ví dụ: Ảnh 1 là người mẫu, ảnh 2 là sản phẩm. Người mẫu ở ảnh 1 cầm sản phẩm ở ảnh 2, mỉm cười nhìn vào máy quay. Bối cảnh quán cà phê sáng, máy quay tiến chậm lại gần."
  : form.mode === "image_to_video" ? "Tả điều sẽ chuyển động trong ảnh. Ví dụ: cô gái quay đầu lại mỉm cười, tóc bay nhẹ trong gió, máy quay tiến chậm lại gần." : "Ví dụ: một chú mèo con nằm bên cửa sổ nắng, vươn vai rồi nhìn vào máy quay. Âm thanh: tiếng mèo kêu khẽ.";

const create = {
  async open() {
    const prompt = el("textarea", { id: "prompt", rows: 6, value: form.prompt, maxLength: home.max_prompt_chars });
    prompt.oninput = () => { form.prompt = prompt.value; keep(); this.error(); };
    this.prompt = prompt;
    this.mode = el("div", { className: "tabs three", role: "group", "aria-label": "Cách tạo" });
    this.files = el("div", { className: "field" });
    this.options = el("div", { className: "stack" });
    this.foot = el("div", { className: "submit" });
    this.problem = el("p", { className: "error", role: "alert", hidden: true });
    this.list = el("div", { className: "job-grid" });
    this.pick = el("input", { type: "file", hidden: true });
    this.pick.onchange = async () => { const files = [...this.pick.files]; this.pick.value = ""; await this.add(files); };
    main.append(el("header", { className: "hello" }, el("h1", {}, "Hôm nay bạn muốn làm video gì?"), el("p", { className: "hint" }, "Viết ý tưởng, chọn khung hình, bấm tạo. Video ngắn thường xong sau 1 tới 2 phút.")), this.perks = el("div", { className: "perks" }),
      el("form", { className: "composer", noValidate: true, onsubmit: (e) => { e.preventDefault(); this.submit(); } }, this.mode, this.files,
        el("div", { className: "field" }, el("label", { className: "label", htmlFor: "prompt" }, "Mô tả video"), prompt,
          el("div", { className: "tools" }, el("a", { className: "text", href: "#mau" }, "Chọn từ mẫu"), button("Giúp tôi viết", compose, "text"), button("Viết sao cho hay?", tips, "text"), button("Xoá", () => { form.prompt = prompt.value = ""; keep(); prompt.focus(); }, "text"))),
        this.options, this.problem, this.foot, this.pick),
      el("div", { className: "stage-col" }, el("div", { className: "between" }, el("h2", {}, "Đang chờ và gần đây"), el("a", { className: "link", href: "#video" }, "Xem tất cả")), this.list));
    this.render();
    await this.update();
  },
  error(text = "") { this.problem.textContent = text; this.problem.hidden = !text; },
  set(change) { Object.assign(form, change); keep(); this.error(); this.render(); },
  render() {
    this.mode.replaceChildren(...Object.entries(MODES).map(([k, t]) => el("button", { type: "button", "aria-pressed": String(k === form.mode), onclick: () => this.set({ mode: k, ratio: k === "text_to_video" && form.ratio === "adaptive" ? "9:16" : form.ratio }) }, t)));
    this.renderFiles();
    const ratios = form.mode === "text_to_video" ? RATIOS : [...RATIOS, ["adaptive", "Theo ảnh"]];
    const seconds = el("input", { type: "range", id: "seconds", min: 4, max: 30, step: 1, value: form.duration });
    const shown = el("span", { className: "num" }, `${form.duration} giây`);
    const quick = el("div", { className: "choices small", role: "group", "aria-label": "Độ dài hay dùng" });
    const drawQuick = () => quick.replaceChildren(...[4, 5, 8, 10, 15, 30].map((n) => button(`${n} giây`, () => { seconds.value = n; seconds.oninput(); }, "", { "aria-pressed": String(n === form.duration) })));
    seconds.oninput = () => { form.duration = Number(seconds.value); shown.textContent = `${form.duration} giây`; keep(); drawQuick(); this.renderFoot(); };
    drawQuick();
    const sound = el("input", { type: "checkbox", checked: form.audio, onchange: () => { form.audio = sound.checked; keep(); } });
    this.options.replaceChildren(
      el("div", { className: "field" }, el("span", { className: "label" }, "Khung hình"), choices("Khung hình", ratios.map(([v, t]) => [v, [shape(v), t]]), form.ratio, (ratio) => this.set({ ratio }))),
      el("div", { className: "field" }, el("div", { className: "between" }, el("label", { className: "label", htmlFor: "seconds" }, "Độ dài"), shown), seconds, quick),
      el("label", { className: "check" }, sound, el("span", {}, "Có tiếng (giá như nhau)")),
      subtitleField(form, () => { keep(); this.error(); }));
    this.renderFoot();
  },
  renderFiles() {
    this.prompt.placeholder = example();
    this.files.hidden = form.mode === "text_to_video";
    if (this.files.hidden) return;
    const pictures = form.mode === "image_to_video", many = manyPictures(), one = pictures && !many, full = pictures && usedFiles().length >= MAX_PICTURES;
    this.pick.accept = pictures ? "image/png,image/jpeg" : "image/png,image/jpeg,video/mp4,video/quicktime,audio/wav,audio/mpeg";
    this.pick.multiple = true;
    const n = { image: 0, video: 0, audio: 0 };
    const drop = el("button", { type: "button", className: "drop", onclick: () => this.pick.click() }, el("b", {}, pictures ? (usedFiles().length ? "Thêm ảnh" : "Chọn một hoặc nhiều ảnh") : "Chọn ảnh, video hoặc âm thanh mẫu"),
      el("span", {}, pictures ? `JPG hoặc PNG, mỗi ảnh tới 20 MB, tối đa ${MAX_PICTURES} ảnh` : "Ảnh 20 MB, video MP4/MOV 100 MB, âm thanh 15 MB"));
    drop.ondragover = (e) => { e.preventDefault(); drop.classList.add("over"); };
    drop.ondragleave = () => drop.classList.remove("over");
    drop.ondrop = (e) => { e.preventDefault(); drop.classList.remove("over"); this.add([...e.dataTransfer.files]); };
    const rows = usedFiles().map((f) => {
      const at = ++n[f.type], tag = f.type === "image" ? `ảnh ${at}` : `@${LABEL[f.type]} ${at}`;
      return el("li", {}, f.type === "image" ? el("img", { src: `/media/uploads/${f.name}`, alt: "" }) : el("span", { className: "kind" }, f.type === "video" ? "Video" : "Tiếng"),
        el("div", {}, one ? null : el("b", {}, f.type === "image" ? `Ảnh ${at}` : tag), el("p", { className: "hint clip" }, f.label)),
        one ? el("span") : button("Chèn", () => { const from = this.prompt.selectionStart; form.prompt = this.prompt.value = `${form.prompt.slice(0, from)}${tag} ${form.prompt.slice(from)}`; keep(); this.prompt.focus(); }, "text"),
        button(icon("close"), () => { form.files = form.files.filter((x) => x !== f); this.set({}); }, "icon-button", { "aria-label": `Bỏ ${f.label}` }));
    });
    this.files.replaceChildren(...[rows.length ? el("ul", { className: "files" }, rows) : null, full ? null : drop,
      pictures ? el("p", { className: "hint" }, many ? "Hãy nói rõ từng ảnh trong mô tả, ví dụ: ảnh 1 là người mẫu, ảnh 2 là sản phẩm. Máy dùng các ảnh làm mẫu, không chắc mở đầu đúng bằng ảnh nào. Giá không đổi." : "Một ảnh: video mở đầu đúng bằng ảnh đó. Nhiều ảnh: máy lấy các ảnh làm mẫu.") : el("p", { className: "hint" }, "Bấm Chèn để nhắc tới file trong mô tả, ví dụ: ảnh 1 là người mẫu, ảnh 2 là sản phẩm. Cần ít nhất một ảnh hoặc video.")].filter(Boolean));
  },
  renderFoot() {
    const price = home.price_per_second * form.duration, free = home.free.left > 0 && form.duration <= home.free.seconds, short = price > home.balance && !free, full = home.active >= home.max_active, paused = home.user.status !== "active";
    this.foot.replaceChildren(...[
      home.problem ? el("p", { className: "notice" }, home.problem) : paused ? el("p", { className: "notice" }, `Tài khoản đang bị tạm dừng tạo video. ${home.user.status_note} Hãy liên hệ quản trị viên.`)
        : full ? el("p", { className: "notice" }, `Bạn đang có ${home.active} video chưa xong. Chờ một video xong rồi tạo tiếp nhé.`)
          : short ? el("p", { className: "notice" }, `Ví còn ${money(home.balance)}, thiếu ${money(price - home.balance)}.`) : null,
      short && !home.problem && !paused ? el("a", { className: "primary big", href: "#vi" }, "Nạp tiền") : el("button", { type: "submit", className: "primary big", disabled: !!home.problem || full || paused }, home.price_per_second && !free ? `Tạo video, ${money(price)}` : "Tạo video"),
      home.free.left ? el("p", { className: "notice" }, free ? `Bạn có ${home.free.left} lượt miễn phí, dùng được cho video này.` : `Bạn có ${home.free.left} lượt miễn phí cho video tới ${home.free.seconds} giây.`) : null,
      home.price_per_second ? el("p", { className: "hint" }, `Trong ví ${money(home.balance)}. `, el("span", { className: "safe" }, "Video hỏng không mất tiền.")) : null].filter(Boolean));
  },
  async add(files) {
    this.error();
    if (form.mode === "image_to_video") {
      const room = MAX_PICTURES - usedFiles().length, pictures = files.filter((f) => ["image/png", "image/jpeg"].includes(f.type));
      if (pictures.length < files.length) this.error("Mục này chỉ nhận ảnh JPG hoặc PNG.");
      if (pictures.length > room) this.error(`Tối đa ${MAX_PICTURES} ảnh cho một video, các ảnh dư đã được bỏ qua.`);
      files = pictures.slice(0, room);
    }
    for (const f of files) {
      toast(`Đang tải lên ${f.name}…`);
      try {
        const r = await api("/api/my/uploads", { method: "POST", body: f });
        form.files.push({ name: r.name, type: TYPES[r.name.split(".").pop()], label: f.name });
      } catch (e) { this.error(`${f.name}: ${e.message}`); }
    }
    keep();
    if (page === this) this.render();
  },
  async submit() {
    this.error();
    if (!form.prompt.trim()) { this.error("Hãy viết mô tả trước."); this.prompt.focus(); return; }
    if (form.mode === "image_to_video" && !names("image").length) { this.error("Hãy chọn ít nhất một ảnh."); return; }
    if (form.mode === "reference_to_video" && !names("image").length && !names("video").length) { this.error("Cần ít nhất một ảnh hoặc video mẫu."); return; }
    const go = this.foot.querySelector("button.primary");
    go.disabled = true;
    try {
      const body = order();
      if (body.prompt.length > home.max_prompt_chars) throw new Error(`Mô tả và phần phụ đề cộng lại dài quá ${count(home.max_prompt_chars)} ký tự. Hãy viết ngắn bớt.`);
      const seen = await api("/api/my/check", { json: body });
      const how = await confirmOrder(seen);
      if (how) {
        const free = how === "free";
        const job = await api("/api/my/jobs", { json: { ...body, request_id: crypto.randomUUID(), free, confirmed_vnd: free ? 0 : seen.price } });
        toast(`Đã nhận video ${job.code}.`);
        await refresh();
      }
    } catch (e) { this.error(e.message); await refresh(); }
    if (page === this) this.renderFoot();
  },
  async update() {
    this.renderFoot();
    this.perks.replaceChildren(...perks());
    const { items } = await api("/api/my/jobs?limit=6");
    paint(this.list, items, () => empty("Video của bạn sẽ hiện ở đây", "Chưa biết làm gì? Bấm một ý để điền sẵn vào ô mô tả.", el("div", { className: "ideas" }, IDEAS.map(([title, text]) => el("button", { type: "button", className: "idea", onclick: () => { form.prompt = this.prompt.value = text; keep(); this.error(); this.prompt.focus(); } }, el("b", {}, title), el("span", { className: "hint two" }, text)))), el("a", { className: "ghost", href: "#mau" }, "Xem thêm mẫu")));
  },
};
const IDEAS = [["Món ăn", "Cận cảnh bát phở bò nóng, khói bốc lên trong ánh sáng ấm, đũa gắp bánh phở lên chậm rãi. Máy quay tiến chậm lại gần. Âm thanh: tiếng xì xụp nhẹ, tiếng quán xá xa xa."],
  ["Phong cảnh", "Ruộng bậc thang Mù Cang Chải lúa chín vàng lúc bình minh, sương trôi trong thung lũng. Máy quay bay chậm từ trên cao. Âm thanh: tiếng gió, tiếng chim."],
  ["Sản phẩm", "Lọ nước hoa thuỷ tinh đứng trên mặt đá đen ướt, ánh sáng vàng lướt qua thân lọ, giọt nước lăn chậm. Máy quay xoay quanh lọ. Âm thanh: tiếng nước nhỏ giọt."]];
function shape(ratio) {
  const [w, h] = shapeOf(ratio), box = el("span", { className: "shape", "aria-hidden": "true" });
  box.style.width = `${(15 * w) / Math.max(w, h)}px`;
  box.style.height = `${(15 * h) / Math.max(w, h)}px`;
  return box;
}
function confirmOrder(seen) {
  return new Promise((resolve) => {
    let how = null;
    const free = seen.free.left > 0 && form.duration <= seen.free.seconds, pick = (v) => () => { how = v; box.close(); };
    const row = (a, b) => el("div", { className: "between" }, el("span", {}, a), el("b", { className: "num" }, b));
    const enough = seen.balance >= seen.price;
    const box = openDialog("Tạo video này?", el("p", { className: "two" }, form.prompt), el("p", { className: "hint" }, `${MODES[form.mode]}${manyPictures() ? ` (${usedFiles().length} ảnh làm mẫu)` : ""}, ${form.duration} giây, ${form.audio ? "có tiếng" : "không tiếng"}${form.subs ? ", có phụ đề" : ", không phụ đề"}`),
      seen.warnings.map((w) => el("p", { className: "notice" }, w)), el("div", { className: "total" }, row("Giá", money(seen.price)), row("Còn lại trong ví", enough ? money(seen.balance - seen.price) : "Không đủ")),
      el("p", { className: "hint" }, free ? `Bạn còn ${seen.free.left} lượt miễn phí. Dùng lượt thì ví không bị trừ. Khi đã bắt đầu tạo thì không huỷ được.` : "Video lỗi thì tiền tự về ví. Khi đã bắt đầu tạo thì không huỷ được."),
      el("div", { className: "actions end" }, button("Thôi", () => box.close()), button(`Tạo video, ${money(seen.price)}`, pick("paid"), free ? "ghost" : "primary", { disabled: !enough || !!seen.problem }), free ? button("Dùng 1 lượt miễn phí", pick("free"), "primary", { disabled: !!seen.problem }) : null));
    box.addEventListener("close", () => resolve(how), { once: true });
  });
}
/** Khách chọn từng ý, trang ghép thành một mô tả đủ ý. Chỉ điền khi khách bấm dùng. */
const PARTS = [["Máy quay", ["Đứng yên", "Tiến chậm lại gần", "Lùi dần ra xa", "Đi theo nhân vật", "Bay từ trên cao", "Xoay quanh chủ thể"]],
  ["Ánh sáng", ["Nắng sớm dịu", "Hoàng hôn vàng", "Đèn neon ban đêm", "Trời mưa âm u", "Đèn phòng chụp sản phẩm"]],
  ["Phong cách", ["Như phim điện ảnh", "Quảng cáo sang trọng", "Đời thường chân thật", "Hoạt hình 3D", "Hoạt hình vẽ tay"]]];
const FULL = { "Máy quay": (v) => `Máy quay ${v}`, "Ánh sáng": (v) => `Ánh sáng: ${v}`, "Phong cách": (v) => `Phong cách: ${v}` };
function compose() {
  const line = (label, placeholder) => { const i = el("input", { type: "text", maxLength: 300, placeholder }); i.oninput = draw; return [i, field(label, i)]; };
  const chosen = {}, preview = el("p", { className: "preview" });
  const [who, whoBox] = line("Ai hoặc cái gì?", "một ly cà phê sữa đá"), [does, doesBox] = line("Đang làm gì? Một hành động thôi", "đá tan chậm, sữa loang dần xuống"), [where, whereBox] = line("Ở đâu?", "trên bàn gỗ cạnh cửa sổ quán nhỏ"), [sound, soundBox] = line("Âm thanh", "tiếng đá chạm ly, tiếng quán xá nhẹ");
  const clean = (i) => i.value.trim().replace(/[.\s]+$/, ""), upper = (t) => t.charAt(0).toUpperCase() + t.slice(1);
  const result = () => {
    const scene = [[clean(who), clean(does)].filter(Boolean).join(" "), clean(where)].filter(Boolean).join(", ");
    return scene ? [upper(scene), ...PARTS.filter(([k]) => chosen[k]).map(([k]) => FULL[k](chosen[k].charAt(0).toLowerCase() + chosen[k].slice(1))), form.audio && clean(sound) ? `Âm thanh: ${clean(sound)}` : ""].filter(Boolean).join(". ") + "." : "";
  };
  const use = button("Dùng mô tả này", () => { form.prompt = create.prompt.value = result(); keep(); create.error(); box.close(); create.prompt.focus(); }, "primary");
  function draw() { preview.textContent = result() || "Mô tả ghép lại sẽ hiện ở đây."; use.disabled = !clean(who) || !clean(does); }
  const picks = PARTS.map(([label, options]) => el("div", { className: "field" }, el("label", { className: "label" }, label, select([["", "Để máy tự chọn"], ...options.map((o) => [o, o])], "", (v) => { chosen[label] = v; draw(); }))));
  const box = openDialog("Giúp tôi viết", el("div", { className: "form" }, whoBox, doesBox, whereBox, el("div", { className: "trio" }, picks), form.audio ? soundBox : null, preview,
    form.prompt.trim() ? el("p", { className: "hint" }, "Mô tả này sẽ thay cho mô tả bạn đang viết.") : null), el("div", { className: "actions end" }, button("Thôi", () => box.close()), use));
  draw();
  who.focus();
}
/** Lấy khung hình cuối làm ảnh mở đầu cho video sau, để ghép nhiều cảnh thành một video dài. */
async function lastFrame(url) {
  const video = el("video", { src: url, muted: true, preload: "auto" });
  const wait = (name) => new Promise((ok, no) => { const late = setTimeout(() => no(new Error("Không đọc được video này. Bạn thử lại nhé.")), 20000); video.addEventListener(name, () => { clearTimeout(late); ok(); }, { once: true }); video.addEventListener("error", () => { clearTimeout(late); no(new Error("Không đọc được video này.")); }, { once: true }); });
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
async function nextScene(j) {
  toast("Đang lấy khung hình cuối…");
  const r = await attempt(async () => api("/api/my/uploads", { method: "POST", body: await lastFrame(j.video_url) }));
  if (!r) return;
  Object.assign(form, { mode: "image_to_video", prompt: "", ratio: RATIOS.some(([v]) => v === j.ratio) ? j.ratio : "adaptive", duration: j.duration, audio: j.audio, files: [{ name: r.name, type: "image", label: `Cảnh cuối của ${j.code}` }] });
  keep();
  if (page === create) { create.prompt.value = ""; create.set({}); create.prompt.focus(); window.scrollTo(0, 0); } else location.hash = "tao";
  toast("Viết chuyện xảy ra tiếp theo rồi bấm Tạo video.");
}
function tips() {
  openDialog("Viết mô tả sao cho hay", el("p", {}, "Viết như đang kể lại một cảnh phim ngắn. Đủ 5 ý này là tốt:"),
    el("ul", { className: "banned" }, ["Ai hoặc cái gì: một bát phở, một chú mèo, một cô gái áo đỏ.", "Đang làm gì: một hành động thôi, đừng nhồi nhiều.", "Ở đâu, lúc nào: chợ đêm, bờ biển lúc bình minh.", "Máy quay: đứng yên, tiến chậm lại gần, bay từ trên cao.", "Âm thanh: tiếng mưa, tiếng xèo xèo, không có nhạc."].map((t) => el("li", {}, t))),
    el("p", { className: "hint" }, "Lời thoại tiếng Việt hiện chưa ổn định, nên thêm lời đọc sau bằng ứng dụng dựng phim. Chữ trong video cũng hay sai."));
}

// --- Thẻ video ------------------------------------------------------------------------------------------

/** Vẽ lại chỉ những thẻ đã đổi, để video đang phát không bị ngắt. */
function paint(box, items, none) {
  const old = new Map([...box.children].map((c) => [c.dataset.key, c]));
  const nodes = items.map((j) => {
    const key = `${j.id}|${j.status}|${j.stage}|${j.progress}|${j.refunded}`;
    const node = old.get(key) || card(j);
    node.dataset.key = key;
    return node;
  });
  if (!nodes.length || nodes.length !== box.children.length || nodes.some((n, i) => n !== box.children[i])) box.replaceChildren(...(nodes.length ? nodes : [none()]));
}
function card(j) {
  let bar = null;
  if (active(j)) {
    const fill = el("i");
    if (j.progress) fill.style.width = `${j.progress}%`;
    bar = el("div", {}, el("p", {}, j.stage, j.progress ? ` · ${j.progress}%` : ""), j.progress ? el("div", { className: "bar" }, fill) : null);
  }
  const video = j.video_url ? el("video", { src: j.video_url, controls: true, preload: "metadata", poster: j.thumb_url || "", playsInline: true }) : null;
  return el("article", { className: "panel job-card" },
    el("div", { className: "between" }, dot(j.status, STATUS[j.status]), button(`Mã ${j.code}`, () => copy(j.code), "text code", { title: "Bấm để chép mã" })),
    el("p", { className: "two" }, j.prompt), video, bar,
    j.reason ? el("div", { className: "notice" }, el("b", {}, `${j.reason.title} (${j.reason.code})`), el("p", {}, j.reason.customer), el("p", {}, j.refunded ? j.price_vnd ? `Đã hoàn ${money(j.price_vnd)} vào ví.` : "Lượt miễn phí đã được trả lại." : j.price_vnd ? "Tiền đang được giữ, quản trị viên sẽ kiểm tra và hoàn lại nếu không có video." : "")) : null,
    el("p", { className: "hint" }, [`${j.duration} giây`, j.price_vnd ? (j.refunded ? "đã hoàn tiền" : money(j.price_vnd)) : j.price_vnd === 0 ? "miễn phí" : null, when(j.created_at), j.keep_until ? `giữ tới ${new Date(j.keep_until * 1000).toLocaleDateString("vi-VN")}` : null].filter(Boolean).join(" · ")),
    el("div", { className: "actions" }, j.video_url ? el("a", { className: "primary", href: `${j.video_url}?download=true` }, "Tải về máy") : null,
      j.video_url ? button("Làm cảnh tiếp theo", () => nextScene(j)) : null, active(j) ? null : button("Tạo lại", () => reuse(j)),
      j.can_cancel ? button("Huỷ", async () => { if (await confirmBox("Huỷ video này?", "Tiền sẽ về lại ví ngay.", "Huỷ video")) { await attempt(() => api(`/api/my/jobs/${j.id}/cancel`, { method: "POST" }), "Đã huỷ, tiền đã về ví."); refresh(); } }) : null,
      button("Báo lỗi", () => report(j), "text"),
      active(j) ? null : button("Xoá", async () => {
        if (!await confirmBox("Xoá video này?", "Video sẽ biến mất khỏi danh sách của bạn. Hãy tải về trước nếu còn cần.", "Xoá", true)) return;
        for (const v of document.querySelectorAll("main video")) { v.pause(); v.removeAttribute("src"); v.load(); }
        await new Promise((r) => setTimeout(r, 300));
        await attempt(() => api(`/api/my/jobs/${j.id}`, { method: "DELETE" }), "Đã xoá.");
        page.update?.();
      }, "text")));
}
function reuse(j) {
  const file = (type) => (name, i) => ({ name, type, label: `${LABEL[type]} ${i + 1}` });
  Object.assign(form, { mode: j.mode, ...splitSubtitles(j.prompt), ratio: j.ratio, duration: j.duration, audio: j.audio,
    files: [...j.images.map(file("image")), ...j.ref_videos.map(file("video")), ...j.ref_audios.map(file("audio"))] });
  keep();
  if (page === create) { create.prompt.value = form.prompt; create.set({}); create.prompt.focus(); } else location.hash = "tao";
}
function report(j) {
  const text = el("textarea", { rows: 4, maxLength: 1000, placeholder: j ? "Video bị làm sao? Ví dụ: hình bị giật, không có tiếng, không đúng mô tả." : "Bạn cần giúp gì?" });
  const box = openDialog(j ? `Báo lỗi video ${j.code}` : "Nhắn quản trị viên", field("Nội dung", text), el("div", { className: "actions end" }, button("Thôi", () => box.close()), button("Gửi", async () => {
    const r = await attempt(() => api("/api/my/tickets", { json: { message: text.value, ...(j ? { job_id: j.id } : {}) } }));
    if (r) { box.close(); toast(`Đã gửi. Mã phiếu ${r.code}.`); if (page === help) help.update(true); }
  }, "primary")));
  text.focus();
}

// --- Video của tôi --------------------------------------------------------------------------------------------

const videos = {
  filter: { status: "", q: "" }, size: 24,
  async open() {
    this.size = 24;
    const tabs = el("div"), q = el("input", { type: "search", value: this.filter.q, placeholder: "Tìm theo mã hoặc mô tả", "aria-label": "Tìm video" });
    let wait;
    q.oninput = () => { clearTimeout(wait); wait = setTimeout(() => { this.filter.q = q.value; this.update(); }, 250); };
    const draw = () => tabs.replaceChildren(choices("Lọc", [["", "Tất cả"], ["active", "Đang chờ"], ["completed", "Xong"], ["failed", "Lỗi, đã huỷ"]], this.filter.status, (v) => { this.filter.status = v; draw(); this.update(); }));
    draw();
    this.list = el("div", { className: "cards" });
    this.more = el("div", { className: "more-row" });
    main.append(head("Video của tôi", null, button("Huỷ video chờ", cancelWaiting), button("Tải tất cả", () => this.saveAll()), el("a", { className: "primary", href: "#tao" }, "Tạo video")), el("div", { className: "filters" }, q, tabs), this.list, this.more);
    await this.update();
  },
  /** Tải lần lượt những video xong đang hiện. Trình duyệt có thể hỏi cho phép tải nhiều file một lần. */
  async saveAll() {
    const rows = (this.items || []).filter((j) => j.video_url);
    if (!rows.length) { toast("Chưa có video nào xong trong danh sách này."); return; }
    if (!await confirmBox(`Tải ${rows.length} video về máy?`, "Trình duyệt có thể hỏi cho phép tải nhiều file, bạn chọn Cho phép.", `Tải ${rows.length} video`)) return;
    for (const j of rows) { el("a", { href: `${j.video_url}?download=true`, download: `${j.code}.mp4` }).click(); await new Promise((r) => setTimeout(r, 900)); }
  },
  async update() {
    const p = new URLSearchParams({ limit: Math.min(60, this.size), q: this.filter.q });
    if (this.filter.status) p.set("status", this.filter.status);
    const { items, total } = await api(`/api/my/jobs?${p}`);
    if (page !== this) return;
    this.items = items;
    paint(this.list, items, () => this.filter.q || this.filter.status ? empty("Không có video nào khớp", "Thử bỏ bộ lọc.") : empty("Chưa có video nào", "Video bạn tạo sẽ nằm ở đây.", el("a", { className: "primary", href: "#tao" }, "Tạo video đầu tiên")));
    this.more.replaceChildren(total > items.length && this.size < 60 ? button("Xem thêm", () => { this.size += 24; this.update(); }) : total > items.length ? el("p", { className: "hint" }, "Tìm theo mã hoặc mô tả để thấy video cũ hơn.") : "");
  },
};

async function cancelWaiting() {
  const { items } = await api("/api/my/jobs?status=active&limit=60"), rows = items.filter((j) => j.can_cancel);
  if (!rows.length) { toast("Không có video nào đang chờ."); return; }
  if (!await confirmBox(`Huỷ ${rows.length} video đang chờ?`, "Tiền của các video này về ví ngay. Video đã bắt đầu tạo vẫn chạy tiếp.", `Huỷ ${rows.length} video`)) return;
  let n = 0;
  for (const j of rows) try { await api(`/api/my/jobs/${j.id}/cancel`, { method: "POST" }); n++; } catch { /* vừa kịp gửi đi */ }
  toast(`Đã huỷ ${n} video, tiền đã về ví.`);
  refresh();
}

// --- Video mẫu --------------------------------------------------------------------------------------------------

const gallery = {
  async open() {
    const items = (await api("/api/samples")).filter((s) => !s.is_guide && !s.hidden);
    main.append(head("Video mẫu", "Chọn một loại gần với ý bạn, bấm Dùng mẫu này rồi sửa lại cho đúng."),
      items.length ? el("div", { className: "cards" }, items.map((s) => el("article", { className: "panel job-card" }, sampleMedia(s), el("h2", {}, s.title), el("p", { className: "hint" }, s.note), el("p", { className: "four" }, s.prompt),
        el("div", { className: "actions" }, button("Dùng mẫu này", () => { Object.assign(form, { mode: "text_to_video", prompt: s.prompt, ratio: s.ratio, duration: s.duration }); keep(); location.hash = "tao"; }, "primary"))))) : empty("Chưa có mẫu nào", ""));
  },
};
export function sampleMedia(s) {
  const box = el("div", { className: "sample" }, s.video_url ? el("video", { src: s.video_url, controls: true, preload: "metadata", playsInline: true, loop: true }) : el("p", { className: "hint" }, "Video mẫu sẽ có sau"));
  box.dataset.ratio = s.ratio;
  return box;
}

// --- Ví ------------------------------------------------------------------------------------------------------------

const wallet = {
  async open() { this.box = el("div", { className: "stack" }); main.append(this.box); await this.update(true); },
  async update(force) {
    const { now, ...w } = await api("/api/my/wallet"), key = JSON.stringify([w, home.bank, home.bonus_tiers, home.free]);
    if (page !== this || (key === this.key && !force)) return;
    this.key = key;
    const ahead = Date.now() / 1000 - now, fresh = (t) => t.phase !== "expired" || t.created_at > now - 86400;
    const waiting = w.topups.filter((t) => t.status === "waiting" && fresh(t)), live = waiting.filter((t) => t.phase !== "expired").length, old = w.topups.filter((t) => !waiting.includes(t)), late = waiting.filter((t) => t.phase === "expired");
    let amount = this.want || 50000;
    const own = el("input", { type: "text", inputMode: "numeric", placeholder: "Số khác, ví dụ 75000", "aria-label": "Số tiền khác" });
    const picks = el("div");
    const lasts = (v) => home.price_per_second ? `${count(Math.floor(v / home.price_per_second))} giây video` : "";
    const about = el("p", { className: "hint" });
    const draw = () => { picks.replaceChildren(el("div", { className: "amounts", role: "group", "aria-label": "Số tiền" }, [...new Set([20000, 50000, 100000, 200000, 500000, ...home.bonus_tiers.map((t) => t.amount)])].sort((a, b) => a - b).map((v) => { const b = bonusOf(home.bonus_tiers, v); return el("button", { type: "button", "aria-pressed": String(!own.value && v === amount), onclick: () => { amount = v; own.value = ""; draw(); } }, el("b", {}, money(v)), el("span", { className: "hint" }, lasts(v + b.extra)), b.extra ? el("span", { className: "gift" }, `Tặng ${money(b.extra)}`) : null); }))); const b = bonusOf(home.bonus_tiers, amount); about.textContent = `Ví được cộng ${money(amount + b.extra)}${b.extra ? `, trong đó tặng ${money(b.extra)}` : ""}${home.price_per_second ? `. Đủ làm ${lasts(amount + b.extra)}` : ""}.`; };
    own.oninput = () => { amount = Number(own.value.replace(/\D/g, "")) || 0; draw(); };
    draw();
    this.box.replaceChildren(...[
      head("Ví tiền", null), el("section", { className: "panel balance" }, el("p", { className: "hint" }, "Số dư"), el("p", { className: "big-money" }, money(w.balance)), el("p", { className: "hint" }, home.price_per_second ? `Giá ${money(home.price_per_second)} mỗi giây video.${w.balance ? ` Còn làm được ${lasts(w.balance)}.` : ""}` : "Quản trị viên chưa đặt giá.")), el("div", { className: "perks" }, perks()),
      ...waiting.filter((t) => t.phase !== "expired").map((t) => transfer(t, ahead)),
      el("div", { className: "wallet-main" }, live < 3 ? el("section", { className: "panel form" }, el("h2", {}, "Nạp tiền"), home.bonus_tiers.length ? el("p", { className: "hint" }, `Nạp từ ${money(home.bonus_tiers[0].amount)} một lần được tặng thêm vào ví, nạp càng nhiều tặng càng cao.`) : null, picks, own, about, el("div", {}, button("Tạo mã QR chuyển tiền", async () => {
        if (amount < home.min_topup) { toast(`Nạp ít nhất ${money(home.min_topup)}.`, true); return; }
        if (await attempt(() => api("/api/my/topups", { json: { amount } }))) this.update(true);
      }, "primary big"))) : null,
      el("section", { className: "panel" }, el("h2", {}, "Lịch sử"), w.entries.length ? el("div", { className: "table-wrap" }, el("table", {}, el("tbody", {}, w.entries.map((e) => el("tr", {}, el("td", {}, e.kind === "adjust" && e.note.startsWith("Thưởng nạp ") ? "Tiền thưởng" : ENTRY[e.kind], el("p", { className: "hint" }, [e.job_code ? `Video ${e.job_code}` : e.note, when(e.created_at)].filter(Boolean).join(" · "))), el("td", { className: `num ${e.amount > 0 ? "plus" : ""}` }, `${e.amount > 0 ? "+" : ""}${money(e.amount)}`)))))) : el("p", { className: "hint" }, "Chưa có giao dịch nào."))),
      late.length ? el("details", {}, el("summary", {}, `Mã đã hết hạn (${late.length}). Đã chuyển tiền rồi thì mở ra để báo`), el("div", { className: "stack tight" }, late.map((t) => transfer(t, ahead)))) : null,
      old.length ? el("details", {}, el("summary", {}, "Các lần nạp trước"), el("ul", { className: "rows-plain" }, old.map((t) => el("li", {}, `${t.code}: ${money(t.received || t.amount)}, ${t.phase === "expired" ? "mã hết hạn" : TOPUP[t.status].toLowerCase()}${t.note ? `. ${t.note}` : ""}`)))) : null].filter(Boolean));
  },
};
/** Đếm ngược theo giờ máy chủ. Tự dừng khi thẻ rời trang. */
function countdown(t, ahead) {
  const box = el("p", { className: "countdown", role: "timer" });
  const tick = () => {
    const left = Math.ceil(t.expires_at + ahead - Date.now() / 1000);
    if (left <= 0) { box.textContent = "Mã vừa hết hạn"; setTimeout(() => { if (page === wallet) wallet.update(true).catch(() => {}); }, 800); return; }
    box.textContent = `Mã còn hạn ${Math.floor(left / 60)}:${String(left % 60).padStart(2, "0")}`;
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
function transfer(t, ahead) {
  const b = home.bank, line = (label, value) => value ? el("div", { className: "between" }, el("span", { className: "hint" }, label), el("span", { className: "between" }, el("b", {}, value), button("Chép", () => copy(value), "text"))) : null;
  const act = (path, done) => async () => { await attempt(() => api(`/api/my/topups/${t.id}${path}`, { method: path ? "POST" : "DELETE" }), done); wallet.update(true); };
  const sent = act("/sent", "Đã báo quản trị viên.");
  const top = (kind, label) => el("div", { className: "between" }, el("h2", {}, `Chuyển ${money(t.amount)}`), dot(kind, label));
  const cancel = button("Huỷ yêu cầu này", async () => { if (await confirmBox("Huỷ yêu cầu nạp?", "Chỉ huỷ nếu bạn chưa chuyển tiền.", "Huỷ yêu cầu")) await act("")(); }, "text");
  if (t.phase === "expired") return el("section", { className: "panel form topup" }, top("cancelled", "Mã hết hạn"),
    el("p", {}, "Chưa chuyển thì hiện lại mã. Đã chuyển rồi thì bấm nút báo, tiền của bạn không mất."),
    el("div", { className: "actions" }, button("Hiện lại mã QR", act("/renew"), "primary"), button("Tôi đã chuyển tiền", sent), cancel));
  if (t.phase === "sent") return el("section", { className: "panel form topup" }, top("processing", "Chờ xác nhận"),
    el("p", {}, `Đã báo quản trị viên. Tiền vào ví sau khi quản trị viên thấy khoản chuyển có nội dung ${t.code}.`), home.contact ? el("p", { className: "hint" }, `Chờ lâu thì liên hệ ${home.contact}.`) : null);
  const image = t.qr_url || b.qr_url;
  if (!image && !b.account) return el("section", { className: "panel form topup" }, top("processing", TOPUP.waiting),
    el("p", { className: "notice" }, `Quản trị viên chưa thêm tài khoản nhận tiền. Hãy liên hệ${home.contact ? ` ${home.contact}` : " trực tiếp"} và đọc mã ${t.code}.`), home.user.role === "owner" ? el("div", {}, el("p", {}, "Bạn là chủ Studio: nhập số tài khoản xong thì mã QR tự hiện ở đây."), el("a", { className: "primary", href: "/#shop" }, "Nhập tài khoản nhận tiền")) : null, el("div", {}, cancel));
  return el("section", { className: "panel form topup" }, top("processing", "Chờ bạn chuyển"),
    el("div", { className: "bank" }, image ? el("div", { className: "qr-box" }, el("img", { src: image, alt: `Mã QR chuyển ${money(t.amount)}, nội dung ${t.code}`, className: "qr" }), t.expires_at ? countdown(t, ahead) : null, t.qr_url ? button("Lưu ảnh QR", () => attempt(() => saveQr(t.qr_url, t.code), "Đã lưu ảnh QR."), "ghost") : null) : null,
      el("div", { className: "stack tight" }, t.qr_url ? el("ol", { className: "numbered" }, [`Mở ứng dụng ngân hàng và quét mã. Trên điện thoại thì bấm Lưu ảnh QR, rồi chọn ảnh đó trong mục quét mã.`, b.holder ? `Kiểm tra tên người nhận đúng là ${b.holder} rồi chuyển. Khác tên thì đừng chuyển.` : "Kiểm tra số tài khoản khớp bên dưới rồi chuyển.", "Quay lại đây bấm Tôi đã chuyển tiền. Quản trị viên thấy tiền về thì cộng vào ví của bạn."].map((x) => el("li", {}, x))) : el("p", {}, "Chuyển đúng số tiền và nội dung bên dưới."),
        line("Ngân hàng", b.name), line("Số tài khoản", b.account), line("Chủ tài khoản", b.holder), line("Số tiền", String(t.amount)), line("Nội dung chuyển khoản", t.code), !image && t.expires_at ? countdown(t, ahead) : null)),
    el("p", { className: "hint" }, `Đừng sửa nội dung ${t.code}. Chuyển xong thì bấm nút dưới đây.`),
    el("div", { className: "actions" }, button("Tôi đã chuyển tiền", sent, "primary"), cancel));
}

// --- Trợ giúp và tài khoản ------------------------------------------------------------------------------------------------

const QUESTIONS = [
  ["Video lỗi có mất tiền không?", "Không. Tiền tự về ví. Nếu hệ thống chưa chắc kết quả, quản trị viên kiểm tra rồi hoàn cho bạn."],
  ["Phải chờ bao lâu?", "Video ngắn thường mất khoảng 1 tới 2 phút sau khi tới lượt. Danh sách cho biết trước bạn còn mấy video."],
  ["Tắt trang có mất video không?", "Không. Video vẫn được tạo tiếp và nằm trong Video của tôi."],
  ["Làm sao báo đúng video bị lỗi?", "Bấm Báo lỗi ngay trên thẻ video. Mã video được gửi kèm tự động."],
  ["Video có nói tiếng Việt không?", "Chưa ổn định. Nên để tiếng động nền, rồi thêm lời đọc bằng ứng dụng dựng phim."],
];
const help = {
  async open() {
    const guide = (await api("/api/samples")).find((s) => s.is_guide && s.video_url);
    this.tickets = el("div");
    main.append(head("Trợ giúp", home.contact ? `Liên hệ quản trị viên: ${home.contact}` : null, button("Nhắn quản trị viên", () => report(null), "primary")),
      guide ? el("section", { className: "panel" }, el("h2", {}, "Video hướng dẫn"), sampleMedia(guide)) : "",
      el("section", { className: "panel section" }, simulation()),
      el("section", { className: "panel section" }, el("h2", {}, "Hỏi nhanh"), QUESTIONS.map(([q, a]) => el("details", {}, el("summary", {}, q), el("p", {}, a)))),
      el("section", { className: "panel section" }, el("h2", {}, "Không được tạo"), el("ul", { className: "banned" }, BANNED.map((t) => el("li", {}, t))), el("p", { className: "hint" }, "Mô tả vi phạm bị chặn ngay và không mất tiền. Lặp lại nhiều lần thì tài khoản bị tạm dừng.")),
      el("section", { className: "panel section" }, el("h2", {}, "Tin đã gửi"), this.tickets),
      el("section", { className: "panel section" }, el("h2", {}, "Tài khoản"), el("p", { className: "hint" }, `${shownName(home.user)}, tên đăng nhập ${masked(home.user.username)}`),
        el("div", { className: "actions" }, el("a", { className: "ghost", href: "login.html#password" }, "Đổi mật khẩu"), home.user.role === "owner" ? el("a", { className: "ghost", href: "/" }, "Về trang quản lý") : null, button("Đổi nền sáng hoặc tối", swapTheme), button("Đăng xuất", logout))));
    this.key = null;
    await this.update(true);
  },
  async update() {
    const rows = await api("/api/my/tickets"), key = JSON.stringify(rows);
    if (page !== this || key === this.key) return;
    this.key = key;
    this.tickets.replaceChildren(rows.length ? el("ul", { className: "rows-plain" }, rows.map((t) => el("li", {}, el("div", { className: "between" }, el("b", {}, `${t.code}${t.job_code ? `, video ${t.job_code}` : ""}`), dot(t.status === "open" ? "processing" : "completed", t.status === "open" ? "Đang xem" : "Đã xử lý")),
      el("p", {}, t.message), t.reply ? el("p", { className: "notice" }, `Trả lời: ${t.reply}`) : null))) : el("p", { className: "hint" }, "Chưa có tin nào."));
  },
};
function swapTheme() {
  const theme = document.documentElement.dataset.theme === "light" ? "dark" : "light";
  document.documentElement.dataset.theme = theme;
  try { localStorage.setItem("studio-theme", theme); } catch { /* lần sau về nền mặc định */ }
}
async function logout() {
  await attempt(() => api("/api/auth/logout", { method: "POST" }));
  try { localStorage.removeItem(FORM); } catch { /* không có gì để xoá */ }
  location.replace("/login.html");
}

// --- Khung ----------------------------------------------------------------------------------------------------------------------

const bulk = bulkPage({ main, home: () => home, refresh: () => refresh(), isOpen: () => page === bulk, done: () => { videos.filter = { status: "", q: "" }; location.hash = "video"; refresh(); } });
const PAGES = { tao: ["Tạo video", create, "create"], "hang-loat": ["Hàng loạt", bulk, "queue"], video: ["Video của tôi", videos, "library"], mau: ["Video mẫu", gallery, "star"], vi: ["Ví tiền", wallet, "costs"], "tro-giup": ["Trợ giúp", help, "guide"] };

function frame() {
  document.getElementById("wallet-card").replaceChildren(el("span", { className: "hint" }, "Trong ví"), el("b", {}, money(home.balance)), el("span", { className: "hint clip" }, shownName(home.user)), el("span", { className: "go" }, "Nạp tiền"));
  const note = document.getElementById("notice");
  note.hidden = home.user.role !== "owner";
  if (!note.hidden && !note.childElementCount) note.append("Bạn đang xem trang của khách bằng tài khoản chủ. ", el("a", { href: "/" }, "Về trang quản lý"));
  const n = document.getElementById("active-count");
  n.textContent = home.active;
  n.hidden = !home.active;
}
async function route() {
  const name = PAGES[location.hash.slice(1)] ? location.hash.slice(1) : "tao";
  page = PAGES[name][1];
  main.replaceChildren();
  main.className = `page page-${name === "tao" || name === "hang-loat" ? "create" : name}`;
  for (const a of document.querySelectorAll("#nav a")) if (a.hash === `#${name}`) a.setAttribute("aria-current", "page"); else a.removeAttribute("aria-current");
  window.scrollTo(0, 0);
  await attempt(() => page.open());
}
async function refresh() {
  clearTimeout(timer);
  try {
    home = await api("/api/my");
    frame();
    const now = JSON.stringify([home.balance, home.active, home.problem, home.user.status]);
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
  document.title = document.getElementById("studio-name").textContent = home.studio_name;
  document.getElementById("nav").replaceChildren(...Object.entries(PAGES).map(([id, [label, , pic]]) => el("a", { href: `#${id}`, title: label }, icon(pic), el("span", {}, label), id === "video" ? el("b", { className: "count", id: "active-count", hidden: true }) : null)));
  frame();
  window.addEventListener("hashchange", route);
  document.addEventListener("visibilitychange", () => { if (!document.hidden) refresh(); });
  await route();
  refresh();
}
start();
