"""Đổi lỗi kỹ thuật thành: mã lỗi, lời cho khách, và lời cho chủ Studio kèm việc cần làm."""
from __future__ import annotations

import re

# mã: (tên, lời cho khách, việc chủ nên làm)
REASONS = {
    "ND": ("Nội dung không được phép", "Mô tả có nội dung bị cấm. Hãy sửa mô tả rồi tạo lại.", "Xem lại prompt. Khách lặp lại nhiều lần thì nên khoá."),
    "FILE": ("File tải lên có vấn đề", "Ảnh hoặc file bạn chọn không dùng được. Hãy thử file khác.", "Kiểm tra định dạng, dung lượng và kích thước file."),
    "VI": ("Hệ thống tạm hết hạn mức", "Hệ thống tạm thời chưa tạo được. Quản trị viên đã được báo.", "Ví nhà cung cấp không đủ tiền. Nạp thêm rồi bảo khách tạo lại."),
    "GH": ("Hệ thống tạm hết hạn mức", "Hệ thống tạm thời chưa tạo được. Quản trị viên đã được báo.", "Đã chạm giới hạn chi mỗi ngày, mỗi tháng hoặc mỗi video do bạn đặt. Tăng ở trang Chi phí."),
    "HM": ("Hệ thống tạm hết hạn mức", "Hệ thống tạm thời chưa tạo được. Quản trị viên đã được báo.", "API Key đã hết hạn mức (quota). Tăng hạn mức ở trang nhà cung cấp."),
    "KEY": ("Hệ thống đang bảo trì", "Hệ thống tạm thời chưa tạo được. Quản trị viên đã được báo.", "API Key hoặc kết nối có vấn đề. Mở Cài đặt, bấm Kiểm tra kết nối."),
    "GIA": ("Giá vừa thay đổi", "Giá vừa thay đổi nên video chưa được gửi. Hãy tạo lại.", "Giá gốc đã đổi. Xem lại giá bán."),
    "MC": ("Máy chủ không tạo được video", "Máy chủ không tạo được video này. Hãy thử viết lại mô tả, hoặc thử lại sau.", "Xem lời báo gốc bên dưới. Thử lại với mô tả đơn giản hơn."),
    "TAI": ("Video đã xong nhưng chưa tải được", "Video đã tạo xong nhưng hệ thống chưa lấy về được. Quản trị viên đang xử lý.", "Mở video, bấm Tải lại video. Không mất thêm tiền, làm trong 7 ngày."),
    "RO": ("Chưa rõ kết quả", "Chưa xác nhận được kết quả. Quản trị viên đang kiểm tra.", "Xem mục Requests ở trang nhà cung cấp. Nếu không có video thì bấm Hoàn tiền."),
    "MANG": ("Mất kết nối", "Đường truyền bị gián đoạn. Hãy thử lại sau ít phút.", "Kiểm tra mạng của máy chạy Studio."),
    "TAT": ("Hệ thống khởi động lại", "Hệ thống khởi động lại khi video chưa được gửi. Bạn tạo lại nhé.", "Không cần làm gì, tiền của khách đã được trả lại."),
    "MAY": ("Máy tạo video gặp lỗi", "Máy tạo video gặp lỗi. Hãy thử lại sau.", "Xem thông báo gốc và VRAM ở trang Hàng đợi."),
    "KHAC": ("Lỗi khác", "Có lỗi khi tạo video. Quản trị viên đã được báo.", "Xem thông báo gốc bên dưới."),
}
_MODERATED = re.compile(r"moderat|policy|policies|safety|unsafe|nsfw|sensitive|prohibited|inappropriate|flagged", re.I)


def classify(text: str, cloud: dict | None = None, provider: str = "") -> str:
    cloud, text = cloud or {}, text or ""
    remote = str(cloud.get("remote_error") or "")
    if "Đã chặn" in text or _MODERATED.search(f"{remote} {text}"):
        return "ND"
    if cloud.get("remote_status") in ("failed", "expired"):
        return "MC"
    if "chưa tải được video" in text or "không còn tìm thấy video" in text:
        return "TAI"
    if (cloud.get("charge") or {}).get("state") == "unknown":
        return "RO"
    for code, pattern in (("TAT", r"khởi động lại|bị tắt khi"), ("GH", r"[Vv]ượt giới hạn"), ("HM", r"quota"), ("VI", r"[Ss]ố dư"),
                          ("GIA", r"Giá đã đổi|Bảng giá|xác nhận mức chi phí"), ("KEY", r"API Key|Chưa dùng được|khoá API|chế độ thử|Lượt thử"),
                          ("FILE", r"[Ff]ile|[Ảả]nh|âm thanh tham chiếu"), ("MANG", r"kết nối|HTTP 5|quá nhiều lần|mạng|phản hồi")):
        if re.search(pattern, text):
            return code
    return "MAY" if provider == "wan" else "KHAC"


def of(job: dict) -> dict | None:
    """Lý do của một tác vụ hỏng hoặc bị hệ thống huỷ. None nếu khách tự huỷ hoặc không có lỗi."""
    restarted = job["status"] == "cancelled" and "khởi động lại" in (job["error"] or "")
    if job["status"] != "failed" and not restarted:
        return None
    code = classify(job["error"], job["cloud"], job["provider"])
    title, customer, fix = REASONS[code]
    return {"code": code, "title": title, "customer": customer, "fix": fix}
