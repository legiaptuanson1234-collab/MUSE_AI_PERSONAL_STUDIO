# AUDIO VALIDATION REPORT

Ngày 30/12/2026. **Video ArgoLink thật đầu tiên có tiếng:** AAC 48 kHz, 2 kênh, dài 4 giây, đỉnh +2,4 dB. Đỉnh trên 0 dB nghĩa là chỗ to nhất có thể hơi rè.

Các file mẫu dưới đây do Studio tự tạo, không phải do AI tạo.

Studio không tin lời báo của máy chủ mà giải mã cả file bằng PyAV có sẵn trong ComfyUI, rồi đo mức âm thanh cao nhất.

| File mẫu, 1280×720, 24 fps, 4 giây | Kết quả đọc được | Studio hiện |
|---|---|---|
| Có tiếng | 96 khung hình, AAC 48 kHz 2 kênh, đỉnh -6,6 dB | Có, đã kiểm tra |
| Không có đường tiếng | 96 khung hình, không có tiếng | THIẾU: file không có tiếng, vẫn giữ video |
| Có đường tiếng nhưng im lặng | Có đường AAC, không có mức âm | Có đường tiếng nhưng gần như im lặng |
| Bạn tắt âm thanh | Không có tiếng | Tắt theo lựa chọn |
| File bị cắt hoặc hỏng | Không giải mã được | Coi là tải lỗi, tải lại |

Ngưỡng im lặng là -60 dB, do Studio chọn.

Nếu máy không có Python của ComfyUI, Studio vẫn đọc cấu trúc file và ghi rõ là chưa giải mã, không báo là đã kiểm tra tiếng.

Studio không đánh giá được nội dung âm thanh. Muse Video 2 tự chọn tiếng, không đảm bảo có lời thoại hay âm thanh cụ thể. Bạn cần tự nghe.
