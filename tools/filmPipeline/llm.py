"""Gọi Claude hoặc Gemini qua HTTP (không cần cài SDK). Khóa API lấy từ biến môi trường."""
import json, os, re, urllib.request


def post(url, headers, body, timeout=900):
    req = urllib.request.Request(url, data=json.dumps(body).encode(), headers={"content-type": "application/json", **headers})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read())


def callClaude(system, user):
    key = os.environ.get("ANTHROPIC_API_KEY") or exit("Chưa có khóa Claude: nhập trong ⚙ Cài đặt của app (hoặc biến môi trường ANTHROPIC_API_KEY)")
    res = post("https://api.anthropic.com/v1/messages",
               {"x-api-key": key, "anthropic-version": "2023-06-01"},
               {"model": os.environ.get("CLAUDE_MODEL", "claude-opus-5-5"), "max_tokens": 32000,
                "system": system, "messages": [{"role": "user", "content": user}]})
    return "".join(b.get("text", "") for b in res["content"])


def callGemini(system, user):
    key = os.environ.get("GEMINI_API_KEY") or exit("Chưa có khóa Gemini: nhập trong ⚙ Cài đặt của app (hoặc biến môi trường GEMINI_API_KEY)")
    model = os.environ.get("GEMINI_MODEL", "gemini-2.5-pro")
    res = post(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
               {"x-goog-api-key": key},
               {"systemInstruction": {"parts": [{"text": system}]},
                "contents": [{"role": "user", "parts": [{"text": user}]}]})
    return "".join(p.get("text", "") for p in res["candidates"][0]["content"]["parts"])


def extractJson(text):
    """Lấy khối JSON từ câu trả lời (chịu được ```json ... ``` và chữ thừa)."""
    m = re.search(r"```(?:json)?\s*(\{.*\})\s*```", text, re.S)
    raw = m.group(1) if m else text[text.find("{"): text.rfind("}") + 1]
    return json.loads(raw)
