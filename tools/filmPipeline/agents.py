"""Đội AI agent của RocesFilm: bảng trạng thái từng agent + agent QA kiểm tra kết quả.

Mỗi phim có file agents.json (trạng thái, việc đang làm, tiến độ, chi phí ước tính, nhật ký ngắn của từng agent).
Đạo diễn (film.cmdAuto) giao việc cho từng agent; mỗi kết quả đi qua QA, chưa đạt thì trả lại kèm góp ý.
"""
import json, os, re, statistics, threading, time

AGENTS = [
    ("director", "🎬", "Đạo diễn", "Điều phối cả đội, đọc báo cáo QA, quyết định làm lại"),
    ("research", "🔎", "Nghiên cứu", "vidIQ + tìm web: kênh, đối thủ, từ khóa, chọn chủ đề"),
    ("writer", "✍️", "Biên kịch", "Dàn ý cả phim và kịch bản từng chương"),
    ("assets", "🧬", "Asset Bible", "Khóa ngoại hình nhân vật, bối cảnh, đạo cụ (anchor)"),
    ("shots", "🎥", "Quay phim", "Bóc micro-shot: cỡ cảnh, góc máy, ánh sáng, chuyển động"),
    ("qa", "🕵️", "QA / Continuity", "Kiểm tra mỗi kết quả, trả lại kèm góp ý"),
    ("video", "🎞", "Video", "Tạo clip bằng Gemini Omni Flash"),
    ("voice", "🎙", "Giọng đọc", "Đọc thoại bằng ElevenLabs"),
]
META = {k: dict(emoji=e, name=n, role=r) for k, e, n, r in AGENTS}
MAX_REDO = 2

# Giá ước tính USD / 1 triệu token (đổi được bằng biến môi trường trong 🧰 Công cụ)
PRICE = {"claude": ("CLAUDE_PRICE_IN", 5.0, "CLAUDE_PRICE_OUT", 25.0), "gemini": ("GEMINI_PRICE_IN", 1.25, "GEMINI_PRICE_OUT", 10.0)}


class Board:
    def __init__(self, base):
        self.path = os.path.join(base, "agents.json")
        self.lock = threading.Lock()
        self.current = "director"
        try:
            self.data = json.load(open(self.path, encoding="utf-8"))
        except Exception:
            self.data = {}
        for k in META:
            self.data.setdefault(k, {"status": "chờ", "task": "", "done": 0, "total": 0, "usd": 0.0, "redo": 0, "log": []})

    def save(self):
        with self.lock:
            tmp = self.path + ".tmp"
            json.dump(self.data, open(tmp, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
            os.replace(tmp, self.path)

    def start(self):
        for k, v in self.data.items():
            v.update(status="chờ", task="", done=0, total=0)
        self.save()

    def set(self, key, **kw):
        self.data[key].update({k: v for k, v in kw.items() if v is not None})
        if kw.get("status") == "đang làm":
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
        self.data[key or self.current]["usd"] = round(self.data[key or self.current]["usd"] + usd, 4)
        self.save()


def usageHook(board):
    """Gắn vào llm.onUsage: cộng chi phí ước tính cho agent đang làm."""
    def hook(api, tokIn, tokOut):
        kin, din, kout, dout = PRICE.get(api, PRICE["claude"])
        pin = float(os.environ.get(kin) or din)
        pout = float(os.environ.get(kout) or dout)
        board.cost((tokIn * pin + tokOut * pout) / 1e6)
    return hook


# ---------------- QA ----------------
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
    txt = open(path, encoding="utf-8").read()
    cid = os.path.splitext(os.path.basename(path))[0]
    issues = []
    scenes = re.findall(r"(?m)^### (C\d+)", txt)
    if not scenes:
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


def qaBreakdown(scriptPath, film, errors):
    """Micro-shot của một chương: đủ cảnh như kịch bản, không có lỗi quy tắc."""
    txt = open(scriptPath, encoding="utf-8").read()
    want = re.findall(r"(?m)^### (C\d+)", txt)
    have = {s["scene"] for s in film["shots"]}
    issues = []
    miss = [c for c in want if c not in have]
    if miss:
        issues.append(f"Thiếu micro-shot cho cảnh: {', '.join(miss)}.")
    mine = [e for e in errors if e.split(":")[0].split("-")[0] in want or e.split(":")[0] in want]
    issues += mine[:15]
    return issues
