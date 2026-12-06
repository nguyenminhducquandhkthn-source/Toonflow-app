"""✂️ Phòng Dựng phim: xếp clip, giọng, nhạc, phụ đề theo thời gian phim và tạo bản nháp CapCut.

Kết quả ở output/capcut/:
  timeline.json   thứ tự và thời điểm từng clip, câu thoại, đoạn nhạc
  subtitles.srt   phụ đề từ lời thoại/lời dẫn
  edit_plan.md    hướng dẫn dựng: âm lượng, chuyển cảnh, nhịp (học từ đối thủ)
Nếu máy có thư viện pycapcut (pip install pycapcut==0.0.4) và CapCut cho Windows, app tạo luôn bản nháp
trong thư mục nháp của CapCut: mở CapCut là thấy dự án, chỉnh rồi xuất. CapCut không có API nên bước xuất bạn bấm tay.
"""
import csv, json, os, struct
import core

DEFAULT_DRAFTS = os.path.expandvars(r"%LOCALAPPDATA%\CapCut\User Data\Projects\com.lveditor.draft")


def env(k, d=""):
    return (os.environ.get(k) or d).strip()


def mp4Duration(path):
    """Đọc thời lượng (giây) từ hộp mvhd của file mp4, không cần ffmpeg."""
    try:
        with open(path, "rb") as f:
            data = f.read()
        i = data.find(b"mvhd")
        if i < 0:
            return None
        ver = data[i + 4]
        if ver == 1:
            scale, dur = struct.unpack(">IQ", data[i + 24:i + 36])
        else:
            scale, dur = struct.unpack(">II", data[i + 16:i + 24])
        return dur / scale if scale else None
    except Exception:
        return None


def mp3Duration(path):
    """mp3 128 kbps của ElevenLabs: thời lượng ≈ dung lượng × 8 / 128000."""
    try:
        return os.path.getsize(path) * 8 / 128000
    except OSError:
        return None


def srtTime(t):
    ms = int(round(t * 1000))
    return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"


def buildTimeline(base):
    out = os.path.join(base, "output")
    clips = json.load(open(os.path.join(out, "clips.json"), encoding="utf-8"))
    shots = {r["shot_id"]: r for r in json.load(open(os.path.join(out, "shots.json"), encoding="utf-8"))}
    lines = list(csv.DictReader(open(os.path.join(out, "voice_lines.csv"), encoding="utf-8-sig"))) if os.path.exists(os.path.join(out, "voice_lines.csv")) else []
    byShot = {}
    for r in lines:
        byShot.setdefault(r["shot_id"], []).append(r)
    t, video, voice, chapStart = 0.0, [], [], {}
    for c in clips:
        path = os.path.join(out, "video", c["id"] + ".mp4")
        real = mp4Duration(path) if os.path.exists(path) else None
        slot = float(c["seconds"]) or (real or 4)
        chapStart.setdefault(c.get("chapter") or "", t)
        video.append(dict(id=c["id"], chapter=c.get("chapter"), start=round(t, 3), dur=round(min(slot, real or slot), 3),
                          file=path if os.path.exists(path) else None))
        st = t
        for sid in c.get("shots") or [c["id"]]:
            for r in byShot.get(sid, []):
                f = os.path.join(out, "audio", r["file_name"])
                d = mp3Duration(f) if os.path.exists(f) else None
                voice.append(dict(shot=sid, speaker=r["speaker"], text=r["text"], start=round(st, 3),
                                  dur=round(d or float(shots.get(sid, {}).get("duration_sec") or 3), 3), file=f if d else None))
            st += float(shots.get(sid, {}).get("duration_sec") or 0)
        t += slot
    total = t
    chapEnd = {}
    keys = list(chapStart)
    for i, k in enumerate(keys):
        chapEnd[k] = chapStart[keys[i + 1]] if i + 1 < len(keys) else total
    music = []
    try:
        cueList = json.load(open(os.path.join(out, "music", "plan.json"), encoding="utf-8")).get("cues", [])
    except Exception:
        cueList = []
    for q in cueList:
        ch = q.get("chapter") or ""
        if ch not in chapStart:
            continue
        s = chapStart[ch] + float(q.get("atSec") or 0)
        f = os.path.join(out, "music", f"{q['id']}.mp3")
        length = mp3Duration(f) if os.path.exists(f) else None
        if not length or s >= chapEnd[ch]:
            continue
        # lặp đoạn nhạc cho đủ tới hết chương (hoặc tới cue kế tiếp trong cùng chương)
        nxt = min([chapStart[ch] + float(x.get("atSec") or 0) for x in cueList if x.get("chapter") == ch and float(x.get("atSec") or 0) > float(q.get("atSec") or 0)] + [chapEnd[ch]])
        while s < nxt - 0.5:
            d = min(length, nxt - s)
            music.append(dict(id=q["id"], mood=q.get("mood"), start=round(s, 3), dur=round(d, 3), file=f))
            s += d
    return dict(total=round(total, 3), video=video, voice=voice, music=music,
                chapters=[dict(id=k, start=round(chapStart[k], 3)) for k in keys])


def writePackage(base, filmName):
    out = os.path.join(base, "output")
    cdir = os.path.join(out, "capcut")
    os.makedirs(cdir, exist_ok=True)
    tl = buildTimeline(base)
    json.dump(tl, open(os.path.join(cdir, "timeline.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    with open(os.path.join(cdir, "subtitles.srt"), "w", encoding="utf-8") as f:
        for i, v in enumerate(tl["voice"], 1):
            f.write(f"{i}\n{srtTime(v['start'])} --> {srtTime(v['start'] + v['dur'])}\n{v['text']}\n\n")
    try:
        style = json.load(open(os.path.join(base, "research", "editStyle.json"), encoding="utf-8"))
    except Exception:
        style = {}
    db = float(env("MUSIC_UNDER_VOICE_DB", str((style.get("music") or {}).get("musicUnderVoiceDb", -20))))
    ed = style.get("edit") or {}
    plan = [f"# Kế hoạch dựng: {filmName}", "",
            f"- Tổng thời lượng: {core.hhmmss(tl['total'])} · {len(tl['video'])} clip ({sum(1 for v in tl['video'] if v['file'])} đã có) · "
            f"{len(tl['voice'])} câu thoại · {len(tl['music'])} đoạn nhạc", "",
            "## Âm lượng", f"- Giọng đọc: 0 dB (100%).", f"- Nhạc nền: {db:g} dB so với giọng (≈{10 ** (db / 20) * 100:.0f}%), dâng lên ở cảnh không thoại.",
            f"- Âm thanh gốc của clip: {env('CLIP_AUDIO_VOLUME', '0.5')} (50% = tiếng động, môi trường).", "",
            "## Nhịp và chuyển cảnh (học từ đối thủ)",
            f"- Độ dài shot trung bình: {ed.get('avgShotSec', '?')} giây. Nhịp: {ed.get('pacing', '')}",
            f"- Chuyển cảnh: {', '.join(ed.get('transitions', []) or ['cắt thẳng, mờ dần giữa chương'])}",
            f"- Mở đầu: {ed.get('hook', '')}", f"- Chữ trên hình: {ed.get('textOnScreen', '')}"]
    plan += [f"- {x}" for x in ed.get("tips", [])]
    plan += ["", "## Mốc chương"] + [f"- {core.hhmmss(c['start'])} {c['id']}" for c in tl["chapters"]]
    if not (60 * 60 <= tl["total"] <= 150 * 60):
        plan += ["", f"⚠ Tổng thời lượng {core.hhmmss(tl['total'])} nằm ngoài khoảng 60–150 phút thường làm của kênh."]
    missing = [v["id"] for v in tl["video"] if not v["file"]]
    if missing:
        plan += ["", f"## Clip còn thiếu ({len(missing)})", ", ".join(missing[:200])]
    open(os.path.join(cdir, "edit_plan.md"), "w", encoding="utf-8").write("\n".join(plan) + "\n")
    draft = makeDraft(filmName, tl, os.path.join(cdir, "subtitles.srt"), db)
    print(f"Gói dựng: output/capcut/ ({len(tl['video'])} clip, {len(tl['voice'])} câu thoại, {len(tl['music'])} đoạn nhạc). {draft}")
    return tl


def makeDraft(name, tl, srt, musicDb):
    """Tạo bản nháp CapCut bằng pycapcut (nếu có). Lỗi thì vẫn giữ gói dựng."""
    try:
        import pycapcut as cc
        from pycapcut import trange_seconds
    except Exception:
        return "Chưa có pycapcut nên chưa tạo bản nháp CapCut (cài: pip install pycapcut==0.0.4)."
    folder = env("CAPCUT_DRAFTS_DIR", DEFAULT_DRAFTS)
    if not os.path.isdir(folder):
        return f"Không thấy thư mục nháp CapCut ({folder}). Mở CapCut một lần, hoặc nhập đường dẫn trong 🧰 Công cụ › CapCut."
    try:
        # maintrack_adsorb=False: giữ đúng vị trí clip (clip thiếu để trống), không để CapCut dồn clip làm lệch giọng
        script = cc.DraftFolder(folder).create_draft(name, 1920, 1080, maintrack_adsorb=False, allow_replace=True)
        script.add_track(cc.TrackType.video)
        script.add_track(cc.TrackType.audio, "giong")
        script.add_track(cc.TrackType.audio, "nhac")
        clipVol, musicVol = float(env("CLIP_AUDIO_VOLUME", "0.5")), 10 ** (musicDb / 20)
        bad = []

        def put(kind, item, track, **kw):
            # đọc thời lượng thật của file để không cắt quá độ dài nguồn (pycapcut báo lỗi nếu vượt)
            try:
                mat = (cc.VideoMaterial if kind == "v" else cc.AudioMaterial)(item["file"])
                dur = min(item["dur"], mat.duration / 1e6 - 0.02)
                if dur <= 0.1:
                    return None
                seg = (cc.VideoSegment if kind == "v" else cc.AudioSegment)(mat, trange_seconds(item["start"], duration=dur), **kw)
                if kind == "m":
                    seg.add_fade("1s", "1s")
                script.add_segment(seg, track)
                return seg
            except Exception as e:
                bad.append(f"{os.path.basename(item['file'])}: {e}")
        for v in tl["video"]:
            if v["file"]:
                put("v", v, None, volume=clipVol)
        for v in tl["voice"]:
            if v["file"]:
                put("a", v, "giong", volume=1.0)
        for m in tl["music"]:
            put("m", m, "nhac", volume=musicVol)
        if tl["voice"]:
            script.import_srt(srt, track_name="phu_de")
        script.save()
        if bad:
            print("   Không đưa vào được:", "; ".join(bad[:5]))
        return f"Đã tạo bản nháp CapCut “{name}”" + (f" ({len(bad)} đoạn không đưa vào được)" if bad else "") + ": mở CapCut để chỉnh và xuất."
    except Exception as e:
        return f"Không tạo được bản nháp CapCut ({type(e).__name__}: {e}); dùng gói dựng trong output/capcut/."


def checkEdit(base, mode, voice=True):
    try:
        tl = json.load(open(os.path.join(base, "output", "capcut", "timeline.json"), encoding="utf-8"))
    except Exception:
        return ["Chưa có timeline dựng."]
    issues = []
    have = [v for v in tl["video"] if v["file"]]
    if mode == "all" and len(have) < len(tl["video"]):
        issues.append(f"Thiếu {len(tl['video']) - len(have)} clip trong timeline.")
    if not have:
        issues.append("Timeline chưa có clip nào.")
    if voice and tl["voice"] and not any(v["file"] for v in tl["voice"]):
        issues.append("Chưa có file giọng nào được đặt vào timeline.")
    over = [v["shot"] for v in tl["voice"] if v["file"] and v["dur"] > 30]
    if over:
        issues.append(f"Câu thoại dài bất thường (>30s): {', '.join(over[:5])}.")
    return issues
