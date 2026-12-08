"""Pre-demo check. Verifies dependencies, local UI files, the API, the PDF report, and pre-loads demo
results for every region so the first click during your presentation is instant.
Usage (from the floodwatch folder):  python scripts\\06_selftest.py"""
import importlib, os, sys, time, warnings
warnings.filterwarnings("ignore")
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
os.chdir(ROOT); sys.path.insert(0, ROOT)
rows = []


def check(name, fn, required=True):
    t = time.time()
    try:
        detail = fn() or ""
        rows.append(("PASS", name, str(detail)))
    except Exception as e:
        rows.append(("FAIL" if required else "INFO", name, str(e)[:150]))


def need(mod):
    def f():
        importlib.import_module(mod)
    return f


for m in ["numpy", "PIL", "skimage", "rasterio", "fastapi", "uvicorn", "shapely", "reportlab", "httpx", "websockets"]:
    check(f"python package: {m}", need(m))
for m in ["torch", "onnxruntime", "matplotlib", "ee"]:
    check(f"optional package: {m}", need(m), required=False)


def files():
    must = ["frontend/index.html", "frontend/app.js", "frontend/style.css", "frontend/fonts.css",
            "frontend/vendor/leaflet/leaflet.js", "frontend/vendor/leaflet/leaflet.css",
            "frontend/vendor/fonts/ibm-plex-sans-latin-400-normal.woff2"]
    miss = [f for f in must if not os.path.exists(f)]
    if miss:
        raise RuntimeError("missing " + ", ".join(miss))
    t = open("frontend/index.html", encoding="utf-8").read()
    if "http://" in t.replace("http://www.w3.org", "") or "https://" in t:
        raise RuntimeError("index.html still loads something from the internet")
    return "UI loads nothing from the internet"
check("UI files are local", files)

app = None
def load_app():
    global app
    from backend.app.main import app as a
    app = a
check("backend imports", load_app)

if app is not None:
    from fastapi.testclient import TestClient
    from backend.app.regions import REGIONS
    c = TestClient(app)
    check("API /health", lambda: c.get("/api/health").json()["status"])
    check("web page served", lambda: (c.get("/").status_code == 200) or (_ for _ in ()).throw(RuntimeError("no page")))
    for rid in REGIONS:
        def run(rid=rid):
            t = time.time()
            r = c.post(f"/api/analyze/{rid}?mode=demo")
            if r.status_code != 200:
                raise RuntimeError(r.text[:120])
            j = r.json()
            return f"{j['stats']['flooded_km2']} km2, {j['stats']['severity']}, {time.time() - t:.1f}s"
        check(f"demo analysis: {rid}", run)
    def pdf():
        r = c.get(f"/api/regions/{next(iter(REGIONS))}/report.pdf?mode=demo")
        if r.status_code != 200 or not r.content.startswith(b"%PDF"):
            raise RuntimeError("bad PDF")
        return f"{len(r.content) // 1024} KB"
    check("PDF report", pdf)
    check("analysis history", lambda: f"{len(c.get('/api/history').json())} runs logged")

def phone():
    from backend.app import notify
    c = notify.load()
    if not (c["enabled"] and (c["ntfy_topic"] or c["telegram_token"])):
        raise RuntimeError("phone alerts are off. Turn them on in the app (Phone alerts section)")
    return "on, channel: " + ("ntfy topic " + c["ntfy_topic"] if c["ntfy_topic"] else "telegram")
if app is not None:
    check("phone alerts", phone, required=False)

def localai():
    from backend.app import chat
    found = chat.detect()
    if not found:
        raise RuntimeError("no local AI program detected (Ollama / LM Studio). The Ask AI chat will not work until one is running")
    return ", ".join(f"{f['provider']} at {f['base_url']}: {len(f['models'])} model(s)" for f in found)
if app is not None:
    check("local AI for chat", localai, required=False)

def model():
    ok = os.path.exists("models/best.pt") or os.path.exists("models/flood_unet.onnx")
    if not ok:
        raise RuntimeError("no trained model yet (the threshold method is used). Train with: python -m ml.train")
    return "trained model found"
check("U-Net model", model, required=False)

def realdata():
    have = [r for r in REGIONS if os.path.exists(f"data/raw/{r}/before_vv.tif") and os.path.exists(f"data/raw/{r}/after_vv.tif")]
    if not have:
        raise RuntimeError("no real satellite data downloaded yet (demo mode only)")
    return "real data for: " + ", ".join(have)
if app is not None:
    check("real satellite data", realdata, required=False)

print("\nFloodWatch India self-test\n" + "-" * 60)
for status, name, detail in rows:
    print(f"[{status}] {name}" + (f"  ({detail})" if detail else ""))
fails = [r for r in rows if r[0] == "FAIL"]
print("-" * 60)
print("READY for the demo." if not fails else f"{len(fails)} problem(s) to fix before the demo.")
sys.exit(1 if fails else 0)
