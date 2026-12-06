"""Các phòng ban của RocesFilm: mỗi phòng một AI chính, Giám đốc điều phối, Phòng Duyệt chấm sau MỖI bước.

Mỗi phim có file agents.json (trạng thái, việc đang làm, tiến độ, chi phí ước tính, nhật ký ngắn của từng phòng).
Kiểm tra theo quy tắc (độ dài, đủ cảnh, lỗi shot...) nằm ở đây; chấm chất lượng bằng AI nằm ở review.py.
"""
import json, os, re, statistics, threading, time

AGENTS = [
    ("director", "🎬", "Giám đốc", "Điều phối các phòng, đọc báo cáo Phòng Duyệt, trả việc về phòng phải sửa"),
    ("research", "🔎", "1. Nghiên cứu", "vidIQ + tìm web: kênh, đối thủ, từ khóa mới, chọn chủ đề"),
    ("writer", "✍️", "2. Biên kịch", "Dàn ý cả phim và kịch bản từng chương"),
    ("art", "🎨", "3. Mỹ thuật", "Khóa ngoại hình nhân vật, bối cảnh, đạo cụ (anchor)"),
    ("dop", "🎥", "4. Đạo diễn hình ảnh", "Bóc micro-shot: cỡ cảnh, góc máy, ánh sáng, chuyển động; xuất prompt"),
    ("camera", "🎞", "5. Quay phim AI", "Tạo clip bằng Google Flow, báo khi hết credit"),
    ("sound", "🎙", "6. Âm thanh", "Giọng đọc ElevenLabs + nhạc nền theo cảm xúc từng chương"),
    ("edit", "✂️", "7. Dựng phim", "Gói dựng + bản nháp CapCut, học cách edit của đối thủ"),
    ("publish", "📣", "8. Phát hành", "Tiêu đề, mô tả, tag, chương, thumbnail cho YouTube"),
    ("review", "🕵️", "Phòng Duyệt", "Chấm lỗi và chất lượng sau mỗi bước, chưa đạt thì trả về kèm góp ý"),
]
META = {k: dict(emoji=e, name=n, role=r) for k, e, n, r in AGENTS}
MAX_REDO = int(os.environ.get("REVIEW_MAX_REDO") or 5)  # số lần trả về sửa tối đa mỗi mục, rồi dừng hỏi bạn


def maxRedo():
    try:
        return max(0, int(os.environ.get("REVIEW_MAX_REDO") or 5))
    except ValueError:
        return 5

# Giá ước tính USD / 1 triệu token (đổi được bằng biến môi trường)
PRICE = {"claude": ("CLAUDE_PRICE_IN", 5.0, "CLAUDE_PRICE_OUT", 25.0), "gemini": ("GEMINI_PRICE_IN", 1.25, "GEMINI_PRICE_OUT", 10.0)}


class Board:
    def __init__(self, base):
        self.path = os.path.join(base, "agents.json")
        self.lock = threading.Lock()
        self.current = "director"
        try:
            old = json.load(open(self.path, encoding="utf-8"))
        except Exception:
            old = {}
        self.data = {k: old.get(k) or {"status": "chờ", "task": "", "done": 0, "total": 0, "usd": 0.0, "redo": 0, "log": []} for k in META}

    def save(self):
        with self.lock:
            tmp = self.path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(self.data, f, ensure_ascii=False, indent=1)
            # Windows: tệp đang bị app đọc, diệt virus hay OneDrive giữ thì đổi tên bị "Access is denied": thử lại,
            # vẫn không được thì bỏ qua lần lưu này (bảng trạng thái không đáng để dừng cả phim)
            for i in range(20):
                try:
                    os.replace(tmp, self.path)
                    return
                except PermissionError:
                    time.sleep(0.25)
            print("   (Chưa lưu được agents.json vì tệp đang bị chương trình khác giữ; sẽ lưu lại ở lần sau)")

    def start(self):
        for v in self.data.values():
            v.update(status="chờ", task="", done=0, total=0)
        self.save()

    def set(self, key, **kw):
        self.data[key].update({k: v for k, v in kw.items() if v is not None})
        if kw.get("status") == "đang làm" and key != "review":
            self.current = key
        self.save()

    def say(self, key, msg):
        m = META[key]
        print(f"[{m['emoji']} {m['name']}] {msg}", flush=True)
        log = self.data[key]["log"]
        log.append(f"{time.strftime('%H:%M:%S')} {msg}")
        del log[:-30]
        self.save()

    def cost(self, usd, key=None):
        k = key or self.current
        self.data[k]["usd"] = round(self.data[k]["usd"] + usd, 4)
        self.save()


def usageHook(board):
    """Gắn vào llm.onUsage: cộng chi phí ước tính cho phòng đang làm."""
    def hook(api, tokIn, tokOut):
        kin, din, kout, dout = PRICE.get(api, PRICE["claude"])
        pin = float(os.environ.get(kin) or din)
        pout = float(os.environ.get(kout) or dout)
        board.cost((tokIn * pin + tokOut * pout) / 1e6)
    return hook


# ---------------- kiểm tra theo quy tắc (Phòng Duyệt dùng trước khi chấm bằng AI) ----------------
def qaResearch(base):
    p = os.path.join(base, "research", "brief.md")
    if not os.path.exists(p):
        return ["Chưa có research/brief.md"]
    txt = open(p, encoding="utf-8").read()
    m = re.search(r"## CHỦ ĐỀ ĐÃ CHỌN\n- (.*)", txt)
    return [] if m and m.group(1).split("(")[0].strip() else ["Chưa chọn được chủ đề rõ ràng"]


def chapterMinutes(film, cid):
    for c in film["chapters"]:
        if c["id"] == cid:
            try:
                return max(0.0, float(c["endMin"] or 0) - float(c["startMin"] or 0))
            except (TypeError, ValueError):
                return 0.0
    return 0.0


def qaScript(path, allPaths, film):
    """Kịch bản chương: có khối cảnh, đủ dài so với thời lượng chương và so với các chương khác."""
    if not os.path.exists(path):
        return ["Chưa có kịch bản."]
    txt = open(path, encoding="utf-8").read()
    cid = os.path.splitext(os.path.basename(path))[0]
    issues = []
    if not re.findall(r"(?m)^### (C\d+)", txt):
        issues.append("Không có khối cảnh nào dạng '### Cxx – ...' như mẫu yêu cầu.")
    lens = [len(open(p, encoding="utf-8").read()) for p in allPaths if p != path and os.path.exists(p)]
    if len(lens) >= 2 and len(txt) < 0.45 * statistics.median(lens):
        issues.append(f"Kịch bản quá ngắn ({len(txt)} ký tự, các chương khác khoảng {int(statistics.median(lens))}). Viết đủ mọi cảnh trong dàn ý, đủ thoại và lời dẫn.")
    mins = chapterMinutes(film, cid)
    if mins and len(txt) < mins * 350:
        issues.append(f"Chương dài {mins:g} phút nhưng kịch bản chỉ {len(txt)} ký tự (cần khoảng {int(mins * 600)}+).")
    if txt.rstrip().endswith((",", "–", " -", ":", ";")):
        issues.append("Kịch bản có vẻ bị cắt ngang ở cuối. Viết lại trọn vẹn đến hết chương.")
    return issues


def qaAssets(film):
    """Mọi nhân vật, bối cảnh đang dùng đều có anchor."""
    used = {sc.get("location") for sc in film["scenes"]} | {s.get(k) for s in film["shots"] for k in ("char1", "char2")}
    issues = [f"{t}: chưa có anchor (mô tả cố định ngoại hình/bối cảnh)." for t, a in film["assets"].items() if not a.get("anchor")]
    issues += [f"{t}: đang được cảnh/shot dùng nhưng chưa có trong ASSET_BIBLE." for t in sorted(x for x in used if x and x not in film["assets"] and x != "NARRATOR")]
    return issues[:20]


def qaBreakdown(scriptPath, film, errors):
    """Micro-shot của một chương: đủ cảnh như kịch bản, không có lỗi quy tắc."""
    txt = open(scriptPath, encoding="utf-8").read()
    m = re.search(r"(CH\d+)", os.path.basename(scriptPath))
    pre = m.group(1) + "-" if m else ""
    want = [pre + c for c in re.findall(r"(?m)^### (C\d+)", txt)]
    have = {s["scene"] for s in film["shots"]}
    issues = []
    miss = [c for c in want if c not in have]
    if miss:
        issues.append(f"Thiếu micro-shot cho cảnh: {', '.join(miss)}.")
    own = lambda e: e.split(":")[0].startswith(pre) if pre else (e.split(":")[0].split("-")[0] in want or e.split(":")[0] in want)
    mine = [e for e in errors if own(e)]
    issues += mine[:15]
    return issues
