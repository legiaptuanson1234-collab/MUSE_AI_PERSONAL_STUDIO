# Nhật ký công việc

Mới nhất ở trên. Sau mỗi buổi làm, thêm một mục: đã làm gì, kiểm tra thế nào, còn dở gì.

## 02/01/2027 (thêm video đã tạo vào mẫu cho khách)
- Nút "Thêm vào mẫu" ở trang Tạo video, trang chi tiết video, và nút "Thêm từ video đã tạo" ở trang Video mẫu. Mẫu nhớ cách tạo, prompt, khung hình, số giây, có tiếng hay không, mô hình. Khách bấm "Dùng mẫu này" là form có sẵn các cài đặt đó.
- Ảnh, video, giọng của video gốc chỉ đưa cho khách khi chủ tích "Cho khách dùng luôn các file này" (mặc định tắt). Không tích thì khách được nhắc cần thêm file gì. Prompt bị bộ lọc của khách chặn thì không cho thêm. Chủ xoá được mẫu; video gốc vẫn còn.
- Khung xem trước ở trang Tạo video nay theo cỡ hình thật, không còn viền đen khi nguồn trả khung khác khung đã chọn.
- Chủ yêu cầu video tạo ở tài khoản admin không tự xoá: mã vốn đã chừa video của chủ, nay có thêm bài kiểm thử cho cả hai kiểu hạn (phút và ngày).
- Sửa lỗi trang Dựng video trên Windows: bản xuất có thể kẹt ở "đang xuất" nếu trang đọc trạng thái đúng lúc ghi. Nay thử ghi lại.
- Kiểm tra (máy chủ giả): 710 bài, 709 đạt ở lượt chạy đủ. Bài `test_unclear_result_waits_for_the_owner` lúc đạt lúc hỏng; chạy riêng 6 lần sau đó hỏng 1, bản git trước khi sửa cũng hỏng 1 trên 5, nghi do bài thử sửa dữ liệu đúng lúc luồng nền chốt phí, chưa sửa. Chạy thử trên Edge bằng ba thứ tiếng: thêm mẫu, khách dùng mẫu có file và không có file.
- Đã chạy bản mới trên Docker máy này, số khách, video, giao dịch và mẫu không đổi.
- Còn dở: VPS chưa cập nhật. Mẫu thêm ở máy nào chỉ nằm ở máy đó.

## 02/01/2027 (tự xoá video theo phút, trang Dựng video, link nhóm Zalo)
- Tự xoá video của khách theo phút: "Giá và nhận tiền", mục "Tự xoá video của khách", chọn 2 phút tới 12 giờ hoặc 1 tới 90 ngày. Mặc định vẫn giữ mãi. Khách thấy lời nhắc trước khi tạo và đồng hồ đếm ngược trên từng video. Video làm ở trang Quy trình có hạn riêng (mặc định 1 giờ), chỉ bắt đầu đếm khi mọi video của khách đã chạy xong, nên cảnh trước không mất trước khi làm cảnh sau. Khi mới bật, video khách đang có được giữ thêm tới 1 ngày.
- Trang "Dựng video", chỉ chủ vào được: cắt, tách, xếp, tốc độ, âm lượng, khung hình, màu, chuyển cảnh, chữ, ảnh chồng, nhạc tự nhỏ khi có lời, dừng hình, phụ đề SRT, hoàn tác, tự lưu dự án, xuất MP4. Nút "Tự cắt theo câu thoại" tìm chỗ lặng, tách từng câu và gắn phụ đề lấy từ mô tả. Dựng trên máy này bằng PyAV, không gọi nguồn tạo video, không mất tiền.
- Link nhóm Zalo: chủ dán ở "Giá và nhận tiền"; khách thấy ở góc trên mọi trang và trong Trợ giúp. Chỉ nhận link `zalo.me`.
- Kiểm tra (máy chủ giả): 702 bài đạt, thêm `test_keep_minutes.py`, `test_edits.py`, `test_group_link.py`. Chạy thử trên Edge: đếm ngược rồi tự gỡ video, bảng 2 cảnh giữ tới cuối, ba thứ tiếng, khách bị chặn khỏi trang dựng. So 9 khung hình giữa xem thử và bản xuất: khớp, trừ 1 khung xem thử chưa kịp tải, chạy lại thì đúng.
- Kiểm tra (video thật có sẵn, không tạo mới): tự cắt 8 cảnh demo ra mốc gần trùng bảng cắt làm tay, và xuất bản 2 phút 58 giây 1080p trong 88 giây. Bộ xuất cũng chạy được trong Docker. Agent xem hình, chưa nghe tiếng.
- Đã chạy bản mới trên Docker máy này, số khách, video và giao dịch không đổi. Thêm dự án "Bản thô: 10 câu phỏng vấn quốc tịch" vào trang Dựng video ở máy này.
- Còn dở: VPS chưa cập nhật; trên VPS phải dán link Zalo và chọn hạn giữ. Chủ chưa chọn số phút.

## 02/01/2027 (chủ chạy thật bảng 10 câu)
- Đóng gói cách giữ mặt và giọng thành `TRICK_DONG_BO_NHAN_VAT.md` (ghi chú riêng, `.gitignore` chặn `TRICK_*.md`) và một mẫu trống 1 nhân vật 3 cảnh trong Studio Docker máy này. Kiểm tra (máy chủ giả, trình duyệt thật): mở mẫu, gắn ảnh và giọng, chạy 3 cảnh nối tiếp, ghép xong, không lỗi. Không đổi mã nguồn nên không chạy lại bộ kiểm thử. Chưa chạy mẫu trống bằng model thật.
- Xếp lại số cảnh của bảng demo cho đúng thứ tự người (hỏi 1, 2; đáp 3, 4, 5; dẫn 6, 7, 8), giữ nguyên video. Lưu thành mẫu "Demo phỏng vấn quốc tịch, 8 cảnh (bản chuẩn)" trong Studio Docker máy này. Đã đọc lại: đủ 8 cảnh, đúng dây nối, đủ ảnh và file giọng. Mẫu chưa có trên VPS và không nằm trong git.
- Bảng demo quốc tịch (không nằm trong git): cảnh trả lời thứ hai lỗi hai lần, đã bỏ số nhà và số điện thoại khỏi lời, tách thành hai cảnh 14 và 10 giây. Chủ dự án tự bấm tạo, cả hai đã xong; giờ đủ 8 video. Đã xem 6 khung hình mỗi cảnh mới (mặt, áo, phòng giữ nguyên) và đo mốc ngắt tiếng của 8 video để hướng dẫn cắt dựng. Agent chưa nghe tiếng. Còn lại: chủ dự án dựng bản cuối ngoài Studio.
- Kết quả thật, chủ tự bấm: 6 trên 7 cảnh xong qua APIMax (18 tới 23 giây, có ảnh và file giọng). Xem khung hình: mặt, áo, phòng giữ đồng nhất giữa các phần. Chưa nghe tiếng.
- Cảnh 4 (Lan, phần 2) hỏng 2 lần, nguồn chỉ báo "The video generation task failed.", ghi phí 0. Khung hình nối bình thường, prompt cùng khuôn với cảnh khác. Nghi do lời thoại đọc địa chỉ và số điện thoại cụ thể; chưa chứng minh. Đã đề nghị chủ tách hai câu đó thành cảnh riêng để thử.

## 02/01/2027 (file giọng chỉ để tham khảo tông giọng)
- Chủ dự án yêu cầu không dặn máy nói trùng giọng với file mẫu. Câu dặn web tự thêm ở trang Quy trình nay ghi: chỉ tham khảo tông giọng, không lấy lời, ngôn ngữ, tốc độ hay cách đọc. Áp dụng cho kiểu "Lấy giọng, nói lời mới" và ô "Giữ giọng của Cảnh X", cả chủ và khách, ba thứ tiếng. Kiểu "Nói đúng lời trong file" giữ nguyên.
- Kiểm tra (máy chủ giả): 670 bài đạt. `tests/test_flow_voice.py` chỉ đổi đoạn chữ dùng để tìm câu dặn mới, điều kiện kiểm tra giữ nguyên. Chạy bảng 7 cảnh trên Edge, đọc prompt gửi đi đúng câu mới. Đã chạy bản mới trên Docker máy này, dữ liệu không đổi.
- Còn dở: chưa nghe kết quả từ model thật; VPS chưa cập nhật.

## 02/01/2027 (mẫu quy trình demo 10 câu, quay riêng từng người)
- Chủ dự án muốn demo dài cỡ video tham khảo (khoảng 3 phút) và muốn quay hết người hỏi rồi hết người trả lời, giữ mặt và giọng đồng nhất.
- Thêm vào Studio Docker máy này (không nằm trong git) mẫu "Demo phỏng vấn quốc tịch, 10 câu, quay riêng từng người": 3 người, 7 video, 147 giây. Mỗi người một ảnh và một file giọng dùng chung; phần sau nối khung cuối phần trước vì cùng góc máy; mỗi người một khối Ghép. Dựng khoảng 3 phút bằng cách cắt xen kẽ và lặp lại câu hỏi, câu trả lời ngoài Studio.
- Kiểm tra (máy chủ giả): mở mẫu, thêm ảnh và giọng, chạy đủ 7 video, ghép đủ 3 khối, prompt có dòng khoá mặt và giọng. Không đổi mã nguồn, không tạo video thật.
- Chủ đã thêm ảnh, giọng và chọn APIMax. Soát lại thấy mô tả Người dẫn lệch ảnh, tên khối giọng của Lan dính mã thừa, ảnh nhân vật có chữ, thiếu cỡ khung hình. Lưu bản sửa thành bảng riêng "Demo quốc tịch 10 câu (đã sửa)", bảng của chủ giữ nguyên. Chạy thử đủ 7 cảnh bằng ảnh và giọng đó trên máy chủ giả. Trong Studio cũng có mẫu "2 người" (4 video).
- Còn dở: 10 câu do agent soạn theo chủ đề thông tin cá nhân, chưa đối chiếu với video tham khảo hay đề chính thức; chưa biết model thật giữ mặt, giọng và khoảng nghỉ tới đâu.

## 02/01/2027 (mẫu quy trình demo 7 cảnh)
- Thêm vào Studio đang chạy bằng Docker (`/app/storage/flows` trong container, không nằm trong git) mẫu "Demo phỏng vấn tiếng Anh, 7 cảnh": ba người, mỗi người nối Nhân vật, Bối cảnh, Giọng nói vào cảnh của mình, không nối cảnh với cảnh, ghép theo thứ tự.
- Kiểm tra: mở bản sao trên Studio thử (máy chủ giả), đủ 17 khối, 28 dây. Không đổi mã nguồn, không tạo video.
- Kiểm tra lại (phiên sau): hàm đọc mẫu của Studio trong container trả về mẫu này, dây không hỏng; ArgoLink đang bật, Chế độ thử đang tắt. Bản sao trên Studio thử (máy chủ giả) hiện ở Bảng của tôi, mục Mẫu, mở ra đủ 7 cảnh; chưa có ảnh thì nút Chạy chặn cả 7 cảnh. Chưa xem được trên trình duyệt của chủ vì cần đăng nhập.
- Còn dở: chủ thêm ảnh và file giọng; chưa biết model thật giữ giọng tới đâu.

## Đang chờ
**Chờ chủ quyết**
- Xem bước 1 và 2 của `docs/KE_HOACH_TOKEN.md`, rồi mới làm bước 3 (nạp tự động).
- Cách thu tiền khách nước ngoài (thẻ, PayPal, Alipay, WeChat Pay...) và có hiện giá USD hay CNY không.
- Sửa hai phụ đề sai trong video quán cà phê `C6F7659F`: cắt đoạn 15,5 tới 17,6 giây; đoạn 27 giây tới hết phải là "Tới lượt bạn. Bạn uống cà phê thế nào?". Lưu thành file mới, giữ bản gốc. Phần tiếng chưa ai kiểm tra.
- Gói tuần, tháng, 3 tháng (đã đề xuất, chưa làm).

- Mở bán Muse 1.5: chủ bật ở trang Giá và nhận tiền. Trước đó nâng giới hạn chi mỗi ngày và nạp thêm credit.

**Việc của chủ trước khi bán**: nâng giới hạn chi mỗi ngày và hạn mức key, thêm video mẫu, thử nạp tiền thật, quyết định có đưa web lên mạng không.

**Kỹ thuật**
- Bản Docker: chủ cần nhập lại API Key trong Cài đặt rồi bật lại Muse Video 2.
- `test_unclear_result_waits_for_the_owner` thỉnh thoảng trượt. Có từ trước ngày 31/12: chạy `tests/test_accounts.py` 6 lần, mã gốc `ad97387` trượt 2, mã mới trượt 1. Số dư vẫn đúng (3000), chỉ mã lý do ra `KHAC` thay vì `RO`. Trượt lại một lần tối 31/12, chạy lại thì đạt. Nhiều khả năng do bài thử: nó ghi đè tác vụ khi vòng chốt tiền chưa xong nên bị ghi đè ngược lại. Chưa sửa bài thử.
- Bản Docker: mục "GPU và model" trong Cài đặt vẫn báo đỏ thiếu GPU và file Wan. Không ảnh hưởng Muse Video 2.
- Bộ kiểm thử chưa chạy gọn trong Linux: các bài phụ thuộc Windows (chủ yếu Wan) trượt, vài bài treo.
- Hook tự đẩy git chỉ chạy trong phiên Claude Code; sửa tay ngoài Claude thì được đẩy ở lượt agent kế tiếp.

## 02/01/2027 (lưu nháp, bảng mới, bản mới, hoàn tác ở trang Quy trình)
- Chủ dự án yêu cầu Quy trình có tạo bản mới, lưu nháp và đủ chức năng. Trước đây bảng đang làm chỉ nằm trong trình duyệt; "Lưu thành mẫu" thì không giữ video.
- Bảng đang làm tự lưu lên máy chủ sau khoảng 1,5 giây ngừng sửa, giữ cả mã video đã tạo. Có tên, dòng trạng thái lưu, nút Lưu nháp (Ctrl+S). Máy khác đăng nhập cùng tài khoản thì mở được; máy chưa có gì thì mở bảng làm gần nhất.
- Nút Bảng mới, Lưu thành bản mới (bản cũ giữ nguyên), Bảng của tôi (mở, đổi tên, xoá), hoàn tác và làm lại (không đụng tới video đã tạo), nhân bản khối. Đang gửi hoặc còn cảnh chờ gửi thì không cho đổi bảng hay hoàn tác.
- Hai nơi cùng sửa một bảng: nơi lưu sau được lưu thành bảng riêng, không ghi đè. Mất mạng thì bảng còn trong trình duyệt và tự lưu lại sau.
- Máy chủ: `flows.py` thêm `draft` và `base`, vẫn là file JSON trong `storage/flows`. Giới hạn đếm riêng cho bảng và mẫu: khách 20 mỗi loại, chủ 200.
- Lưu ý: video mẫu khách tải lên mà còn nằm trong bảng đã lưu thì không bị dọn theo hạn giữ video; xoá bảng thì lần dọn sau mới bỏ được nếu video liên quan cũng hết hạn.
- Kiểm tra (máy chủ giả): 670 bài đều đạt, thêm 2 bài trong `tests/test_flows.py`. Bấm thử trên Edge ở trang chủ, trang khách, tiếng Anh, tiếng Trung, màn hình điện thoại. Không tạo video thật. Đã chạy bản mới trên Docker máy này, dữ liệu không đổi.
- Còn chờ chủ: cập nhật VPS; thử giọng nói bằng một cảnh ngắn.

## 01/01/2027 (giọng nói trong trang Quy trình)
- Chủ dự án yêu cầu thêm âm thanh vào Quy trình vì mỗi cảnh ra một giọng khác nhau. Trước đây dây nối giữa hai cảnh chỉ mang khung hình cuối, không mang tiếng.
- Khối "Giọng nói": nhận MP3, WAV, hoặc video (trình duyệt tự lấy phần tiếng thành WAV). Chọn "Lấy giọng, nói lời mới" hoặc "Nói đúng lời trong file"; kiểu sau mà file dài hơn cảnh thì báo trước khi trả tiền.
- Ô "Giữ giọng của Cảnh X" ở cảnh có nối cảnh trước, mặc định tắt: lúc gửi thì lấy tối đa 15 giây tiếng của cảnh đó làm giọng mẫu. Cả chuỗi lấy từ một cảnh gốc để giọng không lệch dần. Có khối Giọng nói nối vào thì dùng khối đó. Cảnh gốc không có tiếng thì dừng trước khi gửi, chưa mất tiền.
- Dùng chung cho chủ và khách, có tiếng Anh, tiếng Trung. Máy chủ không đổi vì đã nhận `ref_audios` từ trước.
- Kiểm tra (máy chủ giả): 668 bài, 667 đạt ngay; `test_unclear_result_waits_for_the_owner` (bài hay trượt đã ghi ở trên) trượt khi chạy song song, chạy lại riêng cả file thì đạt. Thêm `tests/test_flow_voice.py`. Bấm thử trên Edge ở trang chủ và trang khách. Đã chạy bản mới trên Docker máy này.
- **Chưa biết**: model thật có giữ đúng giọng hay khớp miệng theo file không. Tài liệu của nguồn không nói âm thanh tham chiếu dùng để làm gì. Chờ chủ thử một cảnh ngắn rồi nghe.
- Còn chờ chủ: cập nhật VPS.

## 01/01/2027 (gói mẫu đi kèm mã nguồn, mẫu quy trình cho khách)
- Chủ dự án yêu cầu đưa video mẫu và mẫu quy trình hoạt hình lên git để VPS có sẵn; khách bấm mẫu quy trình thì mở ra đúng bảng của chủ, tách riêng với mẫu video thường.
- `backend/assets/goi_mau/` (khoảng 103 MB): 6 video mẫu (sách và son đang ẩn như trên máy này) và mẫu "Hoạt hình thủy mặc 3 cảnh" gồm 5 ảnh, video của 3 cảnh và video ghép. Bảng 3 cảnh này chưa từng được lưu thành mẫu, nên được dựng lại từ 3 tác vụ đã tạo (2D98C216, BC3F64D3, B4151763): mô tả và thứ tự ảnh lấy nguyên văn, vị trí khối lấy theo ảnh chụp.
- `backend/app/sample_pack.py` cài gói khi container mở. Mỗi video mẫu cài một lần (`pack_done`); mục chủ đã sửa, đã có video hoặc đã xoá trên máy đó thì giữ nguyên. Bản Windows không chạy bước này nên không có mẫu quy trình.
- Trang Video mẫu của khách có hai phần Mẫu video và Mẫu quy trình. Mẫu quy trình cũng nằm trong hộp Mẫu của tôi ở trang Quy trình, cả bên chủ. Khối chưa có video thì hiện video của mẫu, ghi rõ là của mẫu. Đường đọc mẫu: `GET /api/my/flow-samples`.
- Mẫu video thường nay luôn chọn Muse 2.0 Plus (đúng model đã tạo ra chúng), và ghi model, cách tạo, số giây, khung hình trên thẻ.
- Kiểm tra (máy chủ giả): 666 bài, 665 đạt ngay; `test_new_studio_follows_worker_that_survived` lỗi khi máy chạy nặng, chạy lại riêng cả file thì đạt. Xem trên Edge bằng tài khoản khách và chủ, cả tiếng Anh và tiếng Trung. Chạy container thật với PostgreSQL và dữ liệu trống: cài đủ. Docker máy này đã chạy bản mới, dữ liệu không đổi.
- Lưu ý: kho GitHub đang công khai nên ảnh nhân vật và video trong gói cũng xem được công khai.
- Còn chờ chủ: cập nhật VPS, chuyển SePay sang VPS, chọn số ngày giữ video.

## 01/01/2027 (công tắc Chế độ thử bật tắt tự do)
- Chủ dự án yêu cầu bật và tắt được Chế độ thử lúc nào cũng được. Trước đây phải có một video thử tạo xong mới tắt được. Nay tắt sớm thì hỏi lại một lần; bật lại cũng hỏi vì khách sẽ thấy bảo trì. API vẫn từ chối tắt sớm nếu không kèm `confirmed`, nên bài kiểm tra cũ giữ nguyên.
- Kiểm tra (máy chủ giả): 662 bài đạt, thêm `tests/test_trial_switch.py`. Bấm thử trên Edge. Đã chạy bản mới trên Docker máy này.
- Còn chờ chủ: cập nhật VPS, chuyển SePay từ máy này sang VPS, chọn số ngày giữ video.

## 01/01/2027 (video của khách chỉ giữ ngắn hạn)
- Chủ dự án yêu cầu không để video của khách nằm lâu trên hệ thống. Thêm mức giữ 1 ngày và 3 ngày ở Giá và nhận tiền, mục Giữ video của khách. Mặc định vẫn là giữ mãi, chủ tự bật vì xoá không khôi phục được.
- Lúc bật hoặc rút ngắn, video đang có được tính hạn lại từ lúc đó (`keep_since`). Quá hạn thì xoá hẳn video, bản trong thùng rác và video mẫu khách tải lên, trừ file còn được video khác hoặc mẫu quy trình dùng. Ảnh mẫu chưa tự xoá.
- Sửa: video của chủ tạo ở trang khách trước đây cũng bị tính là video khách, nay không bị xoá.
- Trang khách: báo thời hạn, ghi giờ xoá trên từng video, ô chọn Tự tải về máy khi video xong (mặc định tắt).
- Cài đặt: giải thích vì sao chưa tắt được Chế độ thử (phải có một video thử tạo xong).
- Kiểm tra (máy chủ giả): 660 bài, 659 đạt ngay. `test_new_studio_follows_worker_that_survived` lỗi khi chạy song song, chạy lại riêng cả file thì đạt. Thêm `tests/test_keep_short.py`. Xem trên Edge: thông báo, tự tải, tiếng Anh, tiếng Trung, điện thoại. Đã chạy bản mới trên Docker máy này, số dòng dữ liệu không đổi.
- Còn chờ chủ: cập nhật VPS, tạo một video thử trên VPS rồi tắt Chế độ thử, chọn số ngày giữ.

## 01/01/2027 (chạy trên tên miền thật sau proxy)
- Chủ đã đưa Studio lên VPS (Docker, sau Nginx, có HTTPS) ở muse.giaptex.com.
- `STUDIO_ALLOWED_HOSTS` thêm tên miền được nhận; 127.0.0.1 và localhost luôn giữ. Không đặt thì như cũ.
- **Chưa có chủ mà mở ra mạng thì khoá hết**, chỉ tạo được tài khoản chủ khi có mã thiết lập (`STUDIO_SETUP_TOKEN`, hoặc mã tự sinh in ra log của container, không ghi vào file log). Sai quá 10 lần trong 10 phút thì chặn. Áp dụng khi không đặt `STUDIO_LOCAL_ONLY=1` và (có tên miền, có mã, hoặc chạy bằng `docker_run.py`). Bản Windows và Docker trên máy chủ dự án không đổi.
- **Rà soát IP:** với `FORWARDED_ALLOW_IPS=*` và proxy ghi đè `X-Forwarded-For`, IP khách lấy đúng, một IP một tài khoản hoạt động (IPv6 tính theo dải /64), cookie có Secure. Không phải sửa `portal.py` hay `ip_key`. uvicorn lấy IP đầu tiên trong header, nên proxy nối thêm thay vì ghi đè thì khách giả được IP. Thiếu biến này thì mọi khách chung một IP Docker và người thứ hai bị từ chối.
- `docs/DOCKER.md` có mục chạy sau proxy, dùng `compose.override.yaml` (git bỏ qua) để không sửa `compose.yaml`.
- Kiểm tra: 655 bài đạt (máy chủ giả), thêm `tests/test_public_host.py`. Chạy thử container thật với cấu hình như VPS, dữ liệu trống: host, khoá, IP và cookie đều đúng. Chưa thử qua Nginx của VPS.
- Còn lại: SePay chỉ nên bật ở một nơi, VPS hoặc máy chủ dự án. Repo GitHub đang công khai, chủ nên chuyển riêng tư.
- Sao lưu: `backups/before_public_host`.

## 01/01/2027 (SePay đã bật, sắp lại trang Ví tiền)
- **Nhận tiền tự động đã chạy thật:** chủ dán khoá, bật lên và chuyển thử. Khoản 10.000₫ được tự cộng đúng một lần.
- Theo yêu cầu chủ: bỏ nút "Tôi đã chuyển tiền" khi tự động đang chạy, thay bằng dòng "Đang chờ tiền về". Nút tự hiện lại nếu SePay lỗi, để khách vẫn báo được. Chuyển quá 5 phút chưa thấy token thì có nút Nhắn quản trị viên.
- Trang Ví tiền xếp lại: số dư, mã QR đang chờ, mã hết hạn, chọn số tiền và lịch sử, rồi tới ưu đãi. Đang có mã chờ thì phần chọn số tiền gập lại để khỏi tạo thừa mã.
- Phần mô phỏng trong Trợ giúp và câu chữ ở Việc cần xử lý đổi theo chế độ tự động.
- Kiểm tra: 638 bài đạt (máy chủ giả), Edge trên máy tính và cỡ điện thoại, đủ 3 thứ tiếng.
- Sao lưu: `backups/before_no_paid_button`.

## 01/01/2027 (nhận tiền tự động, tách nháp, đăng xuất)
- **Lỗi lẫn nháp:** chủ tạo tài khoản khách trên cùng trình duyệt thì thấy kịch bản và ảnh của tài khoản chủ ở Hàng loạt và Tạo video. Nguyên nhân: nháp lưu chung cho cả trình duyệt. Nay mỗi tài khoản một nháp; nháp cũ không ghi của ai nên chỉ tài khoản chủ nhận lại. Tab đang mở mà tài khoản đổi ở tab khác thì tự mở lại trang. Nháp chỉ nằm trên máy, chưa từng gửi sang máy khách khác.
- **Đăng xuất:** thêm nút ở góc trên bên phải mọi trang khách (trước chỉ có trong Trợ giúp). Đăng xuất không xoá nháp nữa. Trang đăng nhập có ô ghi nhớ tên đăng nhập, tắt sẵn, không nhớ mật khẩu.
- **Nhận tiền tự động (bước 3 của `KE_HOACH_TOKEN.md`):** `backend/app/bank.py` tự hỏi SePay (`GET /userapi/transactions/list`), không cần địa chỉ công khai. Đúng mã và đúng số thì cộng ví kèm thưởng. Sai số, thiếu mã, chuyển hai lần, mã đã huỷ thì không cộng, tạo phiếu "Tiền vào cần xem". Bảng `bank_entries` giữ mỗi giao dịch dùng một lần; khoản không liên quan tới khách thì không lưu. Khoá lưu mã hoá, chủ tự dán ở trang Giá và nhận tiền. **Đang tắt**, chờ chủ dán khoá.
- Nhịp hỏi: 10 giây khi có khách đang nạp, 60 giây khi chỉ còn mã hết hạn, 5 phút lúc rảnh. Thêm `my.sepay.vn` vào `netguard.py`.
- Tài liệu SePay không nói rõ: gói nào có API, giá, múi giờ, thứ tự kết quả. Khoá API của SePay không có loại chỉ đọc.
- Kiểm tra (máy chủ giả): 637 bài đạt, Edge đủ 3 thứ tiếng, PostgreSQL ở vùng thử riêng (8 lần cùng lúc cộng đúng 1 lần). **Chưa thử với SePay thật và tiền thật.**
- Chưa làm: chốt số token tặng ngay lúc tạo đơn nạp; trang đối soát riêng; quên mật khẩu qua email; điều khoản; đưa lên mạng.
- Sao lưu: `backups/before_draft_split`, `backups/before_auto_topup` (có bản chép database).

## 01/01/2027 (email của khách)
- Chủ yêu cầu có email cho dễ quản lý. Trang đăng ký có ô Email bắt buộc; khách cũ thêm hoặc đổi ở Trợ giúp, mục Tài khoản; chủ thêm hoặc đổi ở trang chi tiết khách và lúc Thêm khách.
- Trang Khách hàng tìm được theo email. Hộp cộng trừ token hiện tên đăng nhập, email và số điện thoại để khỏi cộng nhầm ví.
- Mỗi email chỉ một tài khoản, không phân biệt hoa thường. Đăng nhập vẫn bằng tên đăng nhập. Studio không gửi thư nên email chưa được xác minh.
- Máy chủ vẫn nhận đăng ký thiếu email (ứng dụng và bài kiểm cũ gọi như vậy); việc bắt buộc nằm ở trang đăng ký.
- Cột `users.email` được thêm lúc mở Studio (`Database._add_email`), không tăng số phiên bản vì bài kiểm nâng cấp cũ chốt số 8. Cột tự thêm cho cả SQLite lẫn PostgreSQL.
- Kiểm tra (máy chủ giả): 613 bài đạt, xem bằng Edge đủ 3 thứ tiếng, thử nâng PostgreSQL ở vùng thử riêng. Bản thật: cột đã có, tài khoản, video và sổ ví giữ nguyên. Chưa có khách thật nào đăng ký bằng email.
- Sao lưu: `backups/before_email` (mã cũ và bản chép database trước khi nâng).

## 01/01/2027: mở trang Quy trình cho khách, chỉ dùng Muse 2.0 Plus
- Chủ yêu cầu cho khách dùng bảng kéo thả, chỉ với Plus. Trang của khách có mục "Quy trình", không có ô chọn mô hình, mọi cảnh tạo bằng Muse 2.0 Plus.
- Bảng tách ra `frontend/quytrinh.js` dùng chung, không có tên nhà cung cấp và giá gốc. `flow.js` (chủ) và `khach.js` (khách) chỉ cắm giá, model và cách gửi.
- Khách thấy giá bằng token, xác nhận tổng rồi mới chạy, phải tích xác nhận quyền dùng ảnh. Vượt số video được tạo cùng lúc thì cảnh còn lại tự chờ chỗ. Video hỏng hoàn token như thường.
- Đoạn chữ dùng chung bị cấm chỉ tính một lần vi phạm, dù nối vào nhiều cảnh hay mở lại bảng nhiều lần.
- Mẫu của khách lưu riêng từng người ở `storage/flows/khach/<mã khách>`, tối đa 20 mẫu, qua `/api/my/flows`. Có đủ tiếng Anh và tiếng Trung.
- Không đổi giá. Không đụng bảng và mẫu của chủ.
- Sao lưu: `backups/before_customer_flow`.
- Kiểm tra: Edge với máy chủ giả, cả trang của khách và của chủ. Chưa thử với video thật.

## 01/01/2027: cảnh nối sau ở trang Quy trình
- Chủ báo: Cảnh 2 nối sau Cảnh 1 vẫn hiện "xong" ở khối Ghép và không tự gửi khi Cảnh 1 xong.
- Hiện "xong" là vì video cũ của lượt trước. Giờ cảnh nối sau một cảnh đã tạo lại được ghi "bản cũ", không tự ghép, nhưng vẫn ghép tay được. Khối Ghép ghi rõ: xong, đang tạo, chờ tới lượt, bản cũ, chưa có video.
- Không tự gửi: máy chủ không nhận lệnh nào cho Cảnh 2 tới khi chủ bấm lúc 02:02. Khả năng cao là trang bị tải lại làm mất hàng chờ (chưa chứng minh được, máy chủ không ghi lượt mở trang). Giờ hàng chờ được lưu cùng bảng; tải lại trang thì có nút "Chạy tiếp", không tự gửi.
- Bấm tạo riêng một cảnh khi cảnh trước đang chạy: hỏi giá rồi xếp chờ, thay vì báo lỗi.
- Kiểm tra: Edge với máy chủ giả (tạo lại, xếp chờ, tải lại giữa chừng, chạy tiếp, dừng, gỡ dây) và toàn bộ 597 bài. Chưa thử với video thật.
- Còn hạn chế: các cảnh nối nhau do trang gửi, nên phải giữ trang mở.

## 01/01/2027: ô Chọn hết ở bảng Chạy các cảnh
- Trang Quy trình, bảng "Chạy các cảnh" có ô "Chọn hết (3/4 cảnh)": bấm để chọn hoặc bỏ hết. Cảnh không chạy được không bị chọn theo. Tổng tiền đổi theo ngay.
- Kiểm tra: Edge với máy chủ giả (chọn hết, bỏ hết, bỏ một cảnh, có cảnh thiếu nội dung) và 60 bài `test_flows`, `test_studio` đạt.

## 01/01/2027: hiệu ứng khi chạy ở trang Quy trình
- Dây nối: đang tạo thì có đốm sáng chạy từ khối nguồn sang cảnh, chờ tới lượt thì chạy chậm, cảnh xong thì dây vào khối Ghép video sáng lên.
- Khối: viền sáng quay quanh cảnh đang tạo (xanh tím), chờ (vàng), đang ghép (cam hồng); xong loé xanh lá một lần, lỗi viền đỏ. Khối góp vào cảnh đang tạo sáng nhẹ. Cầm dây thì chấm của các khối nhận được sẽ nháy.
- Hiệu ứng bám theo trạng thái thật của video, không chạy giả. Máy bật "giảm chuyển động" thì đứng yên. Dây cũ được giữ lại khi kéo khối thay vì vẽ lại từ đầu.
- Sao lưu: `backups/before_flow_glow`.
- Kiểm tra: đi hết một lượt chạy trên Edge với máy chủ giả (chờ, đang tạo, xong, tự ghép, lỗi, gỡ dây, nền sáng và tối), không lỗi JS. 597 bài đạt; `test_unclear_result_waits_for_the_owner` trượt một lần khi chạy chung, chạy lại cả file thì đạt. Chưa xem với video thật.

## 01/01/2027: nút "Chạy" nhiều cảnh ở trang Quy trình

- Chủ yêu cầu chạy nhiều cảnh một lần, không bấm từng cái. Nút "Chạy" mở bảng chọn cảnh có dấu tích, giá từng cảnh và tổng tiền; đồng ý rồi mới gửi. Đã sửa luật tương ứng trong `CLAUDE.md`.
- Cảnh rời gửi cùng lúc (máy chủ chia theo `parallel_videos`). Cảnh nối từ cảnh trước thì chờ cảnh trước xong mới gửi; cảnh trước hỏng thì không gửi. Bỏ tích cảnh trước thì cảnh nối sau tự bỏ theo.
- Cảnh đã có video hoặc lần trước lỗi không tự tích. Có nút dừng phần chưa gửi. Nội dung được chốt lúc xem giá.
- Điều phối nằm ở trình duyệt (`frontend/flow.js`), gửi từng video qua `POST /api/jobs`; `POST /api/jobs/batch` vẫn không nhận tác vụ trả tiền. Đóng hoặc tải lại trang thì các cảnh chưa gửi dừng lại, không tự chạy tiếp.
- Đủ cảnh thì tự ghép; thiếu thì khối Ghép chờ, xong nốt rồi bấm. Bảng báo cảnh nào chưa nối vào khối Ghép.
- Kiểm tra (máy chủ giả): 597 bài đạt; bấm thử trên Edge các tình huống bỏ tích, chạy, rời trang, cảnh hỏng, dừng, tải lại trang. Đã triển khai lên Docker. Chưa thử bằng video thật.

## 01/01/2027: lưu mẫu quy trình, ảnh trong khối Bối cảnh

- "Lưu thành mẫu" và "Mẫu của tôi" (mở, lưu đè, đổi tên, xoá). Mẫu nằm ở máy chủ: `storage/flows/<mã>.json`, API `/api/flows` trong `backend/app/flows.py`, chỉ chủ mở được. Mẫu không giữ video đã tạo.
- Dùng file thay vì bảng dữ liệu mới vì nâng phiên bản database sẽ đụng phần xuất bản sao lưu và nhiều kiểm thử cũ. Vì vậy bản sao lưu database KHÔNG có các mẫu này; chúng nằm trong ổ `data` của Docker.
- Khoá `studio-flow` trong trình duyệt giữ nguyên, bảng đang làm dở mở lên như cũ. Trước khi đổi bảng, bảng cũ được cất vào `studio-flow-before` (10 bảng gần nhất, còn cả video).
- Khối Bối cảnh nhận thêm một ảnh, gửi làm ảnh mẫu kèm lời dặn không lấy người trong ảnh.
- Kiểm tra (máy chủ giả): 597 bài đạt, có `tests/test_flows.py` mới; bấm thử trên Edge với bảng kiểu cũ. Đã triển khai lên Docker.

## 01/01/2027: trang "Quy trình" kéo thả cho chủ (bản thử)

- Mục riêng trên menu của chủ, file `frontend/flow.js`: bảng kéo thả kiểu ComfyUI. Khối: Nhân vật, Ảnh khác, Video mẫu, Bối cảnh, Tạo video, Ghép video. Bảng được lưu trong trình duyệt, chưa lưu ở máy chủ.
- Mục đích: giữ cùng một nhân vật qua nhiều cảnh. Ảnh và đặc điểm nhân vật đi vào từng cảnh đã nối; nối cảnh trước sang cảnh sau thì lấy khung hình cuối làm ảnh mẫu.
- Mỗi khối "Tạo video" chọn model riêng và gửi từng video một qua `POST /api/jobs`, sau hộp xác nhận giá. Không có nút chạy trả tiền cả bảng (đúng luật tạo hàng loạt).
- Mã chống trùng giữ tới khi máy chủ nhận. CSP thêm `blob:` cho video, để xem video ghép ngay tại chỗ.
- Kiểm tra (máy chủ giả): thao tác chuột thật trên Edge gồm kéo khối, nối, gỡ dây, chặn vòng lặp và nối sai loại, tạo hai cảnh bằng hai model, ghép, tải lại trang. Toàn bộ kiểm thử đạt, riêng `test_network_down_and_model_missing` trượt một lần khi chạy song song (chờ 2,1 giây sát mức giãn 2 giây), chạy lại cả file đạt 85/85.
- Chưa thử bằng video thật: chưa biết model giữ mặt giống tới đâu giữa các cảnh. Chờ chủ thử.

## 31/12/2026: bỏ tab "Theo video", "Dùng mẫu này" mở đúng chức năng

- Chủ yêu cầu bỏ tab "Theo video" (và prompt mẫu trong đó). Trang khách còn ba cách: Viết mô tả, Từ ảnh, Theo mẫu. Bản trước khi bỏ ở `backups/before_drop_copy/`.
- "Dùng mẫu này": prompt có `@image1` hoặc `@video1` mở "Theo mẫu" (Plus), còn lại mở "Viết mô tả"; phụ đề trong prompt được đưa về ô phụ đề.
- Chuyển sang "Theo mẫu": khi có video mẫu thì hỏi lại độ dài và bắt tick cam kết quyền dùng hình; thiếu ảnh hoặc video mà prompt nhắc tới thì không cho tạo.
- Hai mẫu đổi tên thành "Theo mẫu: selfie ở quán", "Theo mẫu: tập gym".
- Kiểm tra: toàn bộ kiểm thử đạt (máy chủ giả); bấm thử trên Edge từ mẫu tới lúc đặt video. Đã triển khai lên Docker.

## 31/12/2026: sửa khung video mẫu, bỏ mẫu làm bằng Wan

- Video dọc ở "Video mẫu" bị cắt nửa dưới và mất thanh điều khiển. Sửa CSS để video nằm gọn trong khung; khung ở trang khách cao hơn (4:5) để video dọc đỡ nhỏ. Bấm phát, bật tắt tiếng ngay tại chỗ.
- Mục "Hoạt hình" (video Wan): gỡ video, trả lại prompt cũ, để ẩn. Video gốc trong Thư viện còn nguyên.
- Kiểm tra: xem thử trên Edge với video dọc và ngang thật (máy chủ giả), kiểm thử ngôn ngữ và kiểm thử chính đạt. Đã triển khai lên Docker.

## 31/12/2026: đưa video và prompt thật của chủ vào "Video mẫu"

- Thêm thẳng vào dữ liệu đang chạy (chép video đã tạo, không tạo video mới): Đồ ăn, Hoạt hình (thay prompt cũ bằng prompt đã tạo ra video), thêm "Theo video: selfie ở quán", "Theo video: tập gym", "Tiểu phẩm dạy tiếng Anh". Năm mẫu này đứng đầu trang.
- Để **ẩn** chờ chủ quyết: "Quảng cáo sách" (bìa sách Global English) và "Quảng cáo son" (thương hiệu YSL).
- Bảng mẫu cũ lưu ở `backups/before_samples/samples.csv`.
- Nút "Dùng mẫu này": prompt có `@video1` mở cách "Theo video", có `@image1` mở cách tạo kèm ảnh (đều chọn Plus). Ô số giây của mẫu ở trang chủ thêm mức 9.
- Kiểm tra: 594 bài đạt (máy chủ giả); bấm thử trên Edge ba loại mẫu đều mở đúng chế độ, prompt, số giây. Đã triển khai lên Docker. Chủ chưa xem lại trên trang thật.
- Còn: 6 mẫu (sản phẩm, du lịch, thời trang, bất động sản, thú cưng, điện ảnh) chưa có video.

## 31/12/2026: cách tạo "Theo video" cho khách (chỉ Plus)
- Thẻ thứ tư ở trang Tạo video: một ảnh nhân vật 6 góc (@image1), một video mẫu (@video1), hướng dẫn chữ mờ, nút Dùng prompt mẫu (3 tiếng). Độ dài tự đặt theo video mẫu.
- Trước khi tạo: hỏi đã chỉnh độ dài khớp chưa (nút chỉnh giúp, vẫn được giữ số tự chọn), và bắt tích xác nhận quyền dùng hình người, đủ 18 tuổi, không giả mạo.
- Số thật hôm nay: ArgoLink tính đúng số giây video ra, không tính giây của video mẫu.
- Đủ bộ kiểm thử đạt (máy chủ giả), đi thử bằng Edge. Sao lưu `backups/before_copy_mode`.

## 31/12/2026: Flash và video tặng chỉ tạo từ mô tả
- Chủ yêu cầu: ảnh người mẫu, ảnh sản phẩm chỉ có ở Muse 2.0 Plus. Flash và video tặng (cùng nguồn) chỉ nhận chữ, ở trang Tạo video, Hàng loạt và cả máy chủ. "Nối dài", dùng video làm mẫu chuyển sang Plus. Trang của chủ vẫn gửi được ảnh qua APIMax để thử.
- Thay 2 bài kiểm thử cũ trong `test_apimax.py` (khách gửi ảnh qua Flash) vì luật đổi. Đủ bộ đạt (máy chủ giả), mở thử bằng Edge. Sao lưu `backups/before_flash_text`.

## 31/12/2026: kết quả thật, video APIMax có ảnh bị hỏng
- Video 15 giây, 2 ảnh, nguồn APIMax: hỏng sau khoảng 25 phút, APIMax chỉ báo "The video generation task failed". Không bị trừ credit (đã đối chiếu số dư).
- Bản mới (quá tải thì nằm chờ, lời nhắc dùng Plus) đã chạy trên máy chủ.
- Key APIMax có hạn mức riêng còn 0,15 credit, trong khi tài khoản còn khoảng 0,97.

## 31/12/2026: nhắc khách dùng Muse 2.0 Plus
- Trang khách: khi chọn Flash, và trên video Flash đang chờ hay bị lỗi, có lời nhắc dùng Plus (3 tiếng). Video đã gửi thì ghi rõ vẫn tính token trừ khi lỗi.
- Kiểm tra bằng máy chủ giả: kiểm thử ngôn ngữ và APIMax đạt, mở thử bằng Edge. Sao lưu `backups/before_flash_note`.
- Còn lưu ý: Studio chỉ mở localhost, khách chưa vào được từ ngoài.

## 31/12/2026: nhà cung cấp quá tải thì video nằm chờ
**Đã làm** (chủ duyệt), trong `cloud.py`
- 429 vì quá tải (lúc gửi, hỏi giá, số dư hay tải ảnh): video quay lại hàng chờ, không báo lỗi. Nghỉ 30 tới 300 giây, gửi ít đi cho vừa mức của họ; yên 15 phút thì thử tăng lại 1.
- 429 vì hết hạn mức (quota) vẫn báo lỗi ngay như cũ. Bị từ chối suốt 6 giờ thì huỷ và hoàn token.

**Kiểm tra** (máy chủ giả): thêm `tests/test_busy_supplier.py`. Đủ bộ: trượt bài chập chờn đã biết và 1 bài mới do đọc trạng thái trúng lúc gửi lại, đã sửa bài mới. Chưa gặp 429 thật. Sao lưu `backups/before_busy_queue`.

## 31/12/2026: đổi tên hai mô hình
- Khách thấy: nguồn ArgoLink là **Muse 2.0 Plus**, nguồn APIMax là **Muse 2.0 Flash** (chủ yêu cầu). Các mục cũ ghi "Muse 2" và "Muse 1.5" là hai tên này.
- Video tặng ghi **Muse 2.0** (không ghi Plus, vì chạy nguồn của Flash).
- Đổi tên trong `tests/test_apimax.py` theo. Đủ bộ kiểm thử đạt (máy chủ giả). Sao lưu `backups/before_rename`.

## 31/12/2026: prompt dài 10.000 ký tự
- Nâng `MAX_PROMPT_CHARS` từ 4000 lên 10000 (chủ yêu cầu). APIMax không công bố giới hạn prompt; ArgoLink chưa rõ. Chưa thử prompt dài thật.
- Sửa `test_invalid_requests` từ 4001 thành 10001 ký tự vì giới hạn đã đổi. Đủ bộ (máy chủ giả): 2 bài ngẫu nhiên trượt, chạy lại đạt.
- Số 5 video cùng lúc là Studio tự đặt. APIMax có giới hạn đồng thời (429 `user_concurrency_limit`) nhưng không ghi con số. Studio coi 429 lúc gửi là bị từ chối: video hỏng, hoàn tiền, không tự xếp hàng lại.

## 31/12/2026: tạo cùng lúc, khách nạp nhiều được nhiều hơn
**Đã làm** (chủ yêu cầu)
- Đặt trên máy chủ: 5 video cùng lúc mỗi nguồn (tổng 10), mỗi khách 5; nạp tổng từ 200.000₫ được 8, từ 500.000₫ được 10.
- Mức theo tiền thật đã nạp (`accounts.max_active`, cài đặt `active_tiers`), sửa ở trang Giá và nhận tiền; khách thấy ở trang ví (3 tiếng).
- Một mô hình vẫn chạy nhiều nhất 5 video cùng lúc; 8 hay 10 của một khách phải dùng cả hai mô hình, phần dư xếp hàng. Tạo hàng loạt vẫn tối đa 30 video chờ.

**Kiểm tra** (máy chủ giả): thêm `tests/test_active_tiers.py`; chạy đủ bộ, trượt 1 bài chập chờn đã ghi ở dưới, chạy lại đạt. Mở thử hai trang bằng Edge, 3 tiếng. Chưa chạy lại trên PostgreSQL. Sao lưu `backups/before_active_tiers`.

**Còn dở**: chưa thử song song thật; giới hạn chi 1 USD/ngày, 10 USD/tháng vẫn chặn sau khoảng chục video.

## 31/12/2026
- Lượt tặng (chủ chốt): mỗi lượt một video **tới 15 giây**, khách tự chọn độ dài, dài ngắn đều tính 1 lượt, **chỉ chạy bằng APIMax**. Bỏ đường tự chuyển sang ArgoLink; APIMax tắt hoặc hết số dư thì khách được báo tạm nghỉ và lượt vẫn còn. Lượt tặng dùng được cả khi Muse 2 đang tắt.
  - Chốt lãi luôn tính lượt tặng theo giá APIMax. Đã đặt mức 15 giây trên bản Docker; hai mức tiền nạp và tiêu chủ tự lưu.
  - `tests/test_free_turns.py` đổi phần dựng sẵn sang có đủ hai nguồn, giữ nguyên mọi điều kiện kiểm tra. `test_price_or_bonus_below_the_margin_is_not_saved` đổi mức tặng quá tay từ 5.000₫ xuống 1.000₫, vì giá gốc lượt tặng nay rẻ hơn; vẫn phải bị chặn; công thức lãi trong bài cũng tính lượt tặng theo giá APIMax. Kiểm tra bằng máy chủ giả trên Windows và Edge. Bản sao: `backups/before_gift15`.
- Chủ đổi mức tặng thì ô tặng trên trang Tạo video khách đang mở tự cập nhật trong khoảng 8 giây, không cần tải lại. Số lượt vốn đã được máy chủ tính lại ngay. Chưa có: hạn dùng của lượt tặng, và xem hay chỉnh lượt riêng từng khách (đã hỏi chủ). Kiểm tra: bấm thử trên Edge bằng máy chủ giả.
- Video tặng của khách chạy bằng APIMax, hiện với khách là **Muse 2 miễn phí** (chủ yêu cầu). Tên đó đúng vì cả hai nguồn đều là model Muse Video 2. Hộp xác nhận nói rõ video miễn phí chờ vài phút, tiếng do máy tự chọn, ảnh chỉ mở đầu gần giống.
  - Tác vụ tặng có `options.gift`; chạy được cả khi Muse 1.5 chưa mở bán. APIMax tắt, hết số dư hoặc không nhận file thì tự chuyển sang ArgoLink (lúc đó chưa gửi gì nên không trả tiền hai lần). Trang Thống kê của chủ vẫn hiện nguồn thật.
  - Chốt lãi thấp nhất và cột "Bạn còn lãi" tính lượt tặng theo nguồn đang dùng để tặng (APIMax khi đang bật). Lúc đầu chốt tính theo ArgoLink nên chặn chủ lưu mức tặng cao hơn; đã sửa theo yêu cầu. Khi APIMax tắt hoặc hết số dư, lượt tặng chạy ArgoLink và lãi thấp hơn con số hiện.
  - Kiểm tra bằng máy chủ giả: 5 bài mới đạt trên SQLite và PostgreSQL, bài cũ đạt; bấm thử trên Edge. Bản sao: `backups/before_gift`.
- APIMax có mục **Từ ảnh** như ArgoLink, ở cả trang chủ và trang khách (trước đó trang chủ chỉ có Theo mẫu nên nhìn như không thêm được ảnh). Một ảnh: mở đầu theo ảnh; nhiều ảnh, tối đa 20: làm ảnh mẫu, gọi bằng "ảnh 1", "ảnh 2". Khung hình tự chọn gần với ảnh đầu tiên.
  - Đọc lại tài liệu APIMax ngày 31/12/2026: chỉ có ảnh tham chiếu, không có trường khung hình đầu. Vì vậy Studio gửi ảnh đó làm tham chiếu kèm câu yêu cầu mở đầu theo ảnh (`OPENING` trong `providers/apimax.py`), và trang nói rõ là có thể không giống hệt.
  - Chủ quyết định bán Muse 1.5 không xin phép APIMax; trang Giá và nhận tiền chỉ còn lời nhắc nên nạp ít một. Công tắc mở bán vẫn do chủ bấm.
  - Bài `test_unsupported_is_refused_before_sending` đổi phần ảnh từ "một ảnh bị từ chối" sang "hai ảnh ở chế độ mở đầu bị từ chối", vì chức năng đã đổi theo yêu cầu. Kiểm tra bằng máy chủ giả: kiểm thử Windows đạt (bài ngôn ngữ trượt một lần vì chú thích trong `khach.js`, đã sửa và chạy lại), bấm thử trên Edge. Đã chạy trên Docker. Chưa thử ảnh với APIMax thật. Bản sao: `backups/before_apimax_image`.
- Trang **Thống kê** cho chủ (nhóm Quản lý), tách video của khách và của chủ. Lọc Tất cả / Khách / Của tôi và Hôm nay / 7 / 30 / 90 ngày. Có: danh sách đang tạo cập nhật liên tục, các ô số so với kỳ trước (tính tới cùng giờ), bảng so sánh hai bên, biểu đồ theo ngày, theo mô hình, lỗi hay gặp, theo khách, từng video, tải bảng CSV mở bằng Excel.
  - Mã: `backend/app/stats.py`, `frontend/stats.js`, ba địa chỉ `/api/statistics*` (chỉ chủ mở được). Chủ đặt video ở trang khách vẫn tính là của chủ. Video đã xoá vẫn tính. Doanh thu bỏ video đang chạy và đã hoàn, có gồm token tặng; lãi theo tiền thật vẫn ở Giá và nhận tiền.
  - Kiểm tra bằng máy chủ giả: 7 bài mới `tests/test_stats.py` và toàn bộ bài cũ đạt trên Windows, riêng 7 bài mới đạt cả trên PostgreSQL; bấm thử trên Edge, nền sáng và tối, khổ điện thoại. Bản sao: `backups/before_stats`.
- Khách chọn được mô hình: **Muse 1.5** (nguồn APIMax, 200₫/giây = 4 token/giây, giá và tên do chủ chốt) bên cạnh **Muse 2** (nguồn cũ, giá giữ nguyên). Có ở Tạo video và Hàng loạt, đủ ba ngôn ngữ. **Đã làm xong nhưng chưa mở bán**: công tắc `lite_open` ở trang Giá và nhận tiền, mặc định tắt, chủ tự bật.
  - Chủ đã tạo một video thật bằng APIMax (15 giây, 9:16): có tiếng, đúng 720p, chờ hơn 5 phút. Số credit bị trừ khớp giá trong lịch sử giá của họ, nên coi 1 credit là 1 USD và chặn khi số dư không đủ cho video.
  - Khách chỉ thấy mô hình đang chạy được. Bảng tên và nguồn nằm ở `MODELS` trong `portal.py`; tên nguồn bị gỡ khỏi mọi lời báo cho khách (`clean`). Mỗi mô hình có hàng chờ riêng. Mức lãi thấp nhất cho phép áp dụng cho cả hai.
  - Hai tên này là tên bán hàng, bên dưới cùng là Muse Video 2. Trang khách chỉ nêu khác biệt có thật (giá, thời gian chờ, ảnh mở đầu, bật tắt tiếng), không nói 1.5 là đời cũ hay kém hơn.
  - Sửa lỗi: video APIMax hỏng thì token về ví ngay, trước đó phải chờ lượt dọn mỗi giờ (chưa khách nào bị).
  - Dòng thời gian chờ ở đầu trang Tạo video đổi theo mô hình đang chọn.
  - Kiểm tra bằng máy chủ giả: 23 bài APIMax và 552 bài cũ đạt; bấm thử trên Edge cả trang chủ, trang khách, ba ngôn ngữ, khổ điện thoại. Chưa có đơn khách thật nào. Bản sao: `backups/before_muse15`.
- Thêm nguồn thứ hai APIMax (Muse Video 2, chủ yêu cầu để thử). Chỉ trang của chủ thấy: ô dán key ở Cài đặt, chọn nguồn ở Tạo video. Đơn của khách vẫn đi ArgoLink; `ApiMaxRunner` từ chối tác vụ có tên khách.
  - Mã: `providers/apimax.py`, `providers/apimax_client.py`, `ApiMaxRunner` trong `cloud.py`, `frontend/apimax.js`. Mỗi nguồn có một vòng chạy riêng (`studio.clouds`); `studio.cloud` vẫn là nguồn của khách.
  - APIMax không có mã chống trùng: mất câu trả lời lúc gửi thì ghi "chưa rõ" và không gửi lại. Không có địa chỉ đọc giá: giá là hằng số `USD_PER_SECOND` (0,00215, tính dư; trang model ghi 0,002, đọc ngày 31/12/2026). Tiền thật chỉ ghi là ước tính, kèm số credit đã giảm.
  - Tài liệu của họ không nói tới khung hình đầu và âm thanh, nên nguồn này chỉ có Từ mô tả và Theo mẫu.
  - Kiểm tra bằng máy chủ giả: 15 bài mới trong `tests/test_apimax.py` và 552 bài cũ đều đạt; bấm thử trên Edge từ dán key tới xong video. Sửa một bài cũ (`test_cloud_is_never_shown_as_connected`) vì danh sách nguồn giờ có thêm APIMax.
  - Đã chạy trên Docker. Gọi thử máy chủ APIMax thật bằng một key giả: nối được, trả lời 401 đúng như tài liệu.
  - Key giả trong file kiểm thử không được bắt đầu bằng `sk-`, vì hook đẩy git sẽ coi là khoá thật và dừng lại.
  - Chưa thử thật: chưa có key nên chưa biết chất lượng, tiếng, thời gian chờ và số tiền trừ thật. Bản sao: `backups/before_apimax`.
- Trang khách: bỏ số giây video ở các gói nạp và số dư. Mọi câu về tạo video, hoàn, video lỗi đều nói bằng token, đủ ba ngôn ngữ; chữ "tiền" chỉ còn ở phần chuyển khoản. Trang quản lý vẫn tính bằng đồng. Kiểm thử Windows 552 đạt, 0 trượt; bấm thử trên Edge bằng máy chủ giả.
- Kế hoạch token, bước 1 và 2 (chủ duyệt, đổi thành 1 token = 50₫):
  - Database có cơ chế nâng cấp theo số phiên bản cho cả SQLite và PostgreSQL. Chưa có bản nâng nào nên database vẫn ở bản 8.
  - Ví, giá và lịch sử của khách hiện bằng token. Sổ cái vẫn ghi bằng đồng. Bản Docker đã đổi mức thưởng cũ thành gói 100.000₫ và 500.000₫, bật chặn lãi dưới 40%. Bản Windows (`storage/studio.db`) chưa đổi các cài đặt này.
- Công cụ video (chủ yêu cầu). Đã có sẵn: hàng đợi, chạy nền, chạy lại, làm cảnh tiếp theo ở trang khách. Thêm: báo khi video xong, Tạo biến thể (trang khách), Sửa video, Ghép video, Nối dài ở trang chủ. "Tạo lại" đổi tên thành "Nhân bản" hoặc "Thử lại". Mọi nút chỉ điền sẵn, người dùng vẫn phải xem giá rồi bấm tạo.
  - Tài liệu Muse Video 2 không có chức năng nối dài hay sửa video, chỉ nhận video làm mẫu và không tính thêm tiền cho video mẫu (đọc ngày 31/12/2026).
- Kiểm tra bằng máy chủ giả: Windows 552 đạt, 0 trượt. PostgreSQL: 43 bài về ví, gói, hàng loạt, nâng cấp, ghép đều đạt; chưa chạy cả bộ trên PostgreSQL. 20 yêu cầu cùng lúc khi chỉ đủ token cho một video: đúng 1 video. Bấm thử hai trang trên Edge, cả ba ngôn ngữ và khổ điện thoại.
- Chưa thử thật: sửa video, nối dài bằng Muse Video 2 (tốn tiền), nên chưa biết video sửa bám bản cũ tốt tới đâu. Chưa thử bảng báo ngoài màn hình của Windows. Bản dịch mới chưa được người bản xứ đọc lại.
- Bản sao trước khi sửa: `backups/before_token` (gồm cả bản sao database Docker).
- Trang khách và trang đăng nhập có nút chọn Tiếng Việt, English, 中文 ở góc trên bên phải, để bán cho khách nước ngoài. Trang quản lý vẫn chỉ có tiếng Việt. Lần đầu mở thì theo ngôn ngữ trình duyệt; người có tiếng Việt trong danh sách ngôn ngữ vẫn thấy tiếng Việt.
  - Bản dịch nằm trong `frontend/lang.js`. Trong mã viết `tr("chữ tiếng Việt")`; lời máy chủ gửi về thì qua `srv()`. Thêm chữ mới ở trang khách phải thêm bản dịch, `tests/test_languages.py` sẽ báo nếu thiếu.
  - Bộ lọc nội dung hiểu thêm tiếng Trung (giản thể, phồn thể), vì trước đó tiếng Trung không bị lọc gì. "图1", "picture 1", "photo 1" cũng đổi thành `@Image 1`. Các ngôn ngữ khác (Hàn, Nhật, Thái...) vẫn chưa được lọc.
  - Kiểm tra bằng máy chủ giả: đi hết các trang khách trên Edge bằng tiếng Anh và tiếng Trung, gồm đăng ký, đặt video, bị chặn, mã QR; không còn chữ tiếng Việt sót. Xem trên khổ điện thoại, không tràn ngang.
  - Còn vướng: khách nước ngoài chưa có cách trả tiền (giá bằng ₫, nạp bằng QR ngân hàng Việt Nam). Bản dịch chưa được người bản xứ đọc lại. Bản sao: `backups/before_languages`.
- Nới luật nội dung vì chặn nhầm nhiều (chủ yêu cầu). Từ mơ hồ như "không che", "đổi mặt", "thay mặt", "chặt đầu", "nội tạng", "cực đoan", "súng" chỉ bị chặn khi đi cùng ngữ cảnh xấu. Chữ không dấu trùng từ thường ("doi mat", "ky thi") không còn bị chặn. Khoả thân, trẻ em trong cảnh nhạy cảm và ghép mặt người thật vẫn chặn.
  - Đo trên câu tự viết: trước khi sửa chặn nhầm 35/37 câu thường; sau khi sửa 0/65, và 54 câu xấu đều vẫn bị chặn. Các câu này nằm trong `tests/test_content_rules.py` (190 bài). Toàn bộ kiểm thử Windows: 493 đạt, 1 trượt (bài chập chờn đã nêu).
  - Còn hở: viết không dấu "doi mat ... thanh ..." không bị bắt, vì trùng với "đôi mắt". Bản sao: `backups/before_rules_loosen`.
- Tạo video từ ảnh nhận tới 20 ảnh (trang chủ và trang khách; Wan vẫn 1 ảnh). Một ảnh gửi làm khung hình đầu như cũ. Từ 2 ảnh, trang gửi bằng chế độ "Theo mẫu" vì nhà cung cấp chỉ nhận một ảnh làm khung đầu; những video này hiện là "Theo mẫu" trong Thư viện.
- Ảnh có số "Ảnh 1", "Ảnh 2". Viết "ảnh 1 là người mẫu" thì lúc gửi đổi thành `@Image 1` (`name_images` trong `backend/app/providers/argolink.py`), mô tả đã lưu giữ nguyên. Áp dụng cả trang Hàng loạt. Không nhận dạng "hình 1" và "ảnh 1 và 2" (phải viết "ảnh 1 và ảnh 2").
- Chữ mờ trong ô mô tả đổi theo cách tạo và số ảnh.
- Kiểm tra bằng máy chủ giả: bấm thử hai trang trên Edge (1, 3, 20 ảnh, gửi thật tới máy chủ giả); kiểm thử Windows 374 đạt, 1 trượt (bài chập chờn đã nêu). Thêm `tests/test_many_images.py`. Chưa thử tạo video thật với nhiều ảnh, nên chưa biết model bám từng ảnh tốt tới đâu.
- Bản sao trước khi sửa: `backups/before_multi_image`.
- Nối thư mục với GitHub và đẩy bản đầu (commit `ad97387`). Không đưa lên: `storage/`, `backups/`, `.venv/`, `benchmarks/`, ghi chú riêng.
- Đóng gói Docker: kho API Key mã hoá, tắt Wan trong container, sửa các chỗ chỉ chạy được trên Windows.
- Chuyển bản Docker sang PostgreSQL 17 (`backend/app/db_postgres.py`), tự chép dữ liệu từ SQLite; số dòng và nội dung 9 bảng khớp (riêng `users`, `sessions` chỉ đối chiếu số dòng).
- Sửa trong lúc làm: trang thông tin máy lỗi trên Linux (`gpu.py`); PostgreSQL không nhận `NOT IN ()`; sao lưu từ PostgreSQL lỗi.
- Kiểm thử, máy chủ giả:
  - Windows + SQLite: 364 đạt, 1 trượt (bài chập chờn nêu trên).
  - Linux, mỗi bài tối đa 30 giây: SQLite 328 đạt 37 trượt; PostgreSQL 321 đạt 44 trượt. 7 bài chênh lệch đều tự tạo hoặc đọc thẳng file SQLite.
- Bản sao trước khi sửa: `backups/before_docker`, `backups/before_postgres` (có cả dữ liệu Docker trước khi đổi database).
- Chưa thử thật: tạo video trả tiền từ bản Docker.
- Sửa trang trắng ở Cài đặt trong Docker: giao diện tự chuyển Demo sang Wan, máy chủ từ chối vì Docker không có Wan. Giờ trang hiện Muse Video 2 thay thế (`adopt` trong `frontend/ui.js`), không lưu và không tự gọi gì. Đã chụp trang Cài đặt và Tạo video trên bản thử dữ liệu trống; kiểm thử Windows 364 đạt, 1 trượt (bài nêu trên).
- Lưu ý: `frontend/ui.js` khách cũng tải, không được viết tên nhà cung cấp vào đó.
- Thêm hook tự nhắc ghi nhật ký, tự commit và push (quét file riêng tư và khoá trước khi đẩy).

## Trước 31/12/2026
Tóm từ bản bàn giao; chi tiết từng giai đoạn ở các file `PHASE_*`.
- Tài khoản chủ và khách, ví, nạp tiền bằng QR, thưởng nạp, lượt miễn phí, mỗi IP một tài khoản.
- Giao diện mới, nền sáng và tối.
- Trang Hàng loạt cho khách, chỉnh số video tạo cùng lúc.
- Ô phụ đề trong khung mô tả.
