// Hướng dẫn cho chủ Studio. Khách có trang Trợ giúp riêng trong khach.js.
import { BANNED, button, el, head } from "./ui.js";
import { simulation } from "./demo.js";

const STEPS = [
  ["Mở Tạo video", "Bấm Tạo video ở cột bên trái."],
  ["Tả cảnh bạn muốn", "Ai, đang làm gì, ở đâu, ánh sáng thế nào. Muốn có tiếng thì tả cả tiếng. Chưa biết viết gì thì bấm Mẫu."],
  ["Chọn khung hình và độ dài", "Video dọc cho TikTok, ngang cho YouTube. Nên thử 4 giây trước, ưng rồi mới làm dài."],
  ["Bấm Tạo video và xem giá", "Hộp xác nhận hiện giá trước. Bạn đồng ý thì video mới được tạo."],
  ["Chờ rồi tải về", "Video ngắn thường mất khoảng 1 tới 2 phút. Xong thì bấm Tải MP4. Video cũng được lưu sẵn."],
];
const EXAMPLE = "Một cô gái đi dưới mưa đêm, đèn neon phản chiếu trên mặt đường ướt, máy quay tiến chậm lại gần. Âm thanh: tiếng mưa rơi, xe chạy xa xa. Không có nhạc.";

export function open(main) {
  main.append(head("Hướng dẫn", "Năm bước để có video đầu tiên."),
    el("ol", { className: "steps" }, STEPS.map(([title, text]) => el("li", { className: "panel" }, el("h2", {}, title), el("p", {}, text)))),
    el("section", { className: "panel section" }, simulation()),
    el("section", { className: "panel section" }, el("h2", {}, "Ví dụ một mô tả tốt"), el("p", { className: "prose" }, EXAMPLE),
      button("Dùng thử mô tả này", async () => { (await import("./create.js")).usePrompt(EXAMPLE); }, "primary")),
    el("section", { className: "panel section" }, el("h2", {}, "Không được tạo"), el("ul", { className: "banned" }, BANNED.map((t) => el("li", {}, t))),
      el("p", { className: "hint" }, "Prompt vi phạm bị chặn trước khi gửi và không mất tiền. Ảnh và file bạn tải lên không được máy kiểm tra, nên bạn phải tự bảo đảm.")),
    el("section", { className: "panel section" }, el("h2", {}, "Dành cho chủ Studio"), el("ul", { className: "banned" },
      el("li", {}, "Cài đặt: nhập key, xem số dư, bật tắt video trả tiền."), el("li", {}, "Chi phí: tiền đã chi và giới hạn mỗi ngày, mỗi tháng."),
      el("li", {}, "Việc cần xử lý: xác nhận khách nạp tiền (bật Nhận tiền tự động ở trang Giá và nhận tiền thì khoản đúng mã, đúng số được cộng sẵn), xem video lỗi và lý do, trả lời khách."), el("li", {}, "Video mẫu: gắn video cho từng loại và video hướng dẫn."), el("li", {}, "Giá và nhận tiền: đặt giá bán, tài khoản ngân hàng, quy định."), el("li", {}, "Trang của khách, ở cuối cột trái: xem đúng những gì khách thấy."))));
}
