// Tổng quan. Mọi số đều lấy từ database và nvidia-smi.
import { argo } from "./argolink.js";
import { api, clock, count, el, empty, gb, head, jobLine, provider, providerTag, state, statusTag, usd, when } from "./ui.js";

const SERIES = [["completed", "Xong"], ["failed", "Lỗi"], ["cancelled", "Đã huỷ"]];
let box, days = 14;

export async function open(main) {
  box = el("div", { className: "stack" });
  main.append(head("Tổng quan", "Số liệu thật từ các tác vụ trên máy này.", el("a", { className: "primary", href: "#create" }, "Tạo video")), box);
  await draw();
}
export async function update(changed) {
  if (changed) await draw();
  else if (state.queue.running.length) await drawGpu();
}

const tile = (label, value, note) => el("div", { className: "tile" }, el("dt", {}, label), el("dd", {}, value), note ? el("p", { className: "hint" }, note) : null);

async function draw() {
  const [o, recent] = await Promise.all([api(`/api/overview?days=${days}`), api("/api/library?limit=6")]);
  const a = o.all;
  if (!a.total) {
    box.replaceChildren(empty("Chưa có video nào", "Tạo video đầu tiên, số liệu và biểu đồ sẽ hiện ở đây.", el("a", { className: "primary", href: "#create" }, "Tạo video đầu tiên")), await machine());
    return;
  }
  const seconds = o.by_provider.reduce((s, p) => s + p.output_seconds, 0);
  const wan = o.by_provider.find((p) => p.provider === "wan" && p.avg_render_seconds);
  const cloud = o.by_provider.filter((p) => provider(p.provider)?.kind === "cloud").reduce((s, p) => s + p.charged_usd, 0);
  box.replaceChildren(
    el("dl", { className: "tiles four-wide" },
      tile("Tổng số tác vụ", count(a.total)), tile("Thành công", count(a.completed)), tile("Thất bại", count(a.failed)), tile("Đã huỷ", count(a.cancelled)),
      tile("Đang xử lý", count(a.waiting + a.processing)), tile("Tổng thời lượng video", clock(seconds)),
      tile("Thời gian tạo trung bình", wan ? clock(wan.avg_render_seconds) : "Chưa có", wan ? "Wan 2.2" : "Cần ít nhất một video Wan"),
      tile("Đã chi cho API", usd(cloud), `Nếu dùng API: khoảng ${usd(a.estimated_usd)}`)),
    el("div", { className: "columns" }, chart(o), await machine()),
    el("section", { className: "panel" }, el("div", { className: "panel-head" }, el("h2", {}, "Hoạt động gần đây"), el("a", { className: "link", href: "#history" }, "Xem lịch sử")),
      el("ul", { className: "rows" }, recent.items.map((j) => el("li", {}, el("a", { className: "row", href: `#video/${j.id}` },
        statusTag(j.status), el("span", { className: "clip" }, j.prompt), el("span", { className: "hint nowrap" }, `${jobLine(j).split(" · ")[0]} · ${when(j.created_at)}`)))))));
}

function chart(o) {
  const byDay = new Map();
  for (const d of o.daily) {
    const day = byDay.get(d.day) || { completed: 0, failed: 0, cancelled: 0 };
    for (const [k] of SERIES) day[k] += d[k];
    byDay.set(d.day, day);
  }
  const last = new Date(`${o.today}T12:00:00`);
  const list = Array.from({ length: days }, (_, i) => {
    const d = new Date(last);
    d.setDate(d.getDate() - (days - 1 - i));
    const key = `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
    return { label: `${d.getDate()}/${d.getMonth() + 1}`, ...(byDay.get(key) || { completed: 0, failed: 0, cancelled: 0 }) };
  });
  const total = (d) => SERIES.reduce((s, [k]) => s + d[k], 0);
  const peak = Math.max(...list.map(total));
  const top = Math.max(4, Math.ceil(peak / 4) * 4);
  const tip = el("div", { className: "chart-tip", hidden: true });
  const columns = list.map((d, i) => {
    const stack = el("span", { className: "column-stack" }, SERIES.filter(([k]) => d[k]).reverse().map(([k]) => {
      const part = el("i", { className: `fill-${k}` });
      part.style.flexGrow = d[k];
      return part;
    }));
    stack.style.height = `${(100 * total(d)) / top}%`;
    const text = SERIES.map(([k, name]) => `${name} ${d[k]}`).join(", ");
    const col = el("button", { type: "button", className: "column", "aria-label": `${d.label}: ${text}` }, stack);
    const show = () => {
      tip.replaceChildren(el("b", {}, d.label), ...SERIES.map(([k, name]) => el("span", {}, el("i", { className: `key fill-${k}` }), `${name}: ${d[k]}`)));
      tip.hidden = false;
      tip.style.left = `${(100 * (i + 0.5)) / days}%`;
      tip.classList.toggle("flip", i > days / 2);
    };
    col.onmouseenter = show; col.onfocus = show;
    col.onmouseleave = col.onblur = () => { tip.hidden = true; };
    return col;
  });
  const every = Math.ceil(days / 7);
  return el("section", { className: "panel" },
    el("div", { className: "panel-head" }, el("h2", {}, `Video theo ngày, ${days} ngày qua`),
      el("div", { className: "choices small", role: "group", "aria-label": "Khoảng thời gian" }, [7, 14, 30].map((n) => el("button", { type: "button", "aria-pressed": String(n === days), onclick: () => { days = n; draw(); } }, `${n} ngày`)))),
    el("div", { className: "legend" }, SERIES.map(([k, name]) => el("span", {}, el("i", { className: `key fill-${k}` }), name))),
    peak ? null : el("p", { className: "hint" }, "Không có tác vụ nào trong khoảng này."),
    el("div", { className: "chart" }, el("div", { className: "chart-axis", "aria-hidden": "true" }, [top, top / 2, 0].map((v) => el("span", {}, String(v)))),
      el("div", { className: "chart-plot" }, columns, tip)),
    el("div", { className: "chart-labels", "aria-hidden": "true" }, list.map((d, i) => el("span", {}, (days - 1 - i) % every ? "" : d.label))),
    el("details", {}, el("summary", {}, "Xem dạng bảng"), el("div", { className: "table-wrap" }, el("table", {},
      el("thead", {}, el("tr", {}, el("th", {}, "Ngày"), SERIES.map(([, n]) => el("th", { className: "num" }, n)))),
      el("tbody", {}, list.filter(total).map((d) => el("tr", {}, el("td", {}, d.label), SERIES.map(([k]) => el("td", { className: "num" }, String(d[k]))))))))));
}

export const meter = (label, used, total, unit = "GB") => {
  const fill = el("i");
  fill.style.width = `${Math.min(100, (100 * used) / total)}%`;
  return el("div", { className: "meter" }, el("div", { className: "between" }, el("span", {}, label), el("span", { className: "num" }, `${gb(used)} / ${gb(total)} ${unit}`)),
    el("div", { className: "bar" }, fill));
};
const gpuBox = el("div", { className: "stack tight" });
async function drawGpu() {
  const g = await api("/api/gpu");
  gpuBox.replaceChildren(...(g.available ? [el("b", {}, g.name), meter("VRAM cả GPU", g.used_gb, g.total_gb), el("p", { className: "hint" }, `Tải ${g.utilization}%, ${g.temperature}°C`)]
    : [el("p", { className: "hint" }, "Không đọc được trạng thái GPU.")]));
}
async function machine() {
  const p = provider(state.settings.provider);
  await drawGpu();
  return el("section", { className: "panel" }, el("div", { className: "panel-head" }, el("h2", {}, "Máy và nhà cung cấp"), el("a", { className: "link", href: "#settings" }, "Cài đặt")),
    ["wan", "argolink", "apimax"].map((id) => provider(id)).filter((x) => x.id !== "apimax" || x.status !== "not_configured").map((x) => el("div", { className: "between" }, el("span", {}, x.name, x.id === p.id ? " (đang chọn)" : ""), providerTag(x))),
    argo?.balance ? el("p", { className: "hint" }, `Ví Muse Video 2: ${usd(argo.balance.available)} khả dụng, ${usd(argo.balance.held)} đang giữ, đọc lúc ${when(argo.balance.checked_at)}`) : null, gpuBox);
}
