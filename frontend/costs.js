// Chi phí và ngân sách. Tiền thật chỉ có ở Cloud API; Wan và Demo luôn là 0.
import { adopt, api, attempt, count, clock, el, empty, field, head, KIND, provider, providerName, select, state, usd, vnd } from "./ui.js";

let box;
export async function open(main) {
  box = el("div", { className: "stack" });
  main.append(head("Chi phí", "Wan chạy trên máy này nên không mất tiền. Chỉ Muse Video 2 trả tiền thật."), box, budget());
  await draw();
}
export async function update(changed) { if (changed) await draw(); }
const table = (headings, rows) => el("div", { className: "table-wrap" }, el("table", {}, el("thead", {}, el("tr", {}, headings.map((h, i) => el("th", { className: i ? "num" : "" }, h)))),
  el("tbody", {}, rows.map((r) => el("tr", {}, r.map((c, i) => el("td", { className: i ? "num" : "" }, c)))))));

async function draw() {
  const [o, stats] = await Promise.all([api("/api/overview?days=90"), api("/api/stats")]);
  const s = state.settings;
  const cloud = o.by_provider.filter((p) => provider(p.provider)?.kind === "cloud");
  const spent = cloud.reduce((sum, p) => sum + p.charged_usd, 0);
  const made = cloud.reduce((sum, p) => sum + p.completed, 0);
  const seconds = cloud.reduce((sum, p) => sum + p.output_seconds, 0);
  const output = o.by_provider.reduce((sum, p) => sum + p.output_seconds, 0);
  const tile = (k, v, note) => el("div", { className: "tile" }, el("dt", {}, k), el("dd", {}, v), note ? el("p", { className: "hint" }, note) : null);
  const ref = providerName(s.reference_provider);
  const days = new Map();
  for (const d of o.daily) {
    const day = days.get(d.day) || { jobs: 0, charged: 0, estimated: 0 };
    day.jobs += d.completed + d.failed + d.cancelled + d.active;
    day.charged += d.charged_usd;
    day.estimated += d.estimated_usd;
    days.set(d.day, day);
  }
  box.replaceChildren(
    el("dl", { className: "tiles" }, tile("Đã chi thật", usd(spent), "Theo số giây bị tính tiền"), tile("Nếu dùng API", usd(o.all.estimated_usd), `Ước tính, không phải tiền đã trả`),
      tile("Tổng thời lượng video", clock(output)), tile("Chi phí mỗi video", made ? usd(spent / made) : "Chưa có", made ? null : "Chưa dùng Cloud API"),
      tile("Chi phí mỗi giây", seconds ? usd(spent / seconds) : "Chưa có", seconds ? null : "Chưa dùng Cloud API")),
    el("section", {}, el("h2", {}, "Theo nhà cung cấp"), o.by_provider.length ? table(["Nhà cung cấp", "Tác vụ", "Hoàn thành", "Thời lượng", "Đã chi thật", "Nếu dùng API"], o.by_provider.map((p) => {
      const kind = provider(p.provider)?.kind;
      return [[providerName(p.provider), el("p", { className: "hint" }, KIND[kind])], count(p.total), count(p.completed), clock(p.output_seconds), kind === "cloud" ? usd(p.charged_usd) : "0₫", usd(p.estimated_usd)];
    })) : empty("Chưa có tác vụ nào", "Chi phí sẽ hiện ở đây sau khi bạn tạo video.")),
    days.size ? el("section", {}, el("h2", {}, "Lịch sử theo ngày"), table(["Ngày", "Tác vụ", "Đã chi thật", "Nếu dùng API"], [...days].reverse().slice(0, 31).map(([day, d]) => [day.split("-").reverse().join("/"), count(d.jobs), usd(d.charged), usd(d.estimated)]))) : "",
    el("section", {}, el("h2", {}, "Giá niêm yết của Cloud API"), table(["Nhà cung cấp", ...state.config.durations.map((d) => `${d} giây`)], state.config.providers.filter((p) => p.kind === "cloud").map((p) => [p.name,
      ...state.config.durations.map((d) => p.costs[d] === null ? "Chưa biết" : [usd(p.costs[d]), el("p", { className: "hint" }, vnd(p.costs[d]))])])),
    el("p", { className: "hint" }, `Muse Video 2: giá trực tiếp, đọc khi mở Cài đặt hoặc Tạo video. APIMax: giá ghi tay ngày 31/12/2026, tính dư một chút. Các nơi khác: đọc ngày ${state.config.prices_checked_on}, có thể đã đổi. Chưa gồm thuế và phí thẻ. Cột "Nếu dùng API" tính theo giá ${ref}.`)),
    el("p", { className: "hint" }, `Hôm nay ${count(stats.today.total)} tác vụ, tháng này ${count(stats.month.total)}.`));
}

function budget() {
  const s = state.settings;
  const number = (value, max, step = "0.01") => el("input", { type: "number", min: 0, max, step, required: true, value });
  const job = number(s.per_job_limit_usd, 1000), day = number(s.daily_limit_usd, 10000), month = number(s.monthly_limit_usd, 100000), fx = number(s.usd_vnd, 1000000, "1");
  fx.min = 1000;
  const ref = select(state.config.providers.filter((p) => p.kind === "cloud" && !["argolink", "apimax"].includes(p.id)).map((p) => [p.id, p.name]), s.reference_provider);
  return el("form", { className: "panel form section", onsubmit: async (e) => {
    e.preventDefault();
    const saved = await attempt(() => api("/api/settings", { method: "PUT", json: { per_job_limit_usd: job.valueAsNumber, daily_limit_usd: day.valueAsNumber, monthly_limit_usd: month.valueAsNumber, usd_vnd: fx.valueAsNumber, reference_provider: ref.value } }), "Đã lưu ngân sách.");
    if (saved) { adopt(saved); draw(); }
  } }, el("h2", {}, "Ngân sách Cloud API"), el("p", { className: "hint" }, "Studio từ chối tạo video trả tiền nếu vượt một trong các mức này."),
  el("div", { className: "fields" }, field("Mỗi video (USD)", job), field("Mỗi ngày (USD)", day), field("Mỗi tháng (USD)", month), field("Tỷ giá USD sang VND", fx), field("Giá tham chiếu", ref)),
  el("div", {}, el("button", { type: "submit", className: "primary" }, "Lưu")));
}
