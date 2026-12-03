"""🎙 Phòng Âm thanh: học cách đối thủ chọn nhạc, lập kế hoạch nhạc nền theo kịch bản, tạo nhạc bằng ElevenLabs Music.

Nhạc tạo bằng ElevenLabs Music (AI huấn luyện trên nhạc có giấy phép). Dùng thương mại trên YouTube cần gói TRẢ PHÍ
của ElevenLabs; app ghi nguồn, model, ngày tạo, gói đang dùng vào output/music/LICENSE.md để làm bằng chứng.
Âm lượng: nhạc đặt thấp hơn giọng MUSIC_UNDER_VOICE_DB (mặc định -20 dB) khi dựng trong CapCut.
"""
import csv, datetime, json, os, urllib.request
import core, llm

here = os.path.dirname(os.path.abspath(__file__))
stageDir = os.path.join(here, "stagePrompts")


def env(k, d=""):
    return (os.environ.get(k) or d).strip()


def prompt(name):
    return open(os.path.join(stageDir, name), encoding="utf-8").read()


def channel():
    import film
    return film.channelContext(research=True)


def stylePath(base):
    return os.path.join(base, "research", "editStyle.json")


def learnStyle(base, api, feedback=None):
    """Claude (+ vidIQ nếu có khóa) xem video đối thủ, rút ra cách chọn nhạc và edit."""
    brief = os.path.join(base, "research", "brief.md")
    user = channel() + "\n\n" + (open(brief, encoding="utf-8").read()[:12000] if os.path.exists(brief) else "")
    if feedback:
        user += "\n\n## GÓP Ý CỦA PHÒNG DUYỆT (sửa đúng các điểm này)\n" + "\n".join(f"- {x}" for x in feedback)
    mcp = llm.mcpServers() if os.environ.get("ANTHROPIC_API_KEY") else []
    use = "claude" if mcp else api
    data = llm.extractJson(llm.call(use, prompt("editStyle.md"), user, search=True, mcp=mcp or None))
    os.makedirs(os.path.dirname(stylePath(base)), exist_ok=True)
    json.dump(data, open(stylePath(base), "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    print(f"Đã học phong cách nhạc/edit từ {len(data.get('sources', []))} video đối thủ.")
    return data


def loadStyle(base):
    try:
        return json.load(open(stylePath(base), encoding="utf-8"))
    except Exception:
        return {}


def checkStyle(base):
    s = loadStyle(base)
    issues = []
    if not s.get("sources"):
        issues.append("Chưa dẫn video đối thủ nào làm căn cứ.")
    if not (s.get("music") or {}).get("moods"):
        issues.append("Chưa có phong cách nhạc theo từng loại cảm xúc.")
    return issues


def planPath(base):
    return os.path.join(base, "output", "music", "plan.json")


def planMusic(base, xlsx, api, feedback=None):
    film = core.loadFilm(xlsx)
    chap = "\n".join(f"- {c['id']} ({c.get('startMin')}–{c.get('endMin')} phút, cảm xúc: {c.get('mood') or '?'}): {c.get('title')}. {c.get('summary')}"
                     for c in film["chapters"])
    user = f"## CÁC CHƯƠNG\n{chap}\n\n## PHONG CÁCH NHẠC ĐỐI THỦ\n{json.dumps(loadStyle(base).get('music', {}), ensure_ascii=False)}"
    if feedback:
        user += "\n\n## GÓP Ý CỦA PHÒNG DUYỆT (sửa đúng các điểm này)\n" + "\n".join(f"- {x}" for x in feedback)
    data = llm.extractJson(llm.call(api, prompt("musicPlan.md"), user))
    os.makedirs(os.path.dirname(planPath(base)), exist_ok=True)
    json.dump(data, open(planPath(base), "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    print(f"Kế hoạch nhạc: {len(data.get('cues', []))} đoạn.")
    return data


def cues(base):
    try:
        return json.load(open(planPath(base), encoding="utf-8")).get("cues", [])
    except Exception:
        return []


def subscriptionTier():
    try:
        req = urllib.request.Request("https://api.elevenlabs.io/v1/user/subscription", headers={"xi-api-key": env("ELEVENLABS_API_KEY")})
        return json.loads(urllib.request.urlopen(req, timeout=30).read()).get("tier", "")
    except Exception:
        return ""


def makeMusic(base, only=None):
    """Tạo từng đoạn nhạc (bỏ qua đoạn đã có). only: tạo lại các id này."""
    key = env("ELEVENLABS_API_KEY")
    if not key:
        raise SystemExit("Cần khóa ElevenLabs trong 🧰 Công cụ để tạo nhạc nền.")
    mdir = os.path.join(base, "output", "music")
    os.makedirs(mdir, exist_ok=True)
    model = env("MUSIC_MODEL", "music_v1")
    # kiểm tra gói TRƯỚC khi tạo để không tốn credit cho nhạc không được dùng thương mại
    if subscriptionTier() == "free" and env("MUSIC_ALLOW_FREE", "") != "1":
        json.dump({"tier": "free", "model": model}, open(os.path.join(mdir, "license.json"), "w"))
        print("   Gói ElevenLabs miễn phí: chưa tạo nhạc (không được dùng thương mại).")
        return []
    made = []
    for c in cues(base):
        dst = os.path.join(mdir, f"{c['id']}.mp3")
        if os.path.exists(dst) and not (only and c["id"] in only):
            continue
        body = {"prompt": c["prompt"] + ("" if "no vocals" in c["prompt"].lower() else ", instrumental, no vocals"),
                "music_length_ms": int(min(600, max(10, float(c.get("seconds") or 120))) * 1000),
                "model_id": model, "force_instrumental": True}
        req = urllib.request.Request("https://api.elevenlabs.io/v1/music?output_format=mp3_44100_128", data=json.dumps(body).encode(),
                                     headers={"xi-api-key": key, "content-type": "application/json"})
        open(dst, "wb").write(urllib.request.urlopen(req, timeout=900).read())
        made.append(c["id"])
        print(f"   ♪ {c['id']} {c.get('chapter', '')} · {c.get('mood', '')} · {c.get('seconds')}s", flush=True)
    tier = subscriptionTier()
    lic = ["# Giấy phép nhạc nền", "", f"- Nguồn: ElevenLabs Music API, model {model}, tạo bằng tài khoản của bạn.",
           f"- Gói ElevenLabs lúc tạo: {tier or 'không đọc được'} (dùng thương mại cần gói trả phí).",
           f"- Ngày: {datetime.date.today().isoformat()}", "- Tất cả là nhạc không lời, AI tạo mới, không dùng bài hát có bản quyền.", "",
           "| Đoạn | Chương | Cảm xúc | Giây | Prompt |", "|---|---|---|---|---|"]
    lic += [f"| {c['id']} | {c.get('chapter', '')} | {c.get('mood', '')} | {c.get('seconds')} | {c['prompt']} |" for c in cues(base)]
    open(os.path.join(mdir, "LICENSE.md"), "w", encoding="utf-8").write("\n".join(lic) + "\n")
    json.dump({"tier": tier, "model": model}, open(os.path.join(mdir, "license.json"), "w"))
    return made


def checkMusic(base):
    mdir = os.path.join(base, "output", "music")
    cs = cues(base)
    issues = []
    if not cs:
        return ["Chưa có kế hoạch nhạc nền."]
    miss = [c["id"] for c in cs if not os.path.exists(os.path.join(mdir, f"{c['id']}.mp3"))]
    if miss:
        issues.append(f"Thiếu file nhạc: {', '.join(miss)}.")
    small = [c["id"] for c in cs if os.path.exists(os.path.join(mdir, f"{c['id']}.mp3")) and os.path.getsize(os.path.join(mdir, f"{c['id']}.mp3")) < 20000]
    if small:
        issues.append(f"File nhạc quá nhỏ, có thể lỗi: {', '.join(small)}.")
    try:
        tier = json.load(open(os.path.join(mdir, "license.json"))).get("tier", "")
    except Exception:
        tier = ""
    if tier == "free":
        issues.append("Tài khoản ElevenLabs đang ở gói miễn phí: nhạc KHÔNG được dùng thương mại trên YouTube. Nâng gói rồi tạo lại.")
    return issues


def checkVoice(base):
    out = os.path.join(base, "output")
    p = os.path.join(out, "voice_lines.csv")
    if not os.path.exists(p):
        return ["Chưa có danh sách thoại (voice_lines.csv)."]
    rows = list(csv.DictReader(open(p, encoding="utf-8-sig")))
    noVoice = sorted({r["speaker"] for r in rows if not r["voice_id"]})
    miss = [r["file_name"] for r in rows if r["voice_id"] and not os.path.exists(os.path.join(out, "audio", r["file_name"]))]
    issues = []
    if noVoice:
        issues.append("Chưa có voice_id cho: " + ", ".join(noVoice) + ". Nhập trong 🧰 Công cụ › ElevenLabs (VOICE_MAP) hoặc cột voice_id của ASSET_BIBLE.")
    if miss:
        issues.append(f"Còn {len(miss)} câu chưa có file giọng (vd {', '.join(miss[:5])}).")
    return issues
