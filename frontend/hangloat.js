// Trang tạo hàng loạt: ảnh người mẫu, ảnh sản phẩm, nhiều kịch bản. Xem đủ từng video và tổng tiền rồi mới tạo.
import { api, button, choices, count, el, field, head, icon, openDialog, subtitleField, toast, withSubtitles } from "./ui.js";

const KEY = "bulk-form", MODEL = "{người mẫu}", PRODUCT = "{sản phẩm}";
const money = (v) => `${count(v)}₫`;
const SCRIPTS = [
  ["Cầm giới thiệu", `Người mẫu trong ${MODEL} đứng trong phòng sáng, cầm sản phẩm trong ${PRODUCT} ngang ngực, xoay nhẹ cho thấy mặt trước rồi mỉm cười nhìn máy quay. Máy quay tiến chậm lại gần. Âm thanh: phòng yên tĩnh, tiếng động nhẹ.`],
  ["Mở hộp", `Cận cảnh hai bàn tay mở một chiếc hộp trên bàn gỗ, nhấc sản phẩm trong ${PRODUCT} ra và đặt đứng giữa khung hình. Ánh sáng cửa sổ dịu. Máy quay nhìn từ trên xuống. Âm thanh: tiếng mở hộp giấy.`],
  ["Cận cảnh sang", `Sản phẩm trong ${PRODUCT} đứng trên mặt đá sáng màu, dải sáng lướt chậm qua thân sản phẩm. Máy quay xoay quanh sản phẩm. Phong cách quảng cáo sang trọng. Âm thanh: không gian yên, một tiếng ngân nhẹ.`],
  ["Dùng hằng ngày", `Người mẫu trong ${MODEL} dùng sản phẩm trong ${PRODUCT} trong căn nhà ấm cúng buổi sáng, cử chỉ tự nhiên, quay kiểu điện thoại cầm tay. Âm thanh: tiếng sinh hoạt nhẹ trong nhà.`],
];

export function bulkPage({ main, home, refresh, isOpen, done }) {
  let form = { model: [], products: [], text: "", perLine: false, together: false, pair: false, lead: null, ratio: "9:16", duration: 5, audio: true, subs: false, subText: null };
  try { form = { ...form, ...JSON.parse(localStorage.getItem(KEY)) }; } catch { /* dùng mặc định */ }
  const keep = () => { try { localStorage.setItem(KEY, JSON.stringify(form)); } catch { /* chỉ mất bản nháp */ } };
  const off = new Set();
  let ui = null, sending = false;

  const scripts = () => form.text.split(form.perLine ? /\n/ : /\n\s*\n/).map((t) => t.trim()).filter(Boolean);
  const autoLead = () => form.model.length && form.products.length ? `Người mẫu trong ${MODEL} cầm và giới thiệu sản phẩm trong ${PRODUCT}. Giữ đúng hình dáng, màu sắc và nhãn của sản phẩm.`
    : form.products.length ? `Quay sản phẩm trong ${PRODUCT}. Giữ đúng hình dáng, màu sắc và nhãn của sản phẩm.` : form.model.length ? `Nhân vật chính là người mẫu trong ${MODEL}.` : "";
  /** Ghép ảnh với kịch bản thành từng video. Mọi chữ được thêm vào đều hiện trong bản xem trước. */
  function plan() {
    const groups = !form.products.length ? [[]] : form.together ? [form.products] : form.products.map((p) => [p]), texts = scripts();
    if (!texts.length) return [];
    const pairs = form.pair ? Array.from({ length: Math.max(groups.length, texts.length) }, (_, i) => [groups[i % groups.length], texts[i % texts.length]]) : groups.flatMap((g) => texts.map((t) => [g, t]));
    const tag = (from, n) => Array.from({ length: n }, (_, i) => `@Image ${from + i + 1}`).join(", ");
    return pairs.map(([group, text], i) => {
      const named = /\{(người mẫu|sản phẩm)\}/i.test(text), people = named && !text.includes(MODEL) ? [] : form.model, files = [...people, ...group], lead = files.length && !named && !/@Image/i.test(text) ? (form.lead ?? autoLead()) : "";
      const prompt = [lead, text].filter(Boolean).join(" ").replaceAll(MODEL, tag(0, people.length)).replaceAll(PRODUCT, tag(people.length, group.length));
      let full = prompt, clash = "";
      try { full = withSubtitles(prompt, form); } catch (e) { clash = e.message; }
      const lost = (!form.model.length && text.includes(MODEL)) || (!group.length && text.includes(PRODUCT));
      return { key: `${i}|${group.map((f) => f.name)}|${text}`, files, text: prompt, prompt: full, lost, clash };
    });
  }
  const chosen = () => plan().filter((v) => !off.has(v.key));

  async function add(kind, files) {
    const limit = kind === "model" ? 3 : 20;
    for (const f of files) {
      if (form[kind].length >= limit) { toast(`Tối đa ${limit} ảnh ở ô này.`, true); break; }
      if (!/^image\/(png|jpeg)$/.test(f.type)) { toast(`${f.name}: chỉ nhận ảnh JPG hoặc PNG.`, true); continue; }
      toast(`Đang tải lên ${f.name}…`);
      try { form[kind].push({ name: (await api("/api/my/uploads", { method: "POST", body: f })).name, label: f.name }); } catch (e) { toast(`${f.name}: ${e.message}`, true); }
    }
    keep();
    if (isOpen()) draw();
  }
  function images(kind, title, note) {
    const pick = el("input", { type: "file", accept: "image/png,image/jpeg", multiple: true, hidden: true });
    pick.onchange = () => { const files = [...pick.files]; pick.value = ""; add(kind, files); };
    const drop = el("button", { type: "button", className: "drop", onclick: () => pick.click() }, el("b", {}, title), el("span", {}, note));
    drop.ondragover = (e) => { e.preventDefault(); drop.classList.add("over"); };
    drop.ondragleave = () => drop.classList.remove("over");
    drop.ondrop = (e) => { e.preventDefault(); drop.classList.remove("over"); add(kind, [...e.dataTransfer.files]); };
    return el("div", { className: "stack tight" }, drop, pick, form[kind].length ? el("ul", { className: "thumbs" }, form[kind].map((f) => el("li", {}, el("img", { src: `/media/uploads/${f.name}`, alt: f.label }),
      button(icon("close"), () => { form[kind] = form[kind].filter((x) => x !== f); keep(); draw(); }, "icon-button", { "aria-label": `Bỏ ${f.label}` })))) : null);
  }

  function draw() {
    const box = (checked, text, set) => { const i = el("input", { type: "checkbox", checked, onchange: () => { set(i.checked); keep(); draw(); } }); return el("label", { className: "check" }, i, el("span", {}, text)); };
    ui.pictures.replaceChildren(el("h2", {}, "1. Ảnh"), el("div", { className: "two-drops" }, images("model", "Ảnh người mẫu", "Dùng chung cho cả loạt, không bắt buộc"), images("products", "Ảnh sản phẩm", "Chọn nhiều ảnh cùng lúc")),
      form.products.length > 1 ? choices("Ảnh sản phẩm là", [[false, "Mỗi ảnh một sản phẩm"], [true, "Các góc của cùng một sản phẩm"]], form.together, (v) => { form.together = v; keep(); draw(); }) : "");
    const lead = el("textarea", { rows: 2, maxLength: 500, value: form.lead ?? autoLead() });
    lead.oninput = () => { form.lead = lead.value; keep(); preview(); };
    ui.extra.replaceChildren(form.model.length || form.products.length ? field("Câu dẫn ghép vào đầu kịch bản chưa nhắc tới ảnh", lead, `${MODEL} và ${PRODUCT} tự đổi thành đúng ảnh của từng video.`) : "",
      form.products.length > 1 && !form.together ? el("div", { className: "field" }, el("span", { className: "label" }, "Cách ghép"), choices("Cách ghép", [[false, "Mỗi sản phẩm làm đủ mọi kịch bản"], [true, "Ghép lần lượt từng cặp"]], form.pair, (v) => { form.pair = v; keep(); draw(); })) : "");
    ui.look.replaceChildren(el("h2", {}, "3. Khung hình và độ dài"), choices("Khung hình", [["9:16", "Dọc 9:16"], ["16:9", "Ngang 16:9"], ["1:1", "Vuông 1:1"]], form.ratio, (v) => { form.ratio = v; keep(); draw(); }),
      choices("Độ dài", [4, 5, 8, 10, 15, 20, 30].map((n) => [n, `${n} giây`]), form.duration, (v) => { form.duration = Number(v); keep(); draw(); }), box(form.audio, "Có tiếng (giá như nhau)", (v) => { form.audio = v; }), subtitleField(form, () => { keep(); preview(); }));
    preview();
  }

  function preview() {
    const all = plan(), list = chosen(), h = home(), each = h.price_per_second * form.duration, total = each * list.length, room = h.max_bulk - h.active, short = total > h.balance;
    ui.list.replaceChildren(el("div", { className: "between" }, el("h2", {}, all.length ? `Sẽ tạo ${list.length} video` : "Xem trước"), list.length < all.length ? button("Lấy lại video đã bỏ", () => { off.clear(); preview(); }, "text") : ""),
      all.length ? el("ol", { className: "plan" }, list.slice(0, 60).map((v, i) => el("li", {}, el("b", { className: "num" }, i + 1), v.files.length ? el("div", { className: "mini" }, v.files.slice(0, 3).map((f) => el("img", { src: `/media/uploads/${f.name}`, alt: f.label }))) : "",
        el("div", {}, el("p", {}, v.text), v.lost ? el("p", { className: "error" }, "Kịch bản này nhắc tới ảnh nhưng bạn chưa thêm ảnh đó.") : ""), button(icon("close"), () => { off.add(v.key); preview(); }, "icon-button", { "aria-label": `Bỏ video ${i + 1}` }))))
        : el("div", { className: "empty" }, el("b", {}, "Chưa có kịch bản"), el("p", {}, "Dán kịch bản vào ô bên cạnh. Từng video sẽ hiện ở đây để bạn xem trước khi tạo.")));
    const stop = h.problem || (h.user.status !== "active" ? "Tài khoản đang bị tạm dừng tạo video. Hãy liên hệ quản trị viên." : list.length > room ? `Lúc này bạn thêm được tối đa ${Math.max(0, room)} video. Bỏ bớt, hoặc chờ video đang chạy xong.`
      : list.some((v) => v.lost) ? "Có kịch bản nhắc tới ảnh chưa thêm. Hãy thêm ảnh hoặc sửa kịch bản." : list.some((v) => v.clash) ? list.find((v) => v.clash).clash : list.some((v) => v.prompt.length > h.max_prompt_chars) ? `Có mô tả dài quá ${count(h.max_prompt_chars)} ký tự.` : "");
    ui.foot.replaceChildren(...[stop ? el("p", { className: "notice" }, stop) : short ? el("p", { className: "notice" }, `Ví còn ${money(h.balance)}, thiếu ${money(total - h.balance)}.`) : null,
      short && !stop ? el("a", { className: "primary big", href: "#vi" }, "Nạp tiền") : el("button", { type: "button", className: "primary big", disabled: !list.length || !!stop || sending, onclick: submit }, list.length ? `Tạo ${list.length} video, ${money(total)}` : "Tạo hàng loạt"),
      el("p", { className: "hint" }, list.length ? `${list.length} video × ${form.duration} giây × ${money(h.price_per_second)}, ${form.subs ? "có" : "không"} phụ đề. ` : "", el("span", { className: "safe" }, "Video hỏng không mất tiền, tiền tự về ví."))].filter(Boolean));
  }

  function submit() {
    const list = chosen(), h = home(), total = h.price_per_second * form.duration * list.length, pictures = list.some((v) => v.files.length), id = crypto.randomUUID();
    const right = el("input", { type: "checkbox", onchange: () => { go.disabled = !right.checked; } }), problem = el("p", { className: "error", role: "alert", hidden: true });
    const row = (a, b) => el("div", { className: "between" }, el("span", {}, a), el("b", { className: "num" }, b));
    const go = button(`Tạo ${list.length} video, ${money(total)}`, async () => {
      go.disabled = sending = true;
      try {
        // Cùng mã cho mọi lần bấm trong hộp này, nên mất mạng rồi bấm lại cũng không tạo trùng.
        await api("/api/my/bulk", { json: { request_id: id, items: list.map((v) => ({ prompt: v.prompt, images: v.files.map((f) => f.name) })), ratio: form.ratio, duration: form.duration, audio: form.audio, confirmed_vnd: total, has_rights: right.checked } });
        box.close();
        toast(`Đã nhận ${list.length} video.`);
        done();
      } catch (e) { problem.textContent = e.message; problem.hidden = false; go.disabled = pictures && !right.checked; await refresh(); }
      sending = false;
      if (isOpen()) preview();
    }, "primary", { disabled: pictures });
    const box = openDialog(`Tạo ${list.length} video này?`, el("div", { className: "total" }, row("Mỗi video", `${form.duration} giây, ${money(h.price_per_second * form.duration)}`), row("Tổng cộng", money(total)), row("Còn lại trong ví", money(h.balance - total))),
      pictures ? el("label", { className: "check" }, right, el("span", {}, "Tôi có quyền dùng các ảnh này. Người trong ảnh từ 18 tuổi và đồng ý xuất hiện trong video quảng cáo.")) : null,
      el("p", { className: "notice good" }, "Video nào hỏng thì tiền của video đó tự về ví. Video chưa bắt đầu thì huỷ được."),
      el("p", { className: "hint" }, `Hệ thống tạo ${h.parallel > 1 ? `tối đa ${h.parallel} video cùng lúc` : "lần lượt từng video"}. Bạn tắt trang vẫn chạy tiếp. Nên thử 1 video trước khi chạy cả loạt.`), problem,
      el("div", { className: "actions end" }, button("Thôi", () => box.close()), go));
  }

  return {
    async open() {
      const text = el("textarea", { id: "scripts", rows: 9, value: form.text, placeholder: "Dán các kịch bản vào đây, cách nhau một dòng trống.\n\nCô gái cầm chai sữa rửa mặt, mỉm cười…\n\nCận cảnh bọt mịn trên tay…" });
      text.oninput = () => { form.text = text.value; keep(); preview(); };
      const put = (t) => { form.text = text.value = [form.text.trim(), t].filter(Boolean).join(form.perLine ? "\n" : "\n\n"); keep(); preview(); };
      const file = el("input", { type: "file", accept: ".txt,text/plain", hidden: true, onchange: async () => { const f = file.files[0]; file.value = ""; if (f) put((await f.text()).replace(/^\uFEFF/, "").replace(/\r/g, "").trim()); } });
      const lines = el("input", { type: "checkbox", checked: form.perLine, onchange: () => { form.perLine = lines.checked; keep(); preview(); } });
      ui = { pictures: el("section", { className: "form" }), extra: el("div", { className: "form" }), look: el("section", { className: "form" }), list: el("section", { className: "stack tight" }), foot: el("div", { className: "submit" }) };
      main.append(el("header", { className: "hello" }, el("h1", {}, "Tạo hàng loạt"), el("p", { className: "hint" }, "Dành cho người bán hàng và làm tiếp thị liên kết.")),
        el("div", { className: "composer" }, ui.pictures, el("section", { className: "form" }, el("h2", {}, el("label", { htmlFor: "scripts" }, "2. Kịch bản")), text,
          el("div", { className: "tools" }, button("Lấy từ file .txt", () => file.click(), "text"), button("Xoá hết", () => { form.text = text.value = ""; keep(); preview(); }, "text"), file),
          el("label", { className: "check" }, lines, el("span", {}, "Mỗi dòng là một kịch bản")),
          el("div", { className: "field" }, el("span", { className: "label" }, "Thêm kịch bản có sẵn"), el("div", { className: "choices small" }, SCRIPTS.map(([name, t]) => button(name, () => put(t), "")))), ui.extra), ui.look, ui.foot),
        el("div", { className: "stage-col" }, ui.list));
      draw();
    },
    update() { if (!sending) preview(); },
  };
}
