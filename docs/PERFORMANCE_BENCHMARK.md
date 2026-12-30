# PERFORMANCE BENCHMARK: Phase 04

Máy: RTX 4060 Laptop 8 GB, i7-13650HX, RAM 15,7 GB. Đo ngày 30/12/2026, trình duyệt và vài ứng dụng khác vẫn mở. Mọi số dưới đây là **đo thật**; chỗ nào suy ra đều ghi rõ. Số gốc nằm trong `benchmarks/phase04/`.

## Vì sao I2V chậm hơn T2V

**Không phải do Image to Video.** Cùng thời lượng thì hai chế độ nhanh như nhau:

| Một lần chạy model | T2V | I2V | Chênh |
|---|---|---|---|
| 73 khung (3 giây) | 6,20 giây | 6,36 giây | 3% |
| 121 khung (5 giây) | 11,53 giây | 11,71 giây | 2% |

Bài I2V cũ mất 13 phút 21 giây so với T2V 4 phút 11 giây vì hai lý do, đều do cấu hình bài đo:

1. **Dài hơn:** 5 giây so với 3 giây, mỗi bước lâu hơn 1,85 lần.
2. **Nhiều bước hơn:** 30 so với 15, gấp 2 lần.

Phần đọc ảnh chỉ thêm 2 tới 4 giây.

## Thời gian đi đâu

T2V 3 giây, 15 bước, bản Phase 03 đo lại trước khi sửa:

| Giai đoạn | Giây | GPU | Công suất | VRAM cả GPU | RAM trống thấp nhất |
|---|---|---|---|---|---|
| Khởi động | 14,0 | 3% | 9 W | 0,28 GB | 4,58 GB |
| Đọc prompt | 16,6 | 25% | 21 W | 6,61 GB | **0,51 GB** |
| Nạp model | 12,0 | 25% | 12 W | 5,23 GB | 4,34 GB |
| Tạo hình | 191,5 | 99% | 86 W | 6,29 GB | 4,18 GB |
| Giải mã | 45,3 | 93% | 71 W | 6,79 GB | 1,24 GB |
| Lưu MP4 | 2,0 | 8% | 18 W | 0,72 GB | |

**Nút thắt là phép tính trên GPU.** Lúc tạo hình GPU chạy 99% ở xung 2468 MHz, nên không còn gì để tăng tốc nếu giữ nguyên phép tính. CPU chỉ dùng khoảng 9%. Lúc đọc prompt, nút thắt là ổ đĩa (khoảng 0,87 GB/giây).

Bên trong một lần chạy model 121 khung (11,8 giây): self-attention 6,5 giây, FFN 3,6 giây, cross-attention 1,2 giây.

## Đã thử để nhanh hơn

| Cách | Kết quả đo | Quyết định |
|---|---|---|
| Đổi kiểu attention | Bản đang dùng (cuDNN) nhanh nhất: 11,7 giây so với 14,3. Flash không chạy được với PyTorch này | Giữ nguyên |
| Chia FFN 2 hoặc 8 phần thay vì 4 | 11,6 và 11,9 giây so với 11,7 | Giữ 4 |
| Nhân ma trận fp8 | Nhanh hơn 25%, hình lệch nhiều nhất (PSNR 22,1) | **Bỏ** |
| EasyCache 0,05 | Tạo hình nhanh hơn 36% ở T2V 3 giây, 50% ở I2V 5 giây. PSNR 27,4 và 29,5 | **Thêm thành lựa chọn riêng "Tăng tốc"** |
| EasyCache 0,10 | Nhanh hơn 53%, chim bị biến dạng | Bỏ |
| EasyCache 0,20 | Nhanh hơn 60%, chim và cánh vỡ hình | Bỏ |
| Dựng khung bộ đọc prompt không cấp bộ nhớ (meta) để đỡ tốn RAM | Lỗi, không chạy được | Bỏ |
| Dùng một tiến trình cho nhiều video | Bỏ được thời gian mở thư viện từ video thứ hai | **Dùng** |
| Nhớ kết quả đọc prompt | Prompt đã dùng không phải đọc lại (khoảng 16 giây) | **Dùng** |

So sánh tăng tốc: cùng prompt, cùng seed, T2V 3 giây 30 bước. Tạo hình bản gốc 372,9 giây; EasyCache 0,05 còn 238,2 giây (38 lần chạy model thay vì 60). PSNR càng cao càng giống bản gốc. Chế độ Tăng tốc mới so trên **hai cảnh**, nên cảnh nhiều chuyển động có thể khác hơn. Bốn video để tự xem nằm ở `benchmarks/phase04/compare/`.

Hai cách chưa làm vì cần bạn quyết:

- **Nâng PyTorch lên bản CUDA 13.0.** ComfyUI báo bản đó có phép tính tối ưu hơn. Phải tải và cài vào môi trường ComfyUI, chưa rõ nhanh hơn bao nhiêu.
- **Lưu sẵn model dạng fp8.** Bớt khoảng 5 giây nạp model mỗi video, tốn thêm khoảng 5 GB ổ đĩa.

## Chất lượng mặc định không đổi

Bản mới và bản Phase 03, cùng prompt, cùng seed, 15 bước: **73/73 khung hình giống nhau từng điểm ảnh**.

(Video T2V đầu tiên trong thư viện được tạo lúc 02:32, trước khi worker Phase 03 hoàn thiện lúc 03:05, nên hơi khác bản tạo lại bây giờ dù cùng seed: PSNR 30,4. Video I2V trong thư viện tạo sau đó và trùng hoàn toàn.)

## Sáu video thật liên tiếp qua hàng đợi

Chạy một mạch không nghỉ bằng cùng một worker. Tất cả hoàn thành, không lỗi, không lần nào phải thử lại vì thiếu VRAM.

| # | Video | Tổng | Nạp model | Tạo hình | Giải mã | VRAM đỉnh allocated / reserved / cả GPU | Nóng nhất |
|---|---|---|---|---|---|---|---|
| 1 | T2V 3 giây, 20 bước | 341,7 giây | 14,1 | 249,3 | 46,3 | 6,27 / 6,27 / 7,33 GB | 81 °C |
| 2 | I2V 5 giây, 30 bước | 796,0 giây | 14,4 | 702,0 | 71,3 | 6,18 / 6,41 / 7,55 GB | 77 °C |
| 3 | I2V 5 giây, 30 bước, **Tăng tốc** | **446,2 giây** | 14,0 | 351,7 | 71,2 | 6,20 / 6,41 / 7,55 GB | 78 °C |
| 4 | T2V 3 giây, 15 bước | 247,4 giây | 14,5 | 185,5 | 44,7 | 5,59 / 5,78 / 6,92 GB | 76 °C |
| 5 | T2V 3 giây dọc, 15 bước | 247,3 giây | 13,7 | 185,5 | 44,7 | 5,59 / 5,78 / 6,92 GB | 75 °C |
| 6 | I2V 3 giây, 15 bước | 255,2 giây | 14,1 | 189,6 | 44,8 | 5,62 / 5,90 / 7,04 GB | 76 °C |

Video 1 còn mất 6,2 giây mở thư viện và 18,8 giây đọc prompt của **cả loạt**. Vì vậy từ video 2 không phải đọc prompt nữa.

## Trước và sau

| | Phase 03 | Bây giờ | Thay đổi |
|---|---|---|---|
| T2V 3 giây, 15 bước, chạy riêng | 285,5 giây | 273,3 giây | Nhanh hơn 4% |
| T2V 3 giây, 15 bước, trong hàng đợi | 285,5 giây | 247,4 giây | Nhanh hơn 13% |
| I2V 5 giây, 30 bước, giữ nguyên chất lượng | 801 giây | 796 giây | Gần như không đổi |
| I2V 5 giây, 30 bước, Tăng tốc | 801 giây | 446 giây | Nhanh hơn 44%, hình có thay đổi |

- 801 giây là số do worker Phase 03 tự ghi, chưa tính vài giây mở tiến trình. Các số còn lại là tổng thời gian.
- Lần chạy T2V riêng của Phase 03 ghi 4 phút 11 giây. Khi đo lại cùng bản đó với công cụ đo thì là 285,5 giây, chủ yếu vì đọc prompt và nạp model chậm hơn. Chênh lệch vài phần trăm giữa hai lần chạy là bình thường, nên con số 4% không nên coi là chắc chắn.

**Kết luận:** ở cùng chất lượng, video dài gần như không nhanh hơn được trên GPU này. Tốc độ tăng rõ chỉ đến từ chế độ Tăng tốc.

## Chất lượng đã xem

Mỗi video được giải mã đủ khung và xem hình ở bốn thời điểm.

| # | Nhận xét |
|---|---|
| 1 | Đúng prompt, nét. Bố cục khác bản 15 bước dù cùng seed |
| 2 | 121/121 khung giống bản Phase 03 từng điểm ảnh |
| 3 | Bố cục và chuyển động như bản chuẩn (PSNR 29,5). **Hoa ở góc dưới bị nhoè và tối hơn về cuối** |
| 4 | Giống hệt bản đo của Phase 04 từng điểm ảnh |
| 5 | Đúng cảnh đèn trên sông đêm. Nhưng là đèn dầu chứ không phải đèn giấy, và có một bàn tay lọt vào khung |
| 6 | Giữ đúng ảnh gốc. **Có vệt trắng loé lên trên mặt trời quanh giây thứ nhất**. 15 bước chỉ nên dùng để nháp |

Thời gian dự kiến trong Studio được cập nhật theo bảng này. Các mức chưa đo trực tiếp (3 giây 30 bước, 3 giây Tăng tốc, 5 giây 20 bước, 5 giây 15 bước) là **ước tính** từ thời gian mỗi bước.
