"""📣 Phòng Phát hành: tiêu đề, mô tả có mốc chương, tag, thumbnail, bình luận ghim (Claude + vidIQ nếu có)."""
import json, os
import core, llm

here = os.path.dirname(os.path.abspath(__file__))


def ytTime(sec):
    """Mốc chương kiểu YouTube: 00:00, 12:34, 1:02:03."""
    h, r = divmod(int(round(sec)), 3600)
    return f"{h}:{r // 60:02d}:{r % 60:02d}" if h else f"{r // 60:02d}:{r % 60:02d}"


def makePackage(base, api, feedback=None):
    import film
    out = os.path.join(base, "output", "publish")
    os.makedirs(out, exist_ok=True)
    brief = os.path.join(base, "research", "brief.md")
    try:
        tl = json.load(open(os.path.join(base, "output", "capcut", "timeline.json"), encoding="utf-8"))
        marks = [(c["start"], c["id"]) for c in tl["chapters"]]
    except Exception:
        marks = []
    f = core.loadFilm(film.xlsxOf(base))
    titles = {c["id"]: c.get("title") or c["id"] for c in f["chapters"]}
    chap = "\n".join(f"{ytTime(s)} {titles.get(cid, cid)}" for s, cid in marks)
    summary = "\n".join(f"- {c['id']}: {c.get('title')}. {c.get('summary')}" for c in f["chapters"])
    user = "\n\n".join([film.channelContext(research=True),
                        open(brief, encoding="utf-8").read()[:15000] if os.path.exists(brief) else "",
                        f"## TÓM TẮT PHIM\n{summary}", f"## MỐC CHƯƠNG (dùng đúng các mốc này)\n{chap}"])
    if feedback:
        user += "\n\n## GÓP Ý CỦA PHÒNG DUYỆT (sửa đúng các điểm này)\n" + "\n".join(f"- {x}" for x in feedback)
    mcp = llm.mcpServers() if os.environ.get("ANTHROPIC_API_KEY") else []
    system = open(os.path.join(here, "stagePrompts", "publish.md"), encoding="utf-8").read()
    data = llm.extractJson(llm.call("claude" if mcp else api, system, user, search=False, mcp=mcp or None))
    data["chapterMarks"] = chap
    json.dump(data, open(os.path.join(out, "publish.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    md = [f"# Gói đăng YouTube", "", f"## Tiêu đề\n{data.get('title', '')}", "", "## Tiêu đề dự phòng (A/B)"] + \
         [f"- {t}" for t in data.get("altTitles", [])] + ["", "## Mô tả", data.get("description", ""), "", "## Tag", ", ".join(data.get("tags", [])), "",
                                                           "## Thumbnail"] + \
         [f"- Chữ: **{t.get('text', '')}**\n  Prompt ảnh: {t.get('prompt', '')}" for t in data.get("thumbnails", [])] + \
         ["", "## Bình luận ghim", data.get("pinnedComment", ""), "",
          "## Lưu ý khi đăng", "- Trong YouTube Studio, mục “Nội dung bị thay đổi” chọn CÓ (phim dùng hình ảnh AI)."]
    open(os.path.join(out, "youtube.md"), "w", encoding="utf-8").write("\n".join(md) + "\n")
    print(f"Gói đăng YouTube: output/publish/youtube.md · Tiêu đề: {data.get('title', '')}")
    return data


def checkPackage(base):
    try:
        d = json.load(open(os.path.join(base, "output", "publish", "publish.json"), encoding="utf-8"))
    except Exception:
        return ["Chưa có gói đăng."]
    issues = []
    t, desc, tags = d.get("title", ""), d.get("description", ""), d.get("tags", [])
    if not t or len(t) > 100:
        issues.append(f"Tiêu đề phải có và ≤100 ký tự (đang {len(t)}).")
    kw = (d.get("keyword") or "").lower()
    if kw and kw not in t.lower():
        issues.append(f"Tiêu đề chưa chứa từ khóa chính “{d.get('keyword')}”.")
    if len(desc) > 5000:
        issues.append(f"Mô tả dài {len(desc)} ký tự, YouTube giới hạn 5000.")
    if d.get("chapterMarks") and "00:00" not in desc:
        issues.append("Mô tả thiếu danh sách chương bắt đầu bằng 00:00.")
    if len(", ".join(tags)) > 500:
        issues.append("Tổng độ dài tag vượt 500 ký tự.")
    if not d.get("thumbnails"):
        issues.append("Chưa có phương án thumbnail.")
    return issues
