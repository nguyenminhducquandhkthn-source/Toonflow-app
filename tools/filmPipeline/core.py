"""Lõi pipeline: đọc thư viện + Sheet, ghép prompt, kiểm tra quy tắc, xuất file."""
import csv, functools, json, os, re, shutil, threading
from collections import defaultdict
from openpyxl import load_workbook
from openpyxl.styles import PatternFill

here = os.path.dirname(os.path.abspath(__file__))
XLSX_LOCK = threading.RLock()  # chế độ dây chuyền: phòng chữ ghi film.xlsx trong lúc phòng hình đọc, nên đọc/ghi lần lượt


def xlsxLocked(fn):
    @functools.wraps(fn)
    def wrap(*a, **kw):
        with XLSX_LOCK:
            return fn(*a, **kw)
    return wrap
libraryPath = os.path.join(here, "data", "cinemaLibrary.md")
templatePath = os.path.join(here, "data", "pipelineTemplate.xlsx")
oddCodes = {"AN-WORM", "AN-TOP", "AN-THROUGH", "AN-REFLECT", "MV-FPV", "MV-SNORRICAM", "DF-SPLIT"}
codeFields = ["size", "angle", "move", "lens", "depth", "light", "fx", "speed", "transition"]
codePrefix = dict(zip(codeFields, ["SZ", "AN", "MV", "LS", "DF", "LT", "FX", "SP", "TR"]))
textFields = ["char1", "char2", "action", "env", "audioType", "speaker", "line", "sfx", "pause"]
shotFields = ["id", "scene", "start", "end"] + codeFields + textFields
sceneFields = ["id", "chapter", "location", "timeOfDay", "preset", "mode", "summary"]
assetFields = ["tag", "type", "name", "stage", "look", "costume", "manner", "anchor", "voiceId", "refLink", "note"]
defaultStyle = {
    "IMG_SUFFIX": "photorealistic, 35mm anamorphic lens, natural film grain --ar 16:9",
    "VID_SUFFIX": "24fps, realistic physics, photorealistic live-action, 16:9",
    "NEGATIVE": "",
    "COMBINED_PREFIX": "Cinematic multi-shot sequence, hard cuts between shots:",
}


# ---------- thư viện ngôn ngữ điện ảnh ----------
def loadLibrary(path=libraryPath):
    """Trả về {mã: {name, prompt, usage, group}} từ file markdown thư viện."""
    lib, group = {}, ""
    for line in open(path, encoding="utf-8"):
        m = re.match(r"^##+ (\d+[a-z]?\.) (.+)", line)
        if m:
            group = m.group(2).strip()
        if not re.match(r"\| [A-Z]{2}-", line):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        code = cells[0]
        if code.startswith("FX-"):
            lib[code] = dict(name="", prompt=re.sub(r"\s*\(.*\)$", "", cells[1]), usage="", group=group)
        elif code.startswith("TR-"):
            lib[code] = dict(name=cells[1], prompt=cells[2], usage="", group=group)
        else:
            lib[code] = dict(name=cells[1], prompt=cells[2], usage=cells[3], group=group)
    return lib


# ---------- đọc / ghi Sheet ----------
def clean(v):
    if v is None:
        return ""
    if isinstance(v, float) and v.is_integer():
        return int(v)
    return v.strip() if isinstance(v, str) else v


def readRows(ws, fields):
    rows = []
    for r in ws.iter_rows(min_row=2, max_col=len(fields), values_only=True):
        if not r or r[0] in (None, ""):
            continue
        rows.append({f: clean(v) for f, v in zip(fields, r)})
    return rows


def readShotRows(ws):
    """SHOT_LIST: cột E (thời lượng) và các cột từ X trở đi là công thức, bỏ qua."""
    rows = []
    for r in ws.iter_rows(min_row=2, max_col=23, values_only=True):
        if not r or r[0] in (None, ""):
            continue
        vals = [clean(v) for v in r[:4] + r[5:23]]
        rows.append(dict(zip(shotFields, vals)))
    return rows


@xlsxLocked
def loadFilm(xlsxPath):
    wb = load_workbook(xlsxPath, data_only=False)
    style = dict(defaultStyle)
    for k, v in wb["STYLE"].iter_rows(min_row=2, max_col=2, values_only=True):
        if k:
            style[k] = clean(v)
    chapters = readRows(wb["DAN_Y"], ["id", "part", "title", "summary", "startMin", "endMin", "durMin", "mood", "oddAngle", "note"])
    for s in (shots := readShotRows(wb["SHOT_LIST"])):
        s["start"] = float(s["start"] or 0)
        s["end"] = float(s["end"] or 0)
        s["pause"] = float(s["pause"] or 0)
    assets = {a["tag"]: a for a in readRows(wb["ASSET_BIBLE"], assetFields)}
    scenes = readRows(wb["CANH"], sceneFields)
    for sc in scenes:
        # AI đôi khi ghi 2 bối cảnh gộp ("A / B"): lấy tag đầu tiên có trong ASSET_BIBLE (mỗi cảnh một bối cảnh)
        loc = sc.get("location") or ""
        if loc and loc not in assets:
            parts = [x.strip() for x in re.split(r"[/,;|+]| và | and ", loc) if x.strip()]
            known = [x for x in parts if x in assets]
            if known:
                sc["location"] = known[0]
    return dict(style=style, chapters=chapters, assets=assets, scenes=scenes, shots=shots)


def newFilm(folder):
    """Tạo thư mục phim mới từ template, xóa các hàng mẫu."""
    os.makedirs(os.path.join(folder, "kichBan"), exist_ok=True)
    os.makedirs(os.path.join(folder, "aiOutput"), exist_ok=True)
    dst = os.path.join(folder, "film.xlsx")
    if os.path.exists(dst):
        raise SystemExit(f"Đã có {dst}, không ghi đè.")
    wb = load_workbook(templatePath)
    for name, lastCol in [("DAN_Y", 6), ("ASSET_BIBLE", 11), ("CANH", 7), ("SHOT_LIST", 23), ("KEYWORD", 8)]:
        ws = wb[name]
        for row in ws.iter_rows(min_row=2, max_col=lastCol):
            for c in row:
                if c.data_type != "f":
                    c.value = None
                    c.fill = PatternFill()
        if name == "DAN_Y":
            for row in ws.iter_rows(min_row=2, min_col=8, max_col=9):
                for c in row:
                    c.value = None
    for row in wb["SHOT_LIST"].iter_rows(min_row=2, min_col=27, max_col=27):
        for c in row:
            c.value = None
    wb.save(dst)
    shutil.copy(os.path.join(here, "data", "sampleScriptCh03.md"), os.path.join(folder, "kichBan", "_mau_CH03.md"))
    return dst


def scopeIds(data, chapter):
    """Mỗi chương tự đánh số cảnh (C14…) nên mã có thể trùng giữa các chương: gắn tiền tố chương
    (C14 → CH02-C14, C14-03 → CH02-C14-03) để chương này không bao giờ ghi đè cảnh/shot của chương khác."""
    if not chapter:
        return data
    sc = lambda x: x if not x or str(x).startswith(chapter + "-") else f"{chapter}-{x}"
    for s in data.get("scenes") or []:
        s["id"], s["chapter"] = sc(s.get("id")), chapter
    for s in data.get("shots") or []:
        s["id"], s["scene"] = sc(s.get("id")), sc(s.get("scene"))
    return data


def normalizeBreakdown(data, chapter):
    """Chuẩn hóa một file bóc shot: gắn tiền tố chương; nếu cùng một cảnh có cả bản cũ không tiền tố (C151) lẫn bản mới
    có tiền tố (CH10-C151) thì bỏ bản cũ; cảnh/shot trùng mã thì giữ bản xuất hiện sau (mới hơn)."""
    if not chapter:
        return data
    pre = chapter + "-"
    fresh = {s.get("id") for s in data.get("scenes") or [] if str(s.get("id") or "").startswith(pre)} | \
            {s.get("scene") for s in data.get("shots") or [] if str(s.get("scene") or "").startswith(pre)}
    data["scenes"] = [s for s in data.get("scenes") or [] if str(s.get("id") or "").startswith(pre) or pre + str(s.get("id")) not in fresh]
    data["shots"] = [s for s in data.get("shots") or [] if str(s.get("scene") or "").startswith(pre) or pre + str(s.get("scene")) not in fresh]
    scopeIds(data, chapter)
    last = lambda items, key: list({x.get(key): x for x in items}.values())
    data["scenes"] = last(data["scenes"], "id")
    data["shots"] = last(data["shots"], "id")
    return data


@xlsxLocked
def clearShots(xlsxPath):
    """Xóa trắng dữ liệu tab CANH và SHOT_LIST (giữ công thức, định dạng) trước khi nhập lại toàn bộ."""
    wb = load_workbook(xlsxPath)
    for r in range(2, wb["CANH"].max_row + 1):
        for c in range(1, len(sceneFields) + 1):
            wb["CANH"].cell(r, c).value = None
    ws = wb["SHOT_LIST"]
    for r in range(2, ws.max_row + 1):
        for c in list(range(1, 24)) + [27, 29]:
            if c != 5:
                ws.cell(r, c).value = None
    wb.save(xlsxPath)


@xlsxLocked
def importAiJson(xlsxPath, data):
    """Ghi assets / scenes / shots (JSON do Claude/Gemini trả về) vào Sheet.
    Cảnh nào có trong JSON thì shot cũ của cảnh đó bị thay; asset/cảnh trùng mã thì cập nhật."""
    wb = load_workbook(xlsxPath)
    counts = {}

    def upsert(ws, fields, items, key="id", firstCol=1):
        existing = {ws.cell(r, firstCol).value: r for r in range(2, ws.max_row + 1) if ws.cell(r, firstCol).value}
        nextRow = max(existing.values(), default=1) + 1
        for it in items:
            r = existing.get(it.get(key))
            if r is None:
                r, nextRow = nextRow, nextRow + 1
            for i, f in enumerate(fields):
                if f and f in it:
                    ws.cell(r, firstCol + i).value = it[f] if it[f] != "" else None  # gán .value: ws.cell(r, c, None) KHÔNG xóa ô cũ
        return len(items)

    assets = data.get("assets") or [{k: c[k] for k in ("tag", "type", "name", "note") if k in c} for c in data.get("cast", [])]
    if assets:
        counts["assets"] = upsert(wb["ASSET_BIBLE"], assetFields, assets, key="tag")
    if data.get("chapters"):
        fields = ["id", "part", "title", "summary", "startMin", "endMin", None, "mood", "oddAngle"]
        counts["chapters"] = upsert(wb["DAN_Y"], fields, data["chapters"])
    if data.get("scenes"):
        counts["scenes"] = upsert(wb["CANH"], sceneFields, data["scenes"])
    if data.get("shots"):
        # shot dài hơn giới hạn một clip: tự chia đôi (C130-08 → C130-08a, C130-08b), đổi cỡ cảnh phần sau nếu được
        split = []
        for s in data["shots"]:
            try:
                st, en = float(s.get("start") or 0), float(s.get("end") or 0)
            except (TypeError, ValueError):
                split.append(s)
                continue
            if en - st <= maxClip() or en <= st:
                split.append(s)
                continue
            k = int(-(-(en - st) // maxClip()))
            step = round((en - st) / k, 2)
            for i in range(k):
                part = dict(s, id=f"{s.get('id')}{'abcdefgh'[i]}", start=round(st + i * step, 2), end=round(en if i == k - 1 else st + (i + 1) * step, 2))
                if i and s.get("line"):
                    part["line"] = ""  # thoại để ở phần đầu, tránh đọc 2 lần
                split.append(part)
        data["shots"] = split
        ws = wb["SHOT_LIST"]
        newScenes = {s["scene"] for s in data["shots"]}
        keep = []
        for r in range(2, ws.max_row + 1):
            v = ws.cell(r, 1).value
            if v and ws.cell(r, 2).value not in newScenes:
                keep.append([ws.cell(r, c).value for c in range(1, 24)] + [ws.cell(r, 27).value, ws.cell(r, 29).value])
        rows = keep + [
            [s.get(f, "") for f in shotFields[:4]] + [None] + [s.get(f, "") for f in shotFields[4:]] + ["Đã có prompt", None]
            for s in data["shots"]
        ]
        order = {sc["id"]: i for i, sc in enumerate(readRows(wb["CANH"], sceneFields))}
        rows.sort(key=lambda x: (order.get(x[1], 10**6), str(x[1]), float(x[2] or 0)))
        last = ws.max_row
        for r in range(2, max(last, len(rows) + 1) + 1):
            vals = rows[r - 2] if r - 2 < len(rows) else [None] * 25
            for c in range(1, 24):
                if c == 5:
                    continue
                v = vals[c - 1]
                ws.cell(r, c).value = None if v == "" else v
            ws.cell(r, 27).value = vals[23]
            ws.cell(r, 29).value = vals[24]
        counts["shots"] = len(data["shots"])
    wb.save(xlsxPath)
    return counts


@xlsxLocked
def importResearch(xlsxPath, data):
    """Kết quả nghiên cứu vidIQ → tab KEYWORD + research/brief.md cho bước lập dàn ý."""
    wb = load_workbook(xlsxPath)
    ws = wb["KEYWORD"]
    for row in ws.iter_rows(min_row=2, max_col=8):
        for c in row:
            c.value = None
    kws = sorted(data.get("keywords", []), key=lambda k: -(k.get("overall") or 0))
    titles = data.get("titles", [])
    topics = {t["id"]: t for t in data.get("topics", [])}
    chosen = topics.get(data.get("chosen")) or next(iter(topics.values()), {})
    for i in range(max(len(kws), len(titles))):
        k = kws[i] if i < len(kws) else {}
        t = titles[i] if i < len(titles) else {}
        note = []
        if k.get("growthPct") is not None:
            note.append(f"tăng {k['growthPct']:+g}%")
        if k.get("markets"):
            note.append(k["markets"])
        if k.get("keyword") in chosen.get("keywords", []):
            note.append("dùng cho chủ đề đã chọn")
        vals = [k.get("keyword"), k.get("monthlySearch"), k.get("competition"), k.get("overall"),
                t.get("title"), f"điểm vidIQ {t['score']}" if t else None, "x" if i == 0 and t else None, "; ".join(note) or None]
        for c, v in enumerate(vals, 1):
            ws.cell(i + 2, c, v)
    wb.save(xlsxPath)

    folder = os.path.join(os.path.dirname(xlsxPath), "research")
    os.makedirs(folder, exist_ok=True)
    byId = {k: o for o in data.get("outliers", []) for k in (o.get("videoId"), o.get("url")) if k}
    src = "tìm kiếm web" if data.get("source") == "web-search" else "vidIQ"  # vidiq / web-search
    lines = [f"# Bản tóm tắt nghiên cứu {src} ({data.get('date', '')})", ""]
    if data.get("idea"):
        lines += ["## Ý TƯỞNG GỐC CỦA NGƯỜI DÙNG", data["idea"], ""]
    lines += [
             f"Ngôn ngữ kênh: {data.get('language', '')}. Ghi chú kênh: {data.get('channel', {}).get('notes', '')}", "",
             "## CHỦ ĐỀ ĐÃ CHỌN", f"- {chosen.get('topic', '')} (điểm {chosen.get('score', '')}, mục tiêu {chosen.get('targetMinutes', 90)} phút)",
             f"- Góc kể: {chosen.get('angle', '')}", f"- Vì sao: {chosen.get('why', '')}",
             f"- Từ khóa: {', '.join(chosen.get('keywords', []))}", "", "## TIÊU ĐỀ ĐỀ XUẤT (dòng đầu là tiêu đề chọn)"]
    lines += [f"- {t['title']} (điểm {t.get('score', '')})" for t in titles]
    if data.get("competitors"):
        lines += ["", "## ĐỐI THỦ ĐANG LÀM GÌ (video mới nhất)"]
        lines += [f"- {c.get('handle', '')}: chủ đề {', '.join(c.get('recentTopics') or [])}; từ khóa {', '.join(c.get('recentKeywords') or [])}"
                  + (f" ({c['note']})" if c.get("note") else "") for c in data["competitors"]]
    lines += ["", "## VIDEO ĐỐI THỦ ĐANG NỔI (tránh kể giống hệt)"]
    lines += [f"- {o['title']} · {o.get('channel', '')} · {o.get('views') or 0:,} view · {o.get('breakout') or '?'}x · {o.get('duration', '')}"
              for o in [byId[v] for v in chosen.get("evidence", []) if v in byId] or data.get("outliers", [])[:5]]
    lines += ["", "## CHỦ ĐỀ DỰ PHÒNG"] + [f"- {t['id']}: {t['topic']} (điểm {t.get('score', '')})" for t in topics.values() if t is not chosen]
    brief = os.path.join(folder, "brief.md")
    open(brief, "w", encoding="utf-8").write("\n".join(lines) + "\n")
    return dict(keywords=len(kws), titles=len(titles), topic=chosen.get("topic", ""), brief=brief)


def writeChapterOutlines(folder, data):
    """Từ JSON dàn ý cả phim, tạo kichBan/dan_y_CHxx.md cho từng chương (đầu vào của bước viết kịch bản)."""
    film = data.get("film", {})
    cast = "\n".join(f"- `{c['tag']}`: {c.get('name', '')} – {c.get('note', '')}" for c in data.get("cast", []))
    allCh = "\n".join(f"- {c['id']} ({c.get('part', '')}, phút {c.get('startMin')}–{c.get('endMin')}): {c.get('title', '')}" for c in data.get("chapters", []))
    out = []
    for c in data.get("chapters", []):
        path = os.path.join(folder, "kichBan", f"dan_y_{c['id']}.md")
        dur = (c.get("endMin") or 0) - (c.get("startMin") or 0)
        txt = (f"# DÀN Ý {c['id']}: {c.get('title', '')}\n\nPhim: {film.get('title', '')}\nLogline: {film.get('logline', '')}\n"
               f"Góc kể: {film.get('angle', '')}\n\n## Chương này\n- Phần: {c.get('part', '')}\n- Thời lượng: khoảng {dur:g} phút "
               f"(phút {c.get('startMin')}–{c.get('endMin')})\n- Cảm xúc: {c.get('mood', '')}\n- Góc lạ bắt buộc: {c.get('oddAngle', '')}\n\n"
               f"{c.get('summary', '')}\n\nKhoảnh khắc hình ảnh mạnh:\n" + "\n".join(f"- {m}" for m in c.get("keyMoments", []))
               + f"\n\n## Nhân vật, bối cảnh (ANCHOR_TAG)\n{cast}\n\n## Mạch cả phim\n{allCh}\n")
        open(path, "w", encoding="utf-8").write(txt)
        out.append(path)
    return out


# ---------- ghép prompt ----------
def join(sep, *parts):
    """Nối các phần khác rỗng; với dấu nối ',' hoặc '.' thì bỏ dấu chấm cuối từng phần để không bị lặp dấu."""
    strip = sep.strip() in (",", ".", "·", ";")
    return sep.join(str(p).strip().rstrip(".") if strip else str(p).strip()
                    for p in parts if p not in (None, "") and str(p).strip())


class Composer:
    def __init__(self, film, lib):
        self.film, self.lib, self.style = film, lib, film["style"]
        self.sceneById = {s["id"]: s for s in film["scenes"]}

    def code(self, shot, field):
        return self.lib.get(shot.get(field), {}).get("prompt", "")

    def anchor(self, tag):
        a = self.film["assets"].get(tag)
        return a["anchor"] if a and a.get("anchor") else ""

    def location(self, shot):
        sc = self.sceneById.get(shot["scene"], {})
        return self.anchor(sc.get("location", ""))

    def image(self, s):
        c = lambda f: self.code(s, f)
        return join(", ", c("size"), c("angle"), c("lens"), c("depth"), self.anchor(s["char1"]), self.anchor(s["char2"]),
                    s["action"], s["env"], self.location(s), c("light"), c("fx"), self.style["IMG_SUFFIX"])

    def video(self, s):
        c = lambda f: self.code(s, f)
        sound = f"Sound: {s['sfx']}" if s.get("sfx") else ""
        return join(". ", join(", ", c("size"), c("angle"), c("move")),
                    join(", ", self.anchor(s["char1"]), self.anchor(s["char2"]), s["action"]),
                    join(", ", s["env"], c("light"), c("fx")), c("speed"), sound, self.style["VID_SUFFIX"]) + "."

    def combined(self, sceneId, shots):
        """Prompt Veo một lần tạo cho cả cảnh (≤ 8s) với mốc thời gian từng micro-shot."""
        sc = self.sceneById.get(sceneId, {})
        seen, pieces = set(), []
        for s in shots:
            c = lambda f: self.code(s, f)
            chars = []
            for t in (s["char1"], s["char2"]):
                if t:
                    chars.append(t if t in seen else self.anchor(t))
                    seen.add(t)
            stamp = f"[{mmss(s['start'])}-{mmss(s['end'])}]"
            pieces.append(f"{stamp} {join(', ', c('size'), c('angle'), c('move'), c('lens'))}: "
                          f"{join(', ', *chars, s['action'], c('light'), c('fx'), c('speed'))}.")
        sfx = join("; ", *[s["sfx"] for s in shots])
        return join(" ", self.style["COMBINED_PREFIX"], f"Setting: {self.anchor(sc.get('location', ''))}.",
                    *pieces, f"Sound: {sfx}." if sfx else "", self.style["VID_SUFFIX"]) + "."


def mmss(sec):
    sec = float(sec)
    m, s = divmod(sec, 60)
    return f"{int(m):02d}:{s:04.1f}" if s % 1 else f"{int(m):02d}:{int(s):02d}"


def hhmmss(sec):
    h, r = divmod(int(round(sec)), 3600)
    return f"{h}:{r // 60:02d}:{r % 60:02d}"


# ---------- kiểm tra quy tắc ----------
def maxClip():
    try:
        return float(os.environ.get("FLOW_CLIP_SECONDS") or 8)
    except ValueError:
        return 8.0


def checkRules(film, lib):
    errors, warns = [], []
    tags = set(film["assets"])
    sceneIds = {s["id"] for s in film["scenes"]}
    byScene = defaultdict(list)
    seenIds = set()
    for sc in film["scenes"]:
        ch = sc.get("chapter") or ""
        if ch and not str(sc["id"]).startswith(ch + "-") and f"{ch}-{sc['id']}" in sceneIds:
            errors.append(f"{ch}-{sc['id']}: cảnh bị nhân đôi (còn bản cũ mã {sc['id']} không tiền tố chương). Chạy: film.py cleanshots")
    for s in film["shots"]:
        byScene[s["scene"]].append(s)
        if s["id"] in seenIds:
            errors.append(f"{s['id']}: mã shot bị trùng trong SHOT_LIST")
        seenIds.add(s["id"])
        if s["scene"] not in sceneIds:
            errors.append(f"{s['id']}: cảnh {s['scene']} chưa có trong tab CANH")
        for f in codeFields:
            v = s.get(f)
            if v and (v not in lib or not v.startswith(codePrefix[f] + "-")):
                errors.append(f"{s['id']}: mã {f} '{v}' không có trong thư viện")
        for f in ("char1", "char2", "speaker"):
            v = s.get(f)
            if v and re.search(r"[\s,;/+]", str(v).strip()):
                errors.append(f"{s['id']}: ô {f} chứa nhiều tag '{v}'. Mỗi ô chỉ MỘT tag nhân vật; bối cảnh đã nằm ở cột location của cảnh, đạo cụ tả trong action")
            elif v and v != "NARRATOR" and v not in tags:
                errors.append(f"{s['id']}: tag '{v}' chưa có trong ASSET_BIBLE")
        for f in ("size", "angle", "move"):
            if not s.get(f):
                warns.append(f"{s['id']}: thiếu {f}")
        d = s["end"] - s["start"]
        if d <= 0:
            errors.append(f"{s['id']}: thời lượng {d}s không hợp lệ")
        elif d > maxClip():
            errors.append(f"{s['id']}: dài {d:g}s > {maxClip():g}s (giới hạn mỗi clip Flow/Veo)")
        if s.get("audioType") == "THOẠI" and not s.get("speaker"):
            errors.append(f"{s['id']}: có thoại nhưng thiếu người nói")
    for sc in film["scenes"]:
        shots = sorted(byScene.get(sc["id"], []), key=lambda x: x["start"])
        if not shots:
            warns.append(f"{sc['id']}: cảnh chưa có micro-shot")
            continue
        if sc.get("location") and sc["location"] not in tags:
            errors.append(f"{sc['id']}: bối cảnh '{sc['location']}' chưa có trong ASSET_BIBLE (mỗi cảnh chỉ một tag bối cảnh)")
        elif not film["assets"].get(sc.get("location"), {}).get("anchor"):
            warns.append(f"{sc['id']}: bối cảnh '{sc.get('location')}' chưa có anchor prompt")
        if len({s["size"] for s in shots}) < 3 and len(shots) >= 3:
            warns.append(f"{sc['id']}: chỉ có {len({s['size'] for s in shots})} cỡ cảnh (cần ≥ 3)")
        total = shots[-1]["end"] - shots[0]["start"]
        if sc.get("mode") == "Gộp" and total > maxClip() and os.environ.get("SPLIT_SHOTS", "on").strip().lower() == "off":
            errors.append(f"{sc['id']}: cảnh Gộp dài {total:g}s > {maxClip():g}s, chuyển sang Tách hoặc cắt bớt")
        for a, b in zip(shots, shots[1:]):
            if a["size"] == b["size"] and a["angle"] == b["angle"]:
                warns.append(f"{a['id']} → {b['id']}: lặp cùng cỡ cảnh + góc máy")
            if abs(a["end"] - b["start"]) > 0.01:
                warns.append(f"{a['id']} → {b['id']}: {'hở' if b['start'] > a['end'] else 'chồng'} thời gian")
        run = 1
        for a, b in zip(shots, shots[1:]):
            run = run + 1 if a["move"] == b["move"] and b["move"] != "MV-STATIC" else 1
            if run == 4:
                warns.append(f"{b['id']}: chuyển động {b['move']} lặp quá 3 shot liền")
    chapterOf = {s["id"]: s["chapter"] for s in film["scenes"]}
    used = defaultdict(set)
    for s in film["shots"]:
        used[chapterOf.get(s["scene"])].update(s.get(f) for f in codeFields)
    for ch in {s["chapter"] for s in film["scenes"]}:
        if not used[ch] & oddCodes:
            warns.append(f"{ch}: chưa có góc lạ nào ({', '.join(sorted(oddCodes))})")
    return errors, warns


# ---------- xuất file ----------
def voiceFromEnv(tag):
    """voice_id dự phòng từ mục Công cụ của app: VOICE_NARRATOR và VOICE_MAP (mỗi dòng TAG=voice_id)."""
    if tag == "NARRATOR" and os.environ.get("VOICE_NARRATOR"):
        return os.environ["VOICE_NARRATOR"].strip()
    for line in os.environ.get("VOICE_MAP", "").splitlines():
        k, _, v = line.partition("=")
        if k.strip() == tag:
            return v.strip()
    return ""


def flowHeader():
    e = lambda k: os.environ.get(k, "").strip()
    bits = [f"Model: {e('FLOW_MODEL')}" if e("FLOW_MODEL") else "", f"Tỉ lệ: {e('FLOW_ASPECT')}" if e("FLOW_ASPECT") else "",
            f"Tối đa {e('FLOW_CLIP_SECONDS')}s/clip" if e("FLOW_CLIP_SECONDS") else ""]
    bits = [b for b in bits if b]
    return f"Cài đặt Flow: {' · '.join(bits)}" if bits else ""

@xlsxLocked
def build(xlsxPath, outDir):
    lib = loadLibrary()
    film = loadFilm(xlsxPath)
    comp = Composer(film, lib)
    os.makedirs(os.path.join(outDir, "flow"), exist_ok=True)
    errors, warns = checkRules(film, lib)

    byScene = defaultdict(list)
    for s in film["shots"]:
        byScene[s["scene"]].append(s)
    order = [sc["id"] for sc in film["scenes"] if sc["id"] in byScene] + [k for k in byScene if k not in comp.sceneById]

    records, offset, filmTime = [], 0.0, {}
    for sid in order:
        shots = sorted(byScene[sid], key=lambda x: x["start"])
        base = shots[0]["start"]
        for s in shots:
            filmTime[s["id"]] = offset + s["start"] - base
            records.append(dict(
                scene_id=sid, shot_id=s["id"], film_time=hhmmss(filmTime[s["id"]]),
                duration_sec=round(s["end"] - s["start"], 2),
                shot_type=lib.get(s["size"], {}).get("name", ""),
                audio_type=s["audioType"], speaker_id=s["speaker"] or ("NARRATOR" if s["audioType"] == "NARRATOR" else ""),
                dialogue_or_vo=s["line"], sfx=s["sfx"], pause_after_sec=s["pause"],
                image_prompt=comp.image(s), video_motion_prompt=comp.video(s),
            ))
        offset += shots[-1]["end"] - base

    # 1. Flow: mỗi cảnh một file, sẵn để dán
    flowAll = []
    for sid in order:
        sc = comp.sceneById.get(sid, {})
        shots = sorted(byScene[sid], key=lambda x: x["start"])
        lines = [f"# {sid} · {sc.get('summary', '')} · {sc.get('mode', 'Tách')} · {len(shots)} shot", flowHeader(), ""]
        # SPLIT_SHOTS=on (mặc định): mỗi micro-shot một clip riêng có ảnh khung riêng, góc và cỡ cảnh riêng
        if sc.get("mode") == "Gộp" and os.environ.get("SPLIT_SHOTS", "on").strip().lower() == "off":
            p = comp.combined(sid, shots)
            lines += ["## PROMPT VIDEO GỘP (dán 1 lần vào Flow, 8s)", p, "",
                      "## ẢNH KEYFRAME (frame đầu, dùng Frames to Video)", comp.image(shots[0]), ""]
            flowAll.append((sid, p, comp.image(shots[0])))
        else:
            for s in shots:
                lines += [f"## {s['id']} ({s['end'] - s['start']:g}s)", "ẢNH:", comp.image(s), "", "VIDEO:", comp.video(s), ""]
                flowAll.append((s["id"], comp.video(s), comp.image(s)))
        open(os.path.join(outDir, "flow", f"{sid}.txt"), "w", encoding="utf-8").write("\n".join(lines))

    clipList = []
    for cid, prompt, image in flowAll:
        sid = cid if cid in byScene else cid.rsplit("-", 1)[0]
        sh = byScene[sid] if cid == sid else [x for x in byScene[sid] if x["id"] == cid]
        tags = {x.get(k) for x in sh for k in ("char1", "char2")} | {comp.sceneById.get(sid, {}).get("location")}
        clipList.append(dict(id=cid, scene=sid, chapter=comp.sceneById.get(sid, {}).get("chapter", ""),
                             seconds=round(sum(x["end"] - x["start"] for x in sh), 2), prompt=prompt,
                             image=re.sub(r"\s*--ar\s+\S+", "", image),
                             shots=[x["id"] for x in sh], tags=sorted(t for t in tags if t and t in film["assets"])))
    json.dump(clipList, open(os.path.join(outDir, "clips.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    with open(os.path.join(outDir, "video_prompts.txt"), "w", encoding="utf-8") as f:
        f.write("\n\n".join(p for _, p, _ in flowAll) + "\n")
    with open(os.path.join(outDir, "image_prompts.txt"), "w", encoding="utf-8") as f:
        f.write("\n\n".join(r["image_prompt"] for r in records) + "\n")

    # 2. Bảng tổng (mở bằng Sheets/Excel) + JSON theo schema style guide
    with open(os.path.join(outDir, "prompts.csv"), "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(records[0].keys()) if records else ["shot_id"])
        w.writeheader()
        w.writerows(records)
    json.dump(records, open(os.path.join(outDir, "shots.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=2)

    # 3. Canva Bulk Create
    vi = lambda code: lib.get(code, {}).get("name", "")
    with open(os.path.join(outDir, "canva_bulk_create.csv"), "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["SHOT", "CANH", "THOI_LUONG", "MAY_QUAY", "ANH_SANG", "NOI_DUNG", "THOAI", "SFX", "PROMPT"])
        for sid in order:
            for s in sorted(byScene[sid], key=lambda x: x["start"]):
                w.writerow([s["id"], sid, f"{s['end'] - s['start']:g}s", join(" · ", vi(s["size"]), vi(s["angle"]), vi(s["move"])),
                            vi(s["light"]), s["action"], s["line"], s["sfx"], comp.video(s)])

    # 4. ElevenLabs: danh sách câu thoại / dẫn chuyện theo thời gian phim
    with open(os.path.join(outDir, "voice_lines.csv"), "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["stt", "shot_id", "film_time", "speaker", "voice_id", "text", "pause_after_sec", "file_name"])
        n = 0
        for r in records:
            if r["dialogue_or_vo"]:
                n += 1
                spk = r["speaker_id"] or "NARRATOR"
                vid = film["assets"].get(spk, {}).get("voiceId", "") or film["style"].get(f"VOICE_{spk}", "") or voiceFromEnv(spk)
                w.writerow([n, r["shot_id"], r["film_time"], spk, vid, r["dialogue_or_vo"], r["pause_after_sec"],
                            f"{n:04d}_{r['shot_id']}_{spk}.mp3"])

    # 5. Báo cáo
    total = offset
    rep = [f"# Báo cáo pipeline: {os.path.basename(xlsxPath)}", "",
           f"- Cảnh: {len(order)} · Micro-shot: {len(film['shots'])} · Tổng thời lượng: {hhmmss(total)}",
           f"- Clip cần tạo trên Flow: {len(flowAll)} (cảnh Gộp tính 1 clip)",
           f"- Lỗi: {len(errors)} · Cảnh báo: {len(warns)}", ""]
    if film["style"].get("NEGATIVE"):
        rep += ["Negative (dán vào ô loại trừ nếu công cụ hỗ trợ):", "", film["style"]["NEGATIVE"], ""]
    rep += ["## Lỗi (phải sửa)", ""] + [f"- {e}" for e in errors] + ["", "## Cảnh báo (nên xem)", ""] + [f"- {x}" for x in warns]
    open(os.path.join(outDir, "report.md"), "w", encoding="utf-8").write("\n".join(rep) + "\n")
    return dict(scenes=len(order), shots=len(film["shots"]), clips=len(flowAll), seconds=total, errors=errors, warns=warns)
