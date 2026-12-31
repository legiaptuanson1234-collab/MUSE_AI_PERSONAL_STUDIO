// Trang chi tiết một video.
import { api, askChange, attempt, button, clock, copy, el, gb, head, isActive, lastFrame, MODE, progress, ratioName, shapeOf, provider, providerName, quality, reason, removeJobs, state, statusTag, toast, usd, when } from "./ui.js";
import { edit, reuse, startFrom } from "./create.js";
import { retry } from "./queue.js";
import { cancelJob, canFollow, facts as cloudFacts, follow } from "./argolink.js";

let box, id, live, list, settling = false;

export async function open(main, arg) {
  id = arg;
  box = el("div", { className: "stack" });
  main.append(box);
  await draw();
}
export async function update(changed) {
  if (changed && live) return draw();
  if (settling) {  // chỉ thay bảng thông tin, để video đang phát không bị ngắt
    const job = await api(`/api/jobs/${id}`).catch(() => null);
    if (job) { const fresh = table(job); list.replaceWith(fresh); list = fresh; }
  }
  const now = state.queue.jobs.find((j) => j.id === id);
  if (now && live) live.replaceChildren(statusTag(now.status), progress(now));
}

function table(job) {
  const m = job.metadata;
  settling = job.cloud?.charge?.state === "pending" && !isActive(job);
  const facts = [
    ["Mã video", job.code], ["Khách", job.user_name], ["Trạng thái", statusTag(job.status)], ["Nhà cung cấp", providerName(job.provider)], ["Model", m.model || (job.is_demo ? "Không có, video mẫu Demo" : null)],
    ["Chế độ", MODE[job.mode]], ["Độ phân giải", m.width ? `${m.width}×${m.height}, gốc từ model` : `Tỷ lệ ${ratioName(job.ratio)}`],
    ["Thời lượng", m.video_seconds ? `${m.video_seconds.toLocaleString("vi-VN")} giây${m.fps ? `, ${m.fps} fps` : ""}` : `${job.duration} giây`],
    ["Chất lượng", m.steps ? `${m.steps} bước${m.easycache ? ", có tăng tốc" : ""}` : job.provider === "wan" ? quality(job.options.wan_quality)?.label : null], ["Seed", m.seed ?? job.options.seed],
    ["Âm thanh", !job.cloud && m.audio === false ? "Không có" : null], ...cloudFacts(job), ["Tạo lúc", when(job.created_at)], ["Bắt đầu", job.submitted_at && when(job.submitted_at)], ["Hoàn thành", job.finished_at && when(job.finished_at)],
    ["Thời gian tạo", m.render_seconds ? clock(m.render_seconds) : null],
    ["VRAM cao nhất", m.vram?.peak ? `${gb(m.vram.peak.allocated)} GB tensor, ${gb(m.vram.peak.gpu)} GB cả GPU` : null],
    ["Chi phí", job.cloud || provider(job.provider)?.kind === "cloud" ? null : `0₫, ${job.is_demo ? "Demo" : "chạy trên máy này"}`],
  ].filter(([, v]) => v !== null && v !== undefined && v !== "");
  return el("dl", { className: "facts panel" }, facts.map(([k, v]) => el("div", {}, el("dt", {}, k), el("dd", {}, v))));
}

/** Làm cảnh tiếp theo, mở đầu bằng khung hình cuối. Chỉ điền sẵn, chưa tạo. */
async function extend(job) {
  toast("Đang lấy khung hình cuối…");
  const r = await attempt(async () => api("/api/uploads?reference=true", { method: "POST", body: await lastFrame(job.video_url) }));
  if (r && !provider(job.provider).capabilities.modes.includes("image_to_video")) {  // nguồn này không hứa mở đầu đúng bằng ảnh
    await startFrom(job, { mode: "reference_to_video", prompt: "Mở đầu bằng khung cảnh giống ảnh 1. ", refs: [{ name: r.name, type: "image" }] });
    toast("Nguồn này chỉ dùng ảnh làm mẫu, cảnh mới có thể không nối liền.");
  } else if (r) { await startFrom(job, { mode: "image_to_video", prompt: "", images: [{ name: r.name }] }); toast("Viết chuyện xảy ra tiếp theo rồi tạo."); }
}
/** Đưa video cũ vào làm mẫu cho Muse Video 2. Chỉ điền sẵn, chưa tạo. */
async function change(job) {
  const prompt = await askChange();
  if (!prompt) return;
  toast("Đang chuẩn bị video…");
  const r = await attempt(async () => api("/api/uploads?reference=true", { method: "POST", body: await (await fetch(job.video_url)).blob() }));
  if (r) { await startFrom({ ...job, provider: job.provider === "apimax" ? "apimax" : "argolink" }, { mode: "reference_to_video", prompt, refs: [{ name: r.name, type: "video" }] }); toast("Đã điền sẵn. Xem lại rồi tạo."); }
}

async function draw() {
  let job;
  try { job = await api(`/api/jobs/${id}`); } catch (e) {
    live = null;
    box.replaceChildren(head("Không tìm thấy video", e.message), el("a", { className: "ghost", href: "#library" }, "Về thư viện"));
    return;
  }
  const m = job.metadata;
  const active = isActive(job);
  live = active ? el("div", { className: "live" }, statusTag(job.status), job.status === "processing" ? progress(job) : el("p", { className: "hint" }, "Đang chờ tới lượt")) : null;
  const [w, h] = m.width ? [m.width, m.height] : shapeOf(job.ratio);
  const frame = el("div", { className: "viewer" }, job.video_url ? el("video", { src: job.video_url, controls: true, preload: "metadata", loop: true })
    : live || el("div", { className: "live" }, statusTag(job.status), job.status === "failed" && !job.deleted_at ? reason(job) : el("p", {}, job.deleted_at ? "Video này đang ở thùng rác." : job.error)));
  frame.style.aspectRatio = `${w} / ${h}`;
  const negative = m.negative_prompt || job.options.negative_prompt;
  const waiting = job.status === "waiting" && !job.submitted_at;
  box.replaceChildren(
    el("a", { className: "link back", href: "#library" }, "Thư viện"),
    el("div", { className: "detail" },
      el("div", { className: "stack" }, el("div", { className: "viewer-wrap" }, frame),
        el("div", { className: "actions" }, job.video_url ? el("a", { className: "primary", href: `${job.video_url}?download=true` }, "Tải MP4") : null,
          button("Nhân bản", () => reuse(job), "ghost", { title: "Điền lại đúng mô tả và cài đặt cũ, chưa tạo" }),
          job.video_url ? button("Nối dài", () => extend(job)) : null, job.video_url && provider("argolink") && !provider("argolink").locked ? button("Sửa video", () => change(job)) : null, waiting && !job.cloud && provider(job.provider)?.kind !== "cloud" ? button("Sửa", () => edit(job)) : null,
          canFollow(job) ? button("Tải lại video", () => follow(job)) : null,
          job.status === "failed" || job.status === "cancelled" ? button("Chạy lại", async () => { const made = await retry(job); if (made) location.hash = `video/${made.id}`; }) : null,
          active ? button(job.cloud && job.submitted_at ? "Ngừng theo dõi" : "Huỷ", async () => { await cancelJob(job); draw(); })
            : job.deleted_at ? null : button("Xoá", () => removeJobs([job], () => { location.hash = "library"; }))),
        job.cloud?.warnings?.length ? el("div", { className: "notice" }, job.cloud.warnings.map((w) => el("p", {}, w))) : null,
        el("section", {}, el("div", { className: "between" }, el("h2", {}, "Prompt"), button("Sao chép", () => copy(job.prompt), "text")), el("p", { className: "prose" }, job.prompt)),
        negative ? el("section", {}, el("h2", {}, "Negative prompt"), el("p", { className: "prose hint" }, negative)) : null,
        job.images.length ? el("section", {}, el("h2", {}, "Ảnh đầu vào"), el("div", { className: "tray" }, job.images.map((n) => el("a", { className: "thumb", href: `/media/uploads/${n}`, target: "_blank" }, el("img", { src: `/media/uploads/${n}`, alt: "Ảnh đầu vào" }))))) : null),
      list = table(job)));
}
