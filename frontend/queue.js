// Hàng đợi: Wan chạy từng video một, đúng thứ tự.
import { api, attempt, button, confirmBox, el, empty, gb, head, jobLine, progress, reason, state, statusTag, when } from "./ui.js";
import { edit, reuse } from "./create.js";
import { cancelJob, canFollow, costLine, follow, soundTag } from "./argolink.js";

const changed = () => document.dispatchEvent(new Event("jobs-changed"));
let summary, note, actions, list, vram, vramNote, recent = [], drawn = "";

export async function open(main) {
  summary = el("p", { className: "hint" });
  actions = el("div", { className: "actions" });
  note = el("p", { className: "notice", role: "status", hidden: true });
  list = el("ul", { className: "queue-list" });
  vram = el("tbody");
  vramNote = el("p", { className: "hint" });
  main.append(el("header", { className: "page-head" }, el("div", {}, el("h1", {}, "Hàng đợi"), summary), actions), note, list,
    el("section", { className: "panel section" }, el("div", { className: "panel-head" }, el("h2", {}, "VRAM của lần tạo gần nhất (GB)")),
      el("div", { className: "table-wrap" }, el("table", {}, el("thead", {}, el("tr", {}, el("th", {}, ""), ["Trước", "Hiện tại", "Cao nhất", "Sau"].map((t) => el("th", { className: "num" }, t)))), vram)), vramNote));
  await loadRecent();
  draw();
}
export async function update(hasChanged) {
  if (hasChanged) await loadRecent();
  draw();
}
async function loadRecent() {
  const { items } = await api("/api/library?limit=30");
  recent = items.filter((j) => j.finished_at).sort((a, b) => b.finished_at - a.finished_at).slice(0, 8);
}

export async function retry(job) {
  if (job.cloud) { await reuse(job); return; }  // trả tiền thì phải xem lại và xác nhận giá mới
  const made = await attempt(() => api(`/api/jobs/${job.id}/retry`, { json: { request_id: crypto.randomUUID() } }), "Đã thêm lại vào hàng đợi.");
  if (made) changed();
  return made;
}
const cancel = cancelJob;

function draw() {
  const q = state.queue;
  summary.textContent = `${q.running.length} đang chạy, còn ${q.pending.length} đang chờ. ` + (q.paused
    ? "Đang tạm dừng: video đang chạy vẫn chạy tiếp, video đang chờ thì chưa bắt đầu." : "Video xong là tới video kế tiếp.");
  note.textContent = q.note;
  note.hidden = !q.note;
  actions.replaceChildren(...[
    q.pending.length ? button("Huỷ tất cả đang chờ", async () => {
      if (!await confirmBox("Huỷ các video đang chờ?", `${q.pending.length} video chưa chạy sẽ bị huỷ. Video đang chạy không bị ảnh hưởng.`, "Huỷ tất cả", true)) return;
      await attempt(() => api("/api/queue/cancel-pending", { method: "POST" }));
      changed();
    }) : null,
    button(q.paused ? "Tiếp tục" : "Tạm dừng", async () => { await attempt(() => api(`/api/queue/${q.paused ? "resume" : "pause"}`, { method: "POST" })); changed(); }),
    el("a", { className: "primary", href: "#create" }, "Thêm video")].filter(Boolean));

  const order = [...q.running, ...q.pending];
  const active = order.map((id) => q.jobs.find((j) => j.id === id)).filter(Boolean);
  const rows = active.map((j, i) => row(j, i + 1));
  if (!rows.length) rows.push(el("li", { className: "whole" }, empty("Hàng đợi trống", "Mỗi prompt hoặc mỗi ảnh có thể là một video riêng.", el("a", { className: "ghost", href: "#create" }, "Thêm video"))));
  if (recent.length) rows.push(el("li", { className: "whole divider" }, "Vừa xong"), ...recent.map((j) => row(j, "")));
  // Danh sách không đổi thì chỉ thay phần tiến trình, để nút đang chọn không mất focus.
  const now = JSON.stringify([active.map((j) => [j.id, j.status, j.submitted_at, j.prompt, j.duration, j.ratio]), recent.map((j) => j.id)]);
  if (now !== drawn || !list.childElementCount) list.replaceChildren(...rows);
  else for (const [i, j] of active.entries()) if (j.status === "processing") list.children[i].querySelector(".progress")?.replaceWith(progress(j));
  drawn = now;

  const measured = active.find((j) => j.metadata.vram) || recent.find((j) => j.metadata.vram);
  const v = measured?.metadata.vram;
  const cell = (x, k) => el("td", { className: "num" }, x ? gb(x[k]) : "–");
  vram.replaceChildren(...[["allocated", "Tensor đang dùng", "allocated: phần model và dữ liệu thật sự chiếm"], ["reserved", "PyTorch đang giữ", "reserved: gồm cả phần trống giữ sẵn để dùng lại"], ["gpu", "Cả GPU", "gồm mọi chương trình khác"]]
    .map(([k, name, text]) => el("tr", {}, el("td", {}, name, el("p", { className: "hint" }, text)), cell(v?.before, k), cell(v?.after ? null : v?.now, k), cell(v?.peak, k), cell(v?.after, k))));
  vramNote.textContent = measured ? `Số đo của: ${measured.prompt.slice(0, 120)}` : "Chưa có số đo. Bảng này có số khi Wan tạo video.";
}

function row(j, place) {
  const started = !!j.submitted_at;
  const waiting = j.status === "waiting" && !started;
  const cloud = costLine(j) !== null;
  const buttons = waiting ? [cloud ? null : button("Sửa", () => edit(j)), button("Bỏ khỏi hàng đợi", () => cancel(j))]
    : j.status === "waiting" || j.status === "processing" ? [button(j.cloud && started ? "Ngừng theo dõi" : "Huỷ", () => cancel(j))]
      : j.status === "failed" || j.status === "cancelled" ? [canFollow(j) ? button("Tải lại video", () => follow(j)) : null, button("Chạy lại", () => retry(j))] : [];
  return el("li", {}, el("span", { className: "place" }, String(place)), statusTag(j.status),
    el("div", {}, el("a", { className: "link two", href: `#video/${j.id}` }, j.prompt), el("p", { className: "hint" }, [`mã ${j.code}`, j.user_name ? `khách ${j.user_name}` : null, jobLine(j), soundTag(j), costLine(j), j.provider_job_id ? `mã máy chủ ${j.provider_job_id}` : null].filter(Boolean).join(" · ") + (j.finished_at ? ` · ${when(j.finished_at)}` : "")),
      j.status === "processing" ? progress(j) : null, j.status === "failed" ? reason(j) : null),
    el("div", { className: "actions" }, buttons));
}
