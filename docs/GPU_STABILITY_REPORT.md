# GPU STABILITY REPORT: Phase 04

Đo ngày 30/12/2026 trên RTX 4060 Laptop 8 GB. Mọi số là đo thật. Số gốc: `benchmarks/phase04/memory_check.json` và `queue_run.json`.

## Ba con số VRAM khác nhau

| Tên | Nghĩa |
|---|---|
| **allocated** | Phần tensor đang thật sự chiếm |
| **reserved** | Phần PyTorch đang giữ, gồm cả chỗ trống để dùng lại. Luôn lớn hơn hoặc bằng allocated |
| **Cả GPU** | Mọi chương trình trên máy, theo Windows và driver. Luôn cộng thêm khoảng 1,06 GB mà PyTorch không tính |

Reserved cao không có nghĩa là rò bộ nhớ. Dấu hiệu rò là **allocated sau khi xong tăng dần** qua từng video. Trang Hàng đợi hiện cả ba, ở bốn thời điểm: trước, hiện tại, cao nhất, sau.

## Vòng đời VRAM của một video

T2V 3 giây, 15 bước, đơn vị GB:

| Giai đoạn | allocated cao nhất | reserved cao nhất |
|---|---|---|
| Trước khi chạy | 0,00 | 0,00 |
| Đọc prompt | 6,27 | 6,27 |
| Nạp model | 4,85 | 5,00 |
| Tạo hình | 5,59 | 5,78 |
| Giải mã | 4,47 | 5,77 |
| **Sau khi xong** | **0,09** | **0,10** |

- Mỗi giai đoạn chỉ giữ một model lớn trên GPU. Bộ đọc prompt, model tạo hình và VAE lần lượt vào rồi ra.
- `gc.collect()` và `empty_cache()` chỉ gọi khi đổi giai đoạn hoặc khi xử lý hết VRAM, không gọi mỗi bước.
- Trước mỗi video, worker kiểm tra VRAM và RAM trống. Thiếu thì báo rõ và không chạy.
- Hết việc 15 giây thì worker tự tắt. Bị huỷ, lỗi, hoặc còn hơn 0,3 GB không trả được thì tắt ngay để Windows thu hồi.
- Studio chỉ dọn bộ nhớ của worker do chính nó mở. Không đụng tới chương trình khác.

## Giữ model trên GPU: đã thử, không dùng

| Cách | Giải mã | Tổng, video 2 bước | Kết quả |
|---|---|---|---|
| **Đang dùng:** đưa model ra trước khi giải mã | 44,2 giây | 85,6 giây (video thứ hai) | Ổn định |
| Giữ model, giải mã ô nhỏ | 134,1 giây | 187,1 giây (video đầu) | Chậm hơn 90 giây để tiết kiệm 13 giây nạp model |
| Như trên, video kế tiếp | | | Không chạy: RAM chỉ còn 2,5 GB |
| Giữ model, giải mã ô thường | | Quá 300 giây, đã dừng | Không chạy nổi trong 8 GB |

Vậy trên máy 8 GB, nạp lại model cho mỗi video là cách nhanh hơn. Những gì được giữ lại giữa hai video là thư viện đã mở và kết quả đọc prompt.

## Khi có lỗi

Chạy với worker thật. Các tình huống thiếu bộ nhớ được tạo bằng cách nâng ngưỡng hoặc giới hạn phần VRAM được dùng.

| Tình huống | Kết quả |
|---|---|
| Thiếu VRAM trước khi chạy | Báo còn bao nhiêu, cần bao nhiêu |
| Thiếu RAM trước khi chạy | Như trên |
| Không thấy GPU | Báo kiểm tra driver |
| Hết VRAM lúc tạo hình, chỉ cho dùng 66% VRAM | Tự dọn và thử lại một lần. Vẫn thiếu nên báo lỗi rõ, không treo |
| Chỉ cho dùng 60% VRAM | Báo lỗi rõ, không treo |
| Đóng và mở lại phần theo dõi khi đang tạo | Theo dõi tiếp đúng bước đang chạy |
| Huỷ khi đang tạo hình | Dừng trong 0,2 giây. VRAM cả GPU từ 6366 về 320 MiB, bằng lúc đầu |

### Giới hạn của việc tự thử lại

Khi hết VRAM, worker dọn bộ nhớ rồi thử lại một lần. **Chưa lần thử lại nào thành công trên GPU thật**, ở cả hai mức 66% và 70% (mức 60% hết VRAM ngay lúc nạp model). Lý do: lúc tạo hình, mức cao nhất đến từ phép attention, còn cách thử lại chỉ chia nhỏ phần FFN nên không hạ được mức đó. Vì vậy việc thử lại chỉ có thể giúp khi thiếu VRAM **tạm thời**, ví dụ chương trình khác vừa trả lại GPU. Điều này chưa được thử.

Trong thực tế, bước kiểm tra trước khi chạy là lớp bảo vệ chính. Video 3 giây cần khoảng 5,6 GB cho tensor, 5 giây cần khoảng 6,2 GB.

## Sáu video liên tiếp: VRAM không tăng dần

| Sau video | allocated | reserved | Cả GPU |
|---|---|---|---|
| 1 | 0,09 | 0,10 | 1,24 |
| 2 | 0,09 | 0,10 | 1,24 |
| 3 | 0,09 | 0,10 | 1,24 |
| 4 | 0,09 | 0,10 | 1,24 |
| 5 | 0,09 | 0,10 | 1,24 |
| 6 | 0,09 | 0,10 | 1,24 |

Theo `nvidia-smi`: trước cả loạt 320 MiB, sau khi worker tự tắt 321 MiB. Tổng thời gian khoảng 39 phút, nhiệt độ cao nhất 81 °C, không lỗi và không treo.

RAM là điểm yếu còn lại: lúc đọc prompt, RAM trống có lúc chỉ còn 0,5 tới 0,8 GB trên máy 15,7 GB. Nên đóng bớt ứng dụng nặng trước khi chạy. Chưa thử chạy nhiều giờ liền.
