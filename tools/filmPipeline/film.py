#!/usr/bin/env python3
"""Hệ thống tự động làm phim AI: ý tưởng → kịch bản → Asset Bible → micro-shot → prompt hàng loạt.

  python film.py new  phim/TenPhim                        tạo thư mục phim + film.xlsx trống
  python film.py prompt script     phim/TenPhim dan_y.md  gói prompt viết kịch bản (dán vào Claude/Gemini)
  python film.py prompt assets     phim/TenPhim kichBan/CH01.md
  python film.py prompt breakdown  phim/TenPhim kichBan/CH01.md
  python film.py ai <stage> phim/TenPhim <file> --api claude|gemini   gọi API thẳng, tự nhập vào Sheet
  python film.py auto phim/TenPhim --api claude            chạy hết mọi chương trong kichBan/ rồi build
  python film.py import phim/TenPhim aiOutput/CH01_breakdown.json     nhập JSON AI trả về vào film.xlsx
  python film.py check  phim/TenPhim                      kiểm tra quy tắc chống lặp, tag, thời lượng
  python film.py build  phim/TenPhim                      xuất prompt Flow/Veo, CSV Canva, file thoại, báo cáo
  python film.py voice  phim/TenPhim                      (tùy chọn) đọc thoại bằng ElevenLabs API
"""
import argparse, csv, json, os, sys, urllib.request
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import core, llm

stageDir = os.path.join(core.here, "stagePrompts")


def xlsxOf(folder):
    p = folder if folder.endswith(".xlsx") else os.path.join(folder, "film.xlsx")
    if not os.path.exists(p):
        sys.exit(f"Không thấy {p}. Chạy 'film.py new {folder}' trước.")
    return p


def folderOf(folder):
    return os.path.dirname(xlsxOf(folder)) or "."


def assetContext(film):
    rows = [f"- {a['tag']} ({a['type']}): {a['anchor'] or a['name']}" for a in film["assets"].values()]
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


def buildStage(stage, folder, srcFile):
    system = open(os.path.join(stageDir, f"{stage}.md"), encoding="utf-8").read()
    film = core.loadFilm(xlsxOf(folder))
    src = open(srcFile, encoding="utf-8").read()
    parts = [f"## ASSET ĐÃ CÓ TRONG SHEET\n{assetContext(film)}"]
    if stage == "breakdown":
        chapters = "\n".join(f"- {c['id']}: {c['title']} ({c['part']})" for c in film["chapters"]) or "(chưa có)"
        parts += [f"## CHƯƠNG\n{chapters}", f"## THƯ VIỆN MÃ (chỉ dùng các mã này)\n{libraryContext(core.loadLibrary())}"]
    label = {"script": "DÀN Ý / Ý TƯỞNG", "assets": "KỊCH BẢN", "breakdown": "KỊCH BẢN CHƯƠNG CẦN BÓC"}[stage]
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


def cmdAi(a):
    system, user = buildStage(a.stage, a.folder, a.file)
    text = (llm.callClaude if a.api == "claude" else llm.callGemini)(system, user)
    name = os.path.splitext(os.path.basename(a.file))[0]
    base = folderOf(a.folder)
    if a.stage == "script":
        out = os.path.join(base, "kichBan", f"{name}_kichban.md")
        open(out, "w", encoding="utf-8").write(text)
        return print(f"Đã lưu kịch bản: {out}. Đọc, sửa, rồi chạy bước assets.")
    out = os.path.join(base, "aiOutput", f"{name}_{a.stage}.json")
    data = llm.extractJson(text)
    json.dump(data, open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    print(f"Đã lưu {out}")
    doImport(a.folder, data)


def cmdAuto(a):
    """Chạy hết: mọi kịch bản trong kichBan/ → Asset Bible → bóc micro-shot → build."""
    base = folderOf(a.folder)
    files = sorted(f for f in os.listdir(os.path.join(base, "kichBan")) if f.endswith(".md") and not f.startswith("_"))
    if not files:
        sys.exit("Chưa có kịch bản trong kichBan/ (file bắt đầu bằng _ bị bỏ qua).")
    for f in files:
        path = os.path.join(base, "kichBan", f)
        for stage in ("assets", "breakdown"):
            if os.path.exists(os.path.join(base, "aiOutput", f"{os.path.splitext(f)[0]}_{stage}.json")) and not a.redo:
                print(f"Đã có {stage} cho {f}, bỏ qua (thêm --redo để làm lại)")
                continue
            print(f"== {f}: {stage} ({a.api})")
            cmdAi(argparse.Namespace(stage=stage, folder=a.folder, file=path, api=a.api))
    cmdBuild(argparse.Namespace(folder=a.folder, out=None))


def doImport(folder, data):
    counts = core.importAiJson(xlsxOf(folder), data)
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
    key = os.environ.get("ELEVENLABS_API_KEY") or sys.exit("Thiếu biến môi trường ELEVENLABS_API_KEY")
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
        x = sp.add_parser(name); x.add_argument("stage", choices=["script", "assets", "breakdown"])
        x.add_argument("folder"); x.add_argument("file"); x.set_defaults(fn=fn)
        if name == "ai":
            x.add_argument("--api", choices=["claude", "gemini"], default="claude")
    x = sp.add_parser("auto"); x.add_argument("folder"); x.add_argument("--api", choices=["claude", "gemini"], default="claude")
    x.add_argument("--redo", action="store_true"); x.set_defaults(fn=cmdAuto)
    x = sp.add_parser("import"); x.add_argument("folder"); x.add_argument("json"); x.set_defaults(fn=cmdImport)
    x = sp.add_parser("check"); x.add_argument("folder"); x.set_defaults(fn=cmdCheck)
    x = sp.add_parser("build"); x.add_argument("folder"); x.add_argument("--out"); x.set_defaults(fn=cmdBuild)
    x = sp.add_parser("voice"); x.add_argument("folder"); x.set_defaults(fn=cmdVoice)
    a = p.parse_args()
    a.fn(a)


if __name__ == "__main__":
    main()
