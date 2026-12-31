// Thống kê: video của khách và của chủ, tách riêng. Mọi số lấy từ database.
import { api, attempt, button, choices, clock, count, el, empty, head, isActive, progress, providerName, state, statusTag, when } from "./ui.js";

const SIDES = [["customers", "Khách"], ["mine", "Của tôi"]];
const STATES = [["completed", "Xong"], ["failed", "Lỗi"], ["cancelled", "Đã huỷ"], ["active", "Đang chạy"]];
const PERIODS = [["1", "Hôm nay"], ["7", "7 ngày"], ["30", "30 ngày"], ["90", "90 ngày"]];
const LISTS = [["", "Tất cả"], ["completed", "Xong"], ["failed", "Lỗi"], ["cancelled", "Đã huỷ"]];
const PAGE = 20;
const dong = (v) => `${Math.round(v).toLocaleString("vi-VN")}₫`;
let who = "all", days = 7, status = "", filters, live, box, list, drawn = "", asked = 0;

export async function open(main) {
  filters = el("div", { className: "stats-filters" });
  live = el("section", { className: "panel" });
  box = el("div", { className: "stack" });
  list = el("section", { className: "panel" });
  drawn = "";
  main.append(head("Thống kê", "Theo dõi video của khách và của bạn."), el("div", { className: "stack" }, filters, live, box, list));
  drawFilters();
  drawLive();
  await load();
}
export async function update(changed) {
  drawLive();
  if (changed) await load();
}

const query = () => `days=${days}&who=${who}`;
function drawFilters() {
  const set = (change) => { change(); drawFilters(); drawLive(); attempt(load); };
  filters.replaceChildren(choices("Của ai", [["all", "Tất cả"], ...SIDES], who, (v) => set(() => { who = v; })),
    choices("Khoảng thời gian", PERIODS, days, (v) => set(() => { days = Number(v); })),
    el("a", { className: "ghost", href: `/api/statistics/table.csv?${query()}`, download: "" }, "Tải bảng Excel"));
}

async function load() {
  const turn = ++asked;
  box.classList.add("refreshing");
  try {
    const [s, videos] = await Promise.all([api(`/api/statistics?${query()}`), page(0)]);
    if (turn !== asked) return;  // đã bấm bộ lọc khác trong lúc chờ
    drawReport(s);
    drawList(videos.items, videos.total);
  } finally { if (turn === asked) box.classList.remove("refreshing"); }
}
const page = (offset) => api(`/api/statistics/videos?${query()}&limit=${PAGE}&offset=${offset}${status ? `&status=${status}` : ""}`);

/* --- Đang tạo --- */
const owner = (mine, name, id) => mine ? el("span", { className: "who" }, el("i", { className: "key fill-mine" }), "Của tôi")
  : el("span", { className: "who" }, el("i", { className: "key fill-customers" }), id ? el("a", { className: "link", href: `#customers/${id}` }, name || "Khách") : name || "Khách");
function drawLive() {
  const q = state.queue, order = [...q.running, ...q.pending];
  const jobs = q.jobs.filter((j) => isActive(j) && !j.is_demo && (who === "all" || (who === "mine") === j.mine)).sort((a, b) => order.indexOf(a.id) - order.indexOf(b.id));
  const now = JSON.stringify([who, q.paused, jobs.map((j) => [j.id, j.status, !!j.submitted_at])]);
  if (now !== drawn) {  // danh sách không đổi thì chỉ thay phần tiến trình, để liên kết đang chọn không mất focus
    drawn = now;
    live.replaceChildren(el("div", { className: "panel-head" }, el("h2", {}, jobs.length ? `Đang tạo (${jobs.length})` : "Đang tạo"), el("a", { className: "link", href: "#queue" }, "Mở hàng đợi")),
      q.paused ? el("p", { className: "notice" }, "Hàng đợi đang tạm dừng.") : "",
      jobs.length ? el("ul", { className: "live-jobs" }, jobs.map((j) => el("li", {}, owner(j.mine, j.user_name, j.user_id),
        el("div", {}, el("a", { className: "link clip", href: `#video/${j.id}` }, j.prompt), el("p", { className: "hint" }, `${j.code} · ${providerName(j.provider)} · ${j.duration} giây · đặt lúc ${when(j.created_at)}`)),
        el("div", { id: `live-${j.id}` })))) : el("p", { className: "hint" }, "Không có video nào đang tạo."));
  }
  for (const j of jobs) {
    const place = q.pending.indexOf(j.id);
    document.getElementById(`live-${j.id}`)?.replaceChildren(place < 0 ? progress(j) : el("p", { className: "hint" }, `Đang chờ, thứ ${place + 1} trong hàng · đã chờ ${clock(Date.now() / 1000 - j.created_at)}`));
  }
}

/* --- Số liệu --- */
const wait = (v) => v === null ? "Chưa có" : clock(v);
const percent = (v) => v === null ? "Chưa có" : `${v.toLocaleString("vi-VN")}%`;
const profit = (s) => el("span", { className: s.profit_vnd < 0 ? "loss" : "" }, dong(s.profit_vnd));

/** So với kỳ trước, tính tới cùng giờ. Kỳ trước trống thì nói thẳng, không bịa phần trăm. */
function versus(now, before, show) {
  if (before === null || now === null) return null;
  const ago = days === 1 ? "hôm qua" : "kỳ trước", gap = now - before;
  if (Math.abs(gap) < 0.05) return `Bằng ${ago}`;
  return `${gap > 0 ? "Tăng" : "Giảm"} ${show(Math.abs(gap))} so với ${ago}`;
}
const tile = (label, value, ...notes) => el("div", { className: "tile" }, el("dt", {}, label), el("dd", {}, value), notes.filter(Boolean).map((n) => el("p", { className: "hint" }, n)));

function drawReport(s) {
  const n = s.now, b = s.before;
  if (!n.total) {
    box.replaceChildren(empty("Chưa có video nào trong khoảng này", "Chọn khoảng thời gian dài hơn, hoặc đổi bộ lọc ở trên."));
    return;
  }
  const parts = [n.completed && `${count(n.completed)} xong`, n.failed && `${count(n.failed)} lỗi`, n.cancelled && `${count(n.cancelled)} huỷ`, n.active && `${count(n.active)} đang chạy`].filter(Boolean).join(", ");
  const than = (key, show) => b.total ? versus(n[key], b[key], show) : null;  // kỳ trước không có video thì không so
  const work = [tile("Số video", count(n.total), parts, than("total", count)),
    tile("Tỷ lệ thành công", percent(n.success_percent), "Không tính video đã huỷ", than("success_percent", (v) => `${v.toLocaleString("vi-VN", { maximumFractionDigits: 1 })} điểm`)),
    tile("Thời lượng đã tạo", clock(n.seconds), than("seconds", clock)),
    tile("Chờ trung bình", wait(n.wait_seconds), "Từ lúc bấm tạo tới lúc xong", than("wait_seconds", clock))];
  const cost = tile("Tiền gốc", dong(n.cost_vnd), who === "all" ? "Của khách và của bạn" : null, than("cost_vnd", dong));
  box.replaceChildren(...(who === "mine" ? [el("dl", { className: "tiles" }, work, cost)] : [el("dl", { className: "tiles four-wide" }, work),
    el("dl", { className: "tiles" }, tile("Khách đã tiêu", dong(n.revenue_vnd), than("revenue_vnd", dong)), cost, tile("Lãi từ khách", profit(n), "Khách đã tiêu trừ tiền gốc của khách"))]),
  n.unclear ? el("p", { className: "notice" }, `${count(n.unclear)} video chưa rõ nhà cung cấp có trừ tiền không, nên tiền gốc thật có thể cao hơn.`) : "",
  who === "all" ? compare(s.sides) : "",
  chart(s),
  el("div", { className: "stats-pair" },
    panel("Theo mô hình", table(["Mô hình", "Video", "Thành công", "Chờ trung bình", "Tiền gốc"], s.by_model.map((m) => [providerName(m.provider), count(m.total), percent(m.success_percent), wait(m.wait_seconds), dong(m.cost_vnd)]))),
    panel("Lỗi hay gặp", s.reasons.length ? table(["Lỗi", "Số lần", "Gần nhất"], s.reasons.map((r) => [[el("b", {}, r.title), el("p", { className: "hint" }, r.fix)],
      [count(r.count), who === "all" ? el("p", { className: "hint" }, `${r.customers} của khách`) : null], el("a", { className: "link", href: `#video/${r.last_id}` }, "Mở")])) : el("p", { className: "hint" }, "Không có video lỗi trong khoảng này."))),
  who === "mine" ? "" : panel("Theo khách", s.by_customer.length ? table(["Khách", "Video", "Lỗi", "Thời lượng", "Đã tiêu", "Tiền gốc", "Lãi", "Tạo gần nhất"], s.by_customer.map((c) => [
    el("a", { className: "link", href: `#customers/${c.user_id}` }, c.name), count(c.total), count(c.failed), clock(c.seconds), dong(c.revenue_vnd), dong(c.cost_vnd), profit(c), when(c.last_at)]))
    : el("p", { className: "hint" }, "Chưa có khách nào tạo video trong khoảng này.")),
  who === "mine" ? "" : el("p", { className: "hint" }, "Khách đã tiêu tính theo token đã trừ, gồm cả token tặng, không tính video đang chạy và video đã hoàn. Lãi theo tiền đã nhận thật xem ở Giá và nhận tiền."));
}
const panel = (title, ...body) => el("section", { className: "panel" }, el("h2", {}, title), body);
const table = (headings, rows) => el("div", { className: "table-wrap" }, el("table", {}, el("thead", {}, el("tr", {}, headings.map((h, i) => el("th", { className: i ? "num" : "" }, h)))),
  el("tbody", {}, rows.map((r) => el("tr", {}, r.map((c, i) => el("td", { className: i ? "num" : "" }, c)))))));

function compare(sides) {
  return panel("Khách và của tôi", table(["", "Video", "Xong", "Lỗi", "Thành công", "Thời lượng", "Chờ trung bình", "Tiền gốc"], SIDES.map(([k, name]) => [k, name, sides[k]]).map(([k, name, s]) => [
    el("span", { className: "who" }, el("i", { className: `key fill-${k}` }), name), count(s.total), count(s.completed), count(s.failed), percent(s.success_percent), clock(s.seconds), wait(s.wait_seconds), dong(s.cost_vnd)])));
}

function chart(s) {
  if (days === 1) return "";  // một ngày chỉ có một cột, các ô số ở trên đã đủ
  const series = who === "all" ? SIDES : STATES, known = new Map(s.daily.map((d) => [d.day, d])), last = new Date(`${s.today}T12:00:00`);
  const bars = Array.from({ length: days }, (_, i) => {
    const d = new Date(last);
    d.setDate(d.getDate() - (days - 1 - i));
    const key = `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
    return { label: `${d.getDate()}/${d.getMonth() + 1}`, total: 0, seconds: 0, cost_vnd: 0, failed: 0, ...Object.fromEntries(series.map(([k]) => [k, 0])), ...known.get(key) };
  });
  const top = Math.max(4, Math.ceil(Math.max(...bars.map((d) => d.total)) / 4) * 4), tip = el("div", { className: "chart-tip", hidden: true });
  const columns = bars.map((d, i) => {
    const stack = el("span", { className: "column-stack" }, series.filter(([k]) => d[k]).reverse().map(([k]) => {
      const part = el("i", { className: `fill-${k}` });
      part.style.flexGrow = d[k];
      return part;
    }));
    stack.style.height = `${(100 * d.total) / top}%`;
    const lines = [...series.map(([k, name]) => [k, `${name}: ${d[k]}`]), ...(who === "all" ? [[null, `Lỗi: ${d.failed}`]] : []), [null, `Thời lượng: ${clock(d.seconds)}`], [null, `Tiền gốc: ${dong(d.cost_vnd)}`]];
    const col = el("button", { type: "button", className: "column", "aria-label": `${d.label}: ${lines.map(([, t]) => t).join(", ")}` }, stack);
    col.onmouseenter = col.onfocus = () => {
      tip.replaceChildren(el("b", {}, d.label), ...lines.map(([k, text]) => el("span", {}, k ? el("i", { className: `key fill-${k}` }) : null, text)));
      tip.hidden = false;
      tip.style.left = `${(100 * (i + 0.5)) / days}%`;
      tip.classList.toggle("flip", i > days / 2);
    };
    col.onmouseleave = col.onblur = () => { tip.hidden = true; };
    return col;
  });
  const every = Math.ceil(days / 7);
  return el("section", { className: "panel" }, el("h2", {}, "Số video theo ngày"),
    el("div", { className: "legend" }, series.map(([k, name]) => el("span", {}, el("i", { className: `key fill-${k}` }), name))),
    el("div", { className: "chart" }, el("div", { className: "chart-axis", "aria-hidden": "true" }, [top, top / 2, 0].map((v) => el("span", {}, String(v)))), el("div", { className: `chart-plot${days > 30 ? " dense" : ""}` }, columns, tip)),
    el("div", { className: "chart-labels", "aria-hidden": "true" }, bars.map((d, i) => el("span", {}, (days - 1 - i) % every ? "" : d.label))),
    el("details", {}, el("summary", {}, "Xem dạng bảng"), table(["Ngày", ...series.map(([, name]) => name), "Thời lượng", "Khách đã tiêu", "Tiền gốc"],
      bars.filter((d) => d.total).reverse().map((d) => [d.label, ...series.map(([k]) => count(d[k])), clock(d.seconds), dong(d.revenue_vnd), dong(d.cost_vnd)]))));
}

/* --- Từng video --- */
function drawList(items, total) {
  const pickStatus = choices("Trạng thái", LISTS, status, (v) => { status = v; attempt(load); });
  pickStatus.classList.add("small");
  const more = items.length < total ? button(`Xem thêm (còn ${count(total - items.length)})`, () => attempt(async () => {
    const turn = asked, next = await page(items.length);
    if (turn === asked) drawList([...items, ...next.items], next.total);
  })) : null;
  list.replaceChildren(el("div", { className: "panel-head" }, el("h2", {}, `Từng video (${count(total)})`), pickStatus),
    items.length ? el("div", { className: "table-wrap" }, el("table", {}, el("thead", {}, el("tr", {}, ["Video", "Của ai", "Trạng thái"].map((h) => el("th", {}, h)), ["Chờ", ...(who === "mine" ? [] : ["Khách trả"]), "Tiền gốc", "Lúc tạo"].map((h) => el("th", { className: "num" }, h)))),
      el("tbody", {}, items.map((j) => el("tr", {},
        el("td", { className: "wide stats-video" }, el("a", { className: "link clip", href: `#video/${j.id}` }, j.prompt), el("p", { className: "hint" }, `${j.code} · ${providerName(j.provider)} · ${j.duration} giây${j.deleted ? " · đã xoá" : ""}`)),
        el("td", {}, owner(j.who === "mine", j.user_name, j.user_id)),
        el("td", {}, statusTag(j.status), j.reason ? el("p", { className: "hint" }, j.reason.title) : null),
        el("td", { className: "num" }, j.wait_seconds === null ? "" : clock(j.wait_seconds)),
        who === "mine" ? null : el("td", { className: "num" }, j.who === "mine" || isActive(j) ? "" : dong(j.revenue_vnd)),
        el("td", { className: "num" }, j.unclear ? "Chưa rõ" : isActive(j) ? "" : dong(j.cost_vnd)), el("td", { className: "num" }, when(j.created_at))))))) : el("p", { className: "hint" }, "Không có video nào."), more || "");
}
