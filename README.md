# FloodWatch India
AI-based flood detection from satellite images (India).

## Setup (Windows, Command Prompt)
1. `setup.bat`
2. `venv\Scripts\activate`
3. `uvicorn backend.app.main:app --reload`  ->  http://127.0.0.1:8000/api/regions
4. `earthengine authenticate`, then `set GEE_PROJECT=your-project-id`
5. `python scripts\02_fetch_sentinel1.py assam_brahmaputra`
6. `python scripts\03_threshold_baseline.py assam_brahmaputra`

## Phases
0-1 skeleton + data (this) | 2 U-Net | 3 realtime backend | 4 map UI | 5 smart features | 6 deploy | 7 docs

## Phase 2 - model (CPU-friendly small U-Net, ~1.9M params)
1. `pip install torch --index-url https://download.pytorch.org/whl/cpu`
2. `pip install -r requirements-ml.txt`
3. `scripts\01_download_sen1floods11.bat`
4. `python -m ml.train --epochs 20`  (add `--base 8` for an even smaller/faster model; `--resume` to continue)
5. `python -m ml.evaluate`  -> reports\ (metrics, curves, confusion matrix, prediction gallery)
6. `python -m ml.export_onnx`  -> models\flood_unet.onnx
7. `python scripts\04_predict_region.py assam_brahmaputra`

## Phase 3 - realtime backend
`uvicorn backend.app.main:app --reload`  then open http://127.0.0.1:8000/docs
- Works with NO data/model: demo mode generates a synthetic flood time series (`?mode=demo`).
- `mode=auto` uses real data if data\raw\<region>\*.tif exist, else demo. Real mode with no tifs fetches them via Earth Engine.
- Uses the U-Net automatically once models\best.pt (or flood_unet.onnx) exists; otherwise the threshold baseline.
- Live progress: WebSocket ws://127.0.0.1:8000/ws/analyze/assam_brahmaputra?mode=demo
- Results/images are served from /files/<region>/<mode>/..., history at /api/history

## Phase 4 - map UI (no build step)
`uvicorn backend.app.main:app --reload`  then open http://127.0.0.1:8000/
- Pick a region, choose Demo (works offline) or Real, press Analyze region. Watch live progress, then the flood spreads over time.
- Views: Flood extent, Before and after (drag the divider), Radar view. Scrub the timeline graph, or press Space to play/pause, arrow keys to step.
- Needs internet only for the map tiles and fonts (CDN). Overlays and results are local.

## Phase 5 - smart features
- **Risk zones:** toggle "Risk zones" on the map. Uses a grid by default; drop a district GeoJSON (EPSG:4326, e.g. a DataMeet India districts file) at data\boundaries\districts.geojson to get real district names.
- **Alerts, exposure (people, cropland, built-up) and rainfall** appear in the side panel. Demo values are synthetic and labeled.
- **PDF report:** "Download PDF report" button, or GET /api/regions/<id>/report.pdf
- **Real-data extras (weekly timeline, WorldPop + WorldCover, CHIRPS rainfall):** `python scripts\05_fetch_extras.py assam_brahmaputra` after step 02. Then run Real mode. Check Earth Engine dataset IDs in backend\app\gee.py if one errors.

## Phase 6 - ready for a laptop demo (no deployment)
- `setup.bat` once, then `selftest.bat` (checks everything and pre-loads demo results), then `run.bat` (starts the app and opens the browser).
- The UI is fully local: Leaflet and fonts are bundled, and a built-in map grid shows when there is no internet. Real map tiles appear automatically when you are online.
- `DEMO_SCRIPT.md` has the 3-minute click path, talking points and likely questions.

## Phone alerts (real push notifications to your own phone)
1. Install the free **ntfy** app (Android or iPhone) on your phone.
2. In FloodWatch (left panel, Phone alerts): press **New** to create a private topic, switch alerts on.
3. In the ntfy app tap **+** and subscribe to the same topic name.
4. Press **Send test alert**. Your phone should buzz within a few seconds.
5. Now every analysis that reaches your chosen level (Moderate/High/Severe) sends an alert. Demo runs are marked **[DEMO]**.
- The laptop needs internet (use your phone's hotspot if the venue has none). The phone can be locked.
- Anyone who knows your topic name can read the alerts, so keep the random name private.
- Telegram works too: create a bot with @BotFather, paste its token and your chat ID under "Use Telegram instead".

## Ask AI (offline chat about the analysis)
1. Start your local AI program first: **Ollama** (just have the app running) or **LM Studio** (Developer tab, start server) or llama.cpp's `llama-server`.
2. In FloodWatch press **Ask AI** (top of the map). Open the gear icon, press **Detect**, pick your Llama model, press **Save**.
3. Ask things like "Which zones are most at risk?" or "Compare all analyzed regions". The model gets the real numbers of the analysis on screen, answers from them, and nothing leaves your laptop.
- Smaller models (3B to 8B) are fine and faster on a laptop. On CPU the first answer can take a while.
