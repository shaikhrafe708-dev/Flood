"""Who and what is in the flood: people, cropland, built-up area. Indicative estimates only.
Real mode needs pop.tif and landcover.tif (fetched by scripts/05_fetch_extras.py); demo mode is synthetic."""
import os, zlib
import numpy as np
from PIL import Image
from .gee import region_scale
from .regions import REGIONS
from skimage.filters import gaussian

WORLDPOP_M = 92.77   # WorldPop 100m grid cell is ~3 arc-seconds


def _fields(region_id, shape):
    rng = np.random.default_rng(zlib.crc32(region_id.encode()) + 7)
    base = gaussian(rng.random(shape), sigma=max(shape) / 14)
    return (base - base.min()) / np.ptp(base)


def synthetic(region_id, flood, km2_px):
    base = _fields(region_id, flood.shape)
    dens = 60 + 2600 * base ** 3                       # people per km2 (synthetic)
    crop = np.clip(1 - 1.2 * base, 0, 1) * 0.6
    built = base ** 2 * 0.4
    return {"people": int(round(float((dens * km2_px)[flood].sum()), -2)),
            "cropland_km2": round(float((crop * km2_px)[flood].sum()), 1),
            "builtup_km2": round(float((built * km2_px)[flood].sum()), 1),
            "source": "synthetic"}


def _resize(arr, shape):
    img = Image.fromarray(arr.astype("float32"), mode="F").resize((shape[1], shape[0]), Image.NEAREST)
    return np.asarray(img)


def from_rasters(region_id, flood, km2_px):
    import rasterio
    d = os.path.join("data", "raw", region_id)
    pp, lp = os.path.join(d, "pop.tif"), os.path.join(d, "landcover.tif")
    if not (os.path.exists(pp) and os.path.exists(lp)):
        return None
    with rasterio.open(pp) as f:
        pop = np.nan_to_num(f.read(1).astype("float32"))
    with rasterio.open(lp) as f:
        lc = f.read(1).astype("float32")
    pop, lc = _resize(pop, flood.shape), _resize(lc, flood.shape)
    # The finer grid repeats each ~93 m population cell several times, so divide the repeats back out.
    scale_m = region_scale(REGIONS[region_id]["bbox"])   # same pixel size the files were downloaded at
    people = float(pop[flood].sum() / (WORLDPOP_M / scale_m) ** 2)
    return {"people": int(round(people, -2)),
            "cropland_km2": round(float(((lc == 40) & flood).sum() * km2_px), 1),
            "builtup_km2": round(float(((lc == 50) & flood).sum() * km2_px), 1),
            "source": "WorldPop 2020 and ESA WorldCover"}
