# PROVIDER COMPARISON — Phase 01

Ngày: 30/12/2026. Mức tin cậy: **[G]** đọc trực tiếp từ nhà cung cấp, **[B3]** nguồn bên thứ ba, **[M]** đo trên máy này.

## 1. Bảng so sánh

| Phương án | Có Muse Video 2 | Giá | Miễn phí | Cách trả | Rủi ro chính |
|---|---|---|---|---|---|
| **Meta chính chủ** | Có [G] | 0,08 USD/giây [G] | Không tìm thấy [G] | Trả sau, trừ thẻ [G] | Không có trần chi cứng, không hoàn tiền [G]; Việt Nam chưa xác nhận |
| **fal.ai** | Có, 5 endpoint [G] | 0,08; giảm còn 0,04 tới nửa đêm 01/01/2027 giờ Thái Bình Dương [G] | Có thể có credit khuyến mãi [G], không công bố mức cố định [B3] | Mua credit trước, hạn 365 ngày, không hoàn [G] | Thêm một bên giữ dữ liệu; lỗi đầu vào vẫn có thể bị tính tiền [G] |
| **OpenRouter** | Có [G] | Từ 0,08 USD/giây [G] | Không thấy model video miễn phí [B3] | Nạp trước, phí thẻ 5,5%, tối thiểu 0,80 USD [B3] | Phí nạp cao khi nạp ít |
| **Runware** | Có [G] | Ví dụ trên trang: 0,80 USD một clip [G] | 2 hoặc 15 USD, nguồn mâu thuẫn [B3] | Chưa xác minh | Chưa đọc điều khoản |
| **BeatAPI** | Tự nhận là có [B3] | Tự nhận 0,01 USD/giây [B3] | Chưa rõ | Chưa rõ | Rẻ hơn giá gốc 8 lần, không rõ nguồn. Không khuyên dùng |
| **thuymmo.shop** | Bán `muse-video`, không nêu phiên bản [G] | 4 credit + 1 credit/giây [G] | Không | Nạp ví QR | Không rõ nguồn; có thể ngừng bất cứ lúc nào |
| **muse2api / moonreel** | Qua web muse.ai | Không phí API | Dùng hạn mức tài khoản | Không | Trái điều khoản, dễ hỏng. Xem mục 2 |
| **Wan 2.2 5B local** | Không, model khác | Chỉ tiền điện | **Có, không giới hạn lượt** [M] | Không | Chất lượng thấp hơn, chậm |

Replicate: chưa có Muse Video 2 tính tới 19/12/2026 [B3].

## 2. muse2api và moonreel

**muse2api** (MIT, khoảng 2.900 sao): chạy trình duyệt ẩn, đăng nhập bằng cookie, điều khiển trang muse.ai và bọc thành API chuẩn OpenAI. Có xoay vòng nhiều tài khoản và tự đổi tài khoản khi hết hạn mức.

**moonreel** (MIT, 86 sao, v0.8.0): ứng dụng làm video ngắn đầy đủ: kịch bản, nhân vật, từng cảnh, phụ đề, giao diện tiếng Việt. Phần tạo video đi hoàn toàn qua muse2api.

### Tính ổn định: thấp
- Ngày 27/10/2026 muse.ai đổi cookie làm muse2api hỏng. moonreel phải kèm bản vá.
- Ghi chú phát hành liên tục sửa lỗi mất video, hết hạn mức tuần, phải đăng nhập lại.

### Rủi ro điều khoản: cao
- Điều khoản Muse (hiệu lực 22/12/2026) cấm dịch ngược Muse và cấm tạo tài khoản hàng loạt hoặc tự động. muse2api tự mô tả là dịch ngược.
- Meta có thể cảnh báo, tạm ngưng hoặc khoá Muse **và các sản phẩm Meta liên quan**.
- README của moonreel tự nhận việc này có thể trái điều khoản.
- Cookie phiên cho người giữ nó quyền dùng tài khoản.

**Đánh giá: không dùng để tạo video.** Chưa cài, chưa chạy, không dùng cookie nào.

**Phần có thể học từ moonreel:** luồng kịch bản → duyệt → từng cảnh → ghép, và lớp `GenerationProvider` để đổi nhà cung cấp. Giấy phép MIT cho phép dùng lại mã nếu giữ thông báo bản quyền; cần xem thêm `THIRD_PARTY_NOTICES.md`.

## 3. Cổng bán lại

Điều khoản Meta cấm bán lại quyền truy cập hoặc cung cấp qua cổng API nếu không có văn bản cho phép. fal gắn nhãn "Partner" cho model này. Chưa thấy bằng chứng thuymmo.shop hay BeatAPI được phép.

## 4. App Muse dùng thủ công

App Muse có mức miễn phí theo tuần, Meta không công bố con số [B3]. Một nguồn liệt kê 5 nước: Mỹ, Canada, Nhật, Singapore, Úc; **không có Việt Nam** [B3]. Đây là đường dùng Muse Video miễn phí hợp lệ duy nhất tìm thấy, nhưng không có API và có thể chưa mở cho bạn.

## 5. Phương án local

Wan 2.2 5B đã chạy được trên máy này [M]: các clip 2 giây 1280x704 đã tạo trước đây. Hạn chế đã thấy: hình trôi khỏi bố cục ban đầu, job thứ hai làm ComfyUI sập nên phải mở lại server cho mỗi job. Không có âm thanh.

## 6. Khuyến nghị

1. **Mặc định:** provider giả lập (mock) để làm app, 0 đồng.
2. **Miễn phí thật:** Wan 2.2 local, chất lượng thấp hơn.
3. **Khi chấp nhận trả tiền:** fal.ai, vì mua credit trước và tài khoản bị khoá khi số dư xuống dưới ngưỡng. Cần kiểm tra tự động nạp đang tắt. Meta chính chủ là lựa chọn thứ hai.
4. **Không tích hợp:** muse2api, thuymmo.shop, BeatAPI.

## Nguồn

- https://fal.ai/muse-video-2
- https://fal.ai/docs/documentation/model-apis/faq
- https://fal.ai/legal/terms-of-service
- https://openrouter.ai/meta/muse-video-2
- https://runware.ai/models/meta-muse-video-2
- https://github.com/siri2moon/moonreel
- https://github.com/czg86389-hub/muse2api
- https://muse.ai/terms
- https://dev.meta.ai/legal/terms-of-service
- https://thuymmo.shop/#api
- Bên thứ ba: https://beatapi.io/blog/muse-video-2-api-pricing, https://promptspend.com/providers/meta/free/, https://www.bitdoze.com/muse-ai-meta-agent/, https://felloai.com/muse-video-2/
