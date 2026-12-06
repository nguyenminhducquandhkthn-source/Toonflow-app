"""🕵️ Phòng Duyệt: chấm kết quả của MỖI bước trước khi sang phòng kế tiếp.

Mỗi lần chấm = kiểm tra theo quy tắc (agents.qa*) + AI đọc kết quả theo tiêu chí của bước đó.
ĐẠT  → ghi review/status.json, phòng kế tiếp được làm.
CHƯA ĐẠT → trả về phòng phụ trách kèm góp ý; sau agents.MAX_REDO lần vẫn chưa đạt thì DỪNG và hỏi người dùng
(bấm "Cho qua" trong app, hoặc tự sửa rồi chạy lại).
"""
import base64, json, os, re, shutil, subprocess, tempfile, threading, time, urllib.request
import agents, llm

# Tiêu chí từng bước (giống bảng "Phòng Duyệt kiểm gì ở từng bước" trên sơ đồ)
CRITERIA = {
    "research": "Số liệu có nguồn (vidIQ/web), chủ đề hợp định hướng kênh, không trùng y hệt video đối thủ đã làm, từ khóa có lượt tìm và mức cạnh tranh hợp lý, tiêu đề hấp dẫn.",
    "outline": "Đủ chương cho thời lượng phim, mạch truyện chặt (mở đầu gây tò mò, cao trào, kết), mỗi chương có mục tiêu rõ, nhân vật và bối cảnh nhất quán, bám chủ đề đã chọn.",
    "script": "Đủ dài cho thời lượng chương, không bị cắt ngang, mở đầu chương cuốn, thoại tự nhiên và đúng tính cách, lời dẫn giàu hình ảnh, bám dàn ý, không mâu thuẫn với chương trước, đúng ngôn ngữ kênh.",
    "assets": "Mọi nhân vật, bối cảnh, đạo cụ có mô tả cố định (anchor) đủ cụ thể để AI vẽ giống nhau mọi shot (tuổi, khuôn mặt, tóc, trang phục, màu), không mâu thuẫn giữa các asset, hợp thời đại câu chuyện.",
    "shots": "Đủ cảnh như kịch bản, không lặp góc máy liên tiếp, mỗi shot tối đa 8 giây, cỡ cảnh và chuyển động phục vụ cảm xúc, thoại khớp shot, prompt rõ ràng.",
    "refImage": "Ảnh khớp đúng mô tả (tuổi, khuôn mặt, tóc, trang phục, màu, chất liệu, kiến trúc), hợp thời đại câu chuyện, rõ nét, không méo, không thừa ngón tay, không chữ hay logo, nhân vật thấy rõ mặt và toàn thân, đủ tốt để làm mẫu cho cả phim. Đây là ẢNH MẪU (reference sheet): nền xám/trơn studio, ánh sáng đều, tư thế đứng thẳng là ĐÚNG CHUẨN, không trừ điểm vì thiếu bối cảnh hay thiếu kịch tính; chỉ chấm độ đúng mô tả và độ dùng được làm mẫu.",
    "frame": "Ảnh khung đầu đúng nội dung shot (hành động, cỡ cảnh, góc máy, ánh sáng), nhân vật và bối cảnh GIỐNG ảnh tham chiếu đi kèm (mặt, tóc, trang phục, kiến trúc), bố cục điện ảnh 16:9, không méo hình, không thừa ngón tay, không chữ lạ.",
    "clip": "Khuôn mặt và trang phục đúng mô tả nhân vật, không méo hình, không thừa ngón tay hay vật thể lạ, không chữ lạ trên hình, đúng nội dung prompt, chuyển động tự nhiên.",
    "editStyle": "Phân tích có dẫn chứng từ video đối thủ cụ thể (thể loại nhạc, nhịp cắt, chuyển cảnh, âm lượng), đủ để áp dụng.",
    "music": "Nhạc hợp cảm xúc từng chương, có nguồn và giấy phép dùng thương mại, không có lời (để không lấn giọng), âm lượng nhạc thấp hơn giọng đọc.",
    "voice": "Đủ file cho mọi câu thoại và lời dẫn, đúng giọng từng nhân vật, đọc đúng chữ, âm lượng đều.",
    "edit": "Đủ clip đúng thứ tự, giọng và phụ đề đặt đúng thời điểm, nhạc nền nhỏ hơn giọng, nhịp và chuyển cảnh theo phong cách đối thủ làm tốt, tổng thời lượng hợp lý.",
    "publish": "Tiêu đề ≤100 ký tự, chứa từ khóa chính, gây tò mò nhưng không lừa người xem; mô tả có mốc chương bắt đầu 00:00; tag đúng chủ đề (tổng ≤500 ký tự); thumbnail rõ một ý; hợp chính sách YouTube.",
}

# Mục tiêu chung: phim phải có khả năng VIRAL trên YouTube (người xem bấm vào, xem lâu, chia sẻ), không phải điểm số tròn.
VIRAL = {
    "research": "Chủ đề có bằng chứng viral: video đối thủ cùng đề tài vượt trội lượt xem so với kênh (outlier), từ khóa đang lên, góc kể MỚI mà đối thủ chưa khai thác.",
    "outline": "Hook 30 giây đầu gây tò mò mạnh; cứ 2–3 phút có một câu hỏi/bí ẩn mới giữ chân; có cao trào cảm xúc và cú ngoặt; kết khiến người xem muốn bình luận, chia sẻ.",
    "script": "Câu mở chương kéo người xem ngay trong 10–15 giây; cuối chương có cliffhanger; không đoạn nào lê thê quá 60 giây không có sự kiện, cảm xúc hay thông tin mới; có khoảnh khắc đáng trích làm Short.",
    "shots": "Shot mở chương ấn tượng thị giác; có khoảnh khắc 'wow' dùng được làm thumbnail/Short; nhịp hình phục vụ giữ chân (không đều đều).",
    "frame": "Khung hình đủ đẹp và kịch tính để dừng tay người lướt (dùng được làm thumbnail).",
    "clip": "Chuyển động hấp dẫn, có điện ảnh, không gây cảm giác AI rẻ tiền làm người xem bỏ đi.",
    "edit": "Nhịp cắt giữ chân: 30 giây đầu dồn dập, không khoảng chết, nhạc đẩy cảm xúc đúng chỗ.",
    "publish": "Tiêu đề + thumbnail tạo khoảng trống tò mò (curiosity gap) khiến muốn bấm, nhưng đúng nội dung; 2 dòng đầu mô tả cũng là hook.",
}
for k, v in VIRAL.items():
    CRITERIA[k] = CRITERIA[k] + " KHẢ NĂNG VIRAL: " + v

# Phòng nào được đổi gì. Lỗi nằm ở phần BỊ KHÓA (do bước trước làm ra) thì ghi vào "upstream", không đánh trượt phòng này,
# vì phòng này không được phép sửa (vd Đạo diễn hình ảnh phải giữ nguyên văn thoại của kịch bản).
SCOPE = {
    "outline": "Phòng Biên kịch được đổi mọi thứ trong dàn ý. Bị khóa: chủ đề đã chọn ở bước nghiên cứu.",
    "script": "Phòng Biên kịch được đổi lời dẫn, thoại, cách kể trong chương. Bị khóa: dàn ý chương (sự kiện chính, thứ tự).",
    "assets": "Phòng Mỹ thuật được đổi mô tả anchor của asset. Bị khóa: nhân vật/bối cảnh nào xuất hiện (do kịch bản quyết định).",
    "shots": "Phòng Đạo diễn hình ảnh CHỈ được đổi: cách chia shot, thời lượng, cỡ cảnh, góc máy, chuyển động, ống kính, ánh sáng, hiệu ứng, "
             "action/env, gắn tag nhân vật có sẵn vào char1/char2 (TỐI ĐA 2 nhân vật mỗi shot, mỗi ô một tag). Bối cảnh nằm ở location của cảnh "
             "(dòng '== cảnh'), pipeline tự ghép vào mọi shot: KHÔNG đòi tag bối cảnh trong shot; đạo cụ tả bằng lời trong action. "
             "BỊ KHÓA: nội dung thoại và lời dẫn (phải giữ nguyên văn), cốt truyện, sự kiện, thứ tự cảnh (thuộc KỊCH BẢN); "
             "danh sách asset, tên tag, thêm asset mới, mô tả ngoại hình (thuộc MỸ THUẬT). Lỗi ở phần bị khóa → ghi vào \"upstream\", "
             "bắt đầu bằng [KỊCH BẢN] hoặc [MỸ THUẬT], ghi rõ mã cảnh/shot/tag.",
    "refImage": "Phòng Mỹ thuật được vẽ lại ảnh. Bị khóa: mô tả anchor (Asset Bible).",
    "frame": "Phòng Đạo diễn hình ảnh được vẽ lại ảnh khung. Bị khóa: nội dung shot, ảnh tham chiếu.",
    "clip": "Phòng Quay phim được quay lại clip. Bị khóa: ảnh khung đầu, nội dung shot, thoại.",
    "edit": "Phòng Dựng được đổi nhịp, thứ tự, chuyển cảnh, âm lượng. Bị khóa: nội dung clip, thoại, nhạc đã tạo.",
    "publish": "Phòng Phát hành được đổi tiêu đề, mô tả, tag, ý thumbnail. Bị khóa: nội dung phim.",
}

SYSTEM = """Bạn là trưởng PHÒNG DUYỆT của một xưởng phim AI làm phim dài cho YouTube. Mục tiêu của xưởng: mỗi phim phải có khả năng VIRAL
(tỉ lệ bấm cao, người xem ở lại lâu, muốn chia sẻ). Chấm cả lỗi kỹ thuật lẫn sức hút với người xem.
Nhiệm vụ: chấm kết quả một bước, tìm LỖI và chỗ CHƯA HAY, rồi góp ý cụ thể để phòng phụ trách sửa.
Khắt khe nhưng công bằng: chỉ đánh trượt khi có lỗi thật hoặc chất lượng dưới mức phát hành được.
Mỗi góp ý phải chỉ rõ vị trí (chương/cảnh/shot/asset) và cách sửa, viết bằng tiếng Việt.
Trả về DUY NHẤT một khối JSON:
{"pass": true/false, "score": 0-10, "issues": ["lỗi phòng này sửa được + cách sửa", ...],
 "upstream": ["lỗi nằm ở phần BỊ KHÓA (do bước trước làm ra) + cách sửa ở bước đó", ...], "good": ["điểm tốt", ...]}
"pass" = true chỉ khi score >= ngưỡng đạt và không còn lỗi nghiêm trọng trong "issues".
QUAN TRỌNG: chỉ chấm điểm và đánh trượt theo phần PHÒNG NÀY ĐƯỢC ĐỔI (xem "PHẠM VI"). Lỗi ở phần bị khóa KHÔNG trừ điểm,
không đưa vào "issues", chỉ ghi vào "upstream" để xưởng trả đúng phòng gây ra lỗi; đưa vào "issues" thì phòng này sửa mãi không được.
Cách cho điểm: 10 = không còn điểm nào cần sửa. Mỗi điểm trừ phải gắn với một góp ý CỤ THỂ, sửa được, nằm trong "issues";
không trừ điểm vì sở thích chung chung không chỉ ra được chỗ sửa. Nếu có "GÓP Ý LẦN TRƯỚC", kiểm từng điểm: đã sửa thì thôi,
chưa sửa thì nêu lại; không bới thêm lỗi mới vụn vặt ở chỗ lần trước đã chấp nhận."""


MEDIA = ("refImage", "frame", "clip")  # bước tạo ảnh/clip: tốn lượt/credit thật, ngưỡng và số lần sửa riêng


def minScore(kind):
    return env("REVIEW_MEDIA_MIN_SCORE", "7.5") if kind in MEDIA else env("REVIEW_MIN_SCORE", "8.5")


def maxRedoFor(kind):
    if kind in MEDIA:
        try:
            return max(0, int(env("REVIEW_MEDIA_MAX_REDO", "2")))
        except ValueError:
            return 2
    return agents.maxRedo()


def prevPath(path):
    """Bản trước của ảnh/clip đang được sửa (vd LUCIO.png → LUCIO_prev.png)."""
    root, ext = os.path.splitext(path)
    return root + "_prev" + ext


class Blocked(SystemExit):
    """Phòng Duyệt chặn: đã sửa tối đa mà vẫn chưa đạt, hoặc cần người dùng làm gì đó (hết credit, đăng nhập...)."""


def env(k, d=""):
    return (os.environ.get(k) or d).strip()


_LOCK = threading.RLock()  # nhiều thợ chạy song song cùng ghi status.json / needs_look.json


class Gate:
    def __init__(self, base, board, api):
        self.base, self.B, self.api = base, board, api
        self._tl = threading.local()
        self.dir = os.path.join(base, "review")
        os.makedirs(self.dir, exist_ok=True)
        self.statusPath = os.path.join(self.dir, "status.json")
        try:
            self.status = json.load(open(self.statusPath, encoding="utf-8"))
        except Exception:
            self.status = {}

    # ---- lưu trạng thái ----
    def approved(self):
        try:
            return set(json.load(open(os.path.join(self.dir, "approved.json"), encoding="utf-8")))
        except Exception:
            return set()

    def passed(self, item):
        return item in self.approved() or bool(self.status.get(item, {}).get("pass"))

    @property
    def genOnly(self):
        """Lượt 1 “làm hết rồi mới duyệt”: step() chỉ làm sản phẩm còn thiếu, chưa chấm (riêng từng luồng)."""
        return getattr(self._tl, "gen", False)

    @genOnly.setter
    def genOnly(self, v):
        self._tl.gen = v

    @property
    def prevIssues(self):
        return getattr(self._tl, "prev", [])

    @prevIssues.setter
    def prevIssues(self, v):
        self._tl.prev = v

    def record(self, item, res):
        with _LOCK:
            self.status[item] = dict(res, time=time.strftime("%Y-%m-%d %H:%M"))
            json.dump(self.status, open(self.statusPath, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
            with open(os.path.join(self.dir, "log.jsonl"), "a", encoding="utf-8") as f:
                f.write(json.dumps(dict(item=item, **self.status[item]), ensure_ascii=False) + "\n")

    def forget(self, prefix):
        """Xóa kết quả chấm cũ của item (vd "edit") hoặc cả nhóm (vd "clip" xóa mọi "clip:...")."""
        with _LOCK:
            self.status = {k: v for k, v in self.status.items() if not (k == prefix or k.startswith(prefix + ":"))}
            json.dump(self.status, open(self.statusPath, "w", encoding="utf-8"), ensure_ascii=False, indent=1)

    def block(self, dept, item, title, issues, kind="review", action=""):
        if getattr(self, "stopping", False) and os.path.exists(os.path.join(self.dir, "blocked.json")):
            raise Blocked(f"Dừng theo thợ khác ở '{title}'")  # thợ khác đã chặn trước: giữ lời nhắn của thợ đó
        data = dict(dept=dept, deptName=agents.META[dept]["name"], item=item, title=title, issues=issues[:12], kind=kind,
                    action=action, time=time.strftime("%Y-%m-%d %H:%M"))
        json.dump(data, open(os.path.join(self.dir, "blocked.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        self.B.set(dept, status="chờ bạn")
        self.B.set("review", status="chặn", task=title)
        self.B.say("director", f"DỪNG ở '{title}'. {action or 'Cần bạn xem: bấm “Cho qua” nếu chấp nhận, hoặc sửa tay rồi bấm ▶ Chạy hết.'}")
        raise Blocked(f"Phòng Duyệt chặn ở '{title}': " + " | ".join(issues[:5]))

    def clearBlock(self):
        p = os.path.join(self.dir, "blocked.json")
        if os.path.exists(p):
            os.remove(p)

    # ---- chấm ----
    def judge(self, kind, item, title, rules=None, material=None, video=None, dept=None, image=None, scene=None):
        """Chấm một sản phẩm. rules: hàm trả danh sách lỗi quy tắc; material: hàm trả văn bản cho AI đọc;
        video: (đường dẫn mp4, mô tả) để Gemini xem clip. Trả dict(pass, score, issues, good).
        AI chấm lỗi thì thử lại 3 lần; vẫn lỗi thì DỪNG hỏi bạn, không cho bước đi tiếp khi chưa được chấm."""
        self.B.set("review", status="đang làm", task=f"Chấm: {title}")
        issues = list(rules() if rules else [])
        res = dict(score=None, good=[])
        old = self.status.get(item) or {}
        self.prevIssues = [] if old.get("pass") else list(old.get("issues") or [])
        if not issues and env("REVIEW_AI", "on") != "off" and (video or material or image or scene):
            err = None
            for i in range(3):
                try:
                    res = (self.aiScene(kind, scene) if scene else self.aiVideo(kind, *video) if video
                           else self.aiImage(kind, *image) if image else self.aiText(kind, title, material()))
                    err = None
                    break
                except llm.GeminiQuota as e:
                    self.B.set("review", status="chờ", task="")
                    self.block(dept or "review", item, title, [f"Hết lượt Gemini: {e}"], kind="setup",
                               action="Chọn một cách: (1) bật trả phí cho khóa Gemini ở aistudio.google.com › API Keys › Set up billing; "
                                      "(2) trong ⚙ Cài đặt đặt “Phòng Duyệt chấm ảnh/clip bằng” = claude (hoặc auto). Rồi bấm ▶ Chạy hết.")
                except (SystemExit, Exception) as e:
                    err = e
                    m = re.search(r"\b(401|403)\b", str(e)) if getattr(e, "code", None) not in (401, 403) else True
                    if m:  # khóa sai: thử lại vô ích
                        self.B.set("review", status="chờ", task="")
                        self.block(dept or "review", item, title, [f"Khóa API sai hoặc bị khóa khi Phòng Duyệt gọi AI: {str(e)[:200]}"], kind="setup",
                                   action="KHÓA API SAI: kiểm tra ô khóa Claude/Gemini trong ⚙ Cài đặt (khóa Claude bắt đầu bằng sk-ant-), rồi bấm ▶ Chạy hết.")
                    print(f"   (Phòng Duyệt chưa gọi được AI, thử lại: {str(e)[:200]})", flush=True)
                    time.sleep(10 * (i + 1))
            if err is not None:
                self.B.set("review", status="chờ", task="")
                self.block(dept or "review", item, title, [f"Phòng Duyệt không gọi được AI để chấm: {str(err)[:300]}"], kind="setup",
                           action="Kiểm tra khóa API, số dư và mạng trong 🧰 Công cụ, rồi bấm ▶ Chạy hết (bước này sẽ được chấm lại). "
                                  "Nếu chấp nhận không chấm AI thì bấm “Cho qua”.")
            if res.get("pass") is False:
                issues += res.get("issues") or [f"Điểm {res.get('score')}/10, dưới ngưỡng đạt. Nâng chất lượng theo tiêu chí."]
        ok = not issues
        up = [x for x in (res.get("upstream") or []) if x]
        out = {"pass": ok, "score": res.get("score"), "issues": issues, "upstream": up, "good": res.get("good") or [],
               "severe": bool(res.get("severe")) or (kind in MEDIA and bool(issues) and res.get("score") is None)}
        self.record(item, out)
        sc = f" ({out['score']}/10)" if out["score"] is not None else ""
        if ok:
            self.B.say("review", f"ĐẠT{sc}: {title}")
        else:
            self.B.say("review", f"CHƯA ĐẠT{sc}: {title}: " + " | ".join(issues[:6]))
        if up:
            self.B.say("review", f"Lỗi thuộc bước trước (không tính cho phòng này): " + " | ".join(up[:4]))
        self.B.set("review", status="chờ", task="")
        return out

    def head(self, kind):
        sc = SCOPE.get(kind)
        out = (f"## TIÊU CHÍ\n{CRITERIA.get(kind, '')}\n" + (f"## PHẠM VI (phòng này được đổi gì)\n{sc}\n" if sc else "")
               + f"## NGƯỠNG ĐẠT: {minScore(kind)}/10\n")
        if kind in MEDIA:
            out += ('Với ảnh/clip, thêm trường "severe": true CHỈ KHI có lỗi nặng không dùng được: sai người/sai mặt so với tham chiếu, '
                    'sai trang phục rõ rệt, méo hình/thừa chi, có chữ/logo, sai hẳn nội dung. Lỗi nhỏ thì "severe": false.\n')
        if getattr(self, "prevIssues", None):
            out += ("## GÓP Ý LẦN TRƯỚC (kiểm từng điểm đã sửa chưa)\n" + "\n".join(f"- {x}" for x in self.prevIssues[:20])
                    + "\nĐÂY LÀ LƯỢT CHẤM LẠI: chấm theo các góp ý trên (sửa được bao nhiêu thì nâng điểm tương ứng). Chỉ thêm vào \"issues\" "
                      "lỗi MỚI nếu nghiêm trọng; ý muốn làm hay hơn mới thì ghi vào \"notes\", không trừ điểm.\n")
        return out + "\n"

    def engine(self):
        """Ai chấm ảnh/clip: REVIEW_ENGINE = gemini (mặc định) | claude | auto (Gemini, hết lượt thì chuyển Claude)."""
        e = env("REVIEW_ENGINE", "gemini").lower()
        if e == "claude" or getattr(self, "geminiOut", False) or (e == "auto" and not env("GEMINI_API_KEY")):
            return "claude"
        return "gemini"

    def withFallback(self, gem, cla):
        """Chạy bằng Gemini; Gemini hết lượt mà REVIEW_ENGINE=auto và có khóa Claude thì chuyển Claude cho cả lượt chạy."""
        if self.engine() == "claude":
            return cla()
        try:
            return gem()
        except llm.GeminiQuota as e:
            if env("REVIEW_ENGINE", "gemini").lower() == "auto" and env("ANTHROPIC_API_KEY"):
                self.geminiOut = True
                print(f"   ({e} Phòng Duyệt chuyển sang Claude cho phần còn lại của lượt chạy.)", flush=True)
                return cla()
            raise

    def aiText(self, kind, title, text):
        user = f"## BƯỚC: {title}\n" + self.head(kind) + f"## KẾT QUẢ CẦN CHẤM\n{text[:90000]}"
        api = "claude" if (self.api == "gemini" and getattr(self, "geminiOut", False)) else self.api
        if api == "gemini":
            raw = self.withFallback(lambda: llm.call("gemini", SYSTEM, user), lambda: llm.call("claude", SYSTEM, user))
        else:
            raw = llm.call(api, SYSTEM, user)
        data = llm.extractJson(raw)
        data["pass"] = bool(data.get("pass")) and float(data.get("score") or 0) >= float(minScore(kind))
        return data

    def aiVideo(self, kind, path, desc):
        return self.withFallback(lambda: self.geminiVideo(kind, path, desc), lambda: self.claudeVideo(kind, path, desc))

    def aiImage(self, kind, paths, desc):
        return self.withFallback(lambda: self.geminiImage(kind, paths, desc), lambda: self.claudeImage(kind, paths, desc))

    def claudeImage(self, kind, paths, desc):
        """Claude xem ảnh: paths[0] là ảnh cần chấm, các ảnh sau là tham chiếu."""
        parts = []
        for i, p in enumerate(paths):
            parts += [("text", "ẢNH CẦN CHẤM:" if i == 0 else f"ẢNH THAM CHIẾU {i} ({os.path.splitext(os.path.basename(p))[0]}):"), ("image", p)]
        parts.append(("text", self.head(kind) + f"## ẢNH PHẢI THỂ HIỆN\n{desc[:6000]}"))
        return self.score(kind, llm.claudeVision(SYSTEM, parts))

    def claudeVideo(self, kind, path, desc):
        """Claude không xem được video: cắt 6 khung hình đều nhau bằng ffmpeg rồi cho Claude chấm theo thứ tự."""
        frames = self.keyframes(path, 6)
        parts = [("text", f"Đây là {len(frames)} khung hình cắt đều theo thời gian từ MỘT clip (không có tiếng). Chấm clip qua các khung này; "
                          "chuyển động/âm thanh không thấy được thì đừng trừ điểm.")]
        for i, f in enumerate(frames):
            parts += [("text", f"KHUNG {i + 1}/{len(frames)}:"), ("image", f)]
        parts.append(("text", self.head(kind) + f"## CLIP PHẢI THỂ HIỆN\n{desc[:6000]}"))
        return self.score(kind, llm.claudeVision(SYSTEM, parts))

    def aiScene(self, kind, clips):
        """Chấm CẢ MỘT CẢNH một lần: clips = [(mp4, mô tả, mã clip)]. Claude xem 3 khung mỗi clip theo thứ tự, chấm cả cảnh
        (từng clip + liền mạch giữa các clip). Mỗi lỗi ghi mã clip ở đầu, "bad" = các clip phải quay lại."""
        parts = [("text", f"Đây là {len(clips)} clip của CÙNG MỘT CẢNH, theo thứ tự phát. Mỗi clip có 3 khung hình (đầu, giữa, cuối), không có tiếng. "
                          "Chấm cả cảnh: từng clip đúng mô tả, nhân vật/trang phục/bối cảnh nhất quán giữa các clip, nối với nhau liền mạch. "
                          "Chuyển động/âm thanh không thấy được thì đừng trừ điểm.")]
        tmp = []
        try:
            for k, (path, desc, cid) in enumerate(clips):
                fr = self.keyframes(path, 3, tag=f"_{k}")
                tmp.append(os.path.dirname(fr[0]))
                parts.append(("text", f"### CLIP {cid} ({k + 1}/{len(clips)}) phải thể hiện: {desc[:1500]}"))
                parts += [("image", f) for f in fr]
            parts.append(("text", self.head(kind) + 'Thêm trường "bad": [mã clip phải quay lại]. Mỗi mục trong "issues" PHẢI bắt đầu bằng '
                                                      '"[mã clip]" của clip bị lỗi. Clip đạt thì đừng đưa vào "bad".'))
            data = self.score(kind, llm.claudeVision(SYSTEM, parts, 3000))
        finally:
            for d in tmp:
                shutil.rmtree(d, ignore_errors=True)
        ids = {c[2] for c in clips}
        data["bad"] = [x for x in (data.get("bad") or []) if x in ids] or sorted({i for i in ids for x in data.get("issues") or [] if i in x})
        return data

    def keyframes(self, path, n, tag=""):
        ff = shutil.which("ffmpeg")
        if not ff:
            raise RuntimeError("Máy chưa có ffmpeg để cắt khung hình clip cho Claude chấm.")
        out = os.path.join(tempfile.gettempdir(), f"rocesfilm_frames_{threading.get_ident()}{tag}")
        shutil.rmtree(out, ignore_errors=True)
        os.makedirs(out)
        dur = 8.0
        probe = shutil.which("ffprobe")
        if probe:
            try:
                dur = float(subprocess.run([probe, "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path], capture_output=True,
                                           text=True, timeout=60, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout.strip())
            except Exception:
                pass
        frames = []
        for i in range(n):
            f = os.path.join(out, f"f{i}.jpg")
            subprocess.run([ff, "-y", "-loglevel", "error", "-ss", f"{dur * (i + 0.5) / n:.2f}", "-i", path, "-frames:v", "1", "-vf", "scale=-2:720", f],
                           timeout=120, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            if os.path.exists(f):
                frames.append(f)
        if not frames:
            raise RuntimeError(f"Không cắt được khung hình nào từ {os.path.basename(path)}.")
        return frames

    def score(self, kind, raw):
        data = llm.extractJson(raw)
        data["pass"] = bool(data.get("pass")) and float(data.get("score") or 0) >= float(minScore(kind))
        return data

    def geminiVideo(self, kind, path, desc):
        """Gemini xem clip (gửi thẳng file mp4 nhỏ hơn 18 MB). Không có khóa Gemini thì chỉ chấm theo quy tắc."""
        key = env("GEMINI_API_KEY")
        if not key:
            raise RuntimeError("Chưa có khóa Gemini để Phòng Duyệt xem clip.")
        if os.path.getsize(path) > 18 * 1024 * 1024:
            path = self.shrink(path)
        body = {"systemInstruction": {"parts": [{"text": SYSTEM}]},
                "contents": [{"role": "user", "parts": [
                    {"inline_data": {"mime_type": "video/mp4", "data": base64.b64encode(open(path, "rb").read()).decode()}},
                    {"text": self.head(kind) + f"## CLIP PHẢI THỂ HIỆN\n{desc[:6000]}"}]}],
                "generationConfig": {"maxOutputTokens": 4096}}
        model = env("REVIEW_VIDEO_MODEL", "gemini-3.5-flash")
        res = llm.geminiPost(model, key, body)
        u = res.get("usageMetadata", {})
        llm.usage("gemini", u.get("promptTokenCount"), u.get("candidatesTokenCount"))
        data = llm.extractJson("".join(p.get("text", "") for p in res["candidates"][0]["content"]["parts"]))
        data["pass"] = bool(data.get("pass")) and float(data.get("score") or 0) >= float(minScore(kind))
        return data

    def geminiImage(self, kind, paths, desc):
        """Gemini xem ảnh. paths[0] là ảnh cần chấm, các ảnh sau là ảnh tham chiếu để so độ giống."""
        key = env("GEMINI_API_KEY")
        if not key:
            raise RuntimeError("Chưa có khóa Gemini để Phòng Duyệt xem ảnh.")
        parts = []
        for i, p in enumerate(paths):
            parts.append({"text": "ẢNH CẦN CHẤM:" if i == 0 else f"ẢNH THAM CHIẾU {i} ({os.path.splitext(os.path.basename(p))[0]}):"})
            raw = open(p, "rb").read()
            # nhận định dạng theo nội dung (Flow có thể trả JPEG dù tên tệp là .png)
            mime = ("image/jpeg" if raw[:3] == b"\xff\xd8\xff" else "image/webp" if raw[8:12] == b"WEBP" else "image/png")
            parts.append({"inline_data": {"mime_type": mime, "data": base64.b64encode(raw).decode()}})
        parts.append({"text": self.head(kind) + f"## ẢNH PHẢI THỂ HIỆN\n{desc[:6000]}"})
        body = {"systemInstruction": {"parts": [{"text": SYSTEM}]}, "contents": [{"role": "user", "parts": parts}],
                "generationConfig": {"maxOutputTokens": 4096}}
        model = env("REVIEW_VIDEO_MODEL", "gemini-3.5-flash")
        res = llm.geminiPost(model, key, body)
        u = res.get("usageMetadata", {})
        llm.usage("gemini", u.get("promptTokenCount"), u.get("candidatesTokenCount"))
        data = llm.extractJson("".join(p.get("text", "") for p in res["candidates"][0]["content"]["parts"]))
        data["pass"] = bool(data.get("pass")) and float(data.get("score") or 0) >= float(minScore(kind))
        return data

    def shrink(self, path):
        """Clip lớn hơn 18 MB: thu nhỏ còn 480p bằng ffmpeg để gửi Gemini xem (không đụng file gốc)."""
        ff = shutil.which("ffmpeg")
        if not ff:
            raise RuntimeError(f"Clip {os.path.basename(path)} lớn hơn 18 MB và máy chưa có ffmpeg để thu nhỏ.")
        tmp = os.path.join(tempfile.gettempdir(), f"rocesfilm_review_{threading.get_ident()}.mp4")
        subprocess.run([ff, "-y", "-loglevel", "error", "-i", path, "-vf", "scale=-2:480", "-c:v", "libx264", "-crf", "30", "-an", tmp],
                       check=True, timeout=600, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        return tmp

    # ---- nhiều thợ cùng lúc ----
    def parallel(self, items, fn, workers):
        """Chạy fn(item) cho từng item với `workers` thợ song song. Một thợ bị chặn (Blocked) thì không nhận việc mới,
        chờ các thợ đang làm xong việc dở rồi dừng cả lượt với lời nhắn của thợ chặn đầu tiên."""
        items = list(items)
        if workers <= 1 or len(items) <= 1:
            for x in items:
                fn(x)
            return
        from concurrent.futures import ThreadPoolExecutor
        first = []
        self.stopping = False

        def wrap(x):
            if self.stopping:
                return
            try:
                fn(x)
            except BaseException as e:  # Blocked là SystemExit
                with _LOCK:
                    if not first:
                        first.append(e)
                        self.stopping = True
        try:
            with ThreadPoolExecutor(max_workers=workers) as ex:
                list(ex.map(wrap, items))
        finally:
            self.stopping = False
        if first:
            raise first[0]

    # ---- vòng làm → duyệt → sửa ----
    def safeMake(self, dept, item, title, make, feedback):
        """Chạy việc của phòng. Lỗi mạng/máy chủ tạm thời (mất mạng, 429, 5xx, hết giờ chờ) thì tự thử lại 3 lần;
        lỗi khác thì DỪNG ở đúng bước này kèm lời giải thích, thay vì làm sập cả lượt chạy."""
        for i in range(4):
            try:
                return make(feedback)
            except SystemExit:
                raise
            except Exception as e:
                msg = f"{type(e).__name__}: {str(e)[:400]}"
                code = getattr(e, "code", None)
                low = msg.lower()
                temp = (code in (408, 429, 500, 502, 503, 504, 529) or isinstance(e, (TimeoutError, ConnectionError))
                        or any(w in low for w in ("timed out", "timeout", "temporarily", "connection reset", "connection aborted",
                                                  "urlopen error", "overloaded", "rate limit", "unavailable", "remote end closed")))
                if temp and i < 3:
                    print(f"   (lỗi tạm thời, thử lại sau {30 * (i + 1)}s: {msg[:200]})", flush=True)
                    time.sleep(30 * (i + 1))
                    continue
                hint = ("Khóa API sai hoặc hết hạn: kiểm tra trong ⚙ Cài đặt." if code in (401, 403) else
                        "Hết số dư/lượt của dịch vụ: nạp thêm hoặc đổi tài khoản trong ⚙ Cài đặt." if code == 402 or "quota" in low or "credit" in low else
                        "Lỗi mạng hoặc dịch vụ đang quá tải: chờ ít phút rồi bấm ▶ Chạy hết." if temp else
                        "Lỗi chưa lường trước: bấm ▶ Chạy hết để thử lại; nếu vẫn lỗi, báo Claude kèm dòng lỗi này.")
                self.block(dept, item, title, [f"Lỗi khi làm bước này: {msg}"], kind="setup", action=hint)

    def step(self, dept, kind, item, title, make, exists=None, rules=None, material=None, video=None, redo=None, image=None, fixUpstream=None,
             keep=None):
        """Phòng `dept` làm `item`; Phòng Duyệt chấm; chưa đạt thì trả về kèm góp ý (tối đa maxRedoFor(kind) lần), rồi chặn.
        make(feedback) tạo sản phẩm; exists() cho biết đã có sản phẩm chưa (có rồi thì chấm luôn, không làm lại);
        redo() dọn sản phẩm cũ trước khi làm lại (vd xóa clip hỏng).
        fixUpstream(issues): lỗi nằm ở bước trước (vd câu thoại trong kịch bản) thì trả đúng phòng đó sửa, rồi phòng này làm lại.
        keep: đường dẫn tệp ảnh/clip. Có thì bản cũ được lưu ở prevPath() để sửa tiếp trên đó, luôn giữ bản điểm cao nhất;
        hết lượt sửa mà bản tốt nhất không có lỗi nặng thì NHẬN bản đó, ghi vào review/needs_look.json để bạn xem sau, xưởng chạy tiếp."""
        if self.passed(item) and (exists is None or exists()):
            return True
        if self.genOnly:  # lượt 1: chỉ làm, chưa chấm
            if not (exists and exists()):
                self.B.set(dept, status="đang làm", task=title)
                self.B.say(dept, title + " (lượt 1: làm trước, duyệt sau)")
                self.safeMake(dept, item, title, make, None)
            return True
        self.B.set(dept, status="đang làm", task=title)
        feedback = None
        have = exists() if exists else False
        maxRedo = maxRedoFor(kind)
        history, counts, upFixed, lastIssues = [], [], 0, None
        best = [None, None]  # (điểm, kết quả chấm) của bản tốt nhất, tệp ở bestPath
        bestPath = keep + ".best" if keep else None

        def settle(issues):
            """Hết cách sửa: ảnh/clip thì nhận bản tốt nhất nếu không có lỗi nặng, còn lại dừng hỏi bạn."""
            if keep and best[0] is not None and os.path.exists(bestPath):
                shutil.copyfile(bestPath, keep)
                os.remove(bestPath)
                if os.path.exists(prevPath(keep)):
                    os.remove(prevPath(keep))
                self.record(item, {"pass": True, "accepted": True, "score": best[0], "issues": best[1].get("issues") or [], "good": []})
                self.needsLook(item, title, best[0], best[1].get("issues") or [])
                self.B.say("review", f"NHẬN bản tốt nhất ({best[0]:g}/10) cho '{title}', ghi vào danh sách để bạn xem lại sau.")
                return True
            self.block(dept, item, title, issues)

        for attempt in range(maxRedo + 1):
            if not have or attempt:
                if attempt and keep and os.path.exists(keep):
                    shutil.copyfile(keep, prevPath(keep))  # bản cũ để phòng sửa tiếp trên đó
                if attempt and redo:
                    redo()
                self.B.say(dept, title + (f" (làm lại lần {attempt}, theo góp ý Phòng Duyệt)" if attempt else ""))
                self.safeMake(dept, item, title, make, feedback)
            res = self.judge(kind, item, title, rules, material, video() if video else None, dept=dept, image=image() if image else None)
            up = res.get("upstream") or []
            if up and fixUpstream and upFixed < 2:
                upFixed += 1
                self.B.say("director", "Lỗi nằm ở bước trước, trả đúng phòng đó sửa: " + " | ".join(up[:3]))
                fixUpstream(up)
                feedback = list(res["issues"]) + [f"(Bước trước đã sửa theo góp ý này, làm lại phần liên quan cho khớp) {x}" for x in up]
                continue
            if res["pass"]:
                if keep and os.path.exists(prevPath(keep)):
                    os.remove(prevPath(keep))
                if bestPath and os.path.exists(bestPath):
                    os.remove(bestPath)
                return True
            try:
                score = float(res.get("score"))
            except (TypeError, ValueError):
                score = None
            if keep and os.path.exists(keep) and score is not None and not res.get("severe") and (best[0] is None or score > best[0]):
                shutil.copyfile(keep, bestPath)
                best[0], best[1] = score, res
            self.B.data[dept]["redo"] += 1
            if attempt and res["issues"] == lastIssues:
                # làm lại mà lỗi y nguyên: phòng này không tự sửa được (thiếu cài đặt, lỗi nằm chỗ khác) → hỏi bạn ngay, khỏi tốn lượt
                return settle(["Làm lại nhưng lỗi vẫn y nguyên, phòng này không tự sửa được:"] + res["issues"])
            lastIssues = list(res["issues"])
            history.append(score)
            # sửa mãi không lên điểm: dừng sớm, khỏi tốn thêm lượt
            counts.append(len(res["issues"]))
            sc = [x for x in history if x is not None]
            if (len(sc) >= 3 and max(sc[-2:]) <= max(sc[:-2]) and min(counts[-2:]) >= min(counts[:-2])):
                return settle([f"Sửa {len(history)} lần mà điểm không lên ({' → '.join(f'{x:g}' for x in sc)}). Góp ý còn lại:"] + res["issues"])
            if attempt < maxRedo:
                self.B.say("director", f"Trả {agents.META[dept]['name']} sửa '{title}' kèm góp ý của Phòng Duyệt.")
            feedback = res["issues"]
        return settle(feedback)

    def needsLook(self, item, title, score, issues):
        with _LOCK:
            self._needsLook(item, title, score, issues)

    def _needsLook(self, item, title, score, issues):
        p = os.path.join(self.dir, "needs_look.json")
        try:
            data = json.load(open(p, encoding="utf-8"))
        except Exception:
            data = []
        data = [x for x in data if x.get("item") != item] + [dict(item=item, title=title, score=score, issues=issues[:6],
                                                                   time=time.strftime("%Y-%m-%d %H:%M"))]
        json.dump(data, open(p, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
