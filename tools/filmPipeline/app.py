#!/usr/bin/env python3
"""RocesFilm: app tự động làm phim AI chạy trên máy, dùng filmPipeline làm lõi.

    python app.py            mở http://localhost:8765
    python app.py --port 9000 --films D:/Phim
"""
import argparse, contextlib, time, datetime, io, json, mimetypes, os, re, sys, threading, traceback, unicodedata, urllib.parse, webbrowser

# Mở bằng lối tắt (pythonw) thì không có cửa sổ dòng lệnh: ghi mọi thông báo và lỗi vào rocesFilm.log cạnh app.
if sys.stdout is None or sys.stderr is None:
    logFile = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "rocesFilm.log"), "a", encoding="utf-8", buffering=1)
    sys.stdout = sys.stdout or logFile
    sys.stderr = sys.stderr or logFile


def showFatal(text):
    """Báo lỗi khởi động bằng hộp thoại trên Windows (khi không có cửa sổ dòng lệnh)."""
    print(text, file=sys.stderr)
    if os.name == "nt":
        try:
            import ctypes
            ctypes.windll.user32.MessageBoxW(0, text[-1500:], "RocesFilm không mở được", 0x10)
        except Exception:
            pass
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
try:
    import core, film, llm
except Exception:
    showFatal("Lỗi khi nạp app:\n" + traceback.format_exc())
    raise

here = core.here
codeFiles = ["app.py", "core.py", "film.py", "llm.py", "agents.py", "review.py", "flow.py", "sound.py", "capcut.py", "publish.py", "art.py",
             os.path.join("web", "index.html"), os.path.join("web", "office.js")]
codeStamp = lambda: max(os.path.getmtime(os.path.join(here, f)) for f in codeFiles if os.path.exists(os.path.join(here, f)))
startStamp = codeStamp()
configPath = os.path.join(here, "config.json")
filmsDir = os.path.join(here, "phim")
job = {"running": False, "title": "", "log": "", "ok": None}
jobLock = threading.Lock()
# Mục "Công cụ": mỗi công cụ một nhóm ô. secret = che khi hiển thị; area = ô nhiều dòng.
toolSchema = [
    {"id": "claude", "name": "Claude", "link": "https://console.anthropic.com/settings/keys", "fields": [
        {"key": "ANTHROPIC_API_KEY", "label": "Khóa API", "secret": True, "ph": "sk-ant-..."},
        {"key": "CLAUDE_MODEL", "label": "Model", "ph": "claude-opus-5-5"}]},
    {"id": "gemini", "name": "Gemini", "link": "https://aistudio.google.com/apikey", "fields": [
        {"key": "GEMINI_API_KEY", "label": "Khóa API", "secret": True},
        {"key": "GEMINI_MODEL", "label": "Model", "ph": "gemini-3.5-flash"}]},
    {"id": "elevenlabs", "name": "ElevenLabs", "link": "https://elevenlabs.io/app/settings/api-keys", "fields": [
        {"key": "ELEVENLABS_API_KEY", "label": "Khóa API", "secret": True},
        {"key": "ELEVENLABS_MODEL", "label": "Model giọng", "ph": "eleven_multilingual_v2"},
        {"key": "VOICE_NARRATOR", "label": "voice_id người dẫn chuyện (NARRATOR)"},
        {"key": "VOICE_MAP", "label": "voice_id nhân vật, mỗi dòng TAG=voice_id (dùng khi ASSET_BIBLE để trống)", "area": True, "ph": "GENERAL_ARAD=abc123\nNABU_SEER=def456"}]},
    {"id": "youtube", "name": "Kênh YouTube", "link": "https://studio.youtube.com", "fields": [
        {"key": "YOUTUBE_HANDLE", "label": "Handle kênh", "ph": "@tenkenh"},
        {"key": "YOUTUBE_CHANNEL_ID", "label": "Channel ID", "ph": "UC..."},
        {"key": "YOUTUBE_LANGUAGE", "label": "Ngôn ngữ phim / lời dẫn", "ph": "vi hoặc en"},
        {"key": "YOUTUBE_MARKETS", "label": "Thị trường chính", "ph": "VN, US"},
        {"key": "YOUTUBE_NICHE", "label": "Chủ đề kênh", "ph": "phim sử thi kinh thánh AI"},
        {"key": "YOUTUBE_STYLE", "label": "Định hướng kênh, phong cách kể, điều cần tránh", "area": True}]},
    {"id": "vidiq", "name": "vidIQ", "link": "https://app.vidiq.com/account/settings/mcp", "fields": [
        {"key": "VIDIQ_API_KEY", "label": "Khóa API vidIQ (Account Settings → MCP → API Keys, đăng nhập đúng tài khoản đã gắn kênh)", "secret": True},
        {"key": "VIDIQ_ACCOUNT", "label": "Tài khoản vidIQ (email)"},
        {"key": "VIDIQ_CREDITS_PER_RUN", "label": "Credit tối đa mỗi lần nghiên cứu", "ph": "30"},
        {"key": "VIDIQ_SEED_KEYWORDS", "label": "Từ khóa hạt giống (để trống: vidIQ tự tìm từ kênh và đối thủ rồi tự điền)", "ph": "để trống để vidIQ tự điền"},
        {"key": "VIDIQ_COMPETITORS", "label": "Kênh đối thủ theo dõi, cách nhau dấu phẩy", "ph": "@kenh1, @kenh2"}]},
    {"id": "flow", "name": "Google Flow (Phòng Quay phim AI)", "link": "https://labs.google/fx/tools/flow", "fields": [
        {"key": "VIDEO_ENGINE", "label": "Tạo clip bằng: flow = Google Flow (tài khoản của bạn) · omni = Gemini Omni Flash qua API (tính USD) · manual = tự làm", "ph": "flow"},
        {"key": "VIDEO_MODE", "label": "Phạm vi: all = cả phim · ch1 = thử chương đầu · off = tắt", "ph": "all"},
        {"key": "FLOW_PROFILE", "label": "Hồ sơ Flow đang dùng (mỗi tài khoản Google một tên, vd acc1, acc2). Hết credit thì đăng nhập tên mới.", "ph": "acc1"},
        {"key": "FLOW_MODEL", "label": "Model video: omni-1.2-flash (3 credit/giây ở 720p, 1 ở 360p), veo-lite (10 credit/clip, Ultra 5). Veo Fast/Quality ngừng từ 5/12/2026", "ph": "omni-1.2-flash"},
        {"key": "FLOW_IMAGE_MODEL", "label": "Model ảnh (tham chiếu + khung đầu): nano2 (nhanh), nano-pro (đẹp hơn, chậm hơn), image4. Ảnh không trừ credit, tính lượt mỗi ngày", "ph": "nano2"},
        {"key": "REF_IMAGES", "label": "Vẽ ảnh tham chiếu nhân vật chính, bối cảnh chính, đồ vật (on/off)", "ph": "on"},
        {"key": "FRAME_IMAGES", "label": "Ảnh khung đầu clip: on = chỉ shot có nhân vật, all = mọi shot, off = không vẽ", "ph": "on"},
        {"key": "SPLIT_SHOTS", "label": "Cảnh “Gộp” cũng tách mỗi micro-shot một clip, mỗi clip một góc máy (on/off)", "ph": "on"},
        {"key": "REF_MAX_CHARS", "label": "Số nhân vật chính tối đa được vẽ (xuất hiện ≥ REF_MIN_SHOTS shot, mặc định 3)", "ph": "25"},
        {"key": "REF_MAX_LOCS", "label": "Số bối cảnh chính tối đa (dùng ≥ 2 cảnh)", "ph": "25"},
        {"key": "REF_MAX_PROPS", "label": "Số đồ vật tối đa", "ph": "15"},
        {"key": "FLOW_ASPECT", "label": "Tỉ lệ khung", "ph": "16:9"},
        {"key": "VIDEO_RESOLUTION", "label": "Độ phân giải", "ph": "720p"},
        {"key": "FLOW_CLIP_SECONDS", "label": "Độ dài tối đa mỗi clip (giây)", "ph": "8"},
        {"key": "FLOW_ACCOUNT", "label": "Ghi chú tài khoản (email từng hồ sơ, gói, credit)", "area": True}]},
    {"id": "omni", "name": "Gemini Omni Flash (dự phòng, tính tiền theo giây)", "link": "https://aistudio.google.com/apikey", "fields": [
        {"key": "VIDEO_MAX_USD", "label": "Giới hạn chi mỗi lần chạy (USD)", "ph": "40"},
        {"key": "OMNI_MODEL", "label": "Model", "ph": "gemini-omni-1.2-flash"}]},
    {"id": "review", "name": "Phòng Duyệt", "fields": [
        {"key": "REVIEW_AI", "label": "Chấm bằng AI sau mỗi bước: on / off (off = chỉ kiểm tra quy tắc)", "ph": "on"},
        {"key": "REVIEW_MIN_SCORE", "label": "Điểm tối thiểu để ĐẠT (0–10). Phòng Duyệt chấm cả lỗi lẫn khả năng viral (hook, giữ chân, tò mò)", "ph": "8.5"},
        {"key": "REVIEW_MAX_REDO", "label": "Số lần trả về sửa tối đa mỗi mục, quá thì dừng hỏi bạn", "ph": "5"},
        {"key": "AUTO_FIX", "label": "Tự xử lý khi đang chạy mà gặp lỗi (nhận bản tốt nhất, đổi hồ sơ Flow, chờ rồi thử lại): on/off", "ph": "on"},
        {"key": "REVIEW_MEDIA_MIN_SCORE", "label": "Điểm đạt cho ảnh/clip (tốn lượt thật)", "ph": "7.5"},
        {"key": "REVIEW_MEDIA_MAX_REDO", "label": "Số lần vẽ/quay lại tối đa mỗi ảnh/clip; hết lượt thì nhận bản tốt nhất (trừ lỗi nặng)", "ph": "2"},
        {"key": "REVIEW_VIDEO_MODEL", "label": "Model Gemini xem clip", "ph": "gemini-3.5-flash"},
        {"key": "REVIEW_ENGINE", "label": "Phòng Duyệt chấm ảnh/clip bằng (gemini | claude | auto = Gemini, hết lượt thì Claude)", "ph": "gemini"},
        {"key": "REVIEW_CLAUDE_MODEL", "label": "Model Claude chấm ảnh/clip", "ph": "claude-sonnet-5-5"},
        {"key": "FLOW_WORKERS", "label": "Số thợ vẽ/quay cùng lúc (auto = số tài khoản Flow + 1; 1 = làm lần lượt)", "ph": "auto"},
        {"key": "REVIEW_WORKERS", "label": "Số bản Phòng Duyệt chấm cùng lúc tối đa", "ph": "4"},
        {"key": "IMAGE_VARIANTS", "label": "Mỗi lần vẽ ảnh làm mấy bản để chọn bản đẹp nhất rồi mới chấm (1–4; tốn lượt ảnh tương ứng)", "ph": "2"},
        {"key": "VIDEO_VARIANTS", "label": "Mỗi lần quay clip làm mấy bản để chọn bản tốt nhất rồi mới chấm (1–4; tốn credit gấp tương ứng)", "ph": "2"},
        {"key": "AUTO_RESTART", "label": "Có bản sửa mới thì app tự khởi động lại; mở app lên thì tự chạy tiếp phim đang dở (on/off)", "ph": "on"},
        {"key": "KEEP_AWAKE", "label": "Giữ máy không tự ngủ khi đang chạy việc (on/off)", "ph": "on"},
        {"key": "PIPELINE", "label": "Dây chuyền: phòng chữ làm chương sau trong lúc phòng hình vẽ, quay chương trước (on/off; mặc định off = làm hết rồi duyệt 1 lượt)", "ph": "off"},
        {"key": "CLIP_REVIEW", "label": "Phòng Duyệt chấm clip: scene = quay xong cả cảnh rồi chấm 1 lần (mặc định), clip = chấm từng clip", "ph": "scene"},
        {"key": "TEXT_WORKERS", "label": "Số chương phòng chữ làm cùng lúc ở lượt 1 (kịch bản, Asset Bible, micro-shot)", "ph": "4"},
        {"key": "VOICE_WORKERS", "label": "Số câu ElevenLabs đọc cùng lúc (tùy gói, thường 3–5)", "ph": "3"}]},
    {"id": "music", "name": "Nhạc nền (ElevenLabs Music)", "link": "https://elevenlabs.io/music-api", "fields": [
        {"key": "MUSIC_MODEL", "label": "Model nhạc", "ph": "music_v1"},
        {"key": "MUSIC_UNDER_VOICE_DB", "label": "Nhạc thấp hơn giọng bao nhiêu dB (để trống = theo đối thủ, mặc định -20)", "ph": "-20"}]},
    {"id": "capcut", "name": "CapCut (Phòng Dựng phim)", "link": "https://www.capcut.com", "fields": [
        {"key": "CAPCUT_DRAFTS_DIR", "label": "Thư mục nháp CapCut (CapCut › Cài đặt › Vị trí bản nháp)", "ph": "C:/Users/<tên>/AppData/Local/CapCut/User Data/Projects/com.lveditor.draft"},
        {"key": "CLIP_AUDIO_VOLUME", "label": "Âm lượng tiếng gốc của clip (0–1)", "ph": "0.5"}]},
    {"id": "canva", "name": "Canva", "link": "https://www.canva.com", "fields": [
        {"key": "CANVA_TEMPLATE_URL", "label": "Link mẫu storyboard dùng Bulk Create", "ph": "https://www.canva.com/design/..."},
        {"key": "CANVA_BRAND_KIT", "label": "Brand kit / font / màu"},
        {"key": "CANVA_NOTES", "label": "Ghi chú", "area": True}]},
    {"id": "other", "name": "Công cụ khác", "fields": [
        {"key": "EXTRA_TOOLS", "label": "Thông tin công cụ khác (tên, link, khóa, ghi chú)", "area": True, "secret": True}]},
]
keyNames = [f["key"] for t in toolSchema for f in t["fields"]] + ["DEFAULT_API"]
secretKeys = {f["key"] for t in toolSchema for f in t["fields"] if f.get("secret")}


# ---------- cài đặt ----------
def loadConfig():
    try:
        return json.load(open(configPath, encoding="utf-8"))
    except Exception:
        return {}


def applyConfig(cfg):
    for k in keyNames:
        if cfg.get(k):
            # bỏ ký tự ẩn hay dính theo khi chép từ YouTube/web (U+200B…U+206F, U+FEFF)
            os.environ[k] = re.sub(r"[\u200b-\u200f\u202a-\u202e\u2060-\u206f\ufeff]", "", str(cfg[k])).strip()
        else:
            os.environ.pop(k, None)


def mask(v):
    if not v:
        return ""
    return "•••• " + v[-4:] if len(v) > 8 else "••••"


def publicConfig():
    cfg = loadConfig()
    values = {k: (mask(cfg.get(k, "")) if k in secretKeys else cfg.get(k, "")) for k in keyNames}
    return {"schema": toolSchema, "values": values, "filled": {k: bool(cfg.get(k)) for k in keyNames}}


def testTool(tool):
    """Kiểm tra khóa bằng một lệnh đọc miễn phí."""
    import urllib.request
    cfg = loadConfig()
    req = {
        "claude": ("https://api.anthropic.com/v1/models", {"x-api-key": cfg.get("ANTHROPIC_API_KEY", ""), "anthropic-version": "2023-06-01"}),
        "gemini": ("https://generativelanguage.googleapis.com/v1beta/models", {"x-goog-api-key": cfg.get("GEMINI_API_KEY", "")}),
        "elevenlabs": ("https://api.elevenlabs.io/v1/voices", {"xi-api-key": cfg.get("ELEVENLABS_API_KEY", "")}),
    }.get(tool)
    if tool == "flow":
        applyConfig(cfg)
        import flow
        if not flow.gflowCmd():
            return {"ok": False, "msg": "Chưa cài gflow-cli. Mở cửa sổ lệnh, chạy:\n  pip install gflow-cli\n  playwright install chromium\nrồi bấm “Đăng nhập tài khoản Flow”."}
        try:
            c = flow.credits()
        except flow.NeedLogin:
            return {"ok": False, "msg": "Phiên Flow đã hết hạn: bấm “Đăng nhập tài khoản Flow”."}
        return {"ok": c is not None, "msg": f"Hồ sơ {cfg.get('FLOW_PROFILE') or 'mặc định'}: còn {c} credit." if c is not None else "Không đọc được credit: có thể chưa đăng nhập hồ sơ này."}
    if tool == "vidiq":
        if not cfg.get("VIDIQ_API_KEY"):
            return {"ok": False, "msg": "Chưa nhập khóa."}
        try:
            text = llm.mcpCall(llm.VIDIQ_MCP, cfg["VIDIQ_API_KEY"], "vidiq_balance", {})
            return {"ok": True, "msg": "Khóa vidIQ dùng được. Số dư:\n" + text[:800]}
        except Exception as e:
            return {"ok": False, "msg": f"vidIQ từ chối hoặc không kết nối được: {e}"}
    if not req:
        return {"ok": None, "msg": "Công cụ này không có API kiểm tra được từ app, thông tin chỉ dùng để điền vào prompt và hướng dẫn."}
    if not list(req[1].values())[0]:
        return {"ok": False, "msg": "Chưa nhập khóa."}
    try:
        data = json.loads(urllib.request.urlopen(urllib.request.Request(req[0], headers=req[1]), timeout=20).read())
    except Exception as e:
        return {"ok": False, "msg": f"Không kết nối được: {e}"}
    if tool == "elevenlabs":
        voices = [f"{v['name']}: {v['voice_id']}" for v in data.get("voices", [])][:30]
        return {"ok": True, "msg": "Khóa dùng được. Giọng trong tài khoản:\n" + "\n".join(voices)}
    return {"ok": True, "msg": "Khóa dùng được."}


# ---------- trạng thái phim ----------
def filmPath(name):
    if not name or name in ("null", "undefined"):
        raise ValueError("Chưa chọn phim. Bấm ▶ Chạy hết để tự tạo phim mới, hoặc “+ Phim mới”.")
    p = os.path.realpath(os.path.join(filmsDir, name))
    if not p.startswith(os.path.realpath(filmsDir) + os.sep):
        raise ValueError("Tên phim không hợp lệ")
    return p


def listDir(p, ext=None):
    if not os.path.isdir(p):
        return []
    return sorted(f for f in os.listdir(p) if not ext or f.endswith(ext))


def filmStatus(name):
    base = filmPath(name)
    kb, ai, out = (os.path.join(base, d) for d in ("kichBan", "aiOutput", "output"))
    chapters = {}
    for f in listDir(kb, ".md"):
        if f.startswith("_"):
            continue
        cid = f[6:-3] if f.startswith("dan_y_") else f[:-3]
        c = chapters.setdefault(cid, {"id": cid})
        c["outline" if f.startswith("dan_y_") else "script"] = f"kichBan/{f}"
    for c in chapters.values():
        stem = c["script"][8:-3] if "script" in c else c["id"]
        c["assets"] = os.path.exists(os.path.join(ai, f"{stem}_assets.json"))
        c["breakdown"] = os.path.exists(os.path.join(ai, f"{stem}_breakdown.json"))
    summary = {}
    try:
        f = core.loadFilm(os.path.join(base, "film.xlsx"))
        summary = dict(assets=len(f["assets"]), chapters=len(f["chapters"]), scenes=len(f["scenes"]), shots=len(f["shots"]),
                       seconds=sum(s["end"] - s["start"] for s in f["shots"]))
    except Exception as e:
        summary = {"error": str(e)}
    report = os.path.join(out, "report.md")
    brief = os.path.join(base, "research", "brief.md")
    idea = os.path.join(base, "research", "idea.md")
    ch = list(chapters.values())
    has = lambda k: bool(ch) and all(c.get(k) for c in ch)
    outputs = [f for f in listDir(out) if os.path.isfile(os.path.join(out, f))]
    audio = listDir(os.path.join(out, "audio"), ".mp3")
    ex = lambda *p: os.path.exists(os.path.join(base, *p))
    pipeline = [("research", "Nghiên cứu", os.path.exists(brief)), ("writer", "Biên kịch", has("script")),
                ("art", "Mỹ thuật", has("assets")), ("dop", "Đạo diễn hình ảnh", "prompts.csv" in outputs),
                ("camera", "Quay phim AI", bool(listDir(os.path.join(out, "video"), ".mp4"))),
                ("sound", "Âm thanh", ex("output", "music", "LICENSE.md") or bool(audio)),
                ("edit", "Dựng phim", ex("output", "capcut", "timeline.json")), ("publish", "Phát hành", ex("output", "publish", "publish.json"))]
    rdir = os.path.join(base, "review")
    readJson = lambda p, d: json.load(open(p, encoding="utf-8")) if os.path.exists(p) else d
    rstat = readJson(os.path.join(rdir, "status.json"), {})
    reviews = dict(passed=sum(1 for v in rstat.values() if v.get("pass")), failed=sum(1 for v in rstat.values() if not v.get("pass")),
                   items=sorted(({"item": k, **v} for k, v in rstat.items()), key=lambda x: x.get("time", ""), reverse=True)[:40])
    return dict(
        name=name, summary=summary,
        idea=open(idea, encoding="utf-8").read().strip() if os.path.exists(idea) else "",
        pipeline=[dict(key=k, label=l, done=d) for k, l, d in pipeline],
        research=open(brief, encoding="utf-8").read() if os.path.exists(brief) else "",
        chapters=sorted(chapters.values(), key=lambda c: c["id"]),
        report=open(report, encoding="utf-8").read() if os.path.exists(report) else "",
        flow=listDir(os.path.join(out, "flow"), ".txt"),
        outputs=outputs,
        audio=audio,
        videos=listDir(os.path.join(out, "video"), ".mp4"),
        anchors=listDir(os.path.join(out, "anchors"), ".png"),
        frames=listDir(os.path.join(out, "frames"), ".png"),
        music=listDir(os.path.join(out, "music"), ".mp3"),
        capcut=listDir(os.path.join(out, "capcut")),
        publish=listDir(os.path.join(out, "publish")),
        blocked=readJson(os.path.join(rdir, "blocked.json"), None),
        reviews=reviews,
    )


# ---------- chạy việc nền ----------
def keepAwake(on):
    """Windows: giữ máy không tự ngủ khi đang chạy việc (màn hình vẫn được tắt). Tắt bằng KEEP_AWAKE=off."""
    if os.name != "nt" or str(loadConfig().get("KEEP_AWAKE", "on")).lower() in ("off", "0", "false", "no"):
        return
    try:
        import ctypes
        ES_CONTINUOUS, ES_SYSTEM_REQUIRED = 0x80000000, 0x00000001
        ctypes.windll.kernel32.SetThreadExecutionState(ES_CONTINUOUS | (ES_SYSTEM_REQUIRED if on else 0))
    except Exception:
        pass


def runJob(title, fn, film=None):
    with jobLock:
        if job["running"]:
            raise RuntimeError("Đang chạy một việc khác, chờ xong đã.")
        job.update(running=True, title=title, log="", ok=None, film=film)
    if "Chạy hết" in title and autopilot.get("last") and autopilot.get("base"):
        try:  # nhớ lượt Chạy hết đang dở: app bị tắt/khởi động lại thì mở lên tự chạy tiếp
            json.dump(dict(base=autopilot["base"], args=autopilot["last"]), open(resumePath, "w", encoding="utf-8"), ensure_ascii=False)
        except Exception:
            pass

    class Tee(io.TextIOBase):
        def write(self, s):
            job["log"] += s
            return len(s)

    def work():
        ok = True
        keepAwake(True)
        try:
            applyConfig(loadConfig())
            with contextlib.redirect_stdout(Tee()):
                fn()
        except SystemExit as e:
            ok = False
            job["log"] += f"\nDừng: {e}\n"
        except Exception:
            ok = False
            job["log"] += "\n" + traceback.format_exc()
        keepAwake(False)
        job.update(running=False, ok=ok)
        job["log"] += "\n✔ Xong.\n" if ok else "\n✘ Lỗi, xem log ở trên.\n"
        if ok and "Chạy hết" in title and os.path.exists(resumePath):
            try:
                os.remove(resumePath)  # phim chạy xong: lần mở app sau không tự chạy lại
            except Exception:
                pass

    threading.Thread(target=work, daemon=True).start()


def ns(**kw):
    return argparse.Namespace(**kw)


def slugName(text, limit=40):
    """'Samson – người hùng bị phản bội' → 'SamsonNguoiHungBiPhanBoi' (tên thư mục không dấu)."""
    t = unicodedata.normalize("NFD", (text or "").replace("đ", "d").replace("Đ", "D"))
    t = "".join(c for c in t if unicodedata.category(c) != "Mn")
    words = re.findall(r"[A-Za-z0-9]+", t)
    return "".join(w[:1].upper() + w[1:] for w in words)[:limit]


def freeName(base):
    name, i = base, 2
    while os.path.exists(os.path.join(filmsDir, name)):
        name, i = f"{base}{i}", i + 1
    return name


def startNewAuto(body):
    """Chưa có phim: tạo phim mới, AI nghiên cứu chủ đề, đặt tên thư mục theo chủ đề rồi chạy hết."""
    if job["running"]:
        raise RuntimeError("Đang chạy một việc khác, chờ xong đã.")
    api = body.get("api") or loadConfig().get("DEFAULT_API") or "claude"
    idea = (body.get("idea") or "").strip() or None
    tmp = freeName(slugName(idea) or datetime.datetime.now().strftime("PhimMoi_%Y%m%d_%H%M"))
    core.newFilm(filmPath(tmp))

    def work():
        base = filmPath(job["film"])
        import agents
        B = agents.Board(base)
        B.start()
        B.set("research", status="đang làm", task="Nghiên cứu kênh, đối thủ, từ khóa, chọn chủ đề")
        llm.onUsage = agents.usageHook(B)
        try:
            r = film.cmdAiResearch(ns(folder=base, api=api, idea=idea))
        finally:
            llm.onUsage = None
        B.set("research", status="xong")
        topic = slugName(r.get("topic"))
        if topic and topic != job["film"]:
            name = freeName(topic)
            os.rename(base, filmPath(name))
            job["film"], base = name, filmPath(name)
            print(f"Đặt tên phim theo chủ đề AI chọn: {name}")
        args = dict(folder=base, api=api, redo=False, idea=None, pause="outline" if body.get("pauseOutline") else "", voice=body.get("voice", True))
        autopilot.update(base=base, args=args, last=dict(args), tries={}, approved=0, until=None, note="")
        film.cmdAuto(ns(**args))
    runJob(f"Phim mới · Chạy hết · {api}", work, film=tmp)
    return tmp


def startAction(name, body):
    base = filmPath(name)
    act, api = body.get("action"), body.get("api") or loadConfig().get("DEFAULT_API") or "claude"
    file = os.path.join(base, body["file"]) if body.get("file") else None
    if act == "ai":
        stage = body["stage"]
        if stage == "outline":
            file = os.path.join(base, "research", "brief.md")
        runJob(f"{stage} · {body.get('file', '')} · {api}", lambda: film.cmdAi(ns(stage=stage, folder=base, file=file, api=api)))
    elif act == "auto":
        autoArgs = dict(folder=base, api=api, redo=bool(body.get("redo")), idea=(body.get("idea") or "").strip() or None,
                        pause="outline" if body.get("pauseOutline") else "", voice=body.get("voice", True))
        autopilot.update(base=base, args=dict(autoArgs, redo=False, idea=None), last=dict(autoArgs, redo=False, idea=None), tries={}, approved=0,
                         until=None, note="")
        runJob(f"Chạy hết · {api}", lambda: film.cmdAuto(ns(**autoArgs)), film=name)
    elif act == "airesearch":
        runJob(f"AI nghiên cứu web · {api}", lambda: film.cmdAiResearch(ns(folder=base, api=api, idea=(body.get("idea") or "").strip() or None)))
    elif act == "check":
        runJob("Kiểm tra quy tắc", lambda: film.cmdCheck(ns(folder=base)))
    elif act == "build":
        runJob("Xuất prompt và file", lambda: film.cmdBuild(ns(folder=base, out=None)))
    elif act == "approve":
        approve(base)
    elif act == "voice":
        runJob("Đọc thoại ElevenLabs", lambda: film.cmdVoice(ns(folder=base)))
    else:
        raise ValueError(f"Không rõ thao tác {act}")


# ---------- tự xử lý khi đang chạy (AUTO_FIX) ----------
def readJson(p, d):
    try:
        return json.load(open(p, encoding="utf-8")) if os.path.exists(p) else d
    except Exception:
        return d


autopilot = dict(base=None, args=None, tries={}, approved=0, until=None, note="")
AUTO_APPROVE_MAX = 40  # mỗi lượt Chạy hết tự “Cho qua” tối đa ngần này mục chất lượng, quá thì dừng hỏi bạn


def autoLog(msg):
    stamp = datetime.datetime.now().strftime("%H:%M")
    job["log"] += f"\n🤖 Tự xử lý {stamp}: {msg}\n"
    autopilot["note"] = f"{stamp} {msg}"
    try:
        with open(os.path.join(autopilot["base"], "review", "autopilot.log"), "a", encoding="utf-8") as f:
            f.write(f"{datetime.datetime.now():%Y-%m-%d %H:%M} {msg}\n")
    except Exception:
        pass


def autoDecide():
    """Lượt Chạy hết vừa dừng: tự xử lý được thì trả (số giây chờ, việc làm trước khi chạy lại); không thì None (dừng hỏi bạn).
    - Phòng Duyệt chặn vì chất lượng: nhận bản hiện tại, ghi vào review/needs_look.json để bạn xem sau, chạy tiếp.
    - Hết credit/lượt Flow: đổi sang hồ sơ Flow khác đã đăng nhập; hết cả thì chờ 3 giờ (lượt ảnh hồi theo ngày) rồi thử lại.
    - Lỗi mạng, AI không gọi được, lỗi bất ngờ: chờ rồi thử lại (tăng dần, tối đa 6 lần cho cùng một chỗ).
    - Việc cần chính bạn (khóa API sai, duyệt chi phí, đọc dàn ý, đăng nhập lần đầu): dừng và nói rõ việc cần làm."""
    base = autopilot["base"]
    rdir = os.path.join(base, "review")
    b = readJson(os.path.join(rdir, "blocked.json"), None)
    tries = autopilot["tries"]
    if b is None:  # lỗi bất ngờ (không qua Phòng Duyệt)
        key = "crash:" + (job["log"].strip().splitlines() or [""])[-2][:80]
        n = tries[key] = tries.get(key, 0) + 1
        if n > 3:
            return None
        return 120 * n, f"lỗi bất ngờ, chạy lại sau {2 * n} phút (lần {n}/3)", None
    item, kind, text = b.get("item", ""), b.get("kind"), " ".join(b.get("issues") or []) + " " + (b.get("action") or "")
    low = text.lower()
    n = tries[item] = tries.get(item, 0) + 1
    if kind == "pause" or item in ("setup:preflight", "setup:elevenlabs", "setup:voice", "setup:gflow"):
        return None
    if kind == "review":
        if autopilot["approved"] >= AUTO_APPROVE_MAX or n > 1:
            return None
        autopilot["approved"] += 1

        def accept():
            look = os.path.join(rdir, "needs_look.json")
            data = readJson(look, []) or []
            data = [x for x in data if x.get("item") != item] + [dict(item=item, title=b.get("title"), issues=(b.get("issues") or [])[:6],
                                                                     auto=True, time=time.strftime("%Y-%m-%d %H:%M"))]
            json.dump(data, open(look, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
            approve(base)
        return 5, f"nhận bản hiện tại của “{b.get('title')}” (ghi vào danh sách xem lại), chạy tiếp", accept
    if kind in ("credit", "login"):
        import flow
        cfg = loadConfig()
        cur = cfg.get("FLOW_PROFILE") or ""
        others = [p for p in flow.profiles() if p != cur and p not in autopilot.setdefault("spent", set())]
        autopilot["spent"].add(cur)
        if others:
            def switch(p=others[0]):
                c = loadConfig()
                c["FLOW_PROFILE"] = p
                json.dump(c, open(configPath, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
                os.remove(os.path.join(rdir, "blocked.json"))
            return 5, f"hồ sơ Flow “{cur}” {'hết credit/lượt' if kind == 'credit' else 'hết phiên'}, đổi sang “{others[0]}”", switch
        if kind == "credit" and n <= 8:
            autopilot["spent"].clear()
            return 3 * 3600, "mọi hồ sơ Flow đều hết lượt, chờ 3 giờ rồi thử lại", lambda: os.remove(os.path.join(rdir, "blocked.json"))
        return None
    if "hết lượt gemini" in low or "khóa api sai" in low or "http 401" in low or "http 403" in low:  # hạn mức theo ngày: thử lại vô ích, cần bạn bật trả phí hoặc đổi sang Claude
        return None
    temp = any(w in low for w in ("không gọi được ai", "mạng", "quá tải", "timed out", "timeout", "429", "503", "502", "500",
                                   "lỗi chưa lường trước", "lỗi gflow", "gflow lỗi", "thử lại"))
    if kind == "setup" and temp and n <= 6:
        wait = min(3600, 300 * n)
        return wait, f"lỗi tạm thời ở “{b.get('title')}”, thử lại sau {wait // 60} phút (lần {n}/6)", lambda: os.remove(os.path.join(rdir, "blocked.json"))
    return None


resumePath = os.path.join(here, "resume.json")
appPort = 8765
restartState = {"stamp": None, "since": 0}


def selfRestart(resume):
    """Code mới vừa được cài (tệp .py đổi): app tự tắt và mở lại để nạp code mới; resume = tham số Chạy hết để chạy tiếp."""
    import subprocess
    if resume:
        json.dump(resume, open(resumePath, "w", encoding="utf-8"), ensure_ascii=False)
    exe = sys.executable
    if os.name == "nt" and os.path.basename(exe).lower() == "python.exe" and os.path.exists(exe[:-10] + "pythonw.exe"):
        exe = exe[:-10] + "pythonw.exe"  # bản mới chạy nền không cửa sổ, ghi log vào rocesFilm.log
    cmd = [exe, os.path.abspath(__file__), "--no-browser", "--films", filmsDir, "--port", str(appPort)] + (["--resume"] if resume else [])
    log = open(os.path.join(here, "rocesFilm.log"), "a", encoding="utf-8")
    kw = {"close_fds": True, "cwd": here, "stdout": log, "stderr": log, "stdin": subprocess.DEVNULL}
    if os.name == "nt":
        kw["creationflags"] = 0x00000008 | 0x00000200 | 0x08000000  # DETACHED_PROCESS | NEW_PROCESS_GROUP | NO_WINDOW
    else:
        kw["start_new_session"] = True
    subprocess.Popen(cmd, **kw)
    try:
        with open(os.path.join(autopilot["base"] or here, "review", "autopilot.log"), "a", encoding="utf-8") as f:
            f.write(f"{datetime.datetime.now():%Y-%m-%d %H:%M} có code mới: tự khởi động lại app{' và chạy tiếp' if resume else ''}\n")
    except Exception:
        pass
    print("Có code mới: RocesFilm tự khởi động lại.", flush=True)
    os._exit(0)


def checkRestart():
    """Gọi trong vòng nền: code đã đổi, đứng yên 60 giây (cài xong hết các tệp) và không có việc đang chạy thì tự khởi động lại."""
    if job["running"] or (loadConfig().get("AUTO_RESTART") or "on").strip().lower() == "off":
        return
    st = codeStamp()
    if st <= startStamp + 1:
        return
    if st != restartState["stamp"]:
        restartState.update(stamp=st, since=time.time())
        return
    if time.time() - restartState["since"] < 60:
        return
    last = autopilot.get("last")
    resume = dict(base=autopilot["base"], args=last) if last and job.get("ok") is False and "Chạy hết" in (job.get("title") or "") else None
    selfRestart(resume)


def resumeAfterRestart():
    """Mở lại sau khi tự khởi động lại: chạy tiếp lượt Chạy hết đang dở."""
    import film
    try:
        r = json.load(open(resumePath, encoding="utf-8"))
    except Exception:
        return
    args, base = r.get("args"), r.get("base")
    if not args or not base:
        return
    autopilot.update(base=base, args=dict(args), last=dict(args), tries={}, approved=0, until=None, note="")
    autoLog("đã nạp code mới và chạy tiếp")
    runJob(f"Chạy hết · {args['api']}", lambda: film.cmdAuto(ns(**args)), film=os.path.basename(base))


def autoLoop():
    """Chạy nền suốt lúc app mở: lượt Chạy hết dừng giữa chừng thì tự xử lý rồi chạy lại (bật/tắt bằng AUTO_FIX trong Cài đặt)."""
    import film
    while True:
        time.sleep(15)
        try:
            checkRestart()
        except Exception:
            pass
        try:
            if job["running"] or job["ok"] is not False or not autopilot["args"] or "Chạy hết" not in job["title"]:
                continue
            if (loadConfig().get("AUTO_FIX") or "on").strip().lower() == "off":
                continue
            if autopilot["until"] is None:
                d = autoDecide()
                if d is None:
                    autoLog("việc này cần bạn làm (xem thẻ “DỪNG” trong app), đã dừng tự xử lý.")
                    autopilot["args"] = None
                    continue
                wait, msg, act = d
                autoLog(msg)
                autopilot["until"], autopilot["act"] = time.time() + wait, act
            if time.time() < autopilot["until"]:
                continue
            act, autopilot["until"] = autopilot.get("act"), None
            if act:
                act()
            log = job["log"]
            args = autopilot["args"]
            runJob(f"Chạy hết · {args['api']}", lambda: film.cmdAuto(ns(**args)), film=os.path.basename(autopilot["base"]))
            job["log"] = log[-20000:] + "\n🤖 Chạy lại…\n" + job["log"]
        except Exception:
            job["log"] += "\n🤖 Tự xử lý gặp lỗi: " + traceback.format_exc()[-400:]
            autopilot["args"] = None


def approve(base):
    """Bạn bấm “Cho qua”: chấp nhận bước Phòng Duyệt đang chặn, lần chạy sau đi tiếp."""
    rdir = os.path.join(base, "review")
    bp, ap = os.path.join(rdir, "blocked.json"), os.path.join(rdir, "approved.json")
    if not os.path.exists(bp):
        return
    item = json.load(open(bp, encoding="utf-8"))["item"]
    items = json.load(open(ap, encoding="utf-8")) if os.path.exists(ap) else []
    if item not in items:
        items.append(item)
    json.dump(items, open(ap, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    os.remove(bp)


def flowLogin(profile):
    """Mở Chrome để bạn đăng nhập tài khoản Flow vào hồ sơ `profile`, rồi dùng hồ sơ đó."""
    import flow
    profile = re.sub(r"[^A-Za-z0-9_-]", "", profile or "") or "acc1"
    cfg = loadConfig()
    cfg["FLOW_PROFILE"] = profile
    json.dump(cfg, open(configPath, "w", encoding="utf-8"), ensure_ascii=False, indent=2)

    def work():
        print(f"Đang mở Chrome: đăng nhập tài khoản Google có Flow cho hồ sơ “{profile}”. Mật khẩu bạn tự nhập trong cửa sổ Chrome.")
        ok = flow.login(profile)
        print("Đăng nhập xong." if ok else "Chưa đăng nhập được, thử lại.")
        c = flow.credits()
        print(f"Hồ sơ {profile}: còn {c} credit." if c is not None else "Chưa đọc được credit.")
    runJob(f"Đăng nhập Flow · {profile}", work)


def stagePrompt(name, stage, file):
    applyConfig(loadConfig())
    base = filmPath(name)
    if stage == "research":
        return open(os.path.join(here, "stagePrompts", "research.md"), encoding="utf-8").read() + "\n\n" + film.channelContext(research=True)
    src = os.path.join(base, "research", "brief.md") if stage == "outline" else os.path.join(base, file)
    system, user = film.buildStage(stage, base, src)
    return f"{system}\n\n---\n\n{user}"


def pasteResult(name, stage, file, text):
    """Dán kết quả từ Claude/Gemini (chế độ không dùng API)."""
    base = filmPath(name)
    if stage == "research":
        data = llm.extractJson(text)
        p = os.path.join(base, "research", f"{data.get('date') or 'vidiq'}.json")
        os.makedirs(os.path.dirname(p), exist_ok=True)
        json.dump(data, open(p, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            film.cmdResearch(ns(folder=base, json=p))
        return buf.getvalue()
    if stage == "script":
        stem = os.path.splitext(os.path.basename(file))[0]
        out = os.path.join(base, "kichBan", (stem[6:] if stem.startswith("dan_y_") else stem) + ".md")
        open(out, "w", encoding="utf-8").write(text.strip() + "\n")
        return f"Đã lưu kịch bản {os.path.relpath(out, base)}"
    stem = "brief" if stage == "outline" else os.path.splitext(os.path.basename(file))[0]
    data = llm.extractJson(text)
    p = os.path.join(base, "aiOutput", f"{stem}_{stage}.json")
    json.dump(data, open(p, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        film.doImport(base, data)
    return buf.getvalue()


# ---------- HTTP ----------
class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def send(self, code, body, ctype="application/json; charset=utf-8", extra=None):
        data = body if isinstance(body, bytes) else (json.dumps(body, ensure_ascii=False) if not isinstance(body, str) else body).encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(data)

    def body(self):
        n = int(self.headers.get("Content-Length") or 0)
        return json.loads(self.rfile.read(n) or b"{}")

    def route(self, method):
        u = urllib.parse.urlparse(self.path)
        parts = [urllib.parse.unquote(p) for p in u.path.strip("/").split("/")]
        q = dict(urllib.parse.parse_qsl(u.query))
        if method == "GET" and u.path in ("/", "/index.html"):
            return self.send(200, open(os.path.join(here, "web", "index.html"), "rb").read(), "text/html; charset=utf-8")
        if method == "GET" and u.path == "/manifest.json":
            return self.send(200, {"name": "RocesFilm", "short_name": "RocesFilm", "start_url": "/", "display": "standalone",
                                   "background_color": "#0b0a1a", "theme_color": "#0b0a1a",
                                   "icons": [{"src": "/icon.png", "sizes": "256x256", "type": "image/png"}]})
        if method == "GET" and u.path.strip("/") in ("icon.svg", "icon.png", "appleTouchIcon.png", "rocesFilm.ico"):
            path = os.path.join(here, "web", u.path.strip("/"))
            return self.send(200, open(path, "rb").read(), mimetypes.guess_type(path)[0] or "image/x-icon")
        if method == "GET" and (u.path == "/office.js" or u.path.startswith("/vendor/")):
            rel = os.path.normpath(u.path.strip("/"))
            path = os.path.join(here, "web", rel)
            if rel.startswith("..") or not os.path.isfile(path):
                return self.send(404, {"error": "not found"})
            return self.send(200, open(path, "rb").read(), "text/javascript; charset=utf-8")
        if parts[0] != "api":
            return self.send(404, {"error": "not found"})
        p = parts[1:]
        if p == ["films"] and method == "GET":
            return self.send(200, [d for d in listDir(filmsDir) if os.path.exists(os.path.join(filmsDir, d, "film.xlsx"))])
        if p == ["films"] and method == "POST":
            name = self.body()["name"].strip()
            core.newFilm(filmPath(name))
            return self.send(200, {"name": name})
        if p == ["settings"]:
            if method == "POST":
                cfg = loadConfig()
                for k, v in self.body().items():
                    if k in keyNames and v is not None and not v.startswith("••••"):
                        cfg[k] = v.strip()
                json.dump(cfg, open(configPath, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
                applyConfig(cfg)
            return self.send(200, publicConfig())
        if len(p) == 2 and p[0] == "test":
            return self.send(200, testTool(p[1]))
        if p == ["flow-login"]:
            flowLogin(self.body().get("profile"))
            return self.send(200, {"started": True})
        if p == ["auto-new"]:
            return self.send(200, {"started": True, "name": startNewAuto(self.body())})
        if p == ["version"]:
            return self.send(200, {"stale": codeStamp() > startStamp + 1})
        if p == ["job"]:
            return self.send(200, job)
        if len(p) >= 2 and p[0] == "film":
            name = p[1]
            if len(p) == 2:
                return self.send(200, filmStatus(name))
            if p[2] == "agents":
                import agents
                try:
                    with open(os.path.join(filmPath(name), "agents.json"), encoding="utf-8") as f:
                        data = json.load(f)
                except Exception:
                    data = {}
                return self.send(200, {"meta": [dict(key=k, emoji=e, name=n, role=r) for k, e, n, r in agents.AGENTS], "state": data})
            if p[2] == "run":
                startAction(name, self.body())
                return self.send(200, {"started": True})
            if p[2] == "prompt":
                b = self.body()
                return self.send(200, {"text": stagePrompt(name, b["stage"], b.get("file"))})
            if p[2] == "paste":
                b = self.body()
                return self.send(200, {"log": pasteResult(name, b["stage"], b.get("file"), b["text"])})
            if p[2] == "file":
                path = os.path.realpath(os.path.join(filmPath(name), q["path"]))
                if not path.startswith(filmPath(name) + os.sep) or not os.path.isfile(path):
                    return self.send(404, {"error": "không có file"})
                ctype = mimetypes.guess_type(path)[0] or "application/octet-stream"
                if ctype.startswith("text/") or path.endswith((".md", ".csv", ".json", ".txt")):
                    ctype = (ctype if ctype.startswith("text/") else "text/plain") + "; charset=utf-8"
                extra = {"Content-Disposition": f"attachment; filename*=UTF-8''{urllib.parse.quote(os.path.basename(path))}"} if q.get("dl") else None
                return self.send(200, open(path, "rb").read(), ctype, extra)
        self.send(404, {"error": "not found"})

    def handle_one(self, method):
        try:
            self.route(method)
        except SystemExit as e:
            self.send(400, {"error": str(e)})
        except Exception as e:
            self.send(400, {"error": f"{type(e).__name__}: {e}"})

    def do_GET(self):
        self.handle_one("GET")

    def do_POST(self):
        self.handle_one("POST")


def openAppWindow(url):
    """Mở như một app riêng (cửa sổ Edge/Chrome không thanh địa chỉ); không có thì mở trình duyệt mặc định."""
    import shutil, subprocess
    home = os.path.expanduser("~")
    candidates = [
        os.path.expandvars(r"%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe"),
        os.path.expandvars(r"%ProgramFiles%\Microsoft\Edge\Application\msedge.exe"),
        os.path.expandvars(r"%ProgramFiles%\Google\Chrome\Application\chrome.exe"),
        os.path.expandvars(r"%LocalAppData%\Google\Chrome\Application\chrome.exe"),
        "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
        "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
        shutil.which("google-chrome") or "", shutil.which("chromium") or "", shutil.which("microsoft-edge") or "",
    ]
    for exe in candidates:
        if exe and os.path.isfile(exe):
            profile = os.path.join(home, ".rocesFilm", "window")
            subprocess.Popen([exe, f"--app={url}", f"--user-data-dir={profile}", "--window-size=1320,900"])
            return
    webbrowser.open(url)


def replaceOldServer(url, port):
    """Cổng đang có RocesFilm bản cũ (chưa nạp code mới) và không bận việc gì: tắt nó để bản mới chạy thay."""
    import subprocess, time, urllib.request, urllib.error
    get = lambda path: json.loads(urllib.request.urlopen(url + path, timeout=5).read())
    try:
        j = get("/api/job")
        if "running" not in j or j["running"]:
            return False
        try:
            if not get("/api/version").get("stale"):
                return False
        except urllib.error.HTTPError as e:
            if e.code != 404:
                return False
    except Exception:
        return False
    pids = set()
    if os.name == "nt":
        out = subprocess.run(["netstat", "-ano", "-p", "TCP"], capture_output=True, text=True).stdout
        pids = {l.split()[-1] for l in out.splitlines() if f":{port} " in l and "LISTENING" in l}
        for pid in pids:
            subprocess.run(["taskkill", "/PID", pid, "/F"], capture_output=True)
    else:
        out = subprocess.run(["lsof", "-ti", f"tcp:{port}", "-sTCP:LISTEN"], capture_output=True, text=True).stdout
        pids = set(out.split())
        for pid in pids:
            subprocess.run(["kill", pid])
    print("Đã tắt RocesFilm bản cũ (PID " + ", ".join(sorted(pids)) + ") để chạy bản mới.")
    for _ in range(20):
        time.sleep(0.5)
        try:
            urllib.request.urlopen(url + "/api/job", timeout=1)
        except Exception:
            return True
    return False


def main():
    for st in (sys.stdout, sys.stderr):  # Windows/pythonw: console cp1252 không in được tiếng Việt → app chết ngay khi mở
        try:
            st.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
    if sys.stdout is None:
        sys.stdout = open(os.devnull, "w", encoding="utf-8")
    if sys.stderr is None:
        sys.stderr = open(os.devnull, "w", encoding="utf-8")
    global filmsDir
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--films", default=filmsDir, help="thư mục chứa các phim")
    ap.add_argument("--no-browser", action="store_true")
    ap.add_argument("--resume", action="store_true", help="chạy tiếp lượt Chạy hết sau khi tự khởi động lại")
    a = ap.parse_args()
    global appPort
    appPort = a.port
    filmsDir = os.path.abspath(a.films)
    os.makedirs(filmsDir, exist_ok=True)
    applyConfig(loadConfig())
    url = f"http://localhost:{a.port}"
    import datetime
    print(f"[{datetime.datetime.now():%Y-%m-%d %H:%M:%S}] RocesFilm đang chạy: {url}  (Ctrl+C để tắt)\nThư mục phim: {filmsDir}")
    server = None
    for _ in range(40 if a.resume else 1):  # tự khởi động lại: chờ bản cũ nhả cổng
        try:
            server = ThreadingHTTPServer(("127.0.0.1", a.port), Handler)
            break
        except OSError:
            if a.resume:
                time.sleep(0.5)
    if server is None:
        if not replaceOldServer(url, a.port):
            # RocesFilm (bản mới nhất) đã chạy sẵn: chỉ mở thêm cửa sổ.
            if not a.no_browser:
                openAppWindow(url)
            return
        server = ThreadingHTTPServer(("127.0.0.1", a.port), Handler)
    if not a.no_browser:
        threading.Timer(1, lambda: openAppWindow(url)).start()
    threading.Thread(target=autoLoop, daemon=True).start()
    if a.resume or (os.path.exists(resumePath) and (loadConfig().get("AUTO_RESTART") or "on").strip().lower() != "off"):
        threading.Timer(3, resumeAfterRestart).start()  # lượt Chạy hết đang dở lúc app tắt: tự chạy tiếp
    server.serve_forever()


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
    except Exception:
        showFatal("RocesFilm gặp lỗi khi khởi động:\n" + traceback.format_exc() + "\nXem thêm trong rocesFilm.log")
        raise
