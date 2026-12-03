# THƯ VIỆN NGÔN NGỮ ĐIỆN ẢNH CHO MICRO-SHOT (VEO / FLOW)

Dùng cùng `style_guide_prompt_template_phim_s_thi_ai.md`. Cụm từ prompt viết dạng đứng độc lập (không có chỗ trống cần điền) để Sheet và script ghép tự động. Mỗi mục có **mã** (để làm danh sách chọn trong Sheet và để script đọc), **tên tiếng Việt**, **cụm từ đưa vào prompt** (tiếng Anh, Veo hiểu tốt nhất) và **khi nào dùng**.

Công thức một prompt micro-shot:

```
[Cỡ cảnh] + [Góc máy] + [Ống kính] of [Chủ thể + ANCHOR_TAG] [hành động], [Chuyển động máy], [Ánh sáng], [Khí quyển/FX], [Tốc độ], [Style guide cố định]
```

---

## 1. CỠ CẢNH (SHOT SIZE)

| Mã | Tên | Prompt | Khi dùng |
|---|---|---|---|
| SZ-EWS | Toàn cảnh cực rộng | extreme wide shot, epic establishing vista | Mở chương, lập thành, quy mô đại quân |
| SZ-WS | Toàn cảnh | wide shot, full environment visible | Đặt nhân vật vào bối cảnh, trận đánh |
| SZ-FS | Toàn thân | full shot, head to toe | Dáng đứng, trang phục, tư thế chiến đấu |
| SZ-MWS | Trung toàn | medium wide shot, knees up | Nhóm 2–4 người, di chuyển |
| SZ-MS | Trung cảnh | medium shot, waist up | Đối thoại, cử chỉ |
| SZ-MCU | Cận trung | medium close-up, chest up | Thoại quan trọng, phản ứng |
| SZ-CU | Cận cảnh | close-up on face | Cảm xúc, quyết định |
| SZ-ECU | Đặc tả | extreme close-up detail | Ánh mắt, nắm chặt kiếm, giọt máu, lời tiên tri |
| SZ-INS | Cắt chèn chi tiết | insert shot, tight macro detail | Vó ngựa, lá cờ, ấn tín, ngọn lửa |
| SZ-OTS | Qua vai | over-the-shoulder shot | Đối đầu hai nhân vật |
| SZ-2S | Cảnh đôi | two-shot, both characters in frame | Quan hệ, căng thẳng giữa hai người |
| SZ-POV | Góc nhìn nhân vật | first-person POV shot | Hoảng loạn, nhìn kẻ thù, bị thương |

## 2. GÓC MÁY (ANGLE)

| Mã | Tên | Prompt | Hiệu ứng cảm xúc |
|---|---|---|---|
| AN-EYE | Ngang tầm mắt | eye-level angle | Trung tính, gần gũi |
| AN-LOW | Góc thấp | low-angle shot looking up | Quyền lực, uy nghi, đe dọa |
| AN-WORM | Sát đất | worm's-eye view, camera on the ground | Vó ngựa, bước chân đại quân, quy mô khổng lồ |
| AN-HIGH | Góc cao | high-angle shot looking down | Yếu thế, cô độc, thất bại |
| AN-TOP | Thẳng từ trên | top-down overhead shot, bird's-eye | Đội hình quân, chiến trường, xác người sau trận |
| AN-AERIAL | Flycam | aerial drone shot sweeping over | Hành quân, thành trì, sa mạc mênh mông |
| AN-DUTCH | Nghiêng khung | dutch angle, tilted horizon | Hỗn loạn, điên loạn, phản bội |
| AN-SHOULDER | Ngang vai thấp | shoulder-level, slightly below eye line | Anh hùng nhưng vẫn gần người xem |
| AN-HIP | Ngang hông | hip-level shot | Rút kiếm, đấu tay đôi kiểu cao bồi |
| AN-GROUND-TRACK | Bám sát mặt đất | low ground-level tracking alongside | Bánh chiến xa, móng ngựa, bụi cuốn |
| AN-THROUGH | Xuyên tiền cảnh | shot through blurred foreground elements | Chiều sâu, cảm giác bị theo dõi |
| AN-REFLECT | Qua phản chiếu | seen as a reflection in water or polished metal | Nội tâm, nhân đôi, điềm báo |

## 3. CHUYỂN ĐỘNG MÁY (CAMERA MOVEMENT)

| Mã | Tên | Prompt | Khi dùng |
|---|---|---|---|
| MV-STATIC | Máy tĩnh | locked-off static camera | Khoảnh khắc nặng ký, để diễn xuất nói |
| MV-PUSH | Đẩy vào chậm | slow push-in on the subject | Nhận ra sự thật, căng dần |
| MV-PULL | Kéo ra | slow pull-back revealing the surroundings | Tiết lộ quy mô, cô độc |
| MV-DOLLYZOOM | Dolly zoom (Vertigo) | dolly zoom, background warps | Sốc, choáng váng |
| MV-TRACK | Bám theo ngang | lateral tracking shot moving alongside the subject | Hành quân, cưỡi ngựa |
| MV-FOLLOW | Bám sau lưng | follow shot from behind the subject | Dẫn người xem vào nơi mới |
| MV-LEAD | Lùi trước mặt | leading shot, camera moving backward ahead of the subject | Tướng quân bước tới, quyết tâm |
| MV-ORBIT | Xoay quanh | slow 180° orbit around the subject | Khoảnh khắc anh hùng, tuyên thệ |
| MV-CRANEUP | Cẩu lên | crane up revealing what lies behind | Từ cá nhân sang đại cục |
| MV-CRANEDOWN | Cẩu xuống | crane down from sky to ground level | Vào cảnh, hạ xuống chiến trường |
| MV-PAN | Lia ngang | slow pan across the scene | Quét đội hình, phong cảnh |
| MV-WHIP | Lia nhanh | whip pan | Chuyển cảnh năng động, bất ngờ |
| MV-TILTUP | Ngửa máy lên | slow tilt up from feet to face | Giới thiệu nhân vật, tượng thần |
| MV-HANDHELD | Cầm tay | handheld camera, subtle shake | Hỗn chiến, hoảng loạn, chân thực |
| MV-SHAKE | Rung mạnh | violent camera shake from an impact | Va chạm, nổ, sập thành |
| MV-FPV | Drone FPV | FPV drone diving fast through the scene | Cảnh mở màn ngoạn mục |
| MV-RACK | Đổi nét | rack focus from foreground to background | Chuyển chú ý, tiết lộ kẻ thù phía sau |
| MV-ARC-LOW | Vòng cung thấp | low arc shot circling the subject | Nhân vật đứng giữa vòng vây |
| MV-STEADICAM | Steadicam lướt | smooth steadicam glide through the scene | Đi xuyên doanh trại, lễ hội, khám phá |
| MV-SNORRICAM | Gắn máy lên người | body-mounted camera, face fixed, world moves | Say, mất phương hướng, chạy trốn |

## 4. ỐNG KÍNH VÀ ĐỘ SÂU TRƯỜNG ẢNH

| Mã | Tên | Prompt | Khi dùng |
|---|---|---|---|
| LS-14 | Siêu rộng 14mm | 14mm ultra-wide lens, distorted edges | Sát đất, FPV, cảm giác khổng lồ |
| LS-24 | Rộng 24mm | 24mm wide lens | Toàn cảnh có chiều sâu |
| LS-35A | Anamorphic 35mm (mặc định) | 35mm anamorphic lens, oval bokeh, horizontal flares | Hầu hết cảnh, khớp style guide |
| LS-50 | 50mm | 50mm lens, natural perspective | Đối thoại |
| LS-85 | Chân dung 85mm | 85mm portrait lens, creamy bokeh | Cận mặt cảm xúc |
| LS-200 | Tele 200mm | 200mm telephoto, compressed background | Đại quân dồn nén, mặt trời khổng lồ sau lưng |
| LS-MACRO | Macro | macro lens, extreme detail | Giọt máu, hạt cát, mắt |
| DF-SHALLOW | Xóa phông sâu | shallow depth of field, f/1.4 | Tách nhân vật khỏi hỗn loạn |
| DF-DEEP | Nét sâu | deep focus, everything sharp | Bố cục nhiều lớp |
| DF-SPLIT | Nét đôi | split diopter, foreground and background both sharp | Đối đầu hai tầng |

## 5. ÁNH SÁNG

### 5a. Thời điểm và nguồn sáng tự nhiên

| Mã | Tên | Prompt | Cảm xúc |
|---|---|---|---|
| LT-GOLDEN | Giờ vàng | golden hour, low warm sun | Hy vọng, vinh quang |
| LT-BLUE | Giờ xanh | blue hour, cold twilight | U buồn, trước bão |
| LT-DAWN | Bình minh sương | misty dawn, soft diffused light | Khởi đầu, tiên tri |
| LT-NOON | Nắng gắt trưa | harsh overhead midday sun, hard shadows | Sa mạc, khắc nghiệt, kiệt sức |
| LT-OVERCAST | Trời âm u | overcast sky, flat grey light | Tang thương, sau trận |
| LT-STORM | Bão tố | stormy sky, lightning flashes | Thần linh nổi giận, cao trào |
| LT-MOON | Ánh trăng | cold moonlight, silver rim | Âm mưu ban đêm |
| LT-ECLIPSE | Nhật thực / trời đỏ | eclipse light, blood-red sky | Điềm dữ, khải huyền |

### 5b. Kiểu chiếu sáng

| Mã | Tên | Prompt | Khi dùng |
|---|---|---|---|
| LT-CHIARO | Tương phản sáng tối | chiaroscuro lighting, deep shadows | Đền thờ, lều trại (style guide) |
| LT-TORCH | Lửa đuốc | warm flickering torchlight against deep teal shadows | Ban đêm mặc định |
| LT-REMBRANDT | Rembrandt | Rembrandt lighting, triangle of light on cheek | Chân dung vua, tướng |
| LT-RIM | Viền sáng | strong rim light outlining silhouette | Tách nhân vật khỏi nền tối |
| LT-BACK | Ngược sáng | backlit by the sun, glowing dust | Anh hùng xuất hiện |
| LT-SILHOUETTE | Bóng đen | full silhouette against bright sky | Hình tượng, đoàn quân trên đồi |
| LT-GODRAYS | Tia sáng thần thánh | volumetric god rays piercing through | Thần linh, phép màu, tiên tri |
| LT-FIRE | Ánh lửa cháy | lit by burning city, orange glow | Thành thất thủ |
| LT-UNDER | Sáng từ dưới | underlighting from campfire | Kể chuyện ma, kẻ ác |
| LT-SPLIT | Nửa mặt | split lighting, half face in darkness | Nội tâm giằng xé, phản bội |
| LT-PRACTICAL | Nguồn sáng trong cảnh | lit only by practical oil lamps | Chân thực, thân mật |
| LT-DAPPLED | Nắng xuyên lá | dappled sunlight through leaves | Ốc đảo, yên bình |
| LT-LIGHTNING | Chớp sáng | scene revealed only by lightning flashes | Kinh dị, bất ngờ |

## 6. KHÍ QUYỂN VÀ HIỆU ỨNG (FX)

| Mã | Prompt |
|---|---|
| FX-DUST | dust kicked up, swirling sand particles |
| FX-SMOKE | drifting battlefield smoke |
| FX-EMBERS | floating embers and ash |
| FX-FOG | low ground fog |
| FX-RAIN | heavy rain, droplets on armor |
| FX-SNOW | falling snow, breath vapor |
| FX-HEAT | heat haze shimmer on the horizon |
| FX-BANNERS | banners whipping in strong wind |
| FX-BLOOD | blood spatter on lens (dùng tiết chế) |
| FX-INCENSE | incense smoke curling in light beams |
| FX-SANDSTORM | wall of sandstorm rolling in, visibility collapsing |
| FX-SPARKS | sparks flying from clashing metal |
| FX-ARROWS | volley of arrows darkening the sky |
| FX-VULTURES | vultures circling overhead |
| FX-SPLASH | water and mud splashing under hooves |

## 7. TỐC ĐỘ VÀ NHỊP

| Mã | Tên | Prompt | Khi dùng |
|---|---|---|---|
| SP-REAL | Tốc độ thật | real-time speed | Mặc định |
| SP-SLOW | Chậm | slow motion, 120fps | Va chạm, giọt nước mắt, mũi tên bay |
| SP-RAMP | Dồn tốc | speed ramp: real-time into slow motion at impact | Khoảnh khắc chém, ngựa nhảy |
| SP-TIMELAPSE | Tua nhanh | time-lapse of clouds / sun moving | Chuyển thời gian, chờ đợi |
| SP-FREEZE | Gần đứng hình | near-frozen moment, particles suspended | Cao trào trước Title Card |

## 8. CHUYỂN CẢNH TRONG MÁY (để micro-shot nối mượt)

| Mã | Cách làm | Prompt gợi ý cho shot sau |
|---|---|---|
| TR-MATCH | Khớp hình dạng | match cut: [shield] becomes [full moon] |
| TR-WIPE | Vật thể quét qua khung | a horse passes in front of the lens, wiping frame |
| TR-WHIP | Lia nhanh nối lia nhanh | ends with whip pan right / starts with whip pan right |
| TR-DARK | Tối đen | camera pushes into dark armor, frame goes black |
| TR-FOCUS | Mờ nét | defocus to blur, then refocus on new scene |
| TR-SOUND | Nối bằng âm thanh | (ghi ở cột SFX: tiếng trống nối cảnh) |

---

## 9. CÔNG THỨC GHÉP SẴN THEO LOẠI CẢNH

Mỗi công thức là một chuỗi micro-shot gợi ý; prompt bóc tách ở bước 2 sẽ chọn và biến tấu, không lặp nguyên khuôn.

**Hành quân / đại quân tiến**
1. SZ-INS + AN-WORM + LS-14: vó ngựa, FX-DUST, SP-SLOW
2. SZ-EWS + AN-AERIAL + MV-TRACK: đội hình trải dài, LT-GOLDEN hoặc LT-NOON + FX-HEAT
3. SZ-MCU + AN-LOW + MV-LEAD: tướng quân, LT-BACK, FX-BANNERS
4. SZ-EWS + LS-200: đoàn quân dồn nén dưới mặt trời khổng lồ, LT-SILHOUETTE

**Trước trận (căng thẳng)**
1. SZ-EWS + AN-HIGH: hai đạo quân đối diện, LT-BLUE hoặc LT-OVERCAST, FX-FOG
2. SZ-ECU: mắt tướng, LS-85, LT-SPLIT, MV-STATIC
3. SZ-INS: tay siết chuôi kiếm, LS-MACRO
4. SZ-OTS + DF-SPLIT: nhìn sang kẻ thù, MV-RACK

**Giao chiến**
1. MV-FPV xuyên qua hàng quân, FX-SMOKE + FX-EMBERS
2. SZ-MS + MV-HANDHELD: đấu tay đôi
3. SZ-CU + SP-RAMP: nhát chém, MV-SHAKE
4. SZ-TOP: hỗn chiến nhìn từ trên
5. SZ-POV: lính ngã, bầu trời quay cuồng, AN-DUTCH

**Lời tiên tri / thần linh**
1. SZ-WS + AN-LOW: đền thờ, LT-GODRAYS, FX-INCENSE
2. SZ-ECU: mắt nhà tiên tri, LT-UNDER hoặc LT-PRACTICAL
3. MV-PUSH chậm vào khuôn mặt người nghe, LT-CHIARO
4. SZ-EWS + LT-STORM hoặc LT-ECLIPSE: điềm báo trên trời

**Đối thoại trong lều / cung điện**
1. SZ-WS + AN-THROUGH (qua vải lều / ngọn lửa): LT-TORCH
2. SZ-OTS luân phiên, LS-50, LT-REMBRANDT
3. SZ-MCU + MV-PUSH khi câu thoại nặng ký, rồi [SILENCE 2–4s]
4. SZ-INS: bản đồ, chén rượu, ấn tín

**Bi kịch / mất mát**
1. SZ-WS + AN-HIGH + MV-PULL: nhân vật quỳ giữa xác người, LT-OVERCAST, FX-SMOKE
2. SZ-CU + LS-85 + DF-SHALLOW: nước mắt, SP-SLOW
3. SZ-ECU: bàn tay buông vũ khí
4. MV-CRANEUP rất chậm: cô độc giữa chiến trường

**Thành thất thủ**
1. SZ-EWS + LT-FIRE: thành cháy, FX-EMBERS
2. MV-HANDHELD bám dân chạy, AN-EYE
3. SZ-FS + LT-SILHOUETTE: kẻ chinh phục trên tường thành
4. SZ-INS: tượng thần đổ vỡ, SP-SLOW

**Cliffhanger kết tập**
1. SZ-EWS + LS-200: kẻ thù xuất hiện ở đường chân trời, FX-HEAT hoặc FX-DUST
2. SZ-ECU + MV-PUSH: ánh mắt nhân vật chính nhận ra
3. SP-FREEZE, cắt đen

---

## 10. QUY TẮC CHỐNG LẶP ĐỂ VIDEO SÁNG TẠO HƠN

1. **Không hai micro-shot liền nhau cùng cỡ cảnh và cùng góc máy.** Nhảy ít nhất 2 bậc cỡ cảnh (ví dụ WS sang MCU) hoặc đổi góc ít nhất 30°.
2. **Mỗi cảnh có ít nhất 3 cỡ cảnh khác nhau**: một rộng, một trung, một cận hoặc chi tiết.
3. **Mỗi chương dùng ít nhất 1 góc "lạ"**: AN-WORM, AN-TOP, AN-THROUGH, AN-REFLECT, MV-FPV, MV-SNORRICAM, DF-SPLIT.
4. **Không lặp cùng một chuyển động máy quá 3 shot liền.** Xen máy tĩnh giữa các shot chuyển động để có nhịp thở.
5. **Ánh sáng có động cơ**: mỗi nguồn sáng phải có lý do trong cảnh (mặt trời, đuốc, lửa, chớp). Không dùng ánh sáng studio phẳng.
6. **Nhịp theo cảm xúc**: hành động 1–3 giây mỗi shot; cảm xúc và tiên tri 4–8 giây; sau thoại nặng ký chèn [SILENCE 2–4s].
7. **Quy tắc 180°** trong đối thoại và đối đầu: giữ hai nhân vật cùng phía khung, trừ khi cố ý gây mất phương hướng.
8. **Giữ ANCHOR_TAG nguyên văn** trong mọi shot có nhân vật, dù đổi góc máy hay ánh sáng.
9. **Bảng màu theo style guide**: ban ngày tông đất ấm, ban đêm cam đuốc đối lập teal. Mọi lựa chọn ánh sáng ở trên phải nằm trong khung này.
