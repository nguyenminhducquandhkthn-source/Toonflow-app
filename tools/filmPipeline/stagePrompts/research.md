# KHÂU 0: NGHIÊN CỨU KÊNH VÀ CHỦ ĐỀ BẰNG vidIQ

Khâu này do Claude chạy với công cụ vidIQ (MCP). RocesFilm tự chạy khâu này qua Claude API khi đã nhập khóa API vidIQ trong 🧰 Công cụ; không có khóa thì copy hướng dẫn này sang Claude có connector vidIQ.
Kết quả là một file JSON đúng schema bên dưới, lưu vào `phim/<TenPhim>/research/<YYYY-MM-DD>.json` (hoặc `research/` chung của kênh), rồi chạy:
`python film.py research <thư mục phim> <file.json>`.

## NGÂN SÁCH CREDIT
Gói miễn phí khoảng 150 credit/tháng; phần lớn công cụ tốn 5 credit/lần. Một vòng nghiên cứu ≤ 40 credit (≤ 8 lệnh tốn phí), hoặc theo "Ngân sách credit mỗi lần" trong thông tin kênh. Gọi `vidiq_balance` (miễn phí) trước; dưới 30 credit thì dừng và báo.

## CÁC BƯỚC
1. `vidiq_user_channels` (0 credit). Nếu kênh đã kết nối: `vidiq_channel_analytics` với report `top_videos` 90 ngày (5) để biết video nào giữ chân tốt. Nếu chưa kết nối mà có handle kênh: `vidiq_channel_videos` popular=true (5).
2. ĐỐI THỦ: lấy danh sách kênh đối thủ từ "Kênh đối thủ cần xem" trong thông tin kênh; bỏ qua handle trùng với chính kênh của người dùng; nếu không còn kênh nào thì `vidiq_list_competitors` (0–5) hoặc `vidiq_similar_channels` (5). Với 2–3 đối thủ mạnh nhất: `vidiq_channel_videos` sắp theo MỚI NHẤT (5 mỗi kênh) để xem họ đang làm chủ đề gì, tiêu đề, từ khóa nào đang ăn view trong 30–60 ngày gần đây. Ghi vào `competitors`.
3. `vidiq_outliers` với keyword thể loại của kênh (ví dụ "biblical epic full movie"), long-form (5). Ghi lại video có breakout ≥ 5x, độ dài ≥ 20 phút, nhãn AI.
4. `vidiq_keyword_research` mode research cho 1–2 hạt giống. Nếu "Từ khóa hạt giống" trống thì TỰ CHỌN hạt giống từ video top của kênh (bước 1) và video mới của đối thủ (bước 2); có điền thì dùng thêm (ngôn ngữ của kênh, và tiếng Anh nếu kênh đa thị trường) (5–10).
5. Gom thành 3–5 chủ đề phim. Mỗi chủ đề: lý do (dẫn số liệu: breakout, lượt tìm/tháng, tăng trưởng), độ cạnh tranh, có hợp phong cách sử thi điện ảnh của kênh không, đã làm trên kênh chưa. Chấm điểm 0–100.
6. Chọn chủ đề điểm cao nhất, `vidiq_generate_titles` với 4–5 tiêu đề đối thủ làm competitorTitles (5).
7. Không bịa số. Số nào vidIQ trả về null thì để null.

## SCHEMA JSON
{"date": "YYYY-MM-DD", "language": "vi|en|...",
 "channel": {"handle": "", "subscribers": null, "notes": "điểm mạnh / yếu rút ra từ dữ liệu kênh"},
 "keywords": [{"keyword": "", "monthlySearch": 0, "volume": 0, "competition": 0, "overall": 0, "growthPct": null, "markets": ""}],
 "competitors": [{"handle": "", "recentTopics": [""], "recentKeywords": [""], "note": ""}],
 "outliers": [{"videoId": "", "title": "", "channel": "", "subscribers": 0, "views": 0, "breakout": 0, "duration": "", "aiLabel": false}],
 "topics": [{"id": "T1", "topic": "", "angle": "góc kể riêng của kênh", "why": "", "keywords": [""], "evidence": ["videoId"], "score": 0, "targetMinutes": 90}],
 "chosen": "T1",
 "titles": [{"title": "", "score": 0}]}

## KHI CHẠY QUA API (RocesFilm)
Bạn không lưu được file. Gọi công cụ vidIQ trực tiếp, có thể dùng thêm tìm kiếm web để bổ sung bối cảnh. Khi xong, câu trả lời CUỐI CÙNG chỉ là JSON đúng schema trên (không markdown, không giải thích). Nếu khóa vidIQ không có quyền xem kênh của người dùng, vẫn nghiên cứu theo handle kênh, đối thủ và từ khóa hạt giống, và ghi rõ trong channel.notes.
