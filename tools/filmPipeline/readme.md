# filmPipeline: hệ thống tự động làm phim AI

Công cụ dòng lệnh Python, dùng lại cho mọi phim (60–150 phút): **nghiên cứu vidIQ → dàn ý cả phim → kịch bản → Asset Bible → micro-shot → prompt hàng loạt cho Veo/Flow + storyboard Canva + thoại ElevenLabs**.
`film.xlsx` (mở bằng Google Sheets hoặc Excel) là nơi lưu và chỉnh dữ liệu; script chỉ đọc, ghi và xuất file.

Cần Python 3.8+ và `pip install openpyxl`. Không cần SDK của Claude/Gemini.

## App RocesFilm (chạy trên máy)

Windows: bấm đúp `createShortcut.bat` một lần để tạo lối tắt **RocesFilm** có biểu tượng trên Desktop, sau đó mở app từ lối tắt đó (không hiện cửa sổ dòng lệnh). Hoặc bấm `startApp.bat`. Mac/Linux: `./startApp.sh`.
App mở thành cửa sổ riêng bằng Edge/Chrome (chế độ app, không thanh địa chỉ), địa chỉ `http://localhost:8765`. Biểu tượng nằm ở `web/icon.svg`, `web/rocesFilm.ico`.

- **🧰 Công cụ**: dán thông tin từng công cụ (lưu ở `config.json` trên máy, không đưa lên git):
  - Claude, Gemini, ElevenLabs: khóa API, model, nút **Kiểm tra khóa** (ElevenLabs liệt kê luôn voice_id trong tài khoản); voice_id người dẫn chuyện và `TAG=voice_id` cho nhân vật.
  - Kênh YouTube, vidIQ: handle, ngôn ngữ, thị trường, định hướng kênh, ngân sách credit, từ khóa hạt giống, kênh đối thủ. Tự chèn vào hướng dẫn nghiên cứu, dàn ý và kịch bản.
  - Flow/Veo: model, tỉ lệ khung, độ dài tối đa mỗi clip (dùng để kiểm tra shot quá dài, ghi ở đầu file prompt từng cảnh).
  - Canva: link mẫu Bulk Create (hiện nút mở nhanh ở bước xuất), brand kit. Công cụ khác: ô ghi chú tự do.
- Mỗi bước có 3 nút: **Chạy bằng AI** (gọi API), **Copy prompt** (dán sang claude.ai / Gemini nếu không dùng API) và **Dán kết quả**.
- **▶ Chạy hết tự động = 8 phòng ban + Phòng Duyệt.** Giám đốc giao việc lần lượt; sau MỖI bước, Phòng Duyệt chấm (quy tắc + AI đọc theo tiêu chí của bước, `review.py`). ĐẠT thì sang phòng kế; CHƯA ĐẠT thì trả về phòng đó kèm góp ý, tối đa 2 lần; vẫn chưa đạt thì dừng, hiện khung đỏ với lỗi và nút **Cho qua**. Kết quả chấm lưu ở `review/` của phim. Bước đã có và đã ĐẠT được bỏ qua, nên bấm lại là chạy tiếp.
  1. Nghiên cứu (vidIQ + web) → 2. Biên kịch (dàn ý, kịch bản từng chương) → 3. Mỹ thuật (anchor) → 4. Đạo diễn hình ảnh (micro-shot, xuất prompt)
  5. Quay phim AI (`flow.py`): Google Flow qua [gflow-cli](https://github.com/ffroliva/gflow-cli) (MIT, không chính thức, mở Chrome thật trên tài khoản của bạn). Cài: `pip install gflow-cli` và `playwright install chromium`; đăng nhập bằng nút 🔑 trong app (mỗi tài khoản một tên hồ sơ). Gemini xem từng clip để chấm. Hết credit: dừng và báo đổi tài khoản. Ảnh tham chiếu nhân vật đặt ở `output/anchors/<TAG>.png` thì Flow dùng làm reference.
  6. Âm thanh (`sound.py`): học cách đối thủ chọn nhạc/edit (`research/editStyle.json`), lập nhạc theo chương, tạo nhạc không lời bằng ElevenLabs Music (`output/music/`, giấy phép ở `LICENSE.md`, cần gói trả phí để dùng thương mại), đọc thoại.
  7. Dựng phim (`capcut.py`): `output/capcut/` gồm timeline, phụ đề `.srt`, `edit_plan.md` (âm lượng nhạc thấp hơn giọng ~20 dB); có `pip install pycapcut==0.0.4` thì tạo luôn bản nháp CapCut.
  8. Phát hành (`publish.py`): `output/publish/youtube.md` (tiêu đề, A/B, mô tả có mốc chương, tag, thumbnail, bình luận ghim).
- **Nghiên cứu bằng vidIQ tự động**: nhập *Khóa API vidIQ* (app.vidiq.com → Account Settings → MCP → API Keys, khóa chỉ đọc) và khóa Claude trong 🧰 Công cụ. Bước 1 sẽ gọi Claude API kèm máy chủ MCP của vidIQ (`https://mcp.vidiq.com/mcp`): xem kênh, video mới nhất của đối thủ, từ khóa đang lên, outlier, rồi chọn chủ đề và tiêu đề. Nút *Kiểm tra khóa* gọi `vidiq_balance` (miễn phí).
- Dự phòng video: đặt *Tạo clip bằng* = `omni` để dùng Gemini Omni Flash qua API (tính USD theo giây, giới hạn `VIDEO_MAX_USD`), hoặc `manual` để tự làm trên Flow.
- **🔎 AI tự nghiên cứu** (khi chưa có khóa vidIQ): Gemini (Google Search) hoặc Claude (web search) tìm video đang nổi, từ khóa, chấm điểm chủ đề và đề xuất tiêu đề; không bịa số (thiếu nguồn thì để trống). vidIQ vẫn dùng được bằng cách copy hướng dẫn sang Claude.
- Chương dài được bóc micro-shot theo từng nhóm 6 cảnh (đổi bằng `BREAKDOWN_SCENES_PER_CALL`) rồi gộp, để AI không bị cắt ngang. Lỗi mạng / quá tải tự thử lại một lần.
- Bước xuất có nút copy prompt ẢNH / VIDEO cho từng shot để dán vào Flow, và nút tải CSV Canva, file thoại.
- Phim lưu trong `phim/<TenPhim>/` (đổi bằng `python app.py --films D:/Phim`).
- vidIQ chỉ dùng được qua Claude có connector vidIQ: app đưa hướng dẫn để copy sang Claude và nhận lại JSON kết quả.

## Dòng lệnh

## Quy trình một phim

```bash
cd tools/filmPipeline
python film.py new phim/TenPhim                 # tạo phim/TenPhim/{film.xlsx, kichBan/, aiOutput/}
```

0. **Nghiên cứu vidIQ** (Claude chạy, vì vidIQ chỉ có qua connector): nhờ Claude "chạy khâu nghiên cứu theo `stagePrompts/research.md`". Claude kiểm tra kênh, tìm video đối thủ đang nổi, từ khóa, chấm điểm 3–5 chủ đề, sinh tiêu đề, rồi lưu `research/<ngày>.json`. Sau đó `python film.py research phim/TenPhim research/<ngày>.json` nạp vào tab KEYWORD và tạo `research/brief.md`. Ví dụ thật: `data/research/sample_2026-12-03.json`.
0b. **Dàn ý cả phim**: `python film.py prompt outline phim/TenPhim phim/TenPhim/research/brief.md` → dán vào AI → `import` JSON trả về. Lệnh này ghi các chương vào tab DAN_Y, nhân vật vào ASSET_BIBLE và tạo `kichBan/dan_y_CH01.md`, `dan_y_CH02.md`…
1. **Kịch bản**: chạy `python film.py prompt script phim/TenPhim phim/TenPhim/kichBan/dan_y_CH01.md`, dán file prompt vào Claude/Gemini, lưu kịch bản trả về thành `phim/TenPhim/kichBan/CH01.md`. Mỗi chương một file, định dạng giống `data/sampleScriptCh03.md`.
2. **Asset Bible**: `python film.py prompt assets phim/TenPhim phim/TenPhim/kichBan/CH01.md` → dán vào AI → lưu JSON trả về → `python film.py import phim/TenPhim <file.json>`. Xem lại tab ASSET_BIBLE, sửa anchor, thêm `voice_id` ElevenLabs và link ảnh tham chiếu.
3. **Bóc micro-shot**: `python film.py prompt breakdown ...` → dán vào AI → lưu JSON → `import`. Lệnh import tự kiểm tra quy tắc.
4. **Chỉnh tay** trong `film.xlsx` nếu cần (đổi mã góc máy, thời lượng…), rồi `python film.py check phim/TenPhim`.
5. **Xuất**: `python film.py build phim/TenPhim` → thư mục `output/`.

Có khóa API thì bỏ qua bước dán tay:

```bash
export ANTHROPIC_API_KEY=...     # hoặc GEMINI_API_KEY (tùy chọn CLAUDE_MODEL / GEMINI_MODEL)
python film.py ai breakdown phim/TenPhim phim/TenPhim/kichBan/CH01.md --api claude
python film.py airesearch phim/TenPhim --api gemini --idea "Samson, sử thi tối"   # AI tìm web chọn chủ đề
python film.py auto phim/TenPhim --api claude --idea "..." [--pause outline] [--no-voice]  # cả quy trình
```

## Đầu ra (`output/`)

| File | Dùng để |
|---|---|
| `flow/Cxx.txt` | Mỗi cảnh một file. Cảnh **Gộp**: 1 prompt video 8s có mốc `[00:00-00:02]` + ảnh keyframe. Cảnh **Tách**: prompt ẢNH + VIDEO cho từng micro-shot. Dán theo thứ tự vào Flow. |
| `video_prompts.txt`, `image_prompts.txt` | Tất cả prompt, cách nhau một dòng trống, để dán hàng loạt. |
| `prompts.csv`, `shots.json` | Bảng tổng theo schema micro-shot của style guide, có `film_time` trên toàn phim. |
| `canva_bulk_create.csv` | Canva → Bulk Create → tải CSV lên để làm storyboard. |
| `voice_lines.csv` | Thoại và lời dẫn theo thứ tự thời gian, kèm voice_id và tên file. `python film.py voice phim/TenPhim` (cần `ELEVENLABS_API_KEY`) đọc thành `output/audio/*.mp3`. |
| `report.md` | Số cảnh, shot, clip cần tạo, tổng thời lượng, lỗi và cảnh báo. |

## Quy tắc tự kiểm tra

Lỗi: mã không có trong thư viện, tag chưa có trong ASSET_BIBLE, shot > 8s, cảnh Gộp > 8s, thoại thiếu người nói.
Cảnh báo: hai shot liền cùng cỡ cảnh + góc máy, cảnh < 3 cỡ cảnh, một chuyển động lặp > 3 shot, hở/chồng thời gian, chương thiếu góc lạ, bối cảnh thiếu anchor.

## Tùy biến

- `data/cinemaLibrary.md`: thư viện mã góc máy, ánh sáng, chuyển động. Thêm dòng mới là script dùng được ngay; chạy `python buildTemplate.py data/pipelineTemplate.xlsx` để cập nhật danh sách chọn trong Sheet.
- Tab STYLE trong `film.xlsx`: hậu tố prompt ảnh/video, negative, câu mở prompt gộp, đổi theo từng phim.
- `stagePrompts/*.md`: system prompt cho từng bước AI.
