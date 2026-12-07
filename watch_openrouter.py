import html
import json
import os
import urllib.request

BOT_TOKEN = os.environ["TELEGRAM_BOT_TOKEN"].strip()
CHAT_ID = os.environ["TELEGRAM_CHAT_ID"].strip()
STATE_FILE = "seen.json"

OPENROUTER_SITE = "https://openrouter.ai"
OPENROUTER_API = OPENROUTER_SITE + "/api/v1/models"
TELEGRAM_API = "https://" + "api.telegram.org" + "/bot" + BOT_TOKEN + "/sendMessage"

def send_tg(text):
    payload = json.dumps({
        "chat_id": CHAT_ID,
        "text": text.strip(),
        "parse_mode": "HTML",
        "disable_web_page_preview": True,
    }).encode("utf-8")
    tg_req = urllib.request.Request(
        TELEGRAM_API,
        data=payload,
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(tg_req, timeout=20) as r:
        print("Telegram status:", r.status)

def send_chunks(header, blocks):
    chunk = header
    for block in blocks:
        if len(chunk) + len(block) + 2 > 3900:
            send_tg(chunk)
            chunk = ""
        chunk += block + "\n\n"
    if chunk.strip():
        send_tg(chunk)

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

def get_badges(m):
    params = set(m.get("supported_parameters") or [])
    in_mods = set((m.get("architecture") or {}).get("input_modalities") or [])
    badges = []
    if "reasoning" in params or "include_reasoning" in params:
        badges.append("🧠 Reasoning")
    if "tools" in params:
        badges.append("🛠️ Tools")
    if "image" in in_mods or "video" in in_mods:
        badges.append("👁️ Vision")
    if "structured_outputs" in params or "response_format" in params:
        badges.append("📐 JSON")
    return " · ".join(badges) if badges else "💬 Standard"

def format_model(m):
    mid = m["id"]
    name = html.escape(m.get("name", mid))
    url = f"{OPENROUTER_SITE}/{mid}"
    ctx = fmt_ctx(m.get("context_length"))

    pricing = m.get("pricing") or {}
    in_price = fmt_price(pricing.get("prompt"))
    out_price = fmt_price(pricing.get("completion"))

    arch = m.get("architecture") or {}
    in_mod = "+".join(arch.get("input_modalities") or ["text"])
    out_mod = "+".join(arch.get("output_modalities") or ["text"])
    badges = get_badges(m)

    desc = (m.get("description") or "").strip().replace("\n", " ")
    if len(desc) > 130:
        desc = desc[:127].rsplit(" ", 1)[0] + "..."
    desc_line = f"\n  <i>{html.escape(desc)}</i>" if desc else ""

    return (
        f"• <a href=\"{url}\"><b>{name}</b></a> (<code>{html.escape(mid)}</code>)\n"
        f"  {badges}\n"
        f"  Ctx: {ctx} | Price: {in_price}/{out_price} | I/O: {html.escape(in_mod)} → {html.escape(out_mod)}"
        f"{desc_line}"
    )

api_req = urllib.request.Request(
    OPENROUTER_API,
    headers={"User-Agent": "Mozilla/5.0 (OpenRouter-Watcher)"},
)
with urllib.request.urlopen(api_req, timeout=20) as resp:
    models = json.loads(resp.read().decode("utf-8"))["data"]

current = {m["id"]: m for m in models if is_free_or_stealth(m)}

if os.path.exists(STATE_FILE):
    with open(STATE_FILE, "r", encoding="utf-8") as f:
        seen = set(json.load(f))
else:
    seen = set()

new_ids = sorted(set(current) - seen)
removed_ids = sorted(seen - set(current))

print(f"Total matching: {len(current)} | New: {len(new_ids)} | Removed: {len(removed_ids)}")

if new_ids:
    send_chunks(
        "🆕 <b>New Free/Stealth OpenRouter Models:</b>\n\n",
        [format_model(current[i]) for i in new_ids],
    )

if removed_ids:
    send_chunks(
        "🗑️ <b>Removed / No Longer Free:</b>\n\n",
        [f"• <code>{html.escape(i)}</code>" for i in removed_ids],
    )

with open(STATE_FILE, "w", encoding="utf-8") as f:
    json.dump(sorted(current), f, indent=2)
