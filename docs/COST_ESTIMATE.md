# COST ESTIMATE — Phase 01

Ngày: 30/12/2026. Chi phí Phase 01: **0 đồng**.

Quy đổi giả định **1 USD = 26.300₫**, chưa đối chiếu tỷ giá ngân hàng. Chưa gồm thuế và phí thẻ quốc tế.

## 1. Prompt và ảnh tham chiếu

| Nhà cung cấp | 5 giây | 10 giây | 15 giây |
|---|---|---|---|
| Meta chính chủ (0,08 USD/giây) | 0,40 USD ≈ 10.520₫ | 0,80 USD ≈ 21.040₫ | 1,20 USD ≈ 31.560₫ |
| fal.ai, giá thường | 0,40 USD | 0,80 USD | 1,20 USD |
| fal.ai, giảm 50% tới 01/01/2027 | 0,20 USD ≈ 5.260₫ | 0,40 USD ≈ 10.520₫ | 0,60 USD ≈ 15.780₫ |
| OpenRouter, gồm phí thẻ 5,5% | 0,42 USD | 0,84 USD | 1,27 USD |
| Wan 2.2 local | Tiền điện | Phải ghép nhiều đoạn | Phải ghép nhiều đoạn |

OpenRouter: phí nạp tối thiểu 0,80 USD theo nguồn bên thứ ba, nên nạp 5 USD mất 5,80 USD.

Để đối chiếu, không khuyến nghị: thuymmo.shop tính 9 / 14 / 19 credit, khoảng 160₫ / 249₫ / 338₫ ở gói 1.000 credit giá 17.800₫.

## 2. Có video đầu vào (ví dụ clip Blender)

Meta và fal tính cả giây đầu vào. Bảng này giả định đầu vào dài bằng đầu ra, giá 0,08 USD/giây.

| | 5 giây | 10 giây | 15 giây |
|---|---|---|---|
| Đầu vào + đầu ra | 0,80 USD ≈ 21.040₫ | 1,60 USD ≈ 42.080₫ | 2,40 USD ≈ 63.120₫ |

Clip đầu vào phải dài ít nhất 4 giây. Mức thấp nhất là 4 + 4 giây = 0,64 USD.

## 3. Làm lại nhiều lần

Mỗi lần tạo lại là một lần trả tiền. Với clip 10 giây, chỉ dùng prompt/ảnh, giá thường:

| Số lần thử | Chi phí |
|---|---|
| 1 | 0,80 USD ≈ 21.040₫ |
| 3 | 2,40 USD ≈ 63.120₫ |
| 5 | 4,00 USD ≈ 105.200₫ |

Một phút phim gồm 6 clip, mỗi clip thử 3 lần: 14,40 USD ≈ 378.720₫.

## 4. Chống phát sinh chi phí

1. Provider mặc định là giả lập, không gọi mạng.
2. Chế độ trả tiền tắt sẵn, phải tự bật.
3. Hiện giá trước mỗi lần tạo và bắt xác nhận.
4. Trần chi theo ngày và theo tháng. Vượt trần thì app từ chối gửi.
5. Không tự gửi lại job lỗi.
6. Lưu `video_id` ngay sau khi tạo để không gửi trùng.

Trần trong app chỉ chặn request gửi từ app. Nếu lộ key, người khác vẫn dùng được. Meta xác nhận **không có trần chi cứng**, chỉ có email cảnh báo. Vì vậy fal (mua credit trước) an toàn hơn về chi phí so với Meta (trả sau).
