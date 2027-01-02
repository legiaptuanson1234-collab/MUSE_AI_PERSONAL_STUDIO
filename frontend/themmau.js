// Đưa một video chủ đã tạo thành mẫu cho khách, kèm cách tạo, prompt và cài đặt đã dùng.
import { api, attempt, button, el, field, MODE, nearestRatio, openDialog, select, splitSubtitles, state } from "./ui.js";

const RATIOS = [["9:16", "Dọc 9:16"], ["16:9", "Ngang 16:9"], ["1:1", "Vuông 1:1"]];
export const canShare = (job) => state.auth.accounts_on && job.video_url && !job.is_demo && !job.user_name;

const filesOf = (job) => [...job.images.map((name) => ({ name, type: "image" })), ...(job.options.ref_videos || []).map((name) => ({ name, type: "video" })), ...(job.options.ref_audios || []).map((name) => ({ name, type: "audio" }))];
const WORD = { image: "ảnh", video: "video", audio: "file giọng" };
export const countFiles = (need) => Object.keys(WORD).filter((t) => need[t]).map((t) => `${need[t]} ${WORD[t]}`).join(", ");
/** Hình thật khách sẽ xem có thể khác khung đã chọn, vì có nguồn tự chọn khung theo ảnh. */
const ratioOf = (job) => job.metadata.width ? nearestRatio(job.metadata.width, job.metadata.height, RATIOS.map(([r]) => r)) : RATIOS.some(([r]) => r === job.ratio) ? job.ratio : "9:16";

/** Hộp thêm mẫu. Chưa bấm Thêm thì chưa có gì thay đổi; không tạo video và không mất tiền. */
export function shareAsSample(job, done) {
  const files = filesOf(job), need = { image: 0, video: 0, audio: 0 };
  for (const f of files) need[f.type]++;
  const title = el("input", { type: "text", maxLength: 80, placeholder: "Ví dụ: Người thật giới thiệu sản phẩm" }), note = el("input", { type: "text", maxLength: 160, placeholder: "Một câu ngắn để khách biết mẫu này làm gì" });
  const prompt = el("textarea", { rows: 7, value: job.prompt }), share = el("input", { type: "checkbox" }), hidden = el("input", { type: "checkbox" }), problem = el("p", { className: "error", role: "alert" });
  const set = { ratio: ratioOf(job) };
  const thumb = (f) => f.type === "image" ? el("img", { src: `/media/uploads/${f.name}`, alt: "" }) : f.type === "video" ? el("video", { src: `/media/uploads/${f.name}#t=0.3`, preload: "metadata", muted: true }) : el("audio", { src: `/media/uploads/${f.name}`, controls: true, preload: "none" });
  const add = button("Thêm vào mẫu", async () => {
    problem.textContent = "";
    if (!title.value.trim()) { problem.textContent = "Hãy đặt tên cho mẫu."; title.focus(); return; }
    add.disabled = true;
    try {
      await api("/api/admin/samples/from-job", { json: { job_id: job.id, title: title.value, note: note.value, prompt: prompt.value, ratio: set.ratio, share_files: share.checked, hidden: hidden.checked } });
      box.close();
      const ok = openDialog("Đã thêm vào mẫu", el("p", {}, hidden.checked ? "Mẫu đang ẩn. Khi nào muốn khách thấy thì bỏ ẩn ở trang Video mẫu." : "Khách thấy mẫu này ngay ở trang Video mẫu. Bấm Dùng mẫu này là có sẵn cách tạo, prompt, khung hình và số giây."),
        el("div", { className: "actions end" }, button("Đóng", () => ok.close()), done ? null : button("Xem trang Video mẫu", () => { ok.close(); location.hash = "samples"; }, "primary")));
      done?.();
    } catch (e) { problem.textContent = e.message; add.disabled = false; }
  }, "primary");
  const box = openDialog("Thêm video này vào mẫu cho khách", el("div", { className: "form" },
    el("p", { className: "hint" }, `Khách bấm dùng mẫu sẽ có sẵn: ${[MODE[job.mode], `${job.duration} giây`, job.options.audio === false ? "không tiếng" : "có tiếng", splitSubtitles(job.prompt).subs ? "có phụ đề" : "không phụ đề"].join(", ")}.`),
    field("Tên mẫu", title), field("Mô tả ngắn", note), field("Prompt cho khách", prompt, "Khách đọc được toàn bộ phần này. Hãy bỏ thông tin riêng nếu có."),
    field("Khung hình", select(RATIOS, set.ratio, (v) => { set.ratio = v; })),
    files.length ? el("div", { className: "field" }, el("span", { className: "label" }, `File đã dùng: ${countFiles(need)}`), el("div", { className: "share-files" }, files.map(thumb)),
      el("label", { className: "check" }, share, el("span", {}, "Cho khách dùng luôn các file này")), el("p", { className: "hint" }, "Chỉ tích khi bạn có quyền chia sẻ: khách xem, nghe và tạo video mới bằng đúng khuôn mặt, giọng nói đó. Không tích thì khách được nhắc tự thêm file của họ.")) : null,
    el("label", { className: "check" }, hidden, el("span", {}, "Tạm ẩn, chưa cho khách thấy")), problem),
  el("div", { className: "actions end" }, button("Thôi", () => box.close()), add));
}

/** Lấy lại tác vụ đầy đủ rồi mở hộp, dùng khi chỉ có dòng tóm tắt trong danh sách. */
export async function shareById(id, done) { const job = await attempt(() => api(`/api/jobs/${id}`)); if (job) shareAsSample(job, done); }
