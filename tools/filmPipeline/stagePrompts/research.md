# KHÂU 0: NGHIÊN CỨU KÊNH VÀ CHỦ ĐỀ BẰNG vidIQ

Khâu này do Claude chạy (Claude Code, Cowork hoặc tác vụ hẹn giờ) vì vidIQ chỉ truy cập được qua connector MCP, không gọi được từ Python.
Kết quả là một file JSON đúng schema bên dưới, lưu vào `phim/<TenPhim>/research/<YYYY-MM-DD>.json` (hoặc `research/` chung của kênh), rồi chạy:
`python film.py research <thư mục phim> <file.json>`.

## NGÂN SÁCH CREDIT
Gói miễn phí khoảng 150 credit/tháng; phần lớn công cụ tốn 5 credit/lần. Một vòng nghiên cứu ≤ 30 credit (≤ 6 lệnh tốn phí). Gọi `vidiq_balance` (miễn phí) trước; dưới 30 credit thì dừng và báo.

## CÁC BƯỚC
1. `vidiq_user_channels` (0 credit). Nếu kênh đã kết nối: `vidiq_channel_analytics` với report `top_videos` 90 ngày (5) để biết video nào giữ chân tốt. Nếu chưa kết nối mà có handle kênh: `vidiq_channel_videos` popular=true (5).
2. `vidiq_outliers` với keyword thể loại của kênh (ví dụ "biblical epic full movie"), long-form (5). Ghi lại video có breakout ≥ 5x, độ dài ≥ 20 phút, nhãn AI.
3. `vidiq_keyword_research` mode research cho 1–2 hạt giống (ngôn ngữ của kênh, và tiếng Anh nếu kênh đa thị trường) (5–10).
4. Gom thành 3–5 chủ đề phim. Mỗi chủ đề: lý do (dẫn số liệu: breakout, lượt tìm/tháng, tăng trưởng), độ cạnh tranh, có hợp phong cách sử thi điện ảnh của kênh không, đã làm trên kênh chưa. Chấm điểm 0–100.
5. Chọn chủ đề điểm cao nhất, `vidiq_generate_titles` với 4–5 tiêu đề đối thủ làm competitorTitles (5).
6. Không bịa số. Số nào vidIQ trả về null thì để null.

## SCHEMA JSON
{"date": "YYYY-MM-DD", "language": "vi|en|...",
 "channel": {"handle": "", "subscribers": null, "notes": "điểm mạnh / yếu rút ra từ dữ liệu kênh"},
 "keywords": [{"keyword": "", "monthlySearch": 0, "volume": 0, "competition": 0, "overall": 0, "growthPct": null, "markets": ""}],
 "outliers": [{"videoId": "", "title": "", "channel": "", "subscribers": 0, "views": 0, "breakout": 0, "duration": "", "aiLabel": false}],
 "topics": [{"id": "T1", "topic": "", "angle": "góc kể riêng của kênh", "why": "", "keywords": [""], "evidence": ["videoId"], "score": 0, "targetMinutes": 90}],
 "chosen": "T1",
 "titles": [{"title": "", "score": 0}]}
