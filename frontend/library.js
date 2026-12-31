// Thư viện và Lịch sử: cùng một nguồn dữ liệu, tìm và lọc ở máy chủ.
import { alertSwitch, api, attempt, button, choices, clock, confirmBox, copy, el, empty, head, icon, jobLine, joinBox, lazyVideo, MODE, providerName, reason, removeJobs, select, state, STATUS, statusTag, toast, when } from "./ui.js";
import { retry } from "./queue.js";
import { costLine, soundTag } from "./argolink.js";

const VIEW = "studio-library-view";
const PAGE = 24;

function listing(gallery) {
  const filter = { q: "", provider: "", mode: "", status: gallery ? "completed" : "", from: "", to: "", sort: "newest", deleted: false };
  let view = "grid";
  if (gallery) try { view = localStorage.getItem(VIEW) === "list" ? "list" : "grid"; } catch { /* dùng mặc định */ }
  let box, bar, note, items = [], total = 0, request = 0;
  const picked = new Set();

  async function open(main) {
    picked.clear();
    box = el("div");
    bar = el("div", { className: "selection", hidden: true });
    note = el("p", { className: "hint", role: "status" });
    main.append(el("div", {}, gallery ? head("Thư viện", null, button("Ghép video", join), choices("Kiểu xem", [["grid", "Lưới"], ["list", "Danh sách"]], view, setView)) : head("Lịch sử", "Mọi tác vụ, kể cả thất bại và đã huỷ.")), tools(), gallery ? alertSwitch() || "" : "", note, bar, box);
    await load();
  }
  async function join() {
    const data = await attempt(() => api("/api/library?status=completed&limit=100"));
    if (data) joinBox(data.items.filter((j) => j.video_url && !j.is_demo && !j.user_name), "/api/library/join", 10, 180);
  }
  const update = async (changed) => { if (changed && !playing()) await load(items.length); };
  const playing = () => [...box.querySelectorAll("video")].some((v) => !v.paused);

  function setView(v) {
    view = v;
    try { localStorage.setItem(VIEW, v); } catch { /* chỉ mất lựa chọn */ }
    for (const b of document.querySelectorAll(".page-head .choices button")) b.setAttribute("aria-pressed", String((b.textContent === "Lưới") === (v === "grid")));
    draw();
  }

  function tools() {
    const set = (k) => (v) => { filter[k] = v; load(); };
    let wait;
    const q = el("input", { type: "search", value: filter.q, placeholder: "Tìm theo mã hoặc prompt", "aria-label": "Tìm trong prompt", oninput: () => { clearTimeout(wait); wait = setTimeout(() => set("q")(q.value), 250); } });
    const date = (k, label) => { const d = el("input", { type: "date", value: filter[k], "aria-label": label, title: label, onchange: () => set(k)(d.value) }); return d; };
    const trash = gallery ? el("input", { type: "checkbox", checked: filter.deleted, onchange: () => { filter.deleted = trash.checked; picked.clear(); load(); } }) : null;
    return el("div", { className: "filters" }, q,
      select([["", "Mọi nhà cung cấp"], ...state.config.providers.filter((p) => !p.is_demo && (p.kind !== "cloud" || ["argolink", "apimax"].includes(p.id))).map((p) => [p.id, p.name])], filter.provider, set("provider"), { "aria-label": "Nhà cung cấp" }),
      select([["", "Mọi chế độ"], ...Object.entries(MODE)], filter.mode, set("mode"), { "aria-label": "Chế độ" }),
      select([["", "Mọi trạng thái"], ...Object.entries(STATUS)], filter.status, set("status"), { "aria-label": "Trạng thái" }),
      date("from", "Từ ngày"), date("to", "Đến ngày"),
      select([["newest", "Mới nhất"], ["oldest", "Cũ nhất"]], filter.sort, set("sort"), { "aria-label": "Sắp xếp" }),
      trash ? el("label", { className: "check" }, trash, el("span", {}, "Thùng rác")) : null);
  }

  /** more = 0: tải lại từ đầu. "append": tải thêm. Số khác: giữ nguyên số mục đang hiện. */
  async function load(more = 0) {
    const params = new URLSearchParams({ sort: filter.sort, limit: Math.min(200, Math.max(PAGE, Number(more) || 0)), offset: more === "append" ? items.length : 0 });
    for (const k of ["q", "provider", "mode"]) if (filter[k]) params.set(k, filter[k]);
    if (filter.deleted) params.set("deleted", "true"); else if (filter.status) params.set("status", filter.status);
    if (filter.from) params.set("since", new Date(`${filter.from}T00:00:00`) / 1000);
    if (filter.to) { const d = new Date(`${filter.to}T00:00:00`); d.setDate(d.getDate() + 1); params.set("until", d / 1000); }
    const mine = ++request;
    const data = await attempt(() => api(`/api/library?${params}`));
    if (!data || mine !== request) return;
    items = more === "append" ? [...items, ...data.items] : data.items;
    total = data.total;
    for (const id of picked) if (!items.some((j) => j.id === id)) picked.delete(id);
    draw();
  }
  const filtered = () => filter.q || filter.provider || filter.mode || filter.from || filter.to || (filter.status && !(gallery && filter.status === "completed"));

  function draw() {
    note.textContent = filter.deleted ? `${total} video trong thùng rác. File vẫn còn trên máy cho tới khi bạn xoá hẳn.` : total ? `${total} ${gallery ? "video" : "tác vụ"}` : "";
    drawBar();
    if (!items.length) {
      box.replaceChildren(filter.deleted ? empty("Thùng rác trống", "") : filtered() ? empty("Không có kết quả", "Thử bỏ bớt điều kiện lọc.")
        : empty(gallery ? "Chưa có video nào" : "Chưa có tác vụ nào", "Video bạn tạo sẽ nằm ở đây.", el("a", { className: "primary", href: "#create" }, "Tạo video")));
      return;
    }
    const more = items.length < total ? el("div", { className: "more-row" }, button(`Xem thêm ${Math.min(PAGE, total - items.length)}`, () => load("append"))) : "";
    box.replaceChildren(gallery && view === "grid" ? el("div", { className: "library" }, items.map(card)) : table(), more);
  }
  const tick = (j) => {
    const active = j.status === "waiting" || j.status === "processing";
    const box = el("input", { type: "checkbox", checked: picked.has(j.id), disabled: active, "aria-label": `Chọn: ${j.prompt.slice(0, 60)}`, title: active ? "Tác vụ chưa xong thì chưa xoá được" : "Chọn", onchange: () => { if (box.checked) picked.add(j.id); else picked.delete(j.id); drawBar(); } });
    return box;
  };
  const chosen = () => items.filter((j) => picked.has(j.id));
  function drawBar() {
    bar.hidden = !picked.size;
    const act = (path, done) => async () => {
      const result = await attempt(() => api(path, { json: { ids: [...picked] } }));
      if (result) toast(result.skipped.length ? `${result.skipped.length} mục chưa làm được: ${result.skipped[0].reason}` : `${done} ${result.done.length} mục.`, result.skipped.length > 0);
      picked.clear();
      load();
    };
    bar.replaceChildren(el("b", {}, `Đã chọn ${picked.size}`), ...(filter.deleted ? [button("Khôi phục", act("/api/library/restore", "Đã khôi phục")),
      button("Xoá hẳn", async () => { if (await confirmBox("Xoá hẳn khỏi máy?", `${picked.size} file MP4 sẽ bị xoá và không khôi phục được.`, "Xoá hẳn", true)) await act("/api/library/purge", "Đã xoá hẳn")(); }, "danger")]
      : [button("Xoá", () => removeJobs(chosen(), () => { picked.clear(); load(); }), "danger")]), button("Bỏ chọn", () => { picked.clear(); draw(); }));
  }

  function card(j) {
    let media = el("div", { className: "no-video" }, statusTag(j.status));
    if (j.video_url) {
      const v = lazyVideo(j);
      const play = button(icon("play"), () => { if (v.paused) v.play(); else v.pause(); }, "play", { "aria-label": "Phát" });
      v.onplay = v.onpause = () => { play.replaceChildren(icon(v.paused ? "play" : "pause")); play.setAttribute("aria-label", v.paused ? "Phát" : "Tạm dừng"); };
      media = el("div", { className: "media" }, el("a", { href: `#video/${j.id}`, tabIndex: -1, "aria-hidden": "true" }, v), play);
    }
    const m = j.metadata;
    return el("article", { className: "card" }, el("div", { className: "card-media" }, media, el("label", { className: "tick" }, tick(j))),
      el("a", { className: "link two", href: `#video/${j.id}` }, j.prompt), el("p", { className: "hint" }, jobLine(j)),
      el("p", { className: "hint" }, [`mã ${j.code}`, j.user_name ? `khách ${j.user_name}` : null, when(j.created_at), m.render_seconds ? `tạo trong ${clock(m.render_seconds)}` : null, soundTag(j), costLine(j)].filter(Boolean).join(" · ")),
      el("div", { className: "tools" }, j.video_url ? el("a", { className: "text", href: `${j.video_url}?download=true` }, "Tải MP4") : null, button("Chép prompt", () => copy(j.prompt), "text")));
  }
  function table() {
    return el("div", { className: "table-wrap" }, el("table", { className: "jobs" }, el("thead", {}, el("tr", {}, ["", "Trạng thái", "Prompt", "Cấu hình", "Thời gian tạo", "Ngày", ""].map((t) => el("th", {}, t)))),
      el("tbody", {}, items.map((j) => el("tr", {}, el("td", {}, tick(j)), el("td", {}, statusTag(j.status)),
        el("td", { className: "wide" }, el("a", { className: "link two", href: `#video/${j.id}` }, j.prompt), el("p", { className: "hint" }, `Mã ${j.code}${j.user_name ? `, khách ${j.user_name}` : ""}`), j.status === "failed" ? reason(j) : null),
        el("td", {}, `${providerName(j.provider)}, ${j.duration} giây`, el("p", { className: "hint" }, [j.metadata.model || MODE[j.mode], costLine(j)].filter(Boolean).join(", "))),
        el("td", { className: "nowrap" }, j.metadata.render_seconds ? clock(j.metadata.render_seconds) : "–"), el("td", { className: "nowrap" }, when(j.created_at)),
        el("td", {}, el("div", { className: "tools" }, j.video_url ? el("a", { className: "text", href: `${j.video_url}?download=true` }, "Tải MP4") : null, button("Chép prompt", () => copy(j.prompt), "text"),
          j.status === "failed" || j.status === "cancelled" ? button("Chạy lại", () => retry(j), "text") : null)))))));
  }
  return { open, update };
}
export const gallery = listing(true);
export const history = listing(false);
