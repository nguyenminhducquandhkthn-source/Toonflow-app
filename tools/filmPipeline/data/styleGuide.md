# STYLE GUIDE & PROMPT TEMPLATE: PHIM SỬ THI ĐIỆN ẢNH AI (4K)

Tài liệu này quy định chuẩn hình ảnh, nhịp dựng và cấu trúc prompt để AI xuất ra dữ liệu đồng bộ, sẵn sàng đưa vào quy trình sản xuất hàng loạt (Midjourney, Flux, Veo, Kling, ElevenLabs, Python/n8n).

---

## 1. VISUAL STYLE GUIDE (QUY CHUẨN HÌNH ẢNH)

- **Tỷ lệ khung hình:** 16:9 (Widescreen Cinematic 4K, 24fps).
- **Chất liệu hình ảnh:** Điện ảnh chân thực (Photorealistic, Live-action epic film), quay bằng ống kính anamorphic 35mm, có hạt phim nhẹ (subtle film grain), độ sâu trường ảnh tự nhiên (shallow depth of field).
- **Bảng màu chủ đạo (Color Palette):**
  - *Bối cảnh ban ngày / sa mạc / chiến trường:* Tông đất ấm, vàng cát, nâu cháy, xanh xám bụi bặm (muted earthy tones, desaturated gold, dusty ochre).
  - *Bối cảnh ban đêm / đền thờ / lều trại:* Tương phản ánh sáng mạnh (chiaroscuro), ánh lửa đuốc cam ấm đối lập với bóng tối xanh thẫm (warm flickering torchlight against deep teal shadows).
- **Chi tiết hiện thực (Anti-AI Look):**
  - Da nhân vật phải có kết cấu thật (nếp nhăn, mồ hôi, bụi bẩn, vết sẹo).
  - Trang phục vải thô (linen, len dệt tay, da thuộc, giáp đồng/sắt trầy xước), tuyệt đối không bóng loáng hay quá sạch sẽ.
- **Điều cấm kỵ (Negative Constraints):** Không da nhựa (plastic skin), không màu sắc rực rỡ kiểu hoạt hình/3D game, không chi tiết hiện đại, không ánh sáng studio phẳng.

---

## 2. CẤU TRÚC KỊCH BẢN & NHỊP DỰNG (PACING)

Áp dụng công thức giữ chân người xem phim dài (60–150 phút):

1. **Cold Open / Trailer Hook (2 – 3 phút đầu):**
   - Cắt nhanh 5–7 phân cảnh cao trào nhất toàn phim (chiến trận, lời tiên tri, xung đột nội tâm, khoảnh khắc bi kịch).
   - Lời dẫn ngắn, giàu sức nặng, xen kẽ tiếng trống trầm (cinematic boom) và khoảng lặng đột ngột trước khi vào Title Card.
2. **Tỷ lệ Thoại – Dẫn chuyện – Khoảng lặng:**
   - **Show, don't tell:** Không để Narrator giải thích những gì hình ảnh đã thể hiện rõ.
   - Luôn chèn thẻ `[SILENCE / SFX]` từ 2–4 giây sau các câu thoại nặng ký hoặc trước khi chuyển cảnh để tạo cảm giác điện ảnh.
3. **Kết phim (Cliffhanger):**
   - Khép lại bằng một phân cảnh mở gợi kịch tính cho tập tiếp theo (ví dụ: kẻ thù xuất hiện ở đường chân trời, nhân vật chính nhận sứ mệnh mới).

---

## 3. ASSET BIBLE TEMPLATE (KHÓA ĐỒNG BỘ NHÂN VẬT)

Trước khi viết prompt phân cảnh, AI **bắt buộc** định nghĩa và giữ nguyên cụm từ khóa (Anchor Tag) cho từng nhân vật qua các giai đoạn tuổi:

```text
[CHAR_ID]: Tên nhân vật (Giai đoạn tuổi)
- Ngoại hình cố định: [Độ tuổi, cấu trúc mặt, râu/tóc, màu mắt, dấu ấn đặc trưng]
- Trang phục cố định: [Chất liệu, màu sắc, phụ kiện/đạo cụ đặc trưng]
- Khí chất: [Ánh mắt, dáng đứng, sắc thái cảm xúc chủ đạo]
```

*Ví dụ:*
- `[SAMUEL_ELDER]`: 70-year-old Israelite prophet, long weathered face, deep-set solemn dark eyes, long flowing silver-white beard and hair, wearing a rough-woven dark brown wool mantle over a dusty beige linen tunic, holding a gnarled wooden staff.

---

## 4. PROMPT TEMPLATES CHUẨN

### A. Prompt tạo ảnh Keyframe (Midjourney / Flux / Imagen)
Cấu trúc bắt buộc (luôn viết bằng tiếng Anh):
> `[Shot Type & Camera Angle]`, `[Character Anchor from Asset Bible]`, `[Specific Action & Micro-expression]`, `[Historical Setting & Background Elements]`, `[Lighting & Atmosphere]`, `epic biblical cinema, shot on ARRI Alexa 65, 35mm anamorphic lens, photorealistic, hyper-detailed weathered textures, natural film grain, dramatic chiaroscuro lighting, 8k --ar 16:9`

### B. Prompt chuyển động Video (Veo / Kling / Runway)
Cấu trúc bắt buộc (tập trung vào chuyển động chậm, mượt, không biến dạng khuôn mặt):
> `[Camera Movement: e.g., Slow cinematic push-in / Subtle handheld pan]`. `[Subject Motion: e.g., The prophet slowly turns his head, eyes glistening, chest rising with a deep breath]`. `[Environment Motion: e.g., Dust motes floating in golden sunbeams, cloak fluttering gently in the desert wind, flickering torchlight]`. `24fps, cinematic epic film pacing, realistic physics.`

### C. Định dạng kịch bản Âm thanh & Lồng tiếng (ElevenLabs / Sound Design)
Mọi dòng thoại phải gắn thẻ rõ ràng để script tự động tách file âm thanh:
- `[NARRATOR | Tone: Deep, resonant, slow]`: Lời dẫn chuyện.
- `[CHAR_ID | Emotion: Whispering, trembling]`: Lời thoại nhân vật.
- `[SFX]`: Âm thanh môi trường (ví dụ: *crackling fire, distant thunder, heavy footsteps on stone, clashing bronze swords*).
- `[PAUSE: 2.5s]`: Khoảng lặng điện ảnh.

---

## 5. ĐỊNH DẠNG ĐẦU RA CHO PIPELINE TỰ ĐỘNG (MICRO-SHOT SCHEMA)

Khi được yêu cầu phân rã kịch bản thành Micro-Shot (mỗi shot 4–8 giây), AI xuất dữ liệu theo đúng cấu trúc bảng hoặc JSON sau để nạp vào công cụ tự động hóa:

```json
{
  "scene_id": "S01",
  "shot_id": "S01_001",
  "duration_sec": 6,
  "shot_type": "Extreme Wide Shot",
  "audio_type": "NARRATOR",
  "speaker_id": "NARRATOR",
  "dialogue_or_vo": "In the silence before dawn, a kingdom held its breath.",
  "sfx": "Low desert wind, distant rams horn echoing",
  "pause_after_sec": 1.5,
  "image_prompt": "...",
  "video_motion_prompt": "..."
}
```