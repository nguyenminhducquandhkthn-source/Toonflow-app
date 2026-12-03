"""Gọi Claude hoặc Gemini qua HTTP (không cần cài SDK). Khóa API lấy từ biến môi trường."""
import json, os, re, time, urllib.error, urllib.request


def post(url, headers, body, timeout=900):
    req = urllib.request.Request(url, data=json.dumps(body).encode(), headers={"content-type": "application/json", **headers})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read())


def callClaude(system, user, search=False):
    """search=True: cho Claude dùng công cụ tìm kiếm web phía máy chủ Anthropic."""
    key = os.environ.get("ANTHROPIC_API_KEY") or exit("Chưa có khóa Claude: nhập trong 🧰 Công cụ của app (hoặc biến môi trường ANTHROPIC_API_KEY)")
    body = {"model": os.environ.get("CLAUDE_MODEL") or "claude-opus-5-5", "max_tokens": 32000,
            "system": system, "messages": [{"role": "user", "content": user}]}
    if search:
        body["tools"] = [{"type": "web_search_20250305", "name": "web_search", "max_uses": 10}]
    res = post("https://api.anthropic.com/v1/messages", {"x-api-key": key, "anthropic-version": "2023-06-01"}, body)
    if res.get("stop_reason") == "max_tokens":
        print("Cảnh báo: câu trả lời của Claude bị cắt vì quá dài.")
    texts = [b.get("text", "") for b in res["content"] if b.get("type") == "text"]
    return texts[-1] if search and texts else "".join(texts)


def callGemini(system, user, search=False):
    """search=True: bật Google Search grounding."""
    key = os.environ.get("GEMINI_API_KEY") or exit("Chưa có khóa Gemini: nhập trong 🧰 Công cụ của app (hoặc biến môi trường GEMINI_API_KEY)")
    model = os.environ.get("GEMINI_MODEL") or "gemini-2.5-pro"
    body = {"systemInstruction": {"parts": [{"text": system}]},
            "contents": [{"role": "user", "parts": [{"text": user}]}],
            "generationConfig": {"maxOutputTokens": 65536}}
    if search:
        body["tools"] = [{"google_search": {}}]
    res = post(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent", {"x-goog-api-key": key}, body)
    cand = res["candidates"][0]
    if cand.get("finishReason") == "MAX_TOKENS":
        print("Cảnh báo: câu trả lời của Gemini bị cắt vì quá dài.")
    return "".join(p.get("text", "") for p in cand["content"]["parts"])


def call(api, system, user, search=False):
    """Gọi AI đã chọn; tự thử lại 1 lần nếu lỗi mạng/quá tải."""
    fn = callClaude if api == "claude" else callGemini
    for attempt in (1, 2):
        try:
            return fn(system, user, search)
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
