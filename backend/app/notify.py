"""Phone alerts. Sends a real push notification to your own phone when a flood analysis is serious.
Providers: ntfy (free app, no account, https://ntfy.sh) and Telegram (optional bot).
Settings live in data/notify.json (local file, never sent anywhere except to the chosen provider)."""
import json, os, re, urllib.error, urllib.request

CFG = os.path.join("data", "notify.json")
ORDER = ["low", "moderate", "high", "severe"]
DEFAULT = {"enabled": False, "ntfy_server": "https://ntfy.sh", "ntfy_topic": "",
           "telegram_token": "", "telegram_chat": "", "min_severity": "high"}
PRIORITY = {"low": 2, "moderate": 3, "high": 4, "severe": 5}
TAGS = {"low": ["information_source"], "moderate": ["warning"], "high": ["warning", "ocean"], "severe": ["rotating_light", "ocean"]}


def load():
    cfg = dict(DEFAULT)
    if os.path.exists(CFG):
        try:
            cfg.update({k: v for k, v in json.load(open(CFG, encoding="utf-8")).items() if k in DEFAULT})
        except Exception:
            pass
    return cfg


def save(patch):
    cfg = load()
    if "enabled" in patch and patch["enabled"] is not None:
        cfg["enabled"] = bool(patch["enabled"])
    if patch.get("min_severity") in ORDER:
        cfg["min_severity"] = patch["min_severity"]
    if patch.get("ntfy_topic") is not None:
        t = patch["ntfy_topic"].strip()
        if t and not re.fullmatch(r"[A-Za-z0-9_-]{4,64}", t):
            raise ValueError("Topic must be 4 to 64 letters, numbers, - or _")
        cfg["ntfy_topic"] = t
    if patch.get("ntfy_server"):
        if not patch["ntfy_server"].startswith(("http://", "https://")):
            raise ValueError("Server must start with http:// or https://")
        cfg["ntfy_server"] = patch["ntfy_server"].rstrip("/")
    for k in ("telegram_token", "telegram_chat"):
        if patch.get(k) is not None and (patch[k] != "" or k == "telegram_chat"):
            cfg[k] = patch[k].strip()
    os.makedirs("data", exist_ok=True)
    json.dump(cfg, open(CFG, "w", encoding="utf-8"), indent=2)
    return cfg


def public(cfg=None):
    cfg = dict(cfg or load())
    cfg["has_telegram_token"] = bool(cfg.pop("telegram_token", ""))
    return cfg


def _post(url, payload):
    req = urllib.request.Request(url, data=json.dumps(payload).encode("utf-8"),
                                 headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=8) as r:
        r.read()


def _send(cfg, title, body, level):
    results = []
    if cfg["ntfy_topic"]:
        try:
            _post(cfg["ntfy_server"], {"topic": cfg["ntfy_topic"], "title": title, "message": body,
                                       "priority": PRIORITY[level], "tags": TAGS[level]})
            results.append({"provider": "ntfy", "ok": True})
        except Exception as e:
            results.append({"provider": "ntfy", "ok": False, "error": _why(e)})
    if cfg["telegram_token"] and cfg["telegram_chat"]:
        try:
            _post(f"https://api.telegram.org/bot{cfg['telegram_token']}/sendMessage",
                  {"chat_id": cfg["telegram_chat"], "text": f"{title}\n{body}"})
            results.append({"provider": "telegram", "ok": True})
        except Exception as e:
            results.append({"provider": "telegram", "ok": False, "error": _why(e)})
    if not results:
        results.append({"provider": "none", "ok": False, "error": "No phone alert channel is set up yet"})
    return results


def _why(e):
    if isinstance(e, urllib.error.HTTPError):
        return f"The service rejected the message (HTTP {e.code}). Check the topic or token."
    if isinstance(e, urllib.error.URLError):
        return "Could not reach the internet. Connect the laptop to Wi-Fi or your phone's hotspot."
    return str(e)[:120]


def message_for(r):
    s = r["stats"]
    level = max((a["level"] for a in r.get("alerts", [])), key=ORDER.index, default=s["severity"])
    demo = r["mode"] == "demo"
    title = f"{'[DEMO] ' if demo else ''}{level.capitalize()} flood alert: {r['name']}"
    lines = [f"{s['flooded_km2']:,.0f} km² under water ({s['flooded_pct']}% of the area)."]
    hot = sorted((f["properties"] for f in r["zones"]["features"] if f["properties"]["severity"] in ("high", "severe")),
                 key=lambda p: -p["pct"])
    if hot:
        lines.append("Highest risk: " + ", ".join(f"{p['name']} ({p['pct']:.0f}%)" for p in hot[:3]) + ".")
    ex = r.get("exposure")
    if ex and ex["people"] >= 1000:
        lines.append(f"About {ex['people']:,} people live in flooded areas.")
    if demo:
        lines.append("Demo data: simulated scene, not a real flood.")
    return title, "\n".join(lines), level


def maybe_send(r):
    """Called after each analysis. Sends only if alerts are on and the level reaches the chosen threshold."""
    cfg = load()
    if not cfg["enabled"]:
        return []
    title, body, level = message_for(r)
    if ORDER.index(level) < ORDER.index(cfg["min_severity"]):
        return []
    return _send(cfg, title, body, level)


def send_test():
    return _send(load(), "FloodWatch India test alert",
                 "If you can read this, phone alerts are working. Real alerts look like this.", "moderate")
