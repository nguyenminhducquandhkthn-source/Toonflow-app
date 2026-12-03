"""Tự tạo video từng clip bằng Gemini Omni Flash (Gemini API, khóa GEMINI_API_KEY).

Veo trên Gemini API đã ngừng (22/10/2026); Omni Flash là model video thay thế, trả về mp4 kèm âm thanh.
Đọc output/clips.json (do build tạo), lưu output/video/<mã clip>.mp4, bỏ qua clip đã có.
"""
import base64, json, os, threading, urllib.error, urllib.request
from concurrent.futures import ThreadPoolExecutor

URL = "https://generativelanguage.googleapis.com/v1beta/interactions"
PRICE = {"360p": 0.023, "720p": 0.07, "1080p": 0.104, "4k": 0.209}  # USD/giây, gemini-omni-1.2-flash (12/2026)


def env(k, d=""):
    return (os.environ.get(k) or d).strip()


def generate(prompt, seconds, resolution, aspect):
    body = {"model": env("OMNI_MODEL", "gemini-omni-1.2-flash"),
            "input": f"{prompt}\nDuration: about {max(3, round(seconds))} seconds. Cinematic, no text overlays, no subtitles.",
            "response_format": {"type": "video", "aspect_ratio": aspect, "resolution": resolution}}
    req = urllib.request.Request(URL, data=json.dumps(body).encode(),
                                 headers={"content-type": "application/json", "x-goog-api-key": env("GEMINI_API_KEY")})
    with urllib.request.urlopen(req, timeout=900) as r:
        res = json.loads(r.read())
    for step in res.get("steps", []):
        for c in step.get("content", []) or []:
            if c.get("type") == "video":
                if c.get("data"):
                    return base64.b64decode(c["data"])
                if c.get("uri"):
                    dl = urllib.request.Request(c["uri"], headers={"x-goog-api-key": env("GEMINI_API_KEY")})
                    return urllib.request.urlopen(dl, timeout=300).read()
    raise RuntimeError("Không thấy video trong kết quả: " + json.dumps(res, ensure_ascii=False)[:300])


def makeVideos(outDir, mode=None, progress=None, only=None):
    """mode: 'ch1' = chỉ chương đầu tiên (thử), 'all' = cả phim, '' = tắt. only: danh sách mã clip cần tạo lại.
    Trả về dict(spent, made, left, fails)."""
    mode = env("VIDEO_MODE", "ch1") if mode is None else mode
    if mode in ("", "off", "tat"):
        print("Bỏ qua (tắt tạo video trong 🧰 Công cụ).")
        return dict(spent=0, made=0, left=0, fails=[])
    if not env("GEMINI_API_KEY"):
        print("Bỏ qua: cần khóa Gemini trong 🧰 Công cụ để tạo video.")
        return dict(spent=0, made=0, left=0, fails=[])
    clips = json.load(open(os.path.join(outDir, "clips.json"), encoding="utf-8"))
    if mode == "ch1":
        first = next((c["chapter"] for c in clips if c["chapter"]), "")
        clips = [c for c in clips if c["chapter"] == first]
        print(f"Chế độ thử: chỉ tạo video {first or 'chương đầu'}. Đổi 'Tạo video' thành 'cả phim' trong 🧰 Công cụ khi đã ưng.")
    res, aspect = env("VIDEO_RESOLUTION", "720p"), env("FLOW_ASPECT", "16:9")
    price = PRICE.get(res, 0.07)
    vdir = os.path.join(outDir, "video")
    os.makedirs(vdir, exist_ok=True)
    todo = [c for c in clips if not os.path.exists(os.path.join(vdir, c["id"] + ".mp4"))]
    if only:
        todo = [c for c in todo if c["id"] in only]
    est = sum(max(3, c["seconds"]) for c in todo) * price
    budget = float(env("VIDEO_MAX_USD", "40") or 40)
    print(f"{len(todo)} clip cần tạo ({len(clips) - len(todo)} đã có), ước tính {est:.2f} USD ở {res}. Giới hạn mỗi lần chạy: {budget:.0f} USD.")
    spent, lock, fails, made = [0.0], threading.Lock(), [], []

    def one(c):
        cost = max(3, c["seconds"]) * price
        with lock:
            if spent[0] + cost > budget:
                return
            spent[0] += cost
        try:
            data = generate(c["prompt"], c["seconds"], res, aspect)
            open(os.path.join(vdir, c["id"] + ".mp4"), "wb").write(data)
            print(f"   ✓ {c['id']} ({c['seconds']:g}s)", flush=True)
            made.append(c["id"])
            if progress:
                progress(len(made), len(todo))
        except urllib.error.HTTPError as e:
            fails.append(c["id"])
            print(f"   ✘ {c['id']}: lỗi {e.code} {e.read().decode(errors='ignore')[:200]}", flush=True)
        except Exception as e:
            fails.append(c["id"])
            print(f"   ✘ {c['id']}: {e}", flush=True)

    with ThreadPoolExecutor(max(1, int(env("VIDEO_PARALLEL", "3") or 3))) as ex:
        list(ex.map(one, todo))
    left = len([c for c in clips if not os.path.exists(os.path.join(vdir, c["id"] + ".mp4"))])
    print(f"Đã dùng khoảng {spent[0]:.2f} USD. Video ở output/video/. Còn {left} clip chưa có"
          + (" (chạm giới hạn USD, bấm Chạy hết lại để làm tiếp)" if left and not fails else "") + ".")
    return dict(spent=spent[0], made=len(made), left=left, fails=fails)
