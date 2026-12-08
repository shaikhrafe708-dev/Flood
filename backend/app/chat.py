"""Offline chat assistant for the analysis. Talks to a local LLM running on your own PC:
  - Ollama                      (http://127.0.0.1:11434)
  - LM Studio / llama.cpp server (OpenAI-compatible: http://127.0.0.1:1234 or :8080)
Nothing leaves your machine. Facts about the current analysis are put into the prompt, so the model
answers from real numbers instead of guessing."""
import json, os
import requests
from . import pipeline
from .regions import REGIONS

CFG = os.path.join("data", "chat.json")
DEFAULT = {"provider": "ollama", "base_url": "http://127.0.0.1:11434", "model": ""}
PROBES = [("ollama", "http://127.0.0.1:11434"), ("openai", "http://127.0.0.1:1234"), ("openai", "http://127.0.0.1:8080")]
LABEL = {"ollama": "Ollama", "openai": "the OpenAI-compatible server (LM Studio or llama.cpp)"}


class ChatError(Exception):
    pass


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
    if patch.get("provider") is not None:
        if patch["provider"] not in LABEL:
            raise ValueError("Provider must be 'ollama' or 'openai'")
        cfg["provider"] = patch["provider"]
    if patch.get("base_url"):
        if not patch["base_url"].startswith(("http://", "https://")):
            raise ValueError("URL must start with http:// or https://")
        cfg["base_url"] = patch["base_url"].strip().rstrip("/")
    if patch.get("model") is not None:
        cfg["model"] = patch["model"].strip()
    os.makedirs("data", exist_ok=True)
    json.dump(cfg, open(CFG, "w", encoding="utf-8"), indent=2)
    return cfg


def _why(provider, base, e):
    if isinstance(e, requests.ConnectionError):
        hint = "Start the Ollama app (check with: ollama list)." if provider == "ollama" else \
               "Start the local server in LM Studio (Developer tab) or run llama-server."
        return f"Could not reach {LABEL[provider]} at {base}. {hint}"
    if isinstance(e, requests.Timeout):
        return f"{LABEL[provider]} at {base} took too long to answer. A big model on CPU can be slow. Try a smaller model."
    return f"Problem talking to {LABEL[provider]}: {str(e)[:150]}"


def list_models(provider, base):
    try:
        if provider == "ollama":
            r = requests.get(base + "/api/tags", timeout=4); r.raise_for_status()
            return [m["name"] for m in r.json().get("models", [])]
        r = requests.get(base + "/v1/models", timeout=4); r.raise_for_status()
        return [m["id"] for m in r.json().get("data", [])]
    except requests.RequestException as e:
        raise ChatError(_why(provider, base, e))


def detect():
    found = []
    for provider, base in PROBES:
        try:
            found.append({"provider": provider, "base_url": base, "models": list_models(provider, base)})
        except ChatError:
            pass
    return found


# ---------------------------------------------------------------------------
# What the assistant knows
# ---------------------------------------------------------------------------
RULES = """You are the FloodWatch India analysis assistant. FloodWatch maps floods in India from Sentinel-1 radar images.
Answer ONLY from the facts below. If the facts do not contain the answer, say you do not have that information.
Never invent numbers, dates or places. Quote numbers exactly as given, with their units.
If the data is marked DEMO it is a synthetic scene made to test the software, not a real flood. Say so when it matters.
Be short and clear: usually under 120 words, plain language, bullets only when listing.
You are not an emergency service. For real safety or evacuation questions, tell the person to follow instructions from local authorities (NDMA, the state disaster management authority, or call 112)."""

PROJECT = """HOW THE PROJECT WORKS:
- Radar (SAR) sees through cloud and at night. Water looks dark in radar images.
- Data: Sentinel-1 VV and VH bands. A small U-Net model (about 1.9 million parameters, trained on the Sen1Floods11 dataset) marks water pixels. If no trained model exists, a simple threshold method is used.
- Flooded area = water after the event that was NOT water before it. Permanent water (rivers, lakes) is not counted as flood.
- Severity by share of the region flooded: low under 2%, moderate 2 to 5%, high 5 to 10%, severe 10% or more.
- Risk zones (grid cells or districts) use: low under 5%, moderate 5 to 15%, high 15 to 30%, severe 30% or more.
- Exposure (people, cropland, built-up) is an indicative estimate from population and land-cover maps. In demo mode it is synthetic.
- Limits: dense vegetation, cities and steep terrain can hide or mimic water. Satellite passes are every 6 to 12 days. Coarse pixels (30 to 50 m) blur small floods."""


def _model_scores():
    p = os.path.join("reports", "eval_metrics.json")
    if not os.path.exists(p):
        return ""
    try:
        m = json.load(open(p))
        f = lambda d: f"IoU {d['iou']:.2f}, F1 {d['f1']:.2f}, precision {d['precision']:.2f}, recall {d['recall']:.2f}"
        out = "MODEL ACCURACY (U-Net, from evaluation):\n"
        if "test" in m: out += f"- Test set: {f(m['test'])}\n"
        if "bolivia_unseen" in m: out += f"- Unseen region (Bolivia): {f(m['bolivia_unseen'])}\n"
        return out
    except Exception:
        return ""


def _describe(r):
    s, reg = r["stats"], REGIONS.get(r["region"], {})
    demo = r["mode"] == "demo"
    L = [f"CURRENT ANALYSIS: {r['name']}",
         f"- Data: {'DEMO (synthetic scene, not a real flood)' if demo else 'real Sentinel-1 satellite data'}",
         f"- Detection method: {'U-Net model' if r['method'] == 'unet' else 'threshold method'}",
         f"- Region area: {s['region_area_km2']:,.0f} km2",
         f"- Flooded area (final): {s['flooded_km2']:,.1f} km2 = {s['flooded_pct']}% of the region. Severity: {s['severity']}",
         f"- Permanent water: {s['permanent_water_km2']:,.1f} km2"]
    if not demo and reg:
        L.append(f"- Before period: {reg['before'][0]} to {reg['before'][1]}. After period: {reg['after'][0]} to {reg['after'][1]}")
    fr = r["frames"]
    if fr:
        L.append("- Flood growth over time (km2): " + ", ".join(f"{f['label']}: {f['flooded_km2']:,.0f}" for f in fr[:12]))
        vals = [0.0] + [f["flooded_km2"] for f in fr]
        labs = ["before"] + [f["label"] for f in fr]
        if len(vals) > 2:
            j = max(range(1, len(vals)), key=lambda i: vals[i] - vals[i - 1])
            L.append(f"- Fastest growth: between {labs[j - 1]} and {labs[j]} (+{vals[j] - vals[j - 1]:,.0f} km2). Peak: {max(vals):,.0f} km2")
    zs = sorted((f["properties"] for f in r["zones"]["features"]), key=lambda p: -p["pct"])[:5]
    kind = "districts" if r.get("zone_kind") == "district" else "grid zones"
    L.append(f"- Most affected {kind}: " + "; ".join(f"{z['name']} {z['pct']}% flooded ({z['flooded_km2']:,.0f} km2, {z['severity']})" for z in zs))
    ex = r.get("exposure")
    if ex:
        L.append(f"- Exposure estimate ({ex['source']}): about {ex['people']:,} people, {ex['cropland_km2']:,.1f} km2 cropland, {ex['builtup_km2']:,.1f} km2 built-up land in flooded areas")
    if r.get("rainfall_mm") is not None:
        L.append(f"- Rainfall before and during the event: {r['rainfall_mm']} mm{' (synthetic)' if demo else ''}")
    L.append("- Alerts: " + " | ".join(f"{a['title']} ({a['level']})" for a in r.get("alerts", [])))
    return "\n".join(L)


def _all_regions():
    rows = []
    for rid, reg in REGIONS.items():
        for mode in ("real", "demo"):
            r = pipeline.load_result(rid, mode)
            if r:
                ppl = f", about {r['exposure']['people']:,} people exposed" if r.get("exposure") else ""
                rows.append(f"- {reg['name']} [{mode}]: {r['stats']['flooded_km2']:,.0f} km2 flooded "
                            f"({r['stats']['flooded_pct']}%), severity {r['stats']['severity']}{ppl}")
    return "ALL ANALYSES RUN SO FAR:\n" + ("\n".join(rows) if rows else "- none yet") + \
           "\nREGIONS AVAILABLE: " + "; ".join(v["name"] for v in REGIONS.values())


def build_context(region, mode):
    r = pipeline.load_result(region, mode if mode in ("real", "demo") else None) if region in REGIONS else None
    parts = [RULES, PROJECT, _describe(r) if r else "CURRENT ANALYSIS: none loaded. Tell the user to pick a region and press Analyze.",
             _all_regions(), _model_scores()]
    return "\n\n".join(p for p in parts if p)


def _clean(messages):
    out = [{"role": m["role"], "content": str(m["content"])[:2000]} for m in messages
           if m.get("role") in ("user", "assistant") and str(m.get("content", "")).strip()]
    return out[-10:]


def stream(cfg, region, mode, messages):
    """Connects to the local model now (so errors surface early), then returns a generator of text pieces."""
    provider, base = cfg["provider"], cfg["base_url"]
    model = cfg["model"]
    if not model and provider == "ollama":
        names = list_models(provider, base)
        if not names:
            raise ChatError("Ollama is running but has no model installed. Install one, for example: ollama pull llama3.2")
        model = names[0]
    msgs = [{"role": "system", "content": build_context(region, mode)}] + _clean(messages)
    try:
        if provider == "ollama":
            r = requests.post(base + "/api/chat", stream=True, timeout=(5, 600), json={
                "model": model, "messages": msgs, "stream": True, "options": {"temperature": 0.2, "num_ctx": 4096}})
        else:
            payload = {"messages": msgs, "stream": True, "temperature": 0.2}
            if model:
                payload["model"] = model
            r = requests.post(base + "/v1/chat/completions", json=payload, stream=True, timeout=(5, 600))
    except requests.RequestException as e:
        raise ChatError(_why(provider, base, e))
    if r.status_code != 200:
        raise ChatError(f"The model server answered with an error (HTTP {r.status_code}): {r.text[:200]}")
    r.encoding = "utf-8"

    def gen():
        try:
            for line in r.iter_lines(decode_unicode=True):
                if not line:
                    continue
                if provider == "ollama":
                    d = json.loads(line)
                    if d.get("error"):
                        yield f"\n[Model error: {d['error']}]"; return
                    yield d.get("message", {}).get("content", "")
                    if d.get("done"):
                        return
                else:
                    if not line.startswith("data:"):
                        continue
                    data = line[5:].strip()
                    if data == "[DONE]":
                        return
                    ch = json.loads(data).get("choices", [{}])[0]
                    yield (ch.get("delta") or {}).get("content") or ""
        except Exception as e:
            yield f"\n[The model stopped unexpectedly: {str(e)[:100]}]"
        finally:
            r.close()
    return gen()
