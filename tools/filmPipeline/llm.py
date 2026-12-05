"""Gọi Claude hoặc Gemini qua HTTP (không cần cài SDK). Khóa API lấy từ biến môi trường."""
import json, os, re, time, urllib.error, urllib.request


def post(url, headers, body, timeout=900):
    req = urllib.request.Request(url, data=json.dumps(body).encode(), headers={"content-type": "application/json", **headers})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read())


GEMINI_FALLBACK = ["gemini-3.5-flash", "gemini-flash-latest"]


class GeminiQuota(SystemExit):
    """Gemini hết hạn mức (vd gói miễn phí 20 lượt/ngày): chờ vài giờ, thử lại liên tục vô ích."""
    def __init__(self, msg, wait):
        super().__init__(msg)
        self.wait = wait


def quotaWait(body):
    """Đọc lỗi 429 của Gemini: trả số giây phải chờ nếu là hết hạn mức dài (theo ngày/gói miễn phí), không thì None."""
    m = re.search(r'"retryDelay"\s*:\s*"(\d+(?:\.\d+)?)s"', body)
    wait = float(m.group(1)) if m else 0
    if wait >= 600 or "PerDay" in body:
        return max(wait, 3600) if "PerDay" in body else wait
    return None


def geminiPost(model, key, body, timeout=900):
    """Gọi Gemini; model đã bị Google ngừng (HTTP 404) thì tự chuyển sang model mới hơn và báo một dòng."""
    tried = []
    for m in [model] + [x for x in GEMINI_FALLBACK if x != model]:
        try:
            res = post(f"https://generativelanguage.googleapis.com/v1beta/models/{m}:generateContent", {"x-goog-api-key": key}, body, timeout)
            if tried:
                print(f"   (model Gemini {', '.join(tried)} không còn dùng được, đã dùng {m}; nên đổi trong ⚙ Cài đặt)")
            return res
        except urllib.error.HTTPError as e:
            if e.code == 429:
                body = e.read().decode(errors="ignore")
                wait = quotaWait(body)
                if wait is not None:
                    free = "free_tier" in body
                    raise GeminiQuota(f"Hết lượt Gemini{' (khóa đang ở gói MIỄN PHÍ)' if free else ''}, Google báo chờ khoảng "
                                      f"{max(1, round(wait / 3600))} giờ.", wait)
                raise urllib.error.HTTPError(e.url, e.code, e.msg, e.headers, __import__("io").BytesIO(body.encode()))
            if e.code != 404:
                raise
            tried.append(m)
    raise RuntimeError(f"Không model Gemini nào dùng được ({', '.join(tried)}). Đổi model trong ⚙ Cài đặt.")


VIDIQ_MCP = "https://mcp.vidiq.com/mcp"
onUsage = None  # hàm (api, token_vào, token_ra) để cộng chi phí cho agent đang làm


def usage(api, tokIn, tokOut):
    if onUsage:
        try:
            onUsage(api, tokIn or 0, tokOut or 0)
        except Exception:
            pass


def mcpServers():
    """Các máy chủ MCP Claude được dùng khi nghiên cứu (hiện là vidIQ, nếu đã nhập khóa)."""
    key = os.environ.get("VIDIQ_API_KEY", "").strip()
    return [{"type": "url", "url": VIDIQ_MCP, "name": "vidiq", "authorization_token": key}] if key else []


def mcpCall(url, token, tool, args):
    """Gọi thẳng một công cụ MCP qua HTTP (dùng để kiểm tra khóa vidIQ)."""
    hdr = {"authorization": f"Bearer {token}", "accept": "application/json, text/event-stream", "content-type": "application/json"}

    def rpc(body, sid=None):
        h = dict(hdr, **({"mcp-session-id": sid} if sid else {}))
        with urllib.request.urlopen(urllib.request.Request(url, data=json.dumps(body).encode(), headers=h), timeout=60) as r:
            raw, sid = r.read().decode(), r.headers.get("mcp-session-id") or sid
        if raw.lstrip().startswith("{"):
            return json.loads(raw), sid
        datas = [l[5:].strip() for l in raw.splitlines() if l.startswith("data:")]
        return (json.loads(datas[-1]) if datas else {}), sid

    _, sid = rpc({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {
        "protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "RocesFilm", "version": "1"}}})
    try:
        rpc({"jsonrpc": "2.0", "method": "notifications/initialized"}, sid)
    except Exception:
        pass
    res, _ = rpc({"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": tool, "arguments": args}}, sid)
    if "error" in res:
        raise RuntimeError(res["error"].get("message", res["error"]))
    return "".join(c.get("text", "") for c in res.get("result", {}).get("content", []))


def callClaude(system, user, search=False, mcp=None):
    """search=True: cho Claude dùng tìm kiếm web phía máy chủ Anthropic. mcp: danh sách máy chủ MCP (vd vidIQ)."""
    key = os.environ.get("ANTHROPIC_API_KEY") or exit("Chưa có khóa Claude: nhập trong 🧰 Công cụ của app (hoặc biến môi trường ANTHROPIC_API_KEY)")
    body = {"model": os.environ.get("CLAUDE_MODEL") or "claude-opus-5-5", "max_tokens": 32000,
            "system": system, "messages": [{"role": "user", "content": user}]}
    headers = {"x-api-key": key, "anthropic-version": "2023-06-01"}
    tools = []
    if search:
        tools.append({"type": "web_search_20250305", "name": "web_search", "max_uses": 10})
    if mcp:
        body["mcp_servers"] = mcp
        tools += [{"type": "mcp_toolset", "mcp_server_name": m["name"]} for m in mcp]
        headers["anthropic-beta"] = "mcp-client-2025-11-20"
    if tools:
        body["tools"] = tools
    content = []
    for _ in range(6):  # công cụ phía máy chủ có thể trả pause_turn: gửi lại để Claude làm tiếp
        res = post("https://api.anthropic.com/v1/messages", headers, body)
        u = res.get("usage", {})
        usage("claude", u.get("input_tokens"), u.get("output_tokens"))
        content += res["content"]
        for b in res["content"]:
            if b.get("type") == "mcp_tool_use":
                print(f"   vidIQ: {b.get('name')}", flush=True)
            elif b.get("type") == "server_tool_use":
                print(f"   tìm web: {json.dumps(b.get('input', {}), ensure_ascii=False)[:120]}", flush=True)
        if res.get("stop_reason") != "pause_turn":
            break
        body["messages"] = body["messages"][:1] + [{"role": "assistant", "content": content}]
    if res.get("stop_reason") == "max_tokens":
        print("Cảnh báo: câu trả lời của Claude bị cắt vì quá dài.")
    texts = [b.get("text", "") for b in content if b.get("type") == "text"]
    return texts[-1] if tools and texts else "".join(texts)


def callGemini(system, user, search=False):
    """search=True: bật Google Search grounding."""
    key = os.environ.get("GEMINI_API_KEY") or exit("Chưa có khóa Gemini: nhập trong 🧰 Công cụ của app (hoặc biến môi trường GEMINI_API_KEY)")
    model = os.environ.get("GEMINI_MODEL") or "gemini-3.5-flash"
    body = {"systemInstruction": {"parts": [{"text": system}]},
            "contents": [{"role": "user", "parts": [{"text": user}]}],
            "generationConfig": {"maxOutputTokens": 65536}}
    if search:
        body["tools"] = [{"google_search": {}}]
    res = geminiPost(model, key, body)
    u = res.get("usageMetadata", {})
    usage("gemini", u.get("promptTokenCount"), (u.get("candidatesTokenCount") or 0) + (u.get("thoughtsTokenCount") or 0))
    cand = res["candidates"][0]
    if cand.get("finishReason") == "MAX_TOKENS":
        print("Cảnh báo: câu trả lời của Gemini bị cắt vì quá dài.")
    return "".join(p.get("text", "") for p in cand["content"]["parts"])


def claudeVision(system, parts, maxTokens=4096, model=None):
    """Claude xem ảnh. parts: danh sách ("text", chuỗi) hoặc ("image", đường dẫn). Ảnh được thu về cạnh dài 1568px JPEG."""
    import base64, io
    from PIL import Image
    key = os.environ.get("ANTHROPIC_API_KEY") or exit("Chưa có khóa Claude để Phòng Duyệt xem ảnh.")
    content = []
    for kind, v in parts:
        if kind == "text":
            content.append({"type": "text", "text": v})
            continue
        im = Image.open(v)
        im = im.convert("RGB")
        im.thumbnail((1568, 1568))
        buf = io.BytesIO()
        im.save(buf, "JPEG", quality=88)
        content.append({"type": "image", "source": {"type": "base64", "media_type": "image/jpeg",
                                                    "data": base64.b64encode(buf.getvalue()).decode()}})
    body = {"model": model or os.environ.get("REVIEW_CLAUDE_MODEL") or "claude-sonnet-5-5", "max_tokens": maxTokens,
            "system": system, "messages": [{"role": "user", "content": content}]}
    res = post("https://api.anthropic.com/v1/messages", {"x-api-key": key, "anthropic-version": "2023-06-01"}, body, 300)
    u = res.get("usage", {})
    usage("claude", u.get("input_tokens"), u.get("output_tokens"))
    return "".join(b.get("text", "") for b in res["content"] if b.get("type") == "text")


def pickBest(paths, desc, video=False):
    """So các bản Flow vừa làm, trả chỉ số bản tốt nhất (0-based). Dùng Claude (nhanh, rẻ); video thì so 3 khung hình mỗi bản."""
    import shutil, subprocess, tempfile, threading
    if not os.environ.get("ANTHROPIC_API_KEY"):
        return 0
    parts = [("text", "Choose the best version for a cinematic film. Criteria in order: matches the description, correct characters/costume "
                      "vs. the description, no deformities or extra limbs, no text/watermark, composition and lighting quality.")]
    tmpd = tempfile.mkdtemp(prefix=f"rf_pick_{threading.get_ident()}_")
    try:
        for i, p in enumerate(paths):
            parts.append(("text", f"VERSION {i + 1}:"))
            if not video:
                parts.append(("image", p))
                continue
            ff = shutil.which("ffmpeg")
            if not ff:
                return 0
            for k, pos in enumerate((["-ss", "0.5"], ["-ss", "2.5"], ["-sseof", "-0.5"])):
                f = os.path.join(tmpd, f"v{i}_{k}.jpg")
                subprocess.run([ff, "-y", "-loglevel", "error"] + pos + ["-i", p, "-frames:v", "1", "-vf", "scale=-2:480", f],
                               timeout=120, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
                if os.path.exists(f):
                    parts.append(("image", f))
        parts.append(("text", f"DESCRIPTION:\n{desc[:3000]}\n\nReply with JSON only: {{\"best\": <version number>, \"why\": \"<short>\"}}"))
        raw = claudeVision("You compare AI-generated film shots and pick the best one.", parts, 300,
                           model=os.environ.get("PICK_MODEL") or "claude-haiku-5-5")
        n = int(extractJson(raw).get("best") or 1) - 1
        return n if 0 <= n < len(paths) else 0
    finally:
        shutil.rmtree(tmpd, ignore_errors=True)


def call(api, system, user, search=False, mcp=None):
    """Gọi AI đã chọn; tự thử lại 1 lần nếu lỗi mạng/quá tải. mcp chỉ dùng với Claude."""
    for attempt in (1, 2):
        try:
            return callClaude(system, user, search, mcp) if api == "claude" else callGemini(system, user, search)
        except GeminiQuota:
            raise
        except urllib.error.HTTPError as e:
            detail = e.read().decode(errors="ignore")[:500]
            if attempt == 2 or e.code not in (429, 500, 502, 503, 529):
                raise SystemExit(f"{api} báo lỗi {e.code}: {detail}")
            print(f"{api} bận ({e.code}), thử lại sau 20 giây…")
            time.sleep(20)
        except (urllib.error.URLError, TimeoutError) as e:
            if attempt == 2:
                raise SystemExit(f"Không kết nối được {api}: {e}")
            print(f"Lỗi mạng ({e}), thử lại sau 20 giây…")
            time.sleep(20)


def extractJson(text):
    """Lấy khối JSON từ câu trả lời (chịu được ```json ... ``` và chữ thừa)."""
    m = re.search(r"```(?:json)?\s*(\{.*\})\s*```", text, re.S)
    raw = m.group(1) if m else text[text.find("{"): text.rfind("}") + 1]
    return json.loads(raw)
