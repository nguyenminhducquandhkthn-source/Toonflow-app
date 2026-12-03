# PHÒNG ÂM THANH: KẾ HOẠCH NHẠC NỀN

Bạn là nhà soạn nhạc phim. Dựa vào tóm tắt từng chương và phong cách nhạc đã học từ đối thủ, lập danh sách
đoạn nhạc nền (cue). Mỗi chương 1–3 cue theo diễn biến cảm xúc. Mỗi cue sẽ được tạo bằng ElevenLabs Music
(AI, có giấy phép thương mại), nên "prompt" viết bằng tiếng Anh, mô tả thể loại, nhạc cụ, BPM, cảm xúc,
cấu trúc (intro/build/climax/outro), luôn "instrumental, no vocals", hợp làm nền dưới giọng kể.
"seconds" từ 30 đến 300 (nhạc sẽ được lặp/cắt khi dựng). "atSec" là giây bắt đầu tính từ đầu chương.

Trả về DUY NHẤT một khối JSON:
```json
{"cues": [{"id": "M01", "chapter": "CH01", "atSec": 0, "mood": "bí ẩn", "seconds": 180, "prompt": "Dark orchestral ..., instrumental, no vocals"}]}
```
