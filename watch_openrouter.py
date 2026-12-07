import json
import os
import urllib.request

BOT_TOKEN = os.environ["TELEGRAM_BOT_TOKEN"].strip()
CHAT_ID = os.environ["TELEGRAM_CHAT_ID"].strip()
STATE_FILE = "seen.json"

OPENROUTER_API = "https://openrouter.ai" + "/api/v1/models"
TELEGRAM_API = "https://" + "api.telegram.org" + "/bot" + BOT_TOKEN + "/sendMessage"

def send_tg(text):
    payload = json.dumps({
        "chat_id": CHAT_ID,
        "text": text.strip(),
        "parse_mode": "Markdown",
    }).encode("utf-8")
    tg_req = urllib.request.Request(
        TELEGRAM_API,
        data=payload,
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(tg_req, timeout=20) as r:
        print("Telegram status:", r.status, r.read().decode("utf-8"))

def fmt_ctx(tokens):
    if not tokens:
        return "N/A"
    if tokens >= 1_000_000:
        return f"{tokens / 1_000_000:.2f}M".rstrip("0").rstrip(".")
    return f"{round(tokens / 1000)}K"

def fmt_price(per_token_str):
    try:
        per_m = float(per_token_str) * 1_000_000
        return "$0" if per_m == 0 else f"${per_m:.2f}".rstrip("0").rstrip(".")
    except (TypeError, ValueError):
        return "?"

def is_free_or_stealth(m):
    mid = m.get("id", "")
    if mid.endswith(":free") or mid.startswith("stealth/"):
        return True
    pricing = m.get("pricing") or {}
    try:
        return float(pricing.get("prompt", -1)) == 0 and float(pricing.get("completion", -1)) == 0
    except (TypeError, ValueError):
        return False

def format_model(m):
    name = m.get("name", m["id"]).replace("*", "").replace("_", "-")
    mid = m["id"]
    ctx = fmt_ctx(m.get("context_length"))

    pricing = m.get("pricing") or {}
    in_price = fmt_price(pricing.get("prompt"))
    out_price = fmt_price(pricing.get("completion"))

    arch = m.get("architecture") or {}
    in_mod = "+".join(arch.get("input_modalities") or ["text"])
    out_mod = "+".join(arch.get("output_modalities") or ["text"])

    params = m.get("supported_parameters") or []
    opts = ", ".join(params) if params else "standard"

    return (
        f"• *{name}* (`{mid}`)\n"
        f"  Context: {ctx} | Price: {in_price}/{out_price} per 1M\n"
        f"  I/O: {in_mod} -> {out_mod}\n"
        f"  Options: {opts}"
    )

api_req = urllib.request.Request(
    OPENROUTER_API,
    headers={"User-Agent": "Mozilla/5.0 (OpenRouter-Watcher)"},
)
with urllib.request.urlopen(api_req, timeout=20) as resp:
    models = json.loads(resp.read().decode("utf-8"))["data"]

current = {m["id"]: m for m in models if is_free_or_stealth(m)}
print(f"Found {len(current)} matching models:", list(current.keys()))

if os.path.exists(STATE_FILE):
    with open(STATE_FILE, "r", encoding="utf-8") as f:
        seen = set(json.load(f))
else:
    seen = set()

new_ids = sorted(set(current) - seen)
print(f"New models to notify: {len(new_ids)}")

if new_ids:
    header = "🆕 *New Free/Stealth OpenRouter Models:*\n\n"
    blocks = [format_model(current[i]) for i in new_ids]

    chunk = header
    for block in blocks:
        if len(chunk) + len(block) + 2 > 3900:
            send_tg(chunk)
            chunk = ""
        chunk += block + "\n\n"
    if chunk.strip():
        send_tg(chunk)

with open(STATE_FILE, "w", encoding="utf-8") as f:
    json.dump(sorted(current), f, indent=2)
