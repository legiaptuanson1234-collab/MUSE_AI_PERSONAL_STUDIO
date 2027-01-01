// Hướng dẫn mô phỏng: một màn hình giả tự gõ, tự bấm theo từng bước. Không gọi máy chủ, không tạo video, không trừ tiền.
import { tr } from "./lang.js";
import { button, el } from "./ui.js";

const PROMPT = tr("Cận cảnh bát phở bò nóng, khói bốc lên, máy quay tiến gần. Âm thanh: tiếng nước dùng sôi nhẹ.");
const node = (id, className, ...children) => el("div", { className, "data-id": id }, ...children);

/** Mỗi kịch bản: màn hình giả, và các bước [lời giải thích, phần tử cần bấm, việc xảy ra sau khi bấm]. */
const TOURS = {
  [tr("Tạo video đầu tiên")]: {
    screen: () => [
      el("div", { className: "sim-left" }, node("prompt", "sim-input", el("span", { className: "sim-ghost" }, tr("Mô tả video…"))),
        el("div", { className: "sim-row" }, node("doc", "sim-chip", tr("Dọc 9:16")), node("ngang", "sim-chip on", tr("Ngang 16:9")), node("vuong", "sim-chip", tr("Vuông 1:1"))),
        node("slider", "sim-slider", el("i"), el("span", {}, tr("10 giây"))), node("go", "sim-button", tr("Tạo video"))),
      node("list", "sim-right", el("span", { className: "sim-ghost" }, tr("Danh sách video"))),
      node("dialog", "sim-dialog", el("b", {}, tr("Tạo video này?")), el("span", {}, tr("Giá hiện ở đây")), node("yes", "sim-button", tr("Tạo video")))],
    steps: [
      [tr("Bấm vào ô mô tả và viết điều bạn muốn thấy. Tả cả âm thanh nếu cần."), "prompt", (s) => s.type("prompt", PROMPT)],
      [tr("Chọn Dọc 9:16 cho TikTok, Reels. Chọn Ngang 16:9 cho YouTube."), "doc", (s) => { s.on("ngang", false); s.on("doc", true); }],
      [tr("Kéo độ dài. Nên thử 4 giây trước cho rẻ, ưng rồi mới làm dài."), "slider", (s) => { s.get("slider").classList.add("short"); s.get("slider").lastChild.textContent = tr("4 giây"); }],
      [tr("Bấm Tạo video. Chưa trừ token ngay đâu."), "go", (s) => s.get("dialog").classList.add("show")],
      [tr("Xem giá rồi bấm đồng ý. Lúc này token mới được giữ."), "yes", (s) => { s.get("dialog").classList.remove("show"); s.job(tr("Đang chờ"), "wait"); }],
      [tr("Video vào danh sách, có mã riêng. Bạn tắt trang cũng không sao."), "list", (s) => s.job(tr("Đang tạo"), "run")],
      [tr("Xong rồi! Xem thử, rồi bấm Tải về máy."), "list", (s) => s.job(tr("Xong"), "ok")],
    ],
  },
  [tr("Nạp tiền vào ví")]: {
    screen: () => [
      el("div", { className: "sim-left" }, el("span", { className: "sim-ghost" }, tr("Số dư")), node("money", "sim-money", tr("0 token")),
        el("div", { className: "sim-row" }, node("a20", "sim-chip", "20.000₫"), node("a50", "sim-chip", "50.000₫"), node("a100", "sim-chip", "100.000₫")), node("get", "sim-button", tr("Tạo mã QR chuyển tiền"))),
      node("list", "sim-right", el("span", { className: "sim-ghost" }, tr("Mã QR sẽ hiện ở đây")))],
    steps: [
      [tr("Vào trang Ví tiền, chọn số tiền muốn nạp."), "a50", (s) => s.on("a50", true)],
      [tr("Bấm Tạo mã QR chuyển tiền. Mã chỉ có hạn vài phút."), "get", (s) => s.get("list").replaceChildren(el("b", {}, tr("Chuyển 50.000₫")), node("code", "sim-chip on", tr("Nội dung: NAPABC123")))],
      [tr("Mở ứng dụng ngân hàng, quét mã QR. Số tiền và nội dung đã điền sẵn, đừng sửa. Xong thì bấm Tôi đã chuyển tiền."), "code", () => {}, tr("Mở ứng dụng ngân hàng, quét mã QR. Số tiền và nội dung đã điền sẵn, đừng sửa.")],
      [tr("Quản trị viên thấy tiền về thì bấm xác nhận. Số dư của bạn tăng lên."), "money", (s) => { s.get("money").textContent = tr("1.000 token"); }, tr("Tiền về là token tự vào ví. Bạn không cần bấm gì thêm.")],
    ],
  },
};

/** auto: tiền về tự vào ví, nên hai bước cuối của phần nạp tiền đọc khác đi. */
export function simulation(auto = false) {
  const stage = el("div", { className: "sim", "aria-hidden": "true" }), cursor = el("i", { className: "sim-cursor" });
  const caption = el("p", { className: "sim-caption", role: "status" }), counter = el("span", { className: "hint num" }), tabs = el("div", { className: "choices small", role: "group", "aria-label": tr("Chọn hướng dẫn") });
  const calm = matchMedia("(prefers-reduced-motion: reduce)").matches;
  let tour = Object.keys(TOURS)[0], at = -1, run = 0, playing = false;
  const play = button(tr("Xem mô phỏng"), () => { if (playing) stop(); else start(); }, "primary");
  const back = button(tr("Lùi"), () => { stop(); show(at - 1); }), next = button(tr("Bước tiếp"), () => { stop(); show(at + 1); });
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  const get = (id) => stage.querySelector(`[data-id=${id}]`);

  const tools = (token, fast) => ({
    get, on: (id, yes) => get(id).classList.toggle("on", yes),
    async type(id, text) {
      if (fast || calm) { get(id).textContent = text; return; }
      for (let i = 1; i <= text.length && token === run; i += 2) { get(id).textContent = text.slice(0, i); await sleep(28); }
      if (token === run) get(id).textContent = text;
    },
    job(text, kind) { get("list").replaceChildren(el("div", { className: "sim-job" }, el("span", { className: `sim-pic ${kind}` }), el("div", {}, el("b", {}, text), el("span", { className: "sim-ghost" }, tr("Mã 7F3A91C2")), kind === "ok" ? el("span", { className: "sim-button" }, tr("Tải về máy")) : null))); },
  });
  function reset() { stage.replaceChildren(...TOURS[tour].screen(), cursor); }
  function point(id) {
    const box = get(id).getBoundingClientRect(), home = stage.getBoundingClientRect();
    cursor.style.left = `${box.left - home.left + box.width / 2}px`;
    cursor.style.top = `${box.top - home.top + box.height / 2}px`;
  }
  function label() {
    const n = TOURS[tour].steps.length;
    counter.textContent = at < 0 ? tr`${n} bước` : `${at + 1} / ${n}`;
    back.disabled = at <= 0;
    next.disabled = at >= n - 1;
    play.textContent = playing ? tr("Dừng") : at >= n - 1 ? tr("Xem lại") : at < 0 ? tr("Xem mô phỏng") : tr("Phát tiếp");
  }
  /** Tới thẳng một bước: dựng lại màn hình rồi làm nhanh các bước trước đó. */
  async function show(to) {
    const token = ++run, { steps } = TOURS[tour];
    if (to < 0) return;
    if (to !== at + 1 || at < 0) { reset(); for (let i = 0; i < to; i++) await steps[i][2](tools(token, true)); }
    at = to;
    const [text, target, act, whenAuto] = steps[to];
    caption.textContent = auto && whenAuto || text;
    label();
    point(target);
    if (!calm) await sleep(850);
    if (token !== run || !stage.isConnected) return;
    cursor.classList.add("press");
    await act(tools(token, false));
    await sleep(calm ? 0 : 200);
    cursor.classList.remove("press");
    return token === run;
  }
  async function start() {
    if (at >= TOURS[tour].steps.length - 1) at = -1;
    playing = true;
    while (playing && at < TOURS[tour].steps.length - 1) {
      if (!await show(at + 1)) break;
      const token = run;
      await sleep(calm ? 3500 : 1900);
      if (token !== run || !stage.isConnected) return;
    }
    playing = false;
    label();
  }
  function stop() { playing = false; run++; label(); }
  function pick(name) {
    stop();
    tour = name;
    at = -1;
    reset();
    caption.textContent = tr("Màn hình mẫu tự chạy từng bước. Không tạo video thật và không trừ token.");
    tabs.replaceChildren(...Object.keys(TOURS).map((t) => button(t, () => pick(t), "", { "aria-pressed": String(t === tour) })));
    label();
  }
  pick(tour);
  return el("div", { className: "stack tight" }, el("div", { className: "between" }, el("h2", {}, tr("Hướng dẫn mô phỏng")), counter), tabs, stage, caption, el("div", { className: "actions" }, play, back, next));
}
