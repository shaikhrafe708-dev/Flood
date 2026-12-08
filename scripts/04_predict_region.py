"""Run the trained model on a fetched region: flood = water(after) AND NOT water(before).
Compares against the threshold baseline. Usage: python scripts/04_predict_region.py assam_brahmaputra"""
import os, sys, json
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import numpy as np, rasterio
from PIL import Image
from ml.infer import water_probability


def main(region_id):
    d = os.path.join("data", "raw", region_id)
    with rasterio.open(os.path.join(d, "before_vv.tif")) as b, rasterio.open(os.path.join(d, "after_vv.tif")) as a:
        sb, sa = b.read()[:2], a.read()[:2]
        rx, ry, lat = abs(a.res[0]), abs(a.res[1]), (a.bounds.top + a.bounds.bottom) / 2
    wb = water_probability(sb) > 0.5
    wa = water_probability(sa) > 0.5
    flood = wa & ~wb
    km2 = (rx * 111.32 * np.cos(np.radians(lat))) * (ry * 110.57)
    out = os.path.join("data", "processed", region_id); os.makedirs(out, exist_ok=True)
    Image.fromarray((flood * 255).astype("uint8")).save(os.path.join(out, "flood_mask_unet.png"))
    stats = {"region": region_id, "permanent_water_km2": round(float(wb.sum() * km2), 2),
             "flooded_km2": round(float(flood.sum() * km2), 2)}
    base = os.path.join(out, "stats_baseline.json")
    if os.path.exists(base):
        stats["baseline_flooded_km2"] = json.load(open(base))["flooded_km2"]
    json.dump(stats, open(os.path.join(out, "stats_unet.json"), "w"), indent=2)
    print(stats)


if __name__ == "__main__":
    main(sys.argv[1])
