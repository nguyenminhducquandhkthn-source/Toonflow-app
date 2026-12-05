"""🎨 Ảnh tham chiếu (Phòng Mỹ thuật) và ảnh khung đầu mỗi clip (Phòng Đạo diễn hình ảnh), vẽ bằng Google Flow.

output/anchors/<TAG>.png   ảnh tham chiếu nhân vật chính, bối cảnh chính, đồ vật quan trọng
output/frames/<CLIP>.png   ảnh khung đầu của từng clip, vẽ theo góc máy + cỡ cảnh của shot, dựa trên ảnh tham chiếu
Phòng Quay phim dùng ảnh khung để tạo clip (i2v), nên mặt nhân vật và bối cảnh giữ đồng nhất suốt phim.
Ảnh Flow không trừ credit mà tính theo lượt mỗi ngày; hết lượt thì app dừng và báo đổi tài khoản.
"""
import os, re
from collections import Counter


def env(k, d=""):
    return (os.environ.get(k) or d).strip()


def kind(asset):
    t = (asset.get("type") or "").lower()
    if any(w in t for w in ("động vật", "con vật", "thú", "animal", "creature")):
        return "beast"
    # nhân vật là con vật (vd sư tử cái ghi loại "Nhân vật"): nhận theo tên/mô tả
    who = f"{asset.get('tag', '')} {asset.get('name', '')} {asset.get('anchor', '')[:120]}".lower()
    if ("nhân" in t or "char" in t) and re.search(r"\b(lioness|lion|leoa|le[aã]o|tiger|horse|cavalo|dog|c[aã]o|wolf|lobo|bear|urso|eagle|[aá]guia|snake|serpente|bull|touro|"
                 r"sư tử|ngựa|chó|sói|gấu|đại bàng|rắn|bò)\b", who):
        return "beast"
    if "nhân" in t or "char" in t:
        return "char"
    if "bối" in t or "loc" in t or "cảnh" in t:
        return "loc"
    return "prop"


def pickRefs(film):
    """Chọn asset chính: nhân vật xuất hiện nhiều shot, bối cảnh dùng nhiều cảnh, đồ vật được nhắc nhiều.
    Trả [(tag, kind, số lần xuất hiện)] theo thứ tự quan trọng."""
    n = Counter()
    for s in film["shots"]:
        for f in ("char1", "char2"):
            if s.get(f):
                n[s[f]] += 1
    for sc in film["scenes"]:
        if sc.get("location"):
            n[sc["location"]] += 1
    text = " ".join(f"{s.get('action', '')} {s.get('env', '')}" for s in film["shots"])
    for tag, a in film["assets"].items():
        if kind(a) == "prop":
            n[tag] += len(re.findall(re.escape(tag), text)) + len(re.findall(re.escape(a.get("name") or "\0"), text, re.I))
    limits = {"char": (int(env("REF_MAX_CHARS", "25")), int(env("REF_MIN_SHOTS", "3"))),
              "beast": (int(env("REF_MAX_CHARS", "25")) // 3 or 1, int(env("REF_MIN_SHOTS", "3"))),
              "loc": (int(env("REF_MAX_LOCS", "25")), int(env("REF_MIN_SCENES", "2"))),
              "prop": (int(env("REF_MAX_PROPS", "15")), 2)}
    out = []
    for k, (most, least) in limits.items():
        tags = sorted((t for t, a in film["assets"].items() if kind(a) == k and a.get("anchor") and n[t] >= least), key=lambda t: -n[t])
        out += [(t, k, n[t]) for t in tags[:most]]
    return out


def refPrompt(asset, k, style):
    suffix = re.sub(r"\s*--ar\s+\S+", "", style.get("IMG_SUFFIX", ""))
    a = asset.get("anchor", "")
    if k == "char":
        return (f"Character reference sheet for a film: {a}. Left: full body standing, front view. Right: head-and-shoulders close-up portrait. "
                f"Same person, same costume in both views, neutral expression, plain light grey studio background, soft even lighting. {suffix}")
    if k == "beast":
        return (f"Creature reference for a film: {a}. Full body side view and a head close-up, natural pose, plain neutral background, "
                f"soft even lighting, anatomically correct. {suffix}")
    if k == "loc":
        return f"Establishing wide shot of the film location: {a}. No people, clear view of the architecture and landscape. {suffix}"
    return f"Prop reference for a film: {a}. Isolated object on a plain neutral background, soft studio lighting, sharp detail. {suffix}"


def refPath(outDir, tag):
    return os.path.join(outDir, "anchors", f"{tag}.png")


def framePath(outDir, clipId):
    return os.path.join(outDir, "frames", f"{clipId}.png")


def checkImage(path):
    if not os.path.exists(path):
        return ["Chưa có file ảnh."]
    if os.path.getsize(path) < 20 * 1024:
        return [f"File ảnh quá nhỏ ({os.path.getsize(path)} byte), có thể bị lỗi."]
    return []
