#!/usr/bin/env python3
"""Hệ thống tự động làm phim AI: vidIQ → dàn ý → kịch bản → Asset Bible → micro-shot → prompt hàng loạt.

  python film.py new  phim/TenPhim                        tạo thư mục phim + film.xlsx trống
  python film.py research phim/TenPhim research.json      nạp kết quả vidIQ (Claude chạy theo stagePrompts/research.md)
  python film.py prompt outline    phim/TenPhim phim/TenPhim/research/brief.md   dàn ý cả phim, chia chương
  python film.py prompt script     phim/TenPhim dan_y.md  gói prompt viết kịch bản (dán vào Claude/Gemini)
  python film.py prompt assets     phim/TenPhim kichBan/CH01.md
  python film.py prompt breakdown  phim/TenPhim kichBan/CH01.md
  python film.py ai <stage> phim/TenPhim <file> --api claude|gemini   gọi API thẳng, tự nhập vào Sheet
  python film.py airesearch phim/TenPhim --api gemini --idea "..."   AI tự tìm kiếm web để chọn chủ đề (thay vidIQ)
  python film.py auto phim/TenPhim --api claude [--idea ...] [--pause outline] [--no-voice]
                                                          chạy cả quy trình: nghiên cứu → dàn ý → kịch bản → asset → micro-shot → xuất → giọng
  python film.py import phim/TenPhim aiOutput/CH01_breakdown.json     nhập JSON AI trả về vào film.xlsx
  python film.py check  phim/TenPhim                      kiểm tra quy tắc chống lặp, tag, thời lượng
  python film.py build  phim/TenPhim                      xuất prompt Flow/Veo, CSV Canva, file thoại, báo cáo
  python film.py video  phim/TenPhim [--mode ch1|all]     tạo video từng clip bằng Gemini Omni Flash
  python film.py voice  phim/TenPhim                      (tùy chọn) đọc thoại bằng ElevenLabs API
"""
import argparse, csv, datetime, glob, json, os, re, shutil, sys, threading, time, urllib.error, urllib.request
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import agents, art, capcut, core, flow, llm, publish, review, sound, video

stageDir = os.path.join(core.here, "stagePrompts")


def xlsxOf(folder):
    p = folder if folder.endswith(".xlsx") else os.path.join(folder, "film.xlsx")
    if not os.path.exists(p):
        sys.exit(f"Không thấy {p}. Chạy 'film.py new {folder}' trước.")
    return p


def folderOf(folder):
    return os.path.dirname(xlsxOf(folder)) or "."


def assetContext(film):
    rows = [f"- {a['tag']} ({a['type']}): " + (a["anchor"] or f"{a['name']} · CHƯA CÓ ANCHOR" + (f" · {a['note']}" if a.get("note") else ""))
            for a in film["assets"].values()]
    return "\n".join(rows) or "(chưa có asset nào)"


def libraryContext(lib):
    out, group = [], None
    for code, v in lib.items():
        if v["group"] != group:
            group = v["group"]
            out.append(f"\n## {group}")
        out.append(f"- {code}: {v['name'] or v['prompt']}" + (f" — {v['usage']}" if v["usage"] else ""))
    md = open(core.libraryPath, encoding="utf-8").read()
    presets = md[md.find("## 9."):md.find("## 10.")]
    return "\n".join(out) + "\n\n" + presets


def channelContext(research=False):
    """Thông tin kênh và công cụ người dùng nhập trong mục Công cụ của app (hoặc biến môi trường)."""
    e = lambda k: os.environ.get(k, "").strip()
    rows = [("Handle kênh", e("YOUTUBE_HANDLE")), ("Channel ID", e("YOUTUBE_CHANNEL_ID")), ("Ngôn ngữ phim", e("YOUTUBE_LANGUAGE")),
            ("Thị trường chính", e("YOUTUBE_MARKETS")), ("Chủ đề kênh", e("YOUTUBE_NICHE")), ("Định hướng / phong cách", e("YOUTUBE_STYLE"))]
    if research:
        rows += [("Tài khoản vidIQ", e("VIDIQ_ACCOUNT")), ("Ngân sách credit mỗi lần", e("VIDIQ_CREDITS_PER_RUN")),
                 ("Từ khóa hạt giống", e("VIDIQ_SEED_KEYWORDS")), ("Kênh đối thủ cần xem", e("VIDIQ_COMPETITORS"))]
    rows = [f"- {k}: {v}" for k, v in rows if v]
    return "## THÔNG TIN KÊNH (từ mục Công cụ)\n" + "\n".join(rows) if rows else ""


def buildStage(stage, folder, srcFile):
    system = open(os.path.join(stageDir, f"{stage}.md"), encoding="utf-8").read()
    film = core.loadFilm(xlsxOf(folder))
    src = open(srcFile, encoding="utf-8").read()
    parts = [f"## ASSET ĐÃ CÓ TRONG SHEET\n{assetContext(film)}"]
    if stage in ("outline", "script") and channelContext():
        parts.insert(0, channelContext())
    if stage == "breakdown":
        chapters = "\n".join(f"- {c['id']}: {c['title']} ({c['part']})" for c in film["chapters"]) or "(chưa có)"
        parts += [f"## CHƯƠNG\n{chapters}", f"## THƯ VIỆN MÃ (chỉ dùng các mã này)\n{libraryContext(core.loadLibrary())}"]
    label = {"outline": "BẢN TÓM TẮT NGHIÊN CỨU", "script": "DÀN Ý / Ý TƯỞNG", "assets": "KỊCH BẢN",
             "breakdown": "KỊCH BẢN CHƯƠNG CẦN BÓC"}[stage]
    parts.append(f"## {label}\n{src}")
    return system, "\n\n".join(parts)


def cmdPrompt(a):
    system, user = buildStage(a.stage, a.folder, a.file)
    name = os.path.splitext(os.path.basename(a.file))[0]
    out = os.path.join(folderOf(a.folder), "aiOutput", f"{name}_{a.stage}_prompt.md")
    open(out, "w", encoding="utf-8").write(f"<!-- SYSTEM PROMPT -->\n{system}\n\n<!-- NỘI DUNG -->\n{user}\n")
    print(f"Đã tạo {out}\nDán toàn bộ file vào Claude hoặc Gemini. "
          + ("Lưu kịch bản trả về vào kichBan/." if a.stage == "script" else
             f"Lưu JSON trả về thành aiOutput/{name}_{a.stage}.json rồi chạy: film.py import {a.folder} aiOutput/{name}_{a.stage}.json"))


SCENES_PER_CALL = int(os.environ.get("BREAKDOWN_SCENES_PER_CALL") or 6)


def splitScenes(text):
    """Tách kịch bản thành phần đầu + các khối '### Cxx' (mỗi khối một cảnh)."""
    parts = re.split(r"(?m)^(?=### )", text)
    return parts[0], [p for p in parts[1:] if p.strip()]


def breakdownChunked(api, system, user, src, feedback=None, current=None):
    """Chương dài: bóc từng nhóm cảnh để AI không bị cắt ngang, rồi gộp kết quả.
    Có góp ý của Phòng Duyệt: chỉ bóc lại những cảnh bị nêu tên (các cảnh khác giữ nguyên), và gửi góp ý kèm MỌI nhóm."""
    head, blocks = splitScenes(src)
    prefix = user[:user.rfind(src)]
    fb = list(feedback or [])
    if fb:
        named = set(re.findall(r"\bC\d+\b", " ".join(fb)))
        sid = lambda b: (re.match(r"### (C\d+)", b) or [None, None])[1]
        hit = [b for b in blocks if sid(b) in named]
        if hit:
            print(f"   chỉ bóc lại {len(hit)} cảnh bị Phòng Duyệt nêu: {', '.join(sid(b) for b in hit)}")
            blocks = hit
    curNote = lambda g: ""
    if fb and current:
        def curNote(g):
            ids = [m.group(1) for m in (re.match(r"### (C\d+)", b) for b in g) if m]
            txt = "\n".join(current(c) for c in ids)
            return ("\n\n## SHOT HIỆN TẠI CỦA CÁC CẢNH NÀY (SỬA TRÊN BẢN NÀY: giữ nguyên shot không bị góp ý, chỉ sửa đúng chỗ bị nêu, "
                    "đừng làm lại từ đầu)\n" + txt) if txt.strip() else ""
    feedNote = lambda g: ("\n\n## GÓP Ý CỦA PHÒNG DUYỆT (lần trước CHƯA ĐẠT, sửa đúng các điểm này)\n" + "\n".join(
        f"- {x}" for x in fb if not re.findall(r"\bC\d+\b", x) or any(f"### {c}" in "".join(g) for c in re.findall(r"\bC\d+\b", x)))) if fb else ""
    if len(blocks) <= SCENES_PER_CALL:
        return llm.extractJson(llm.call(api, system, prefix + head + "".join(blocks) + curNote(blocks) + feedNote(blocks)))
    merged, prev = {"scenes": [], "shots": [], "missingAssets": []}, ""
    groups = [blocks[i:i + SCENES_PER_CALL] for i in range(0, len(blocks), SCENES_PER_CALL)]
    for n, g in enumerate(groups, 1):
        print(f"   bóc nhóm cảnh {n}/{len(groups)} ({len(g)} cảnh)")
        note = f"\n\n## SHOT CUỐI CỦA NHÓM TRƯỚC (đừng lặp cỡ cảnh + góc máy)\n{prev}" if prev else ""
        data = llm.extractJson(llm.call(api, system, prefix + head + "".join(g) + note + curNote(g) + feedNote(g)))
        merged["scenes"] += data.get("scenes", [])
        merged["shots"] += data.get("shots", [])
        merged["missingAssets"] += [m for m in data.get("missingAssets", []) if m not in merged["missingAssets"]]
        prev = "\n".join(f"- {s.get('id')}: {s.get('size')} {s.get('angle')} {s.get('move')}" for s in data.get("shots", [])[-3:])
    return merged


def cmdAi(a):
    system, user = buildStage(a.stage, a.folder, a.file)
    name = os.path.splitext(os.path.basename(a.file))[0]
    base = folderOf(a.folder)
    fb = getattr(a, "feedback", None)
    scriptOut = os.path.join(base, "kichBan", f"{name[6:] if name.startswith('dan_y_') else name + '_kichban'}.md")
    if fb and a.stage != "breakdown":
        # làm lại = SỬA trên bản cũ (giữ phần đã tốt), không viết lại từ đầu rồi lặp lại lỗi cũ
        prevPath = scriptOut if a.stage == "script" else os.path.join(base, "aiOutput", f"{name}_{a.stage}.json")
        if os.path.exists(prevPath):
            user += ("\n\n## BẢN HIỆN TẠI (SỬA TRÊN BẢN NÀY: giữ nguyên mọi phần không bị góp ý, chỉ sửa đúng chỗ bị nêu, "
                     "trả về TOÀN BỘ bản đã sửa đúng định dạng như cũ)\n" + open(prevPath, encoding="utf-8").read()[:120000])
        user += "\n\n## GÓP Ý CỦA PHÒNG DUYỆT (lần trước CHƯA ĐẠT, sửa đúng các điểm này)\n" + "\n".join(f"- {x}" for x in fb)
    if a.stage == "script":
        text = llm.call(a.api, system, user)
        out = scriptOut
        if os.path.exists(out):
            os.makedirs(os.path.join(base, "kichBan", "_cu"), exist_ok=True)
            shutil.copy2(out, os.path.join(base, "kichBan", "_cu", f"{os.path.basename(out)[:-3]}_{time.strftime('%Y%m%d_%H%M%S')}.md"))
        open(out, "w", encoding="utf-8").write(text)
        return print(f"Đã lưu kịch bản: {out}")
    if a.stage == "breakdown":
        ch = chapterOf(name)
        film = core.loadFilm(xlsxOf(a.folder))

        def current(c):  # shot đang có của cảnh c (để sửa tiếp thay vì bóc lại từ đầu)
            sc = f"{ch}-{c}" if ch else c
            rows = [s for s in film["shots"] if s["scene"] == sc]
            return "\n".join(json.dumps({k: s.get(k) for k in ("id", "start", "end", "size", "angle", "move", "lens", "depth", "light", "fx",
                                                              "char1", "char2", "action", "env", "audioType", "speaker", "line", "sfx")},
                                         ensure_ascii=False, default=str) for s in rows)
        data = breakdownChunked(a.api, system, user, open(a.file, encoding="utf-8").read(), fb, current)
        core.scopeIds(data, ch)
    else:
        data = llm.extractJson(llm.call(a.api, system, user))
    out = os.path.join(base, "aiOutput", f"{name}_{a.stage}.json")
    if a.stage == "breakdown" and fb and os.path.exists(out):
        # chỉ bóc lại vài cảnh: gộp vào file cũ, giữ các cảnh khác
        try:
            old = core.normalizeBreakdown(json.load(open(out, encoding="utf-8")), ch)  # file cũ có thể còn mã không tiền tố
            new = {s.get("id") for s in data.get("scenes", [])} | {s.get("scene") for s in data.get("shots", [])}
            data = {"scenes": [x for x in old.get("scenes", []) if x.get("id") not in new] + data.get("scenes", []),
                    "shots": [x for x in old.get("shots", []) if x.get("scene") not in new] + data.get("shots", []),
                    "missingAssets": list(dict.fromkeys((old.get("missingAssets") or []) + (data.get("missingAssets") or [])))}
            data = core.normalizeBreakdown(data, ch)
        except Exception as e:
            print("   (không gộp được với bản bóc cũ:", str(e)[:200], ")")
    json.dump(data, open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    print(f"Đã lưu {out}")
    doImport(a.folder, data)


def chapterOf(name):
    """CH02 / CH02_kichban / dan_y_CH02 → CH02 (rỗng nếu tên tệp không theo mẫu chương)."""
    m = re.search(r"(CH\d+)", name or "")
    return m.group(1) if m else ""


def ideaOf(base, idea=None):
    path = os.path.join(base, "research", "idea.md")
    if idea:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        open(path, "w", encoding="utf-8").write(idea.strip() + "\n")
    return open(path, encoding="utf-8").read().strip() if os.path.exists(path) else ""


def cmdAiResearch(a):
    """AI tự tìm kiếm web (Gemini Google Search / Claude web search) để chọn chủ đề, thay cho bước vidIQ."""
    base = folderOf(a.folder)
    idea = ideaOf(base, getattr(a, "idea", None))
    ctx = channelContext(research=True)
    if not idea and not ctx:
        sys.exit("Chưa có ý tưởng phim và chưa có thông tin kênh. Nhập ý tưởng, hoặc điền mục YouTube trong 🧰 Công cụ.")
    today = datetime.date.today().isoformat()
    user = "\n\n".join(x for x in [f"Hôm nay là {today}.", ctx, f"## Ý TƯỞNG CỦA NGƯỜI DÙNG\n{idea}" if idea else ""] if x)
    mcp = llm.mcpServers()
    if mcp and os.environ.get("ANTHROPIC_API_KEY"):
        if a.api != "claude":
            print("vidIQ chỉ chạy được qua Claude, nên bước nghiên cứu dùng Claude; các bước sau vẫn dùng", a.api)
        system = open(os.path.join(stageDir, "research.md"), encoding="utf-8").read()
        print("Claude đang nghiên cứu bằng vidIQ (kênh, đối thủ, từ khóa mới) + tìm web…")
        data = llm.extractJson(llm.call("claude", system, user, search=True, mcp=mcp))
        data["source"] = "vidiq"
    else:
        if mcp:
            print("Có khóa vidIQ nhưng chưa có khóa Claude, nên dùng tìm kiếm web thay vidIQ.")
        system = open(os.path.join(stageDir, "researchWeb.md"), encoding="utf-8").read()
        print(f"AI ({a.api}) đang tìm kiếm web để chọn chủ đề…")
        data = llm.extractJson(llm.call(a.api, system, user, search=True))
        data["source"] = "web-search"
    data.setdefault("date", today)
    if idea:
        data["idea"] = idea
    os.makedirs(os.path.join(base, "research"), exist_ok=True)
    out = os.path.join(base, "research", f"{data['source']}_{today}.json")
    json.dump(data, open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    r = core.importResearch(xlsxOf(a.folder), data)
    print(f"Đã nạp {r['keywords']} từ khóa, {r['titles']} tiêu đề. Chủ đề chọn: {r['topic']}")
    fillChannelConfig(data)
    return r


def fillChannelConfig(data):
    """Ô “Từ khóa hạt giống” trống: điền bằng từ khóa vidIQ vừa tìm được (5 từ điểm cao nhất), để lần sau nghiên cứu tiếp từ đó.
    Ô chỉ cập nhật khi đang trống; bạn sửa tay thì app giữ nguyên."""
    path = os.path.join(core.here, "config.json")
    try:
        cfg = json.load(open(path, encoding="utf-8"))
    except Exception:
        return
    kws = sorted((k for k in data.get("keywords") or [] if k.get("keyword")), key=lambda k: -(k.get("overall") or 0))
    changed = False
    if not (cfg.get("VIDIQ_SEED_KEYWORDS") or "").strip() and kws:
        cfg["VIDIQ_SEED_KEYWORDS"] = ", ".join(dict.fromkeys(k["keyword"] for k in kws[:5]))
        changed = True
    if changed:
        json.dump(cfg, open(path, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
        os.environ["VIDIQ_SEED_KEYWORDS"] = cfg["VIDIQ_SEED_KEYWORDS"]
        print("Đã tự điền ô Từ khóa hạt giống bằng kết quả vidIQ:", cfg["VIDIQ_SEED_KEYWORDS"])


def cmdResearch(a):
    data = llm.extractJson(open(a.json, encoding="utf-8").read())
    r = core.importResearch(xlsxOf(a.folder), data)
    print(f"Đã nạp {r['keywords']} từ khóa, {r['titles']} tiêu đề vào tab KEYWORD. Chủ đề chọn: {r['topic']}")
    print(f"Bước tiếp: python film.py prompt outline {a.folder} {r['brief']}  (hoặc: ai outline ... --api claude)")


def fillAnchors(a, base, kb):
    """Asset tạo từ dàn ý chưa có anchor (mô tả cố định): viết bù một lần cho tất cả, dựa trên toàn bộ dàn ý."""
    film = core.loadFilm(xlsxOf(a.folder))
    used = {sc.get("location") for sc in film["scenes"]} | {s.get(k) for s in film["shots"] for k in ("char1", "char2")}
    missing = [t for t, x in film["assets"].items() if not x.get("anchor")]
    missing += sorted(t for t in used if t and t not in film["assets"] and t != "NARRATOR")
    if not missing:
        return
    print(f"== Viết anchor cho {len(missing)} asset còn thiếu: {', '.join(missing[:12])}{'…' if len(missing) > 12 else ''}")
    src = os.path.join(kb, "_tat_ca_dan_y.md")
    parts = [open(os.path.join(kb, f), encoding="utf-8").read() for f in sorted(os.listdir(kb)) if f.startswith("dan_y_")]
    extra = [t for t in missing if t not in film["assets"]]
    if extra:
        parts.append("## TAG ĐANG ĐƯỢC CẢNH/SHOT DÙNG NHƯNG CHƯA CÓ TRONG SHEET (phải tạo)\n" + "\n".join(f"- {t}" for t in extra))
    open(src, "w", encoding="utf-8").write("\n\n".join(parts))
    cmdAi(argparse.Namespace(stage="assets", folder=a.folder, file=src, api=a.api))


def step(n, total, text):
    print(f"\n[BƯỚC {n}/{total}] {text}", flush=True)


def cmdAuto(a):
    base = folderOf(a.folder)
    B = agents.Board(base)
    try:
        runTeam(a, B)
    except review.Blocked:
        B.set("director", status="chờ bạn")
        raise
    except BaseException as e:
        B.set(B.current, status="lỗi")
        B.say("director", f"Dừng vì lỗi ở {agents.META[B.current]['name']}: {str(e)[:200] or type(e).__name__}")
        raise
    finally:
        llm.onUsage = None


def readText(path, limit=60000):
    return open(path, encoding="utf-8").read()[:limit] if os.path.exists(path) else ""


def shotsText(film, cid):
    byId = {sc["id"]: sc for sc in film["scenes"]}
    scenes = {sc["id"] for sc in film["scenes"] if sc.get("chapter") == cid}
    rows = [s for s in film["shots"] if s["scene"] in scenes] or [s for s in film["shots"] if s["scene"].startswith(cid)]
    head = ("CỘT: shot | thời lượng | cỡ/góc/chuyển động | nhân vật (char1 char2, tối đa 2) | action | thoại\n"
            "BỐI CẢNH của mỗi cảnh nằm ở dòng '== cảnh' (cột location), pipeline tự ghép vào prompt mọi shot; KHÔNG cần tag bối cảnh trong shot.\n")
    out, last = [], None
    for s in rows:
        if s["scene"] != last:
            sc = byId.get(s["scene"], {})
            out.append(f"== cảnh {s['scene']} | location={sc.get('location') or '(trống)'} | {sc.get('timeOfDay') or ''} | {sc.get('summary') or ''}")
            last = s["scene"]
        out.append(shotLine(s))
    return head + "\n".join(out)


def shotLine(s):
    return "\n".join(f"{s['id']} | {s['end'] - s['start']:g}s | {s.get('size')}/{s.get('angle')}/{s.get('move')} | "
                     f"{s.get('char1') or ''} {s.get('char2') or ''} | {s.get('action')} | {s.get('line') or ''}" for s in [s])


def videoMode():
    d = "all" if os.environ.get("VIDEO_ENGINE", "flow") in ("flow", "") else "ch1"
    return (os.environ.get("VIDEO_MODE") or d).strip()


def preflight():
    """Kiểm tra MỘT LẦN mọi thứ cần cho cả lượt chạy (khóa, đăng nhập, giọng...) trước khi tiêu credit; trả danh sách việc bạn cần làm."""
    e = lambda k: (os.environ.get(k) or "").strip()
    probs = []
    if not e("ANTHROPIC_API_KEY") and not e("GEMINI_API_KEY"):
        probs.append("Chưa có khóa Claude hoặc Gemini để viết và chấm.")
    if e("REVIEW_AI") != "off":
        if not e("GEMINI_API_KEY") and (e("REVIEW_ENGINE") or "gemini").lower() == "gemini":
            probs.append("Chưa có khóa Gemini: Phòng Duyệt cần nó để xem ảnh và clip (hoặc đặt “Phòng Duyệt chấm bằng” = claude).")
        else:
            try:
                urllib.request.urlopen(urllib.request.Request("https://generativelanguage.googleapis.com/v1beta/models?pageSize=1",
                                                              headers={"x-goog-api-key": e("GEMINI_API_KEY")}), timeout=30)
            except urllib.error.HTTPError as x:
                if x.code in (400, 401, 403):
                    probs.append("Khóa Gemini không hợp lệ hoặc bị khóa (⚙ Cài đặt › Gemini).")
            except Exception:
                pass
    keys = {k: e(k) for k in ("ANTHROPIC_API_KEY", "GEMINI_API_KEY", "ELEVENLABS_API_KEY", "VIDIQ_API_KEY") if e(k)}
    names = {"ANTHROPIC_API_KEY": "Claude", "GEMINI_API_KEY": "Gemini", "ELEVENLABS_API_KEY": "ElevenLabs", "VIDIQ_API_KEY": "vidIQ"}
    seen = {}
    for k, v in keys.items():
        if v in seen:
            probs.append(f"Ô khóa {names[k]} và ô khóa {names[seen[v]]} đang giống hệt nhau (dán nhầm). Dán lại đúng khóa vào ô {names[k]} trong ⚙ Cài đặt.")
        seen.setdefault(v, k)
    ck = e("ANTHROPIC_API_KEY")
    if ck and not ck.startswith("sk-ant-"):
        probs.append("Ô khóa Claude không phải khóa Claude (khóa Claude bắt đầu bằng sk-ant-). Tạo ở console.anthropic.com › API Keys.")
    elif ck:
        try:  # đếm token: không tốn tiền, nhưng báo được khóa sai
            urllib.request.urlopen(urllib.request.Request(
                "https://api.anthropic.com/v1/messages/count_tokens",
                data=json.dumps({"model": "claude-haiku-5-5", "messages": [{"role": "user", "content": "ok"}]}).encode(),
                headers={"x-api-key": ck, "anthropic-version": "2023-06-01", "content-type": "application/json"}), timeout=30)
        except urllib.error.HTTPError as x:
            if x.code in (401, 403):
                probs.append("Khóa Claude không hợp lệ hoặc bị khóa (⚙ Cài đặt › Claude).")
        except Exception:
            pass
    if (e("VIDEO_ENGINE") or "flow") == "flow" and videoMode() not in ("off", "", "tat"):
        if not flow.gflowCmd():
            probs.append("Máy chưa có gflow-cli để điều khiển Google Flow.")
        elif not flow.hasProfile():
            probs.append("Chưa đăng nhập tài khoản Flow nào (nút 🔑 ở thẻ 5).")
    el = sound.elevenStatus()
    if el:
        probs.append(el)
    handle = e("YOUTUBE_HANDLE").lstrip("@").lower()
    comps = [c.strip().lstrip("@").lower() for c in re.split(r"[,\n]", e("VIDIQ_COMPETITORS")) if c.strip()]
    if handle and handle in comps:  # chỉ nhắc, không chặn: bước nghiên cứu đã xong thì ô này không ảnh hưởng phim đang làm
        print(f"CHÚ Ý: Ô “Kênh đối thủ” đang có chính kênh của bạn (@{handle}); thay bằng 2–3 kênh đối thủ thật (⚙ Cài đặt › vidIQ).")
    return probs


def runTeam(a, B):
    """Giám đốc điều phối 8 phòng ban. Sau MỖI bước, Phòng Duyệt chấm: ĐẠT thì sang phòng kế,
    CHƯA ĐẠT thì trả về phòng đó kèm góp ý (tối đa agents.MAX_REDO lần), vẫn chưa đạt thì dừng hỏi bạn.
    Bước nào đã có kết quả và đã ĐẠT thì bỏ qua, nên bấm ▶ Chạy hết lại là làm tiếp từ chỗ dừng."""
    base = folderOf(a.folder)
    xlsx = xlsxOf(a.folder)
    kb = os.path.join(base, "kichBan")
    out = os.path.join(base, "output")
    brief = os.path.join(base, "research", "brief.md")
    B.start()
    llm.onUsage = agents.usageHook(B)
    G = review.Gate(base, B, a.api)
    flow.useProject(out, os.path.basename(os.path.normpath(base)))
    G.clearBlock()
    ns = lambda **kw: argparse.Namespace(folder=a.folder, api=a.api, **kw)
    loadF = lambda: core.loadFilm(xlsx)
    T = 8
    B.set("director", status="đang làm", task="Điều phối 8 phòng, mỗi bước qua Phòng Duyệt")
    if not G.passed("setup:preflight"):
        probs = preflight()
        if probs:
            G.block("director", "setup:preflight", "Kiểm tra trước khi chạy", probs, kind="setup",
                    action="Sửa các mục trên trong ⚙ Cài đặt rồi bấm ▶ Chạy hết. Muốn chạy luôn các bước không cần chúng thì bấm “Cho qua” "
                           "(app sẽ dừng lại đúng bước cần mục đó).")

    # 1. Nghiên cứu
    step(1, T, "Phòng Nghiên cứu: kênh, đối thủ, từ khóa, chủ đề")
    if getattr(a, "idea", None):
        G.forget("research")
    G.step("research", "research", "research", "Nghiên cứu kênh, đối thủ, từ khóa, chọn chủ đề",
           make=lambda fb: cmdAiResearch(a) if not fb else cmdAiResearch(argparse.Namespace(**{**vars(a), "idea": (ideaOf(base) + "\n\nGÓP Ý PHÒNG DUYỆT: " + "; ".join(fb)).strip()})),
           exists=lambda: os.path.exists(brief) and not getattr(a, "idea", None),
           rules=lambda: agents.qaResearch(base), material=lambda: readText(brief))
    a.idea = None
    B.set("research", status="xong")

    # 2. Biên kịch: dàn ý rồi từng chương
    step(2, T, "Phòng Biên kịch: dàn ý và kịch bản từng chương")
    hasOutline = lambda: any(f.startswith("dan_y_") for f in os.listdir(kb))
    allOutlines = lambda: "\n\n".join(readText(os.path.join(kb, f), 20000) for f in sorted(os.listdir(kb)) if f.startswith("dan_y_"))
    G.step("writer", "outline", "outline", "Dàn ý cả phim, chia chương",
           make=lambda fb: cmdAi(ns(stage="outline", file=brief, feedback=fb)), exists=hasOutline,
           rules=lambda: [] if hasOutline() else ["Không tạo được dàn ý chương nào."], material=allOutlines)
    if getattr(a, "pause", "") == "outline" and not G.passed("approved:outline-read"):
        G.block("writer", "approved:outline-read", "Bạn đọc dàn ý", ["Bạn chọn dừng sau dàn ý để tự đọc."], kind="pause",
                action="Đọc dàn ý trong kichBan/dan_y_*.md (sửa nếu cần), rồi bấm “Cho qua” và ▶ Chạy hết.")
    outlines = sorted(f for f in os.listdir(kb) if f.startswith("dan_y_"))
    scriptPaths = [os.path.join(kb, f[6:]) for f in outlines]
    remade = set()  # chương vừa viết lại / bóc lại: phải làm lại micro-shot và chấm lại clip của chương đó

    def stale(stem):
        """Kịch bản chương đổi: cất bản bóc shot cũ vào aiOutput/_cu/ để Phòng Đạo diễn hình ảnh làm lại."""
        old = os.path.join(base, "aiOutput", f"{stem}_breakdown.json")
        if os.path.exists(old):
            os.makedirs(os.path.join(base, "aiOutput", "_cu"), exist_ok=True)
            os.replace(old, os.path.join(base, "aiOutput", "_cu", f"{stem}_breakdown_{time.strftime('%Y%m%d_%H%M%S')}.json"))
        G.forget(f"shots:{stem}")
        remade.add(stem)

    def scriptStep(n, f):
        path = os.path.join(kb, f[6:])
        B.set("writer", done=n - 1, total=len(outlines))
        G.step("writer", "script", f"script:{f[6:-3]}", f"Kịch bản {f[6:-3]}",
               make=lambda fb, f=f: (cmdAi(ns(stage="script", file=os.path.join(kb, f), feedback=fb)), stale(f[6:-3])),
               exists=lambda path=path: os.path.exists(path),
               rules=lambda path=path: agents.qaScript(path, scriptPaths, loadF()),
               material=lambda path=path, f=f: f"### DÀN Ý CHƯƠNG\n{readText(os.path.join(kb, f), 15000)}\n\n### KỊCH BẢN\n{readText(path, 80000)}")

    listFiles = lambda: sorted(f for f in os.listdir(kb) if f.endswith(".md") and not f.startswith(("_", "dan_y_")))
    files = listFiles()

    def makeArt(fb):
        if fb:
            src = os.path.join(kb, "_tat_ca_dan_y.md")
            open(src, "w", encoding="utf-8").write(allOutlines())
            return cmdAi(ns(stage="assets", file=src, feedback=fb))
        for n, f in enumerate(files, 1):
            B.set("art", done=n - 1, total=len(files))
            if not os.path.exists(os.path.join(base, "aiOutput", f"{os.path.splitext(f)[0]}_assets.json")) or a.redo:
                cmdAi(ns(stage="assets", file=os.path.join(kb, f)))
        fillAnchors(a, base, kb)
    artDone = lambda: all(os.path.exists(os.path.join(base, "aiOutput", f"{os.path.splitext(f)[0]}_assets.json")) for f in files)

    def artGate():
        nonlocal files
        files = listFiles()
        if not files:
            sys.exit("Chưa có kịch bản trong kichBan/ (file bắt đầu bằng _ bị bỏ qua).")
        step(3, T, "Phòng Mỹ thuật: Asset Bible (nhân vật, bối cảnh, đạo cụ)")
        G.step("art", "assets", "assets", "Khóa ngoại hình nhân vật, bối cảnh, đạo cụ", make=makeArt, exists=artDone,
               rules=lambda: agents.qaAssets(loadF()),
               material=lambda: "\n".join(f"- {t} ({x.get('type')}): {x.get('anchor')}" for t, x in loadF()["assets"].items()))
        B.set("art", status="xong", done=len(files), total=len(files))

    engine = os.environ.get("VIDEO_ENGINE", "flow") or "flow"
    useFlow = engine == "flow" and videoMode() not in ("off", "", "tat")

    def needGflow():
        if not flow.gflowCmd():
            G.block("camera", "setup:gflow", "Cài công cụ điều khiển Flow", ["Máy chưa có gflow-cli."], kind="setup",
                    action="Cài gflow-cli (xem 🧰 Công cụ › Google Flow), đăng nhập tài khoản Flow, rồi bấm ▶ Chạy hết.")
        if not flow.hasProfile():
            G.block("camera", "setup:flowlogin", "Đăng nhập tài khoản Flow", ["Máy chưa đăng nhập tài khoản Flow nào."], kind="login",
                    action="Bấm 🔑 Đăng nhập tài khoản Flow (thẻ 5), đặt tên hồ sơ (vd acc1) và tự đăng nhập Google, rồi bấm ▶ Chạy hết.")

    def flowWorkers():
        """Số thợ cho việc vẽ/quay: mỗi hồ sơ Flow 1 thợ + 1 thợ để Phòng Duyệt chấm bản trước trong lúc Flow làm bản sau.
        FLOW_WORKERS trong ⚙ Cài đặt: số cụ thể, hoặc auto (mặc định); 1 = làm lần lượt như cũ."""
        v = os.environ.get("FLOW_WORKERS", "auto").strip().lower()
        if v.isdigit():
            return max(1, int(v))
        n = flow.pool().size() + 1
        return max(1, min(n, int(os.environ.get("REVIEW_WORKERS", "4") or 4) + 1))

    def makeAllThenReview(items, do, have, dept, what):
        """Ảnh: VẼ HẾT trước (Flow làm liền một mạch), rồi Phòng Duyệt chấm một lượt nhiều bản cùng lúc; bản chưa đạt mới vẽ lại.
        Hết lượt/credit Flow giữa chừng thì vẫn chấm những ảnh đã có, rồi mới dừng chờ (lượt ảnh hồi theo ngày).
        IMAGE_BATCH=off: làm như cũ (vẽ xong ảnh nào chấm ảnh đó)."""
        if os.environ.get("IMAGE_BATCH", "on").strip().lower() == "off":
            G.parallel(items, do, flowWorkers())
            return
        B.say(dept, f"Lượt 1: vẽ hết {what} còn thiếu, chưa chấm")
        held = None
        bp = os.path.join(base, "review", "blocked.json")

        def gen1(it):
            try:
                do(it, True)
            except review.Blocked:
                info = json.load(open(bp, encoding="utf-8")) if os.path.exists(bp) else {}
                if info.get("kind") in ("credit", "login") or info.get("item") == "setup:gflow":
                    raise
                if os.path.exists(bp):
                    os.remove(bp)  # một ảnh lỗi riêng lẻ: bỏ qua, vẽ lại ở lượt cuối
                print(f"   (bỏ qua tạm 1 {what} lỗi, sẽ vẽ lại sau: {'; '.join(info.get('issues') or [])[:200]})", flush=True)
        try:
            G.parallel(items, gen1, flowWorkers())
        except review.Blocked as e:
            info = json.load(open(bp, encoding="utf-8")) if os.path.exists(bp) else {}
            if info.get("kind") not in ("credit", "login"):
                raise
            held = (e, info)  # hết lượt: chấm phần đã vẽ trước, rồi mới dừng
            os.remove(bp)
            B.say(dept, f"Flow hết lượt giữa chừng: chấm trước các {what} đã vẽ")
        ready = [it for it in items if have(it)]
        B.say("review", f"Lượt 2: chấm một lượt {len(ready)} {what}")
        G.parallel(ready, do, max(1, int(os.environ.get("REVIEW_WORKERS", "4") or 4)))
        if held:
            json.dump(held[1], open(os.path.join(base, "review", "blocked.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
            raise held[0]
        G.parallel([it for it in items if not have(it)], do, flowWorkers())  # ảnh vẽ hỏng ở lượt 1 (nếu có)

    def guarded(dept, item, title, fn):
        """Gọi Flow; hết credit/lượt hoặc hết phiên đăng nhập thì DỪNG và báo bạn đổi tài khoản."""
        try:
            return fn()
        except flow.OutOfCredit as e:
            G.block(dept, item, title, [f"Hết credit/lượt Flow ({e})."], kind="credit",
                    action="HẾT LƯỢT FLOW: đăng nhập tài khoản khác trong 🧰 Công cụ › Google Flow (hoặc chờ sang ngày mai với lượt ảnh), rồi bấm ▶ Chạy hết để làm tiếp.")
        except flow.NeedLogin as e:
            G.block(dept, item, title, [str(e)], kind="login", action="Đăng nhập lại Flow trong 🧰 Công cụ › Google Flow, rồi bấm ▶ Chạy hết.")
        except flow.FlowBlocked as e:
            G.block(dept, item, title, [str(e)], kind="setup", action=str(e))
        except FileNotFoundError as e:
            G.block(dept, "setup:gflow", "Cài công cụ điều khiển Flow", [str(e)], kind="setup", action=str(e))


    # 4. Đạo diễn hình ảnh: micro-shot từng chương, rồi xuất prompt
    def fixUpstreamShots(stem, up):
        """Lỗi thuộc bước trước khi chấm micro-shot: [MỸ THUẬT] (thêm/đổi asset) → Mỹ thuật; còn lại (thoại, truyện) → Biên kịch."""
        artIss = [x for x in up if re.search(r"MỸ THUẬT|ASSET|asset|tag ", x)]
        rest = [x for x in up if x not in artIss]
        if artIss:
            B.set("art", status="đang làm", task=f"Bổ sung asset theo Phòng Duyệt ({stem})")
            B.say("art", "Bổ sung/sửa asset: " + " | ".join(artIss[:3]))
            src = os.path.join(kb, f"{stem}.md")
            cmdAi(ns(stage="assets", file=src, feedback=["Chỉ THÊM asset còn thiếu hoặc sửa đúng asset bị nêu (giữ nguyên tag cũ đang được dùng, "
                                                         "không đổi tên tag đã có; tag mới thì đặt tên sạch, không chứa mã góc máy), mỗi asset có anchor đầy đủ: " + x
                                                         for x in artIss]))
            B.set("art", status="xong", task="")
        if rest:
            fixScript(stem, rest)

    def fixScript(stem, up):
        """Phòng Duyệt thấy lỗi nằm trong KỊCH BẢN (vd câu thoại) khi chấm micro-shot: Biên kịch sửa đúng chỗ đó
        (sửa trên bản cũ, giữ phần khác), không làm mất bản bóc shot của các cảnh khác."""
        src = os.path.join(kb, f"dan_y_{stem}.md")
        if not os.path.exists(src):
            return B.say("writer", f"Không thấy dàn ý {stem} để sửa kịch bản, bỏ qua: " + " | ".join(up[:2]))
        B.set("writer", status="đang làm", task=f"Sửa kịch bản {stem} theo Phòng Duyệt")
        B.say("writer", f"Sửa kịch bản {stem}: " + " | ".join(up[:3]))
        cmdAi(ns(stage="script", file=src, feedback=["CHỈ sửa đúng các chỗ sau, mọi câu khác giữ NGUYÊN VĂN: " + x for x in up]))
        B.set("writer", status="xong", task="")

    def shotsStep(n, f, total):
        B.set("dop", done=n - 1, total=total)
        stem, path = os.path.splitext(f)[0], os.path.join(kb, f)

        def rules(path=path):
            film = loadF()
            return agents.qaBreakdown(path, film, core.checkRules(film, core.loadLibrary())[0])
        G.step("dop", "shots", f"shots:{stem}", f"Micro-shot {stem}",
               make=lambda fb, path=path, stem=stem: (cmdAi(ns(stage="breakdown", file=path, feedback=fb)), remade.add(stem)),
               exists=lambda stem=stem: os.path.exists(os.path.join(base, "aiOutput", f"{stem}_breakdown.json")) and not a.redo,
               rules=rules, material=lambda stem=stem: shotsText(loadF(), stem),
               fixUpstream=lambda up, stem=stem: fixUpstreamShots(stem, up))

    def buildNow():
        B.say("dop", "Xuất prompt Flow, CSV Canva, danh sách thoại")
        cmdBuild(argparse.Namespace(folder=a.folder, out=None))
        if remade:
            # clip cũ của chương vừa đổi phải được Phòng Duyệt xem lại theo prompt mới (không đạt thì quay lại)
            for c in json.load(open(os.path.join(out, "clips.json"), encoding="utf-8")):
                if c.get("chapter") in remade or any(c["scene"].startswith(s) for s in remade):
                    G.forget(f"clip:{c['id']}")
                    G.forget(f"scene:{c['scene']}")
        remade.clear()

    def flowWork(chs=None):
        """Vẽ ảnh tham chiếu, ảnh khung, quay clip. chs = các chương đã sẵn sàng (chế độ dây chuyền); None = cả phim."""
        inCh = lambda c: chs is None or (c.get("chapter") or chapterOf(c.get("scene"))) in chs
        # 4a. Phòng Mỹ thuật vẽ ảnh tham chiếu nhân vật chính, bối cảnh chính, đồ vật quan trọng (mỗi ảnh qua Phòng Duyệt).
        # Làm sau khi bóc shot để biết ai/cảnh nào xuất hiện nhiều.
        remadeRefs = set()
        if useFlow and os.environ.get("REF_IMAGES", "on").strip().lower() != "off":
            needGflow()
            filmNow = loadF()
            picks = art.pickRefs(filmNow)
        if chs is not None:  # chỉ vẽ ảnh tham chiếu cho nhân vật/bối cảnh/đồ vật mà các chương đã sẵn sàng dùng tới
            want = set().union(*[set(c.get("tags") or []) for c in flow.clipsFor(out, videoMode()) if inCh(c)])
            picks = [p for p in picks if p[0] in want]
            kindName = {"char": "nhân vật", "beast": "con vật", "loc": "bối cảnh", "prop": "đồ vật"}
            B.say("art", "Vẽ ảnh tham chiếu: " + ", ".join(f"{sum(k == x for _, k, _ in picks)} {kindName[x]}" for x in kindName))
            def doRef(it, genOnly=False):
                n, (tag, k, uses) = it
                B.set("art", done=n - 1, total=len(picks))
                dst, asset = art.refPath(out, tag), filmNow["assets"][tag]
                prompt = art.refPrompt(asset, k, filmNow["style"])

                def makeRef(fb, tag=tag, dst=dst, prompt=prompt, k=k):
                    prev = review.prevPath(dst)
                    edit = bool(fb) and os.path.exists(prev)  # sửa trên ảnh cũ: giữ phần đã đúng, chỉ chỉnh chỗ bị nêu
                    guarded("art", f"ref:{tag}", f"Ảnh tham chiếu {tag}",
                            lambda: flow.generateImage((("Edit the reference image: keep everything that is already right, change ONLY: " + "; ".join(fb)
                                                         + ". Target description: " + prompt) if edit else
                                                        prompt + (" Fix: " + "; ".join(fb) if fb else "")),
                                                       dst, [prev] if edit else (), aspect="1:1" if k == "prop" else "16:9"))
                    remadeRefs.add(tag)
                if genOnly:  # lượt 1: chỉ vẽ ảnh còn thiếu, chưa chấm
                    if not G.passed(f"ref:{tag}") and not (os.path.exists(dst) or flow.adopt("", dst)):
                        makeRef(None)
                    return
                G.step("art", "refImage", f"ref:{tag}", f"Ảnh tham chiếu {kindName[k]} {tag}", make=makeRef,
                       exists=lambda dst=dst: os.path.exists(dst) or flow.adopt("", dst), rules=lambda dst=dst: art.checkImage(dst),
                       image=lambda dst=dst, asset=asset: ([dst], f"{asset.get('name') or ''}: {asset.get('anchor')}"),
                       redo=lambda dst=dst: os.path.exists(dst) and os.remove(dst), keep=dst)
            makeAllThenReview(list(enumerate(picks, 1)), doRef, lambda it: os.path.exists(art.refPath(out, it[1][0])), "art", "ảnh tham chiếu")
            B.set("art", done=len(picks), total=len(picks))
        B.set("art", status="xong")
        # 4b. Ảnh khung đầu từng clip (mỗi micro-shot một khung, đúng góc máy và cỡ cảnh), vẽ dựa trên ảnh tham chiếu
        if useFlow and os.environ.get("FRAME_IMAGES", "on").strip().lower() != "off":
            needGflow()
            fclips = [c for c in flow.clipsFor(out, videoMode()) if inCh(c)]
            if os.environ.get("FRAME_IMAGES", "on").strip().lower() != "all":
                # chỉ vẽ khung cho shot có nhân vật/con vật (cần giữ đúng mặt); shot cảnh vật quay thẳng từ ảnh tham chiếu bối cảnh
                fa = loadF()["assets"]
                living = {t for t, x in fa.items() if art.kind(x) in ("char", "beast")}
                n0 = len(fclips)
                fclips = [c for c in fclips if living & set(c.get("tags") or [])]
                B.say("dop", f"{n0 - len(fclips)} clip không có nhân vật: quay thẳng từ ảnh tham chiếu bối cảnh, không cần ảnh khung")
            B.say("dop", f"Vẽ {len(fclips)} ảnh khung đầu clip")
            def doFrame(it, genOnly=False):
                n, c = it
                B.set("dop", done=n - 1, total=len(fclips))
                fp, vp = art.framePath(out, c["id"]), os.path.join(out, "video", c["id"] + ".mp4")
                if genOnly and os.path.exists(fp) and remadeRefs & set(c.get("tags") or []):
                    os.makedirs(os.path.join(out, "frames", "_cu"), exist_ok=True)
                    os.replace(fp, os.path.join(out, "frames", "_cu", f"{c['id']}_{time.strftime('%Y%m%d_%H%M%S')}.png"))
                    G.forget(f"frame:{c['id']}")

                def makeFrame(fb, c=c, fp=fp, vp=vp):
                    prev = review.prevPath(fp)
                    edit = bool(fb) and os.path.exists(prev)
                    guarded("dop", f"frame:{c['id']}", f"Ảnh khung {c['id']}",
                            lambda: flow.generateImage((("Edit the first image (the previous frame): keep composition and everything already right, "
                                                         "change ONLY: " + "; ".join(fb) + ". Other images are character/location references. Shot: ")
                                                        if edit else "") + (c.get("image") or c["prompt"]) + (" Fix: " + "; ".join(fb) if fb and not edit else ""),
                                                       fp, ([prev] if edit else []) + flow.anchorRefs(out, c)[:3]))
                    if os.path.exists(vp):  # khung đổi thì clip cũ không còn khớp: cất đi để quay lại
                        os.makedirs(os.path.join(out, "video", "_cu"), exist_ok=True)
                        os.replace(vp, os.path.join(out, "video", "_cu", f"{c['id']}_{time.strftime('%Y%m%d_%H%M%S')}.mp4"))
                        G.forget(f"clip:{c['id']}")
                if genOnly:  # lượt 1: chỉ vẽ ảnh còn thiếu, chưa chấm
                    if not G.passed(f"frame:{c['id']}") and not (os.path.exists(fp) or flow.adopt("", fp)):
                        makeFrame(None)
                    return
                G.step("dop", "frame", f"frame:{c['id']}", f"Ảnh khung {c['id']}", make=makeFrame,
                       exists=lambda fp=fp: os.path.exists(fp) or flow.adopt("", fp), rules=lambda fp=fp: art.checkImage(fp),
                       image=lambda fp=fp, c=c: ([fp] + flow.anchorRefs(out, c)[:3], c.get("image") or c["prompt"]),
                       redo=lambda fp=fp: os.path.exists(fp) and os.remove(fp), keep=fp)
            makeAllThenReview(list(enumerate(fclips, 1)), doFrame, lambda it: os.path.exists(art.framePath(out, it[1]["id"])), "dop", "ảnh khung")
        B.set("dop", status="xong", done=len(files), total=len(files))

        # 5. Quay phim AI (Google Flow)
        step(5, T, "Phòng Quay phim AI: tạo clip bằng Google Flow")
        mode = videoMode()
        if mode in ("off", "", "tat"):
            B.say("camera", "Bỏ qua (tắt tạo video trong 🧰 Công cụ).")
        else:
            if engine == "flow":
                needGflow()
            clips = [c for c in flow.clipsFor(out, mode) if inCh(c)]
            B.say("camera", f"{len(clips)} clip ({'cả phim' if mode == 'all' else 'chương đầu'}) bằng {engine}")
            todo = [c for c in clips if not os.path.exists(os.path.join(out, "video", c["id"] + ".mp4"))]
            probe = None
            if engine == "flow" and len(todo) > 3 and not G.passed("approved:clipcost"):
                probe = (todo[0]["id"], flow.credits(), len(todo))  # quay thử 1 clip để đo đúng credit mỗi clip trước khi quay hàng loạt
            def doClip(it):
                n, c = it
                B.set("camera", done=n - 1, total=len(clips))
                dst = os.path.join(out, "video", c["id"] + ".mp4")

                def make(fb, c=c):
                    usd = guarded("camera", f"clip:{c['id']}", f"Clip {c['id']}",
                                  lambda: flow.makeClip(out, dict(c, prompt=c["prompt"] + ("\nAvoid: " + "; ".join(fb) if fb else ""))))
                    if usd:
                        B.cost(usd, "camera")
                G.step("camera", "clip", f"clip:{c['id']}", f"Clip {c['id']} ({c['seconds']:g}s)", make=make,
                       exists=lambda dst=dst: os.path.exists(dst),
                       rules=lambda dst=dst, c=c: flow.checkClip(dst, c),
                       video=lambda dst=dst, c=c: (dst, c["prompt"]),
                       redo=lambda dst=dst: os.path.exists(dst) and os.remove(dst), keep=dst)
                if probe and c["id"] == probe[0]:
                    probeCheck(c)
            def probeCheck(c):
                after = flow.credits()
                if probe[1] is not None and after is not None:
                    per = max(0, probe[1] - after)
                    need = per * (probe[2] - 1)
                    msg = [f"Clip thử {c['id']} tốn {per:g} credit (kể cả lần quay lại nếu có).",
                           f"Còn {probe[2] - 1} clip: dự kiến khoảng {need:,.0f} credit; tài khoản đang còn {after:,.0f} credit."]
                else:
                    msg = [f"Đã quay thử clip {c['id']} nhưng không đọc được số credit để ước tính.", f"Còn {probe[2] - 1} clip cần quay."]
                G.block("camera", "approved:clipcost", "Duyệt chi phí quay clip", msg, kind="pause",
                        action="Xem clip thử trong output/video/. Đồng ý chi phí thì bấm “Cho qua” rồi ▶ Chạy hết để quay hết; "
                               "muốn rẻ hơn thì đổi Model/độ phân giải trong ⚙ Cài đặt › Google Flow trước.")

            def genClip(c, fb=None):
                """Quay 1 clip nếu chưa có (chưa chấm)."""
                if os.path.exists(os.path.join(out, "video", c["id"] + ".mp4")):
                    return
                usd = guarded("camera", f"clip:{c['id']}", f"Clip {c['id']}",
                              lambda: flow.makeClip(out, dict(c, prompt=c["prompt"] + ("\nAvoid: " + "; ".join(fb) if fb else ""))))
                if usd:
                    B.cost(usd, "camera")

            def doScene(it, total):
                """Quay hết các clip của 1 cảnh, rồi Phòng Duyệt chấm cả cảnh 1 lần (từng clip + liền mạch giữa các clip).
                Clip bị nêu lỗi thì quay lại đúng clip đó (tối đa số lần sửa của clip); hết lượt thì nhận, ghi vào danh sách xem lại."""
                n, (sid, cl) = it
                vp = lambda c: os.path.join(out, "video", c["id"] + ".mp4")
                item, title = f"scene:{sid}", f"Cảnh {sid} ({len(cl)} clip)"
                B.set("camera", done=n - 1, total=total)
                if G.passed(item) and all(os.path.exists(vp(c)) for c in cl):
                    return
                B.set("camera", status="đang làm", task=title)
                for c in cl:
                    genClip(c)
                maxRedo = review.maxRedoFor("clip")
                for attempt in range(maxRedo + 1):
                    issues, bad, scores = [], set(), []
                    for k in range(0, len(cl), 12):  # cảnh dài: chấm từng 12 clip
                        part = cl[k:k + 12]
                        res = G.judge("clip", item, title, dept="camera",
                                      rules=lambda part=part: [f"[{c['id']}] {x}" for c in part for x in flow.checkClip(vp(c), c)],
                                      scene=[(vp(c), c["prompt"], c["id"]) for c in part])
                        issues += res.get("issues") or []
                        bad |= set(res.get("bad") or []) | {c["id"] for c in part for x in res.get("issues") or [] if c["id"] in x}
                        if res.get("score") is not None:
                            scores.append(float(res["score"]))
                    score = min(scores) if scores else None
                    if not issues:
                        G.record(item, {"pass": True, "score": score, "issues": [], "good": []})
                        return
                    if not bad or attempt == maxRedo:
                        G.record(item, {"pass": True, "accepted": True, "score": score, "issues": issues, "good": []})
                        G.needsLook(item, title, score, issues)
                        B.say("review", f"NHẬN cảnh {sid} sau {attempt} lần quay lại, ghi vào danh sách để bạn xem lại.")
                        return
                    B.data["camera"]["redo"] += 1
                    B.say("director", f"Cảnh {sid}: quay lại {len(bad)} clip theo góp ý Phòng Duyệt")
                    for c in cl:
                        if c["id"] in bad:
                            os.makedirs(os.path.join(out, "video", "_cu"), exist_ok=True)
                            if os.path.exists(vp(c)):
                                os.replace(vp(c), os.path.join(out, "video", "_cu", f"{c['id']}_{time.strftime('%Y%m%d_%H%M%S')}.mp4"))
                            genClip(c, [x for x in issues if c["id"] in x])

            items = list(enumerate(clips, 1))
            byClip = os.environ.get("CLIP_REVIEW", "scene").strip().lower() == "clip"  # clip = chấm từng clip như cũ
            if probe:  # clip thử chạy một mình trước để đo đúng credit
                first = [x for x in items if x[1]["id"] == probe[0]]
                items = [x for x in items if x[1]["id"] != probe[0]]
                for x in first:
                    if byClip:
                        doClip(x)
                    else:
                        genClip(x[1])
                        probeCheck(x[1])
                if not byClip:
                    items = first + items
            if byClip:
                G.parallel(items, doClip, flowWorkers())
            else:
                byScene = {}
                for _, c in items:
                    byScene.setdefault(c["scene"], []).append(c)
                B.say("camera", f"Quay theo cảnh: {len(byScene)} cảnh, quay xong cả cảnh rồi Phòng Duyệt chấm cảnh đó 1 lần")
                G.parallel(list(enumerate(byScene.items(), 1)), lambda it: doScene(it, len(byScene)), flowWorkers())
            B.set("camera", done=len(clips), total=len(clips))
        B.set("camera", status="xong")

    pipe = os.environ.get("PIPELINE", "off").strip().lower() == "on"
    textW = max(1, int(os.environ.get("TEXT_WORKERS", "4") or 4))
    reviewW = max(1, int(os.environ.get("REVIEW_WORKERS", "4") or 4))

    def makeAllThenReviewText(items, fn, what, dept):
        """Phòng chữ: lượt 1 làm HẾT các phần còn thiếu (nhiều chương cùng lúc), lượt 2 Phòng Duyệt chấm cả loạt, phần chưa đạt mới sửa."""
        def gen(x):
            G.genOnly = True
            try:
                fn(x)
            finally:
                G.genOnly = False
        B.say(dept, f"Lượt 1: làm hết {what}, chưa duyệt")
        G.parallel(items, gen, textW)
        B.say("review", f"Lượt 2: chấm một lượt {len(items)} {what}")
        G.parallel(items, fn, reviewW)

    if not pipe:
        makeAllThenReviewText(list(enumerate(outlines, 1)), lambda x: scriptStep(*x), "kịch bản chương", "writer")
        B.set("writer", status="xong", done=len(outlines), total=len(outlines))
        files = listFiles()
        need = [f for f in files if not os.path.exists(os.path.join(base, "aiOutput", f"{os.path.splitext(f)[0]}_assets.json"))]
        if need:  # Asset Bible từng chương làm cùng lúc, rồi viết bù mô tả còn thiếu, rồi Phòng Duyệt chấm cả bộ 1 lần
            B.set("art", status="đang làm", task=f"Asset Bible {len(need)} chương")
            G.parallel(need, lambda f: cmdAi(ns(stage="assets", file=os.path.join(kb, f))), textW)
            fillAnchors(a, base, kb)
        artGate()
        step(4, T, "Phòng Đạo diễn hình ảnh: micro-shot và prompt")
        makeAllThenReviewText(list(enumerate(files, 1)), lambda x: shotsStep(x[0], x[1], len(files)), "chương micro-shot", "dop")
        buildNow()
        flowWork()
    else:
        # Dây chuyền: phòng chữ (Biên kịch → Mỹ thuật → Đạo diễn hình ảnh) chạy nền từng chương; chương nào bóc shot xong
        # là phòng hình (ảnh tham chiếu → ảnh khung → quay clip) làm ngay, không chờ cả phim. Flow không phải ngồi chờ.
        order = [chapterOf(f) or f for f in outlines]
        ready = {ch: threading.Event() for ch in order}
        st = dict(err=None, stop=False)
        okChs = set()

        def textLine():
            try:
                for n, f in enumerate(outlines, 1):
                    if st["stop"]:
                        return
                    scriptStep(n, f)
                    sf = f[6:]
                    if not os.path.exists(os.path.join(base, "aiOutput", f"{os.path.splitext(sf)[0]}_assets.json")) and not st["stop"]:
                        B.set("art", status="đang làm", task=f"Asset Bible {order[n - 1]}")
                        cmdAi(ns(stage="assets", file=os.path.join(kb, sf)))
                    if st["stop"]:
                        return
                    shotsStep(n, sf, len(outlines))
                    fillAnchors(a, base, kb)  # asset shot mới dùng mà chưa có mô tả cố định: viết bù trước khi vẽ ảnh tham chiếu
                    B.say("director", f"{order[n - 1]} đã bóc shot xong: chuyển sang vẽ và quay")
                    okChs.add(order[n - 1])
                    ready[order[n - 1]].set()
                B.set("writer", status="xong", done=len(outlines), total=len(outlines))
                artGate()
            except BaseException as e:
                st["err"] = e
            finally:
                for ev in ready.values():
                    ev.set()

        step(4, T, "Dây chuyền: phòng chữ làm chương sau trong lúc phòng hình vẽ, quay chương trước")
        th = threading.Thread(target=textLine, daemon=True, name="phongChu")
        th.start()
        try:
            for ch in order:
                while not ready[ch].wait(10):
                    pass
                if ch not in okChs:  # phòng chữ dừng (bị chặn) trước chương này
                    break
                buildNow()
                flowWork({ch})
        except BaseException:
            st["stop"] = True
            th.join(900)
            raise
        th.join()
        if st["err"] is not None:
            raise st["err"]
        buildNow()
        flowWork()  # vét lại cả phim: ảnh/clip còn thiếu sau khi Mỹ thuật duyệt Asset Bible toàn phim
        B.set("dop", status="xong", done=len(files), total=len(files))


    def finishing():
        """Âm thanh → Dựng → Phát hành."""
        mode = videoMode()
        # 6. Âm thanh: học đối thủ → kế hoạch nhạc → nhạc nền → giọng đọc
        step(6, T, "Phòng Âm thanh: nhạc nền và giọng đọc")
        eleven = sound.elevenStatus()
        noEleven = bool(eleven) and G.passed("setup:elevenlabs")  # bạn đã “Cho qua”: làm tiếp không có nhạc và giọng
        if eleven and not noEleven:
            G.block("sound", "setup:elevenlabs", "Khóa ElevenLabs", [eleven], kind="setup",
                    action=eleven + " Rồi bấm ▶ Chạy hết. Nếu muốn dựng trước không có nhạc và giọng, bấm “Cho qua”.")
        G.step("sound", "editStyle", "editStyle", "Học cách đối thủ chọn nhạc và edit",
               make=lambda fb: sound.learnStyle(base, a.api, fb), exists=lambda: os.path.exists(sound.stylePath(base)),
               rules=lambda: sound.checkStyle(base), material=lambda: readText(sound.stylePath(base)))
        G.step("sound", "music", "musicPlan", "Kế hoạch nhạc nền theo từng chương",
               make=lambda fb: sound.planMusic(base, xlsx, a.api, fb), exists=lambda: os.path.exists(sound.planPath(base)),
               rules=lambda: [] if sound.cues(base) else ["Kế hoạch nhạc trống."],
               material=lambda: "### CHƯƠNG\n" + "\n".join(f"- {c['id']}: {c.get('mood')} · {c.get('summary')}" for c in loadF()["chapters"])
                                + "\n\n### KẾ HOẠCH NHẠC\n" + readText(sound.planPath(base)))
        if noEleven:
            B.say("sound", "Bỏ qua nhạc nền và giọng đọc (chưa có khóa ElevenLabs dùng được, bạn chọn Cho qua).")
        else:
          G.step("sound", "music", "musicFiles", "Tạo nhạc nền (ElevenLabs Music)",
               make=lambda fb: sound.makeMusic(base),
               exists=lambda: bool(sound.cues(base)) and not sound.checkMusic(base),
               rules=lambda: sound.checkMusic(base), redo=lambda: [os.remove(os.path.join(out, "music", f"{q['id']}.mp3"))
                                                                  for q in sound.cues(base) if os.path.exists(os.path.join(out, "music", f"{q['id']}.mp3"))
                                                                  and os.path.getsize(os.path.join(out, "music", f"{q['id']}.mp3")) < 20000])
        if getattr(a, "voice", True) is False or noEleven:
            B.say("sound", "Bỏ qua giọng đọc." if noEleven else "Bỏ qua giọng đọc (đã tắt).")
        else:
            sound.loadCast(base)
            cmdBuild(argparse.Namespace(folder=a.folder, out=None))  # voice_lines.csv theo giọng mới nhất
            rows = list(csv.DictReader(open(os.path.join(out, "voice_lines.csv"), encoding="utf-8-sig")))
            need = sorted({r["speaker"] for r in rows if not r["voice_id"]})
            if need:
                try:
                    cast = sound.autoCast(base, loadF(), need)
                    if cast:
                        B.say("sound", f"Tự chọn giọng cho {len(cast)} người nói (xem output/voice_cast.md, đổi được trong ⚙ Cài đặt).")
                        cmdBuild(argparse.Namespace(folder=a.folder, out=None))
                except Exception as e:
                    B.say("sound", f"Chưa tự chọn được giọng: {str(e)[:150]}")
            noVoice = [x for x in sound.checkVoice(base) if x.startswith("Chưa có voice_id") or x.startswith("Chưa có danh sách")]
            skipVoice = G.passed("setup:voice") and bool(noVoice)  # bạn đã bấm “Cho qua”: làm tiếp không có giọng
            if skipVoice:
                B.say("sound", "Bỏ qua giọng đọc (bạn chọn Cho qua khi chưa có voice_id).")
            elif noVoice and not G.passed("voice"):
                G.block("sound", "setup:voice", "Chọn giọng đọc ElevenLabs", noVoice, kind="setup",
                        action="Vào ⚙ Cài đặt › ElevenLabs: nhập VOICE_NARRATOR (giọng dẫn chuyện) và VOICE_MAP (mỗi dòng TAG=voice_id cho nhân vật có thoại), "
                               "rồi bấm ▶ Chạy hết. Nếu chưa muốn làm giọng, bấm “Cho qua”.")
            if not skipVoice:
                G.step("sound", "voice", "voice", "Đọc thoại và lời dẫn (ElevenLabs)", make=lambda fb: cmdVoice(a),
                       rules=lambda: sound.checkVoice(base))
        B.set("sound", status="xong")

        # 7. Dựng phim (CapCut)
        step(7, T, "Phòng Dựng phim: gói dựng và bản nháp CapCut")
        name = os.path.basename(os.path.abspath(base))
        G.forget("edit")  # clip/giọng/nhạc có thể đã đổi: luôn dựng lại timeline
        G.step("edit", "edit", "edit", "Dựng timeline, phụ đề, bản nháp CapCut", make=lambda fb: capcut.writePackage(base, name),
               rules=lambda: capcut.checkEdit(base, mode, voice=getattr(a, "voice", True) is not False and not G.passed("setup:voice") and not noEleven), material=lambda: readText(os.path.join(out, "capcut", "edit_plan.md")))
        B.set("edit", status="xong")

        # 8. Phát hành
        step(8, T, "Phòng Phát hành: tiêu đề, mô tả, tag, thumbnail")
        G.step("publish", "publish", "publish", "Gói đăng YouTube", make=lambda fb: publish.makePackage(base, a.api, fb),
               exists=lambda: os.path.exists(os.path.join(out, "publish", "publish.json")),
               rules=lambda: publish.checkPackage(base), material=lambda: readText(os.path.join(out, "publish", "youtube.md")))
        B.set("publish", status="xong")

    # Âm thanh, Dựng, Phát hành: lượt 1 làm đủ cả 3 phòng, lượt 2 Phòng Duyệt chấm từng phần (chưa đạt mới sửa)
    G.genOnly = True
    try:
        finishing()
    finally:
        G.genOnly = False
    finishing()

    total = sum(v["usd"] for v in B.data.values())
    B.say("director", f"XONG cả 8 phòng, mọi bước đã qua Phòng Duyệt. Chi phí API ước tính (cộng dồn): {total:.2f} USD.")
    B.set("director", status="xong")
    print("\n✅ XONG. Clip: output/video/ · Nhạc: output/music/ · Dựng: output/capcut/ (mở CapCut) · Đăng: output/publish/youtube.md")


def doImport(folder, data):
    counts = core.importAiJson(xlsxOf(folder), data)
    if data.get("chapters") and data.get("film"):
        for p in core.writeChapterOutlines(folderOf(folder), data):
            print("Dàn ý chương:", p)
    print("Đã nhập vào film.xlsx:", counts)
    if data.get("missingAssets"):
        print("AI báo thiếu asset, thêm vào ASSET_BIBLE:", data["missingAssets"])
    cmdCheck(argparse.Namespace(folder=folder))


def cmdImport(a):
    doImport(a.folder, llm.extractJson(open(a.json, encoding="utf-8").read()))


def cmdCleanShots(a):
    """Làm sạch SHOT_LIST: nhập lại mọi aiOutput/*_breakdown.json (sao lưu film.xlsx trước) và xóa kết quả chấm shot cũ
    để Phòng Duyệt chấm lại trên dữ liệu sạch. Dùng một lần sau bản sửa lỗi ô cũ không bị xóa khi nhập."""
    base, xlsx = folderOf(a.folder), xlsxOf(a.folder)
    bak = xlsx[:-5] + time.strftime("_truocLamSach_%Y%m%d_%H%M%S.xlsx")
    shutil.copy2(xlsx, bak)
    print("Đã sao lưu:", bak)
    now = core.loadFilm(xlsx)
    order = {c["id"]: i for i, c in enumerate(now["chapters"])}
    # Nguồn giữ cảnh: Sheet hiện tại (+ bản sao lưu nếu chỉ định). Cảnh nào có trong Sheet mà file bóc shot không có
    # thì được bổ sung vào file trước khi xóa trắng, nên không bao giờ mất cảnh.
    sources = [core.loadFilm(a.src)] if getattr(a, "src", None) else []
    sources.append(now)
    files = sorted(glob.glob(os.path.join(base, "aiOutput", "*_breakdown.json")),
                   key=lambda p: (order.get(os.path.basename(p).split("_")[0], 999), p))
    have = {chapterOf(os.path.basename(p)) for p in files}
    for ch in sorted({sc.get("chapter") for f in sources for sc in f["scenes"] if sc.get("chapter")} - have - {""}):
        p = os.path.join(base, "aiOutput", f"{ch}_breakdown.json")
        json.dump({"scenes": [], "shots": []}, open(p, "w", encoding="utf-8"))
        files.append(p)

    def fromSheet(film, ch):
        scenes = [{k: sc.get(k) for k in core.sceneFields} for sc in film["scenes"]
                  if sc.get("chapter") == ch or str(sc["id"]).startswith(ch + "-")]
        ids = {f"{ch}-{sc['id']}" if not str(sc["id"]).startswith(ch + "-") else sc["id"] for sc in scenes}
        shots = [{k: v for k, v in s.items() if k in core.shotFields} for s in film["shots"]
                 if (s["scene"] if str(s["scene"]).startswith(ch + "-") else f"{ch}-{s['scene']}") in ids]
        return core.normalizeBreakdown({"scenes": scenes, "shots": shots}, ch)
    core.clearShots(xlsx)  # nhập lại từ đầu: cảnh/shot của mỗi chương mang tiền tố chương, không còn đè nhau
    G = review.Gate(base, agents.Board(base), None)
    changed = []
    for p in files:
        raw = open(p, encoding="utf-8").read()
        ch = chapterOf(os.path.basename(p))
        data = core.normalizeBreakdown(json.loads(raw), ch)
        for src in sources:  # bổ sung cảnh chỉ còn trong Sheet (file bóc shot bị ghi đè thiếu ở bản app cũ)
            add = fromSheet(src, ch)
            got = {sc["id"] for sc in data["scenes"]}
            miss = [sc for sc in add["scenes"] if sc["id"] not in got]
            if miss:
                ids = {sc["id"] for sc in miss}
                data["scenes"] += miss
                data["shots"] += [x for x in add["shots"] if x["scene"] in ids]
                print(f"   {ch}: lấy lại {len(miss)} cảnh từ Sheet{' sao lưu' if src is not now else ''}")
        order2 = {sc["id"]: i for i, sc in enumerate(sorted(data["scenes"], key=lambda x: int((re.search(r"C(\d+)$", str(x["id"])) or [0, 0])[1])))}
        data["scenes"].sort(key=lambda x: order2[x["id"]])
        data["shots"].sort(key=lambda x: (order2.get(x["scene"], 10**6), float(x.get("start") or 0)))
        new = json.dumps(data, ensure_ascii=False, indent=2)
        if new != raw:  # ghi lại file đã chuẩn hóa (sao lưu bản cũ) để lần sửa sau không gộp ra hai bộ shot
            os.makedirs(os.path.join(base, "aiOutput", "_cu"), exist_ok=True)
            shutil.copy2(p, os.path.join(base, "aiOutput", "_cu", os.path.basename(p)[:-5] + time.strftime("_truocLamSach_%Y%m%d_%H%M%S.json")))
            open(p, "w", encoding="utf-8").write(new)
            changed.append(os.path.splitext(os.path.basename(p))[0].replace("_breakdown", ""))
        counts = core.importAiJson(xlsx, data)
        print("Nhập lại", os.path.basename(p), counts)
    for stem in changed:  # chỉ chấm lại chương có dữ liệu thay đổi, chương khác giữ kết quả ĐẠT
        G.forget(f"shots:{stem}")
    print("Chương đã chuẩn hóa và sẽ được chấm lại:", ", ".join(changed) or "không có")
    return cmdCheck(a)


def cmdCheck(a):
    errors, warns = core.checkRules(core.loadFilm(xlsxOf(a.folder)), core.loadLibrary())
    for e in errors:
        print("LỖI   ", e)
    for w in warns:
        print("CHÚ Ý ", w)
    print(f"{len(errors)} lỗi, {len(warns)} cảnh báo")
    return errors


def cmdBuild(a):
    out = a.out or os.path.join(folderOf(a.folder), "output")
    r = core.build(xlsxOf(a.folder), out)
    print(f"{r['scenes']} cảnh, {r['shots']} micro-shot, {r['clips']} clip Flow, {core.hhmmss(r['seconds'])}. "
          f"{len(r['errors'])} lỗi, {len(r['warns'])} cảnh báo. Xem {out}/report.md")


def cmdVoice(a):
    key = os.environ.get("ELEVENLABS_API_KEY") or sys.exit("Chưa có khóa ElevenLabs: nhập trong ⚙ Cài đặt của app (hoặc biến môi trường ELEVENLABS_API_KEY)")
    base = os.path.join(folderOf(a.folder), "output")
    os.makedirs(os.path.join(base, "audio"), exist_ok=True)
    todo = []
    for row in csv.DictReader(open(os.path.join(base, "voice_lines.csv"), encoding="utf-8-sig")):
        dst = os.path.join(base, "audio", row["file_name"])
        if os.path.exists(dst):
            continue
        if not row["voice_id"]:
            print("Bỏ qua (chưa có voice_id trong ASSET_BIBLE):", row["shot_id"], row["speaker"])
            continue
        todo.append((row, dst))

    def one(item):
        row, dst = item
        for i in range(4):
            try:
                req = urllib.request.Request(
                    f"https://api.elevenlabs.io/v1/text-to-speech/{row['voice_id']}?output_format=mp3_44100_128",
                    data=json.dumps({"text": row["text"], "model_id": os.environ.get("ELEVENLABS_MODEL", "eleven_multilingual_v2")}).encode(),
                    headers={"xi-api-key": key, "content-type": "application/json"})
                data = urllib.request.urlopen(req, timeout=120).read()
                break
            except urllib.error.HTTPError as e:
                if e.code != 429 or i == 3:  # 429: gói ElevenLabs giới hạn số câu đọc cùng lúc, chờ rồi thử lại
                    raise
                time.sleep(5 * (i + 1))
        open(dst + ".tmp", "wb").write(data)
        os.replace(dst + ".tmp", dst)
        print("OK", dst, flush=True)
    # ElevenLabs cho đọc nhiều câu cùng lúc (số luồng tùy gói); VOICE_WORKERS trong ⚙ Cài đặt, mặc định 3
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(max_workers=max(1, int(os.environ.get("VOICE_WORKERS", "3") or 3))) as ex:
        list(ex.map(one, todo))


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = p.add_subparsers(dest="cmd", required=True)
    x = sp.add_parser("new"); x.add_argument("folder")
    x.set_defaults(fn=lambda a: print("Đã tạo", core.newFilm(a.folder)))
    for name, fn in [("prompt", cmdPrompt), ("ai", cmdAi)]:
        x = sp.add_parser(name); x.add_argument("stage", choices=["outline", "script", "assets", "breakdown"])
        x.add_argument("folder"); x.add_argument("file"); x.set_defaults(fn=fn)
        if name == "ai":
            x.add_argument("--api", choices=["claude", "gemini"], default="claude")
    x = sp.add_parser("auto"); x.add_argument("folder"); x.add_argument("--api", choices=["claude", "gemini"], default="claude")
    x.add_argument("--redo", action="store_true"); x.add_argument("--idea"); x.add_argument("--pause", choices=["outline", ""], default="")
    x.add_argument("--no-voice", dest="voice", action="store_false"); x.set_defaults(fn=cmdAuto)
    x = sp.add_parser("airesearch"); x.add_argument("folder"); x.add_argument("--api", choices=["claude", "gemini"], default="gemini")
    x.add_argument("--idea"); x.set_defaults(fn=cmdAiResearch)
    x = sp.add_parser("research"); x.add_argument("folder"); x.add_argument("json"); x.set_defaults(fn=cmdResearch)
    x = sp.add_parser("import"); x.add_argument("folder"); x.add_argument("json"); x.set_defaults(fn=cmdImport)
    x = sp.add_parser("check"); x.add_argument("folder"); x.set_defaults(fn=cmdCheck)
    x = sp.add_parser("cleanshots"); x.add_argument("folder"); x.add_argument("--from", dest="src", default=None,
                                                  help="film.xlsx sao lưu để lấy lại cảnh mà file bóc shot không có"); x.set_defaults(fn=cmdCleanShots)
    x = sp.add_parser("build"); x.add_argument("folder"); x.add_argument("--out"); x.set_defaults(fn=cmdBuild)
    x = sp.add_parser("voice"); x.add_argument("folder"); x.set_defaults(fn=cmdVoice)
    x = sp.add_parser("video"); x.add_argument("folder"); x.add_argument("--mode", choices=["ch1", "all"], default=None)
    x.set_defaults(fn=lambda a: video.makeVideos(os.path.join(folderOf(a.folder), "output"), a.mode))
    a = p.parse_args()
    a.fn(a)


if __name__ == "__main__":
    main()
