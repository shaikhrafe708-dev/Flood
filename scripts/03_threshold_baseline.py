"""Classical baseline: flood = water(after) AND NOT water(before). The benchmark the U-Net must beat.
Usage: python scripts/03_threshold_baseline.py assam_brahmaputra"""
import os, sys, json
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import numpy as np, rasterio
from PIL import Image
from backend.app.baseline import water_mask


def main(region_id):
    d = os.path.join("data", "raw", region_id)
    with rasterio.open(os.path.join(d, "before_vv.tif")) as b, rasterio.open(os.path.join(d, "after_vv.tif")) as a:
        vb, va = b.read(1).astype("float32"), a.read(1).astype("float32")
        res_x, res_y = abs(a.res[0]), abs(a.res[1])
        lat = (a.bounds.top + a.bounds.bottom) / 2
    wb, tb = water_mask(vb)
    wa, ta = water_mask(va)
    flood = wa & ~wb
    km2_px = (res_x * 111.32 * np.cos(np.radians(lat))) * (res_y * 110.57)
    out = os.path.join("data", "processed", region_id)
    os.makedirs(out, exist_ok=True)
    Image.fromarray((flood * 255).astype("uint8")).save(os.path.join(out, "flood_mask_baseline.png"))
    stats = {"region": region_id, "thresholds_db": [tb, ta],
             "permanent_water_km2": round(float(wb.sum() * km2_px), 2),
             "flooded_km2": round(float(flood.sum() * km2_px), 2)}
    json.dump(stats, open(os.path.join(out, "stats_baseline.json"), "w"), indent=2)
    print(stats)


if __name__ == "__main__":
    main(sys.argv[1])
