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
import argparse, csv, datetime, json, os, re, sys, urllib.request
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import core, llm, video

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


def breakdownChunked(api, system, user, src):
    """Chương dài: bóc từng nhóm cảnh để AI không bị cắt ngang, rồi gộp kết quả."""
    head, blocks = splitScenes(src)
    if len(blocks) <= SCENES_PER_CALL:
        return llm.extractJson(llm.call(api, system, user))
    prefix = user[:user.rfind(src)]
    merged, prev = {"scenes": [], "shots": [], "missingAssets": []}, ""
    groups = [blocks[i:i + SCENES_PER_CALL] for i in range(0, len(blocks), SCENES_PER_CALL)]
    for n, g in enumerate(groups, 1):
        print(f"   bóc nhóm cảnh {n}/{len(groups)} ({len(g)} cảnh)")
        note = f"\n\n## SHOT CUỐI CỦA NHÓM TRƯỚC (đừng lặp cỡ cảnh + góc máy)\n{prev}" if prev else ""
        data = llm.extractJson(llm.call(api, system, prefix + head + "".join(g) + note))
        merged["scenes"] += data.get("scenes", [])
        merged["shots"] += data.get("shots", [])
        merged["missingAssets"] += [m for m in data.get("missingAssets", []) if m not in merged["missingAssets"]]
        prev = "\n".join(f"- {s.get('id')}: {s.get('size')} {s.get('angle')} {s.get('move')}" for s in data.get("shots", [])[-3:])
    return merged


def cmdAi(a):
    system, user = buildStage(a.stage, a.folder, a.file)
    name = os.path.splitext(os.path.basename(a.file))[0]
    base = folderOf(a.folder)
    if a.stage == "script":
        text = llm.call(a.api, system, user)
        out = os.path.join(base, "kichBan", f"{name[6:] if name.startswith('dan_y_') else name + '_kichban'}.md")
        open(out, "w", encoding="utf-8").write(text)
        return print(f"Đã lưu kịch bản: {out}")
    if a.stage == "breakdown":
        data = breakdownChunked(a.api, system, user, open(a.file, encoding="utf-8").read())
    else:
        data = llm.extractJson(llm.call(a.api, system, user))
    out = os.path.join(base, "aiOutput", f"{name}_{a.stage}.json")
    json.dump(data, open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    print(f"Đã lưu {out}")
    doImport(a.folder, data)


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
    return r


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
    """Chạy cả quy trình; bước nào đã có kết quả thì bỏ qua, nên có thể chạy lại để làm tiếp."""
    base = folderOf(a.folder)
    kb = os.path.join(base, "kichBan")
    brief = os.path.join(base, "research", "brief.md")
    T = 9
    step(1, T, "Nghiên cứu chủ đề")
    if getattr(a, "idea", None) or not os.path.exists(brief):
        cmdAiResearch(a)
    else:
        print("Đã có research/brief.md, bỏ qua.")
    step(2, T, "Lập dàn ý cả phim, chia chương")
    if not any(f.startswith("dan_y_") for f in os.listdir(kb)):
        cmdAi(argparse.Namespace(stage="outline", folder=a.folder, file=brief, api=a.api))
        if getattr(a, "pause", "") == "outline":
            print("\n⏸ DỪNG ĐỂ DUYỆT: đọc dàn ý trong kichBan/dan_y_*.md (sửa nếu cần), rồi bấm ▶ Chạy hết lần nữa để viết kịch bản.")
            return
    else:
        print("Đã có dàn ý, bỏ qua.")
    step(3, T, "Viết kịch bản từng chương")
    for f in sorted(os.listdir(kb)):
        if f.startswith("dan_y_") and not os.path.exists(os.path.join(kb, f[6:])):
            print(f"== {f}: viết kịch bản ({a.api})")
            cmdAi(argparse.Namespace(stage="script", folder=a.folder, file=os.path.join(kb, f), api=a.api))
    files = sorted(f for f in os.listdir(kb) if f.endswith(".md") and not f.startswith(("_", "dan_y_")))
    if not files:
        sys.exit("Chưa có kịch bản trong kichBan/ (file bắt đầu bằng _ bị bỏ qua).")
    for n, stage, label in ((4, "assets", "Asset Bible (nhân vật, bối cảnh, đạo cụ)"), (5, "breakdown", "Bóc micro-shot")):
        step(n, T, label)
        for f in files:
            if os.path.exists(os.path.join(base, "aiOutput", f"{os.path.splitext(f)[0]}_{stage}.json")) and not a.redo:
                print(f"Đã có {stage} cho {f}, bỏ qua.")
                continue
            print(f"== {f}: {stage} ({a.api})")
            cmdAi(argparse.Namespace(stage=stage, folder=a.folder, file=os.path.join(kb, f), api=a.api))
    fillAnchors(a, base, kb)
    step(6, T, "Kiểm tra quy tắc")
    cmdCheck(argparse.Namespace(folder=a.folder))
    step(7, T, "Xuất prompt Flow/Veo, CSV Canva, file thoại")
    cmdBuild(argparse.Namespace(folder=a.folder, out=None))
    step(8, T, "Tạo video từng clip (Gemini Omni Flash)")
    video.makeVideos(os.path.join(base, "output"))
    step(9, T, "Giọng đọc ElevenLabs")
    if getattr(a, "voice", True) is False:
        print("Bỏ qua (đã tắt đọc giọng).")
    elif not os.environ.get("ELEVENLABS_API_KEY"):
        print("Bỏ qua: chưa có khóa ElevenLabs trong 🧰 Công cụ.")
    else:
        cmdVoice(a)
    print("\n✅ XONG. Video ở output/video/, prompt ở output/flow/, CSV Canva ở output/canva_bulk_create.csv.")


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
    for row in csv.DictReader(open(os.path.join(base, "voice_lines.csv"), encoding="utf-8-sig")):
        dst = os.path.join(base, "audio", row["file_name"])
        if os.path.exists(dst):
            continue
        if not row["voice_id"]:
            print("Bỏ qua (chưa có voice_id trong ASSET_BIBLE):", row["shot_id"], row["speaker"])
            continue
        req = urllib.request.Request(
            f"https://api.elevenlabs.io/v1/text-to-speech/{row['voice_id']}?output_format=mp3_44100_128",
            data=json.dumps({"text": row["text"], "model_id": os.environ.get("ELEVENLABS_MODEL", "eleven_multilingual_v2")}).encode(),
            headers={"xi-api-key": key, "content-type": "application/json"})
        open(dst, "wb").write(urllib.request.urlopen(req, timeout=120).read())
        print("OK", dst)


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
    x = sp.add_parser("build"); x.add_argument("folder"); x.add_argument("--out"); x.set_defaults(fn=cmdBuild)
    x = sp.add_parser("voice"); x.add_argument("folder"); x.set_defaults(fn=cmdVoice)
    x = sp.add_parser("video"); x.add_argument("folder"); x.add_argument("--mode", choices=["ch1", "all"], default=None)
    x.set_defaults(fn=lambda a: video.makeVideos(os.path.join(folderOf(a.folder), "output"), a.mode))
    a = p.parse_args()
    a.fn(a)


if __name__ == "__main__":
    main()
