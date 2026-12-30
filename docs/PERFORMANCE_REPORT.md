# PERFORMANCE REPORT

Máy: RTX 4060 Laptop 8 GB, i7-13650HX, RAM 15,7 GB. Đo ngày 30/12/2026, trình duyệt và vài ứng dụng khác vẫn mở.

## Thời gian tạo

| Video | Chuẩn, 30 bước | Nháp, 15 bước |
|---|---|---|
| 3 giây | khoảng 7 phút (suy ra) | **4 phút 11 giây** và **4 phút 17 giây** (đo) |
| 5 giây | **13 phút 21 giây** (đo, I2V) | khoảng 7 phút (suy ra) |

"Suy ra" là tính từ thời gian mỗi bước đã đo, chưa chạy trọn.

## Thời gian đi đâu (I2V 5 giây, 30 bước)

| Giai đoạn | Giây | VRAM đỉnh của Wan* |
|---|---|---|
| Đọc prompt | 10,8 | 6,27 GB |
| Đọc ảnh | 2,5 | 1,89 GB |
| Nạp model | 9,4 | 5,00 GB |
| Tạo hình, khoảng 23,4 giây mỗi bước | 701,9 | **6,41 GB** |
| Dựng khung hình | 69,4 | 5,73 GB |
| Lưu và đọc lại MP4 | 1,5 | |

*Đo ở lần chạy thử 5 bước cùng cấu hình; đỉnh chung của lần chạy trọn cũng là 6,41 GB. Cả GPU, gồm chương trình khác, đỉnh 7,55 GB.

RAM của Wan đỉnh khoảng 5,7 GB. RAM trống của máy từng xuống còn 1,6 GB, nên hãy đóng bớt ứng dụng nặng.

## Đã tối ưu

| Thay đổi | Trước | Sau |
|---|---|---|
| Nạp model thẳng lên GPU, clip thử 2 giây | 392 giây | 87 giây (gồm cả dòng dưới) |
| Dựng khung hình theo ô, clip thử 2 giây | 192 giây | 28 giây |
| Bỏ VAE khỏi GPU sau khi đọc ảnh, I2V 5 giây | khoảng 170 giây/bước | khoảng 31 giây/bước |
| Chia nhỏ FFN, I2V 5 giây | 7,37 GB, khoảng 31 giây/bước | 6,41 GB, khoảng 23 giây/bước |

## Kiểm soát tài nguyên

- Một video Wan mỗi lúc. Tiến trình chạy ở mức ưu tiên thấp; Studio trả lời trong khoảng 3 mili giây khi Wan đang chạy.
- Từ chối chạy khi trống dưới 6 GB VRAM, 3 GB RAM hoặc 1 GB ổ đĩa.
- Xong hoặc huỷ thì VRAM trở về mức ban đầu (đo khi huỷ: 6240 xuống 193 MiB).
- Wan im lặng quá 20 phút thì bị dừng và báo lỗi.

**Lưu ý:** khi thiếu VRAM, Windows thường mượn RAM thay vì báo lỗi, nên triệu chứng là rất chậm. Nếu mỗi bước lâu hơn 40 giây, hãy đóng game hoặc tab video rồi tạo lại.
