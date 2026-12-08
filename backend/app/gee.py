"""Google Earth Engine helper: fetch before/after Sentinel-1 (band 1 = VV, band 2 = VH, dB)."""
import os, requests
from .regions import REGIONS

BASE_SCALE = 30       # finest resolution we would like (metres per pixel)
MAX_DOWNLOAD_MB = 40  # Earth Engine allows ~50 MB per direct download; keep a safety margin


def region_scale(bbox, bands=2):
    """Pick a pixel size (metres) so the download stays under Earth Engine's size limit.
    Small regions keep 30 m; big ones get coarser (40 m, 50 m, ...)."""
    import math
    w, s, e, n = bbox
    area_m2 = (e - w) * 111320 * math.cos(math.radians((s + n) / 2)) * (n - s) * 110570
    mb_at_base = area_m2 / BASE_SCALE ** 2 * bands * 4 * 1.3 / 1e6   # float32, +30% for grid distortion
    scale = BASE_SCALE * math.sqrt(max(mb_at_base / MAX_DOWNLOAD_MB, 1.0))
    return int(math.ceil(scale / 10.0) * 10)


def _s1_median(ee, geom, start, end):
    col = (ee.ImageCollection("COPERNICUS/S1_GRD").filterBounds(geom).filterDate(start, end)
           .filter(ee.Filter.eq("instrumentMode", "IW"))
           .filter(ee.Filter.listContains("transmitterReceiverPolarisation", "VV"))
           .filter(ee.Filter.listContains("transmitterReceiverPolarisation", "VH"))
           .select(["VV", "VH"]))
    if col.size().getInfo() == 0:
        raise RuntimeError(f"No Sentinel-1 scenes for {start} to {end}")
    return col.median().clip(geom).toFloat()   # float32 halves the download size


def _download(img, geom, path, scale):
    url = img.getDownloadURL({"region": geom, "scale": scale, "format": "GEO_TIFF", "crs": "EPSG:4326"})
    r = requests.get(url, timeout=300)
    r.raise_for_status()
    with open(path, "wb") as f:
        f.write(r.content)


def fetch_region(region_id, progress=lambda p, m: None):
    import ee
    project = os.environ.get("GEE_PROJECT")
    if not project:
        raise RuntimeError("GEE_PROJECT is not set (run: set GEE_PROJECT=your-project-id)")
    ee.Initialize(project=project)
    reg = REGIONS[region_id]
    geom = ee.Geometry.Rectangle(reg["bbox"])
    out = os.path.join("data", "raw", region_id)
    os.makedirs(out, exist_ok=True)
    sc = region_scale(reg["bbox"])
    progress(12, f"Downloading pre-event Sentinel-1 ({sc} m pixels)")
    _download(_s1_median(ee, geom, *reg["before"]), geom, os.path.join(out, "before_vv.tif"), sc)
    progress(28, "Downloading post-event Sentinel-1")
    _download(_s1_median(ee, geom, *reg["after"]), geom, os.path.join(out, "after_vv.tif"), sc)


# ---------------------------------------------------------------------------
# Extras (Phase 5): weekly timeline frames, population/land cover, rainfall.
# Dataset IDs below are the standard Earth Engine catalog names; if one errors, check the catalog page.
# ---------------------------------------------------------------------------
def _init():
    import ee
    project = os.environ.get("GEE_PROJECT")
    if not project:
        raise RuntimeError("GEE_PROJECT is not set (run: set GEE_PROJECT=your-project-id)")
    ee.Initialize(project=project)
    return ee


def fetch_timeline(region_id, max_frames=8, progress=lambda p, m: None):
    """Composite Sentinel-1 into consecutive windows (>= 6 days, the satellite revisit) between the
    before period and the end of the after period. Saves frame_k.tif and frames.json."""
    import json
    from datetime import date, timedelta
    ee = _init()
    reg = REGIONS[region_id]
    geom = ee.Geometry.Rectangle(reg["bbox"])
    d0 = date.fromisoformat(reg["before"][1]) + timedelta(days=1)
    d1 = date.fromisoformat(reg["after"][1])
    step = max(6, (d1 - d0).days // max_frames + 1)
    out = os.path.join("data", "raw", region_id)
    os.makedirs(out, exist_ok=True)
    frames, s, k = [], d0, 0
    while s < d1 and k < max_frames:
        e = min(s + timedelta(days=step), d1)
        progress(10 + int(40 * k / max_frames), f"Downloading Sentinel-1 window starting {s:%d %b}")
        try:
            _download(_s1_median(ee, geom, s.isoformat(), e.isoformat()), geom, os.path.join(out, f"frame_{k}.tif"),
                      region_scale(reg["bbox"]))
            frames.append({"label": f"{s:%d %b}", "file": f"frame_{k}.tif"})
            k += 1
        except RuntimeError:
            pass  # no scene in this window
        s = e
    json.dump(frames, open(os.path.join(out, "frames.json"), "w"), indent=2)
    return frames


def fetch_exposure(region_id, progress=lambda p, m: None):
    """Population (WorldPop 2020) and land cover (ESA WorldCover) on the same grid -> pop.tif, landcover.tif."""
    ee = _init()
    geom = ee.Geometry.Rectangle(REGIONS[region_id]["bbox"])
    out = os.path.join("data", "raw", region_id)
    os.makedirs(out, exist_ok=True)
    progress(60, "Downloading population grid")
    pop = (ee.ImageCollection("WorldPop/GP/100m/pop").filter(ee.Filter.eq("country", "IND"))
           .filter(ee.Filter.eq("year", 2020)).mosaic().select("population").clip(geom))
    sc = region_scale(REGIONS[region_id]["bbox"])
    _download(pop, geom, os.path.join(out, "pop.tif"), sc)
    progress(70, "Downloading land cover")
    lc = ee.ImageCollection("ESA/WorldCover/v200").first().select("Map").clip(geom)
    _download(lc, geom, os.path.join(out, "landcover.tif"), sc)


def fetch_rainfall(region_id):
    """Total CHIRPS rainfall (mm, regional mean) in the 15 days before the flood period plus the period itself."""
    import json
    from datetime import date, timedelta
    ee = _init()
    reg = REGIONS[region_id]
    geom = ee.Geometry.Rectangle(reg["bbox"])
    start = (date.fromisoformat(reg["after"][0]) - timedelta(days=15)).isoformat()
    end = reg["after"][1]
    total = (ee.ImageCollection("UCSB-CHG/CHIRPS/DAILY").filterDate(start, end).select("precipitation").sum()
             .reduceRegion(ee.Reducer.mean(), geom, 5000).get("precipitation").getInfo())
    out = os.path.join("data", "raw", region_id)
    os.makedirs(out, exist_ok=True)
    json.dump({"mm": round(float(total), 0), "start": start, "end": end}, open(os.path.join(out, "rain.json"), "w"))
    return total


def fetch_extras(region_id, progress=lambda p, m: None):
    fetch_timeline(region_id, progress=progress)
    fetch_exposure(region_id, progress)
    progress(80, "Fetching rainfall")
    fetch_rainfall(region_id)
