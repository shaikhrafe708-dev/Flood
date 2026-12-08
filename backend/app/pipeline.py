"""End-to-end analysis: fetch -> preprocess -> segment -> stats -> zones/exposure/alerts -> web-ready images.
Runs identically for real data and demo data; only the source of the SAR arrays differs."""
import json, math, os, time
import numpy as np
from PIL import Image
from .regions import REGIONS
from . import alerts as alertmod, baseline, demo, exposure as expo, store, zones as zonemod

PROCESSED = os.path.join("data", "processed")
RAW = os.path.join("data", "raw")
MAX_WEB_PX = 2048
Progress = lambda p, m: None


def model_available():
    return os.path.exists(os.path.join("models", "flood_unet.onnx")) or os.path.exists(os.path.join("models", "best.pt"))


def resolve_mode(region_id, requested="auto"):
    if requested in ("real", "demo"):
        return requested
    d = os.path.join(RAW, region_id)
    return "real" if all(os.path.exists(os.path.join(d, f)) for f in ("before_vv.tif", "after_vv.tif")) else "demo"


def out_dir(region_id, mode):
    return os.path.join(PROCESSED, region_id, mode)


def load_result(region_id, mode=None):
    modes = [mode] if mode in ("real", "demo") else ["real", "demo"]  # prefer real results
    for m in modes:
        p = os.path.join(out_dir(region_id, m), "result.json")
        if os.path.exists(p):
            return json.load(open(p))
    return None


def _area_km2(bbox):
    w, s, e, n = bbox
    return (e - w) * 111.32 * math.cos(math.radians((s + n) / 2)) * (n - s) * 110.57


def _severity(pct):
    return "low" if pct < 2 else "moderate" if pct < 5 else "high" if pct < 10 else "severe"


def _resize(img, resample):
    w, h = img.size
    s = min(1.0, MAX_WEB_PX / max(w, h))
    return img if s == 1.0 else img.resize((int(w * s), int(h * s)), resample)


def _save_sar(arr_db, path):
    g = np.clip((np.nan_to_num(arr_db, nan=-30.0) + 25) / 25, 0, 1)  # -25..0 dB -> 0..1
    _resize(Image.fromarray((g * 255).astype("uint8")), Image.BILINEAR).save(path)


def _save_overlay(mask, path, rgb):
    rgba = np.zeros(mask.shape + (4,), "uint8")
    rgba[mask] = (*rgb, 175)
    _resize(Image.fromarray(rgba, "RGBA"), Image.NEAREST).save(path)


def _segmenter():
    """U-Net if a trained model exists, otherwise the threshold baseline."""
    if model_available():
        from ml.infer import water_probability
        return "unet", lambda sar: water_probability(sar) > 0.5
    return "threshold", lambda sar: baseline.water_mask(sar[0])[0]


def _read2(path):
    import rasterio
    with rasterio.open(path) as f:
        return f.read()[:2].astype("float32")


def _load_real(region_id, progress):
    d = os.path.join(RAW, region_id)
    if not all(os.path.exists(os.path.join(d, f)) for f in ("before_vv.tif", "after_vv.tif")):
        from .gee import fetch_region
        fetch_region(region_id, progress)
    if os.environ.get("FLOODWATCH_EXTRAS") == "1" and not os.path.exists(os.path.join(d, "frames.json")):
        from .gee import fetch_extras
        fetch_extras(region_id, progress)
    before = _read2(os.path.join(d, "before_vv.tif"))
    fj = os.path.join(d, "frames.json")
    if os.path.exists(fj):  # weekly composites from scripts/05_fetch_extras.py
        frames = [(f["label"], _read2(os.path.join(d, f["file"]))) for f in json.load(open(fj))]
        if frames:
            return before, frames
    return before, [("After event", _read2(os.path.join(d, "after_vv.tif")))]


def _real_rain(region_id):
    p = os.path.join(RAW, region_id, "rain.json")
    return int(json.load(open(p))["mm"]) if os.path.exists(p) else None


def run_analysis(region_id, mode="auto", progress=Progress):
    if region_id not in REGIONS:
        raise KeyError(f"Unknown region: {region_id}")
    mode = resolve_mode(region_id, mode)
    reg, t0 = REGIONS[region_id], time.time()
    d = out_dir(region_id, mode)
    os.makedirs(d, exist_ok=True)
    stamp = int(t0)

    progress(5, "Starting analysis")
    if mode == "demo":
        progress(15, "Generating synthetic SAR time series (demo mode)")
        before, frames = demo.generate(region_id)
        time.sleep(0.5)
    else:
        before, frames = _load_real(region_id, progress)
    progress(40, "Preprocessing SAR (speckle-aware normalisation)")

    method, seg = _segmenter()
    progress(55, f"Segmenting water ({method})")
    wb = seg(before)
    H, W = wb.shape
    area = _area_km2(reg["bbox"])
    km2_px = area / (H * W)

    frame_out, flood = [], None
    for i, (label, sar) in enumerate(frames):
        progress(55 + int(28 * (i + 1) / len(frames)), f"Detecting flood extent: {label}")
        wa = seg(sar)
        flood = wa & ~wb
        name = f"flood_{i}.png"
        _save_overlay(flood, os.path.join(d, name), (53, 224, 208))
        frame_out.append({"label": label, "mask": f"/files/{region_id}/{mode}/{name}?v={stamp}",
                          "flooded_km2": round(float(flood.sum() * km2_px), 2)})
        if mode == "demo":
            time.sleep(0.25)

    progress(86, "Scoring risk zones")
    zone_geojson, zone_kind = zonemod.compute(reg["bbox"], flood, km2_px)

    progress(90, "Estimating people and land affected")
    exposure = expo.synthetic(region_id, flood, km2_px) if mode == "demo" else None
    if mode == "real":
        try:
            exposure = expo.from_rasters(region_id, flood, km2_px)
        except Exception:
            exposure = None
    rain = demo.rainfall_mm(region_id) if mode == "demo" else _real_rain(region_id)

    progress(94, "Rendering map layers")
    _save_sar(before[0], os.path.join(d, "before.png"))
    _save_sar(frames[-1][1][0], os.path.join(d, "after.png"))
    _save_overlay(wb, os.path.join(d, "permanent.png"), (79, 124, 255))

    flooded = float(flood.sum() * km2_px)
    pct = 100 * flooded / area
    stats = {"region_area_km2": round(area, 1), "permanent_water_km2": round(float(wb.sum() * km2_px), 2),
             "flooded_km2": round(flooded, 2), "flooded_pct": round(pct, 2), "severity": _severity(pct)}
    url = lambda n: f"/files/{region_id}/{mode}/{n}?v={stamp}"
    seconds = round(time.time() - t0, 1)
    result = {"region": region_id, "name": reg["name"], "bbox": reg["bbox"], "mode": mode, "method": method,
              "generated_at": stamp, "seconds": seconds, "stats": stats,
              "images": {"before": url("before.png"), "after": url("after.png"),
                         "permanent": url("permanent.png"), "flood": frame_out[-1]["mask"]},
              "frames": frame_out, "zones": zone_geojson, "zone_kind": zone_kind,
              "exposure": exposure, "rainfall_mm": rain,
              "alerts": alertmod.build(stats, zone_geojson, exposure)}
    json.dump(result, open(os.path.join(d, "result.json"), "w"), indent=2)
    store.add_run(region_id, mode, method, stats, seconds)
    progress(100, "Done")
    return result
