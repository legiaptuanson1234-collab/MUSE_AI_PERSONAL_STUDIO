// Trang tạo hàng loạt: ảnh người mẫu, ảnh sản phẩm, nhiều kịch bản. Xem đủ từng video và tổng tiền rồi mới tạo.
import { srv, tr } from "./lang.js";
import { api, button, choices, count, draft, el, field, head, icon, openDialog, subtitleField, toast, tokens, withSubtitles } from "./ui.js";

const KEY = "bulk-form", MODEL = tr("{người mẫu}"), PRODUCT = tr("{sản phẩm}");
const SCRIPTS = [
  [tr("Cầm giới thiệu"), tr`Người mẫu trong ${MODEL} đứng trong phòng sáng, cầm sản phẩm trong ${PRODUCT} ngang ngực, xoay nhẹ cho thấy mặt trước rồi mỉm cười nhìn máy quay. Máy quay tiến chậm lại gần. Âm thanh: phòng yên tĩnh, tiếng động nhẹ.`],
  [tr("Mở hộp"), tr`Cận cảnh hai bàn tay mở một chiếc hộp trên bàn gỗ, nhấc sản phẩm trong ${PRODUCT} ra và đặt đứng giữa khung hình. Ánh sáng cửa sổ dịu. Máy quay nhìn từ trên xuống. Âm thanh: tiếng mở hộp giấy.`],
  [tr("Cận cảnh sang"), tr`Sản phẩm trong ${PRODUCT} đứng trên mặt đá sáng màu, dải sáng lướt chậm qua thân sản phẩm. Máy quay xoay quanh sản phẩm. Phong cách quảng cáo sang trọng. Âm thanh: không gian yên, một tiếng ngân nhẹ.`],
  [tr("Dùng hằng ngày"), tr`Người mẫu trong ${MODEL} dùng sản phẩm trong ${PRODUCT} trong căn nhà ấm cúng buổi sáng, cử chỉ tự nhiên, quay kiểu điện thoại cầm tay. Âm thanh: tiếng sinh hoạt nhẹ trong nhà.`],
];

/** Chọn mô hình. Chỉ hiện khi có nhiều hơn một, hoặc khi mô hình duy nhất không phải bản thường. */
export function modelPicker(models, now, price, set) {
  if (models.length < 2 && now.id === "main") return "";
  return el("div", { className: "field" }, el("span", { className: "label" }, tr("Mô hình")), choices(tr("Mô hình"), models.map((m) => [m.id, tr`${m.name}, ${price(m.price_per_second)}/giây`]), now.id, set),
    el("p", { className: "hint" }, now.files ? tr("Thêm được ảnh người mẫu, ảnh sản phẩm và chọn được có tiếng hay không.") : tr("Giá tiết kiệm, thường chờ vài phút. Chỉ tạo từ mô tả, tiếng do máy tự chọn.")));
}

export function bulkPage({ main, home, refresh, isOpen, done }) {
  let form = { model: [], products: [], text: "", perLine: false, together: false, pair: false, lead: null, engine: "main", ratio: "9:16", duration: 5, audio: true, subs: false, subText: null };
  let loaded = false;
  /** Đọc nháp của tài khoản đang đăng nhập. Chỉ gọi được khi đã biết là ai, nên không đọc ngay lúc tải trang. */
  const load = () => { if (!loaded) { loaded = true; form = { ...form, ...draft(KEY, home().user) }; } };
  const keep = () => { try { localStorage.setItem(`${KEY}-${home().user.id}`, JSON.stringify(form)); } catch { /* chỉ mất bản nháp */ } };
  const money = (v) => tokens(v, home().token_vnd);  // giá và số dư, hiện bằng token
  const engine = () => home().models.find((m) => m.id === form.engine) || home().models[0];
  /** Ảnh dùng được với mô hình đang chọn. */
  const pics = () => engine().files ? form : { model: [], products: [] };
  const off = new Set();
  let ui = null, sending = false;

  /** Kịch bản viết lúc trang ở ngôn ngữ khác vẫn hiểu được. */
  const marks = (text) => text.replace(/\{(người mẫu|model|模特)\}/gi, MODEL).replace(/\{(sản phẩm|product|产品)\}/gi, PRODUCT);
  const scripts = () => marks(form.text).split(form.perLine ? /\n/ : /\n\s*\n/).map((t) => t.trim()).filter(Boolean);
  const autoLead = () => pics().model.length && pics().products.length ? tr`Người mẫu trong ${MODEL} cầm và giới thiệu sản phẩm trong ${PRODUCT}. Giữ đúng hình dáng, màu sắc và nhãn của sản phẩm.`
    : pics().products.length ? tr`Quay sản phẩm trong ${PRODUCT}. Giữ đúng hình dáng, màu sắc và nhãn của sản phẩm.` : pics().model.length ? tr`Nhân vật chính là người mẫu trong ${MODEL}.` : "";
  /** Ghép ảnh với kịch bản thành từng video. Mọi chữ được thêm vào đều hiện trong bản xem trước. */
  function plan() {
    const { model, products } = pics(), groups = !products.length ? [[]] : form.together ? [products] : products.map((p) => [p]), texts = scripts();
    if (!texts.length) return [];
    const pairs = form.pair ? Array.from({ length: Math.max(groups.length, texts.length) }, (_, i) => [groups[i % groups.length], texts[i % texts.length]]) : groups.flatMap((g) => texts.map((t) => [g, t]));
    const tag = (from, n) => Array.from({ length: n }, (_, i) => `@Image ${from + i + 1}`).join(", ");
    return pairs.map(([group, text], i) => {
      const named = (text.includes(MODEL) || text.includes(PRODUCT)), people = named && !text.includes(MODEL) ? [] : model, files = [...people, ...group], lead = files.length && !named && !/@Image/i.test(text) ? marks(form.lead ?? autoLead()) : "";
      const prompt = [lead, text].filter(Boolean).join(" ").replaceAll(MODEL, tag(0, people.length)).replaceAll(PRODUCT, tag(people.length, group.length));
      let full = prompt, clash = "";
      try { full = withSubtitles(prompt, form); } catch (e) { clash = e.message; }
      const lost = (!model.length && text.includes(MODEL)) || (!group.length && text.includes(PRODUCT));
      return { key: `${i}|${group.map((f) => f.name)}|${text}`, files, text: prompt, prompt: full, lost, clash };
    });
  }
  const chosen = () => plan().filter((v) => !off.has(v.key));

  async function add(kind, files) {
    const limit = kind === "model" ? 3 : 20;
    for (const f of files) {
      if (form[kind].length >= limit) { toast(tr`Tối đa ${limit} ảnh ở ô này.`, true); break; }
      if (!/^image\/(png|jpeg)$/.test(f.type)) { toast(tr`${f.name}: chỉ nhận ảnh JPG hoặc PNG.`, true); continue; }
      toast(tr`Đang tải lên ${f.name}…`);
      try { form[kind].push({ name: (await api("/api/my/uploads", { method: "POST", body: f })).name, label: f.name }); } catch (e) { toast(`${f.name}: ${e.message}`, true); }
    }
    if (form.lead === "") form.lead = null;  // đổi ảnh thì gợi ý lại câu dẫn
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
      button(icon("close"), () => { form[kind] = form[kind].filter((x) => x !== f); keep(); draw(); }, "icon-button", { "aria-label": tr`Bỏ ${f.label}` })))) : null);
  }

  function draw() {
    const box = (checked, text, set) => { const i = el("input", { type: "checkbox", checked, onchange: () => { set(i.checked); keep(); draw(); } }); return el("label", { className: "check" }, i, el("span", {}, text)); };
    if (!engine().files) ui.pictures.replaceChildren(el("h2", {}, tr("1. Ảnh")), el("p", { className: "notice" }, tr("Mô hình đang chọn chỉ tạo từ mô tả. Muốn dùng ảnh người mẫu hay ảnh sản phẩm, hãy đổi mô hình ở mục 3.")));
    else ui.pictures.replaceChildren(el("h2", {}, tr("1. Ảnh")), el("div", { className: "two-drops" }, images("model", tr("Ảnh người mẫu"), tr("Dùng chung cho cả loạt, không bắt buộc")), images("products", tr("Ảnh sản phẩm"), tr("Chọn nhiều ảnh cùng lúc"))),
      form.products.length > 1 ? choices(tr("Ảnh sản phẩm là"), [[false, tr("Mỗi ảnh một sản phẩm")], [true, tr("Các góc của cùng một sản phẩm")]], form.together, (v) => { form.together = v; keep(); draw(); }) : "");
    const lead = el("textarea", { rows: 2, maxLength: 500, value: form.lead ?? autoLead() });
    lead.oninput = () => { form.lead = lead.value; keep(); preview(); };
    ui.extra.replaceChildren(pics().model.length || pics().products.length ? field(tr("Câu dẫn ghép vào đầu kịch bản chưa nhắc tới ảnh"), lead, tr`${MODEL} và ${PRODUCT} tự đổi thành đúng ảnh của từng video.`) : "",
      pics().products.length > 1 && !form.together ? el("div", { className: "field" }, el("span", { className: "label" }, tr("Cách ghép")), choices(tr("Cách ghép"), [[false, tr("Mỗi sản phẩm làm đủ mọi kịch bản")], [true, tr("Ghép lần lượt từng cặp")]], form.pair, (v) => { form.pair = v; keep(); draw(); })) : "");
    ui.look.replaceChildren(el("h2", {}, tr("3. Khung hình và độ dài")), modelPicker(home().models, engine(), money, (v) => { form.engine = v; keep(); draw(); }), choices(tr("Khung hình"), [["9:16", tr("Dọc 9:16")], ["16:9", tr("Ngang 16:9")], ["1:1", tr("Vuông 1:1")]], form.ratio, (v) => { form.ratio = v; keep(); draw(); }),
      choices(tr("Độ dài"), [4, 5, 8, 10, 15, 20, 30].map((n) => [n, tr`${n} giây`]), form.duration, (v) => { form.duration = Number(v); keep(); draw(); }), engine().sound_choice ? box(form.audio, tr("Có tiếng (giá như nhau)"), (v) => { form.audio = v; }) : "", subtitleField(form, () => { keep(); preview(); }));
    preview();
  }

  function preview() {
    const all = plan(), list = chosen(), h = home(), each = engine().price_per_second * form.duration, total = each * list.length, room = h.max_bulk - h.active, short = total > h.balance;
    ui.list.replaceChildren(el("div", { className: "between" }, el("h2", {}, all.length ? tr`Sẽ tạo ${list.length} video` : tr("Xem trước")), list.length < all.length ? button(tr("Lấy lại video đã bỏ"), () => { off.clear(); preview(); }, "text") : ""),
      all.length ? el("ol", { className: "plan" }, list.slice(0, 60).map((v, i) => el("li", {}, el("b", { className: "num" }, i + 1), v.files.length ? el("div", { className: "mini" }, v.files.slice(0, 3).map((f) => el("img", { src: `/media/uploads/${f.name}`, alt: f.label }))) : "",
        el("div", {}, el("p", {}, v.text), v.lost ? el("p", { className: "error" }, tr("Kịch bản này nhắc tới ảnh nhưng bạn chưa thêm ảnh đó.")) : ""), button(icon("close"), () => { off.add(v.key); preview(); }, "icon-button", { "aria-label": tr`Bỏ video ${i + 1}` }))))
        : el("div", { className: "empty" }, el("b", {}, tr("Chưa có kịch bản")), el("p", {}, tr("Dán kịch bản vào ô bên cạnh. Từng video sẽ hiện ở đây để bạn xem trước khi tạo."))));
    const stop = srv(h.problem) || (h.user.status !== "active" ? tr("Tài khoản đang bị tạm dừng tạo video. Hãy liên hệ quản trị viên.") : list.length > room ? tr`Lúc này bạn thêm được tối đa ${Math.max(0, room)} video. Bỏ bớt, hoặc chờ video đang chạy xong.`
      : list.some((v) => v.lost) ? tr("Có kịch bản nhắc tới ảnh chưa thêm. Hãy thêm ảnh hoặc sửa kịch bản.") : list.some((v) => v.clash) ? list.find((v) => v.clash).clash : list.some((v) => v.prompt.length > h.max_prompt_chars) ? tr`Có mô tả dài quá ${count(h.max_prompt_chars)} ký tự.` : "");
    ui.foot.replaceChildren(...[stop ? el("p", { className: "notice" }, stop) : short ? el("p", { className: "notice" }, tr`Ví còn ${money(h.balance)}, thiếu ${money(total - h.balance)}.`) : null,
      short && !stop ? el("a", { className: "primary big", href: "#vi" }, tr("Nạp tiền")) : el("button", { type: "button", className: "primary big", disabled: !list.length || !!stop || sending, onclick: submit }, list.length ? tr`Tạo ${list.length} video, ${money(total)}` : tr("Tạo hàng loạt")),
      el("p", { className: "hint" }, list.length ? tr`${list.length} video × ${form.duration} giây × ${money(engine().price_per_second)}, ${form.subs ? tr("có") : tr("không")} phụ đề. ` : "", el("span", { className: "safe" }, tr("Video hỏng không mất token, token tự về ví.")))].filter(Boolean));
  }

  function submit() {
    const list = chosen(), h = home(), kind = engine(), total = kind.price_per_second * form.duration * list.length, pictures = list.some((v) => v.files.length), id = crypto.randomUUID();
    const right = el("input", { type: "checkbox", onchange: () => { go.disabled = !right.checked; } }), problem = el("p", { className: "error", role: "alert", hidden: true });
    const row = (a, b) => el("div", { className: "between" }, el("span", {}, a), el("b", { className: "num" }, b));
    const go = button(tr`Tạo ${list.length} video, ${money(total)}`, async () => {
      go.disabled = sending = true;
      try {
        // Cùng mã cho mọi lần bấm trong hộp này, nên mất mạng rồi bấm lại cũng không tạo trùng.
        await api("/api/my/bulk", { json: { request_id: id, items: list.map((v) => ({ prompt: v.prompt, images: v.files.map((f) => f.name) })), ratio: form.ratio, duration: form.duration, audio: form.audio, model: kind.id, confirmed_vnd: total, has_rights: right.checked } });
        box.close();
        toast(tr`Đã nhận ${list.length} video.`);
        done();
      } catch (e) { problem.textContent = e.message; problem.hidden = false; go.disabled = pictures && !right.checked; await refresh(); }
      sending = false;
      if (isOpen()) preview();
    }, "primary", { disabled: pictures });
    const box = openDialog(tr`Tạo ${list.length} video này?`, el("div", { className: "total" }, row(tr("Mỗi video"), tr`${form.duration} giây, ${money(kind.price_per_second * form.duration)}`), row(tr("Tổng cộng"), money(total)), row(tr("Còn lại trong ví"), money(h.balance - total))),
      pictures ? el("label", { className: "check" }, right, el("span", {}, tr("Tôi có quyền dùng các ảnh này. Người trong ảnh từ 18 tuổi và đồng ý xuất hiện trong video quảng cáo."))) : null,
      el("p", { className: "notice good" }, tr("Video nào hỏng thì token của video đó tự về ví. Video chưa bắt đầu thì huỷ được.")),
      el("p", { className: "hint" }, tr`Hệ thống tạo ${h.parallel > 1 ? tr`tối đa ${h.parallel} video cùng lúc` : tr("lần lượt từng video")}. Bạn tắt trang vẫn chạy tiếp. Nên thử 1 video trước khi chạy cả loạt.`), problem,
      el("div", { className: "actions end" }, button(tr("Thôi"), () => box.close()), go));
  }

  return {
    /** Điền sẵn từ nơi khác, ví dụ Tạo biến thể. Không tạo gì. */
    fill(change) { load(); Object.assign(form, change); off.clear(); keep(); },
    async open() {
      load();
      const text = el("textarea", { id: "scripts", rows: 9, value: form.text, placeholder: tr("Dán các kịch bản vào đây, cách nhau một dòng trống.\n\nCô gái cầm chai sữa rửa mặt, mỉm cười…\n\nCận cảnh bọt mịn trên tay…") });
      text.oninput = () => { form.text = text.value; keep(); preview(); };
      const put = (t) => { form.text = text.value = [form.text.trim(), t].filter(Boolean).join(form.perLine ? "\n" : "\n\n"); keep(); preview(); };
      const file = el("input", { type: "file", accept: ".txt,text/plain", hidden: true, onchange: async () => { const f = file.files[0]; file.value = ""; if (f) put((await f.text()).replace(/^\uFEFF/, "").replace(/\r/g, "").trim()); } });
      const lines = el("input", { type: "checkbox", checked: form.perLine, onchange: () => { form.perLine = lines.checked; keep(); preview(); } });
      ui = { pictures: el("section", { className: "form" }), extra: el("div", { className: "form" }), look: el("section", { className: "form" }), list: el("section", { className: "stack tight" }), foot: el("div", { className: "submit" }) };
      main.append(el("header", { className: "hello" }, el("h1", {}, tr("Tạo hàng loạt")), el("p", { className: "hint" }, tr("Dành cho người bán hàng và làm tiếp thị liên kết."))),
        el("div", { className: "composer" }, ui.pictures, el("section", { className: "form" }, el("h2", {}, el("label", { htmlFor: "scripts" }, tr("2. Kịch bản"))), text,
          el("div", { className: "tools" }, button(tr("Lấy từ file .txt"), () => file.click(), "text"), button(tr("Xoá hết"), () => { form.text = text.value = ""; keep(); preview(); }, "text"), file),
          el("label", { className: "check" }, lines, el("span", {}, tr("Mỗi dòng là một kịch bản"))),
          el("div", { className: "field" }, el("span", { className: "label" }, tr("Thêm kịch bản có sẵn")), el("div", { className: "choices small" }, SCRIPTS.map(([name, t]) => button(name, () => put(t), "")))), ui.extra), ui.look, ui.foot),
        el("div", { className: "stage-col" }, ui.list));
      draw();
    },
    update() { if (!sending) preview(); },
  };
}
