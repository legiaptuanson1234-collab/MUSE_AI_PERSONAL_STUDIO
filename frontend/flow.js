// Quy trình của chủ: cắm model, giá gốc và cách gửi của chủ vào bảng dùng chung (quytrinh.js).
import * as board from "./quytrinh.js";
import { api, attempt, progress, provider, reason, selectable, state, usable, usd, vnd } from "./ui.js";
import { argo, confirmPaid, refresh as refreshArgo } from "./argolink.js";
import * as apimax from "./apimax.js";

const paid = (id) => provider(id).kind === "cloud";
let spent = 0;  // đã dùng hôm nay, USD
const host = {
  key: "studio-flow", before: "studio-flow-before", flows: "/api/flows", uploads: "/api/uploads?reference=true", jobs: "/api/jobs", join: "/api/library/join",
  maxPrompt: () => state.config.max_prompt_chars,
  engines: () => selectable().filter(usable).map((p) => ({ id: p.id, name: p.name, durations: p.durations, ratios: p.ratios.filter((r) => r !== "adaptive"), modes: p.capabilities.modes, audio: p.capabilities.audio })),
  pickModel: true, none: "Chưa có model nào sẵn sàng. Mở Cài đặt để nhập key và bật.", approx: "khoảng ",
  price(p, seconds) {
    const each = !paid(p.id) ? 0 : p.id === "apimax" ? provider(p.id).usd_per_second : argo?.price.usd_per_second;
    return each === 0 ? ", 0₫" : each ? `, khoảng ${vnd(each * seconds)}` : "";
  },
  status: (job) => job.status === "processing" ? progress(job) : job.status === "failed" ? reason(job) : null,
  async rules(order) {
    if (!paid(order.p.id)) return [];
    const { warnings } = await api("/api/content-check", { json: { prompt: order.body.prompt } });
    if (order.images.length || order.body.ref_videos.length || order.body.ref_audios.length) warnings.push("Máy không kiểm tra được ảnh và file bạn tải lên. Chỉ tiếp tục nếu không có nội dung bị cấm và bạn có quyền dùng chúng.");
    return warnings;
  },
  async quote(p, seconds) {
    if (!paid(p.id)) return { cost: 0 };
    const q = await api(`/api/${p.id}/quote?duration=${seconds}`, { method: "POST" });
    return { cost: q.cost_usd, pool: p.id, name: p.name, have: q.balance.available };
  },
  money: vnd, total: (v) => `${vnd(v)} (${usd(v)})`,
  limit: (total) => total && spent + total > state.settings.daily_limit_usd ? `Có thể vượt giới hạn ngày ${usd(state.settings.daily_limit_usd)} (hôm nay đã dùng ${usd(spent)}). Cảnh nào vượt sẽ bị từ chối và không mất tiền.` : null,
  confirm: (n, order, summary, notes) => !paid(order.p.id) ? 0 : (order.p.id === "apimax" ? apimax.confirmPaid : confirmPaid)(n.duration, summary, notes),
  async submit(body, cost) {
    const job = await api("/api/jobs", { json: { ...body, ...(paid(body.provider) ? { confirmed_cost_usd: cost } : {}) } });
    document.dispatchEvent(new Event("jobs-changed"));
    return job;
  },
  async ready() { for (const [id, refresh] of [["argolink", refreshArgo], ["apimax", apimax.refresh]]) if (provider(id).status !== "not_configured") await attempt(() => refresh()); },
  async today() { spent = (await api("/api/stats")).today.charged_usd; },
  room: async () => Infinity,
};
export const open = (main) => board.open(main, { ...host, first: state.settings.provider });
export const { leave, update } = board;
