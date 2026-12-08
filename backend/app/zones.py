"""Risk zones: per-zone flooded share. Uses real district boundaries if you provide
data/boundaries/districts.geojson (EPSG:4326, e.g. a DataMeet India districts file), otherwise a grid."""
import json, math, os
import numpy as np

NAME_KEYS = ["dtname", "DISTRICT", "district", "District", "NAME_2", "Dist_Name", "name", "NAME"]
DISTRICTS_PATH = os.path.join("data", "boundaries", "districts.geojson")


def zone_severity(pct):
    return "low" if pct < 5 else "moderate" if pct < 15 else "high" if pct < 30 else "severe"


def _feature(geom, name, flooded, area, kind):
    pct = 100 * flooded / area if area else 0.0
    return {"type": "Feature", "geometry": geom,
            "properties": {"name": name, "kind": kind, "flooded_km2": round(float(flooded), 2),
                           "area_km2": round(float(area), 1), "pct": round(float(pct), 1),
                           "severity": zone_severity(pct)}}


def grid_zones(bbox, flood, km2_px, ny=5):
    w, s, e, n = bbox
    H, W = flood.shape
    width_km = (e - w) * 111.32 * math.cos(math.radians((s + n) / 2))
    height_km = (n - s) * 110.57
    nx = int(np.clip(round(ny * width_km / height_km), 3, 9))
    ys, xs = np.linspace(0, H, ny + 1).astype(int), np.linspace(0, W, nx + 1).astype(int)
    out = []
    for r in range(ny):
        for c in range(nx):
            cell = flood[ys[r]:ys[r + 1], xs[c]:xs[c + 1]]
            lon0, lon1 = w + (e - w) * xs[c] / W, w + (e - w) * xs[c + 1] / W
            lat1, lat0 = n - (n - s) * ys[r] / H, n - (n - s) * ys[r + 1] / H
            geom = {"type": "Polygon", "coordinates": [[[lon0, lat0], [lon1, lat0], [lon1, lat1], [lon0, lat1], [lon0, lat0]]]}
            out.append(_feature(geom, f"Zone {chr(65 + r)}{c + 1}", cell.sum() * km2_px, cell.size * km2_px, "grid"))
    return out


def district_zones(path, bbox, flood, km2_px):
    from shapely.geometry import shape, box, mapping
    from rasterio import features
    from rasterio.transform import from_bounds
    H, W = flood.shape
    tr, bx = from_bounds(*bbox, W, H), box(*bbox)
    out = []
    for f in json.load(open(path, encoding="utf-8"))["features"]:
        if not f.get("geometry"):
            continue
        g = shape(f["geometry"])
        if not g.is_valid:
            g = g.buffer(0)
        if not g.intersects(bx):
            continue
        g = g.intersection(bx)
        if g.is_empty:
            continue
        m = features.rasterize([(g, 1)], out_shape=(H, W), transform=tr, fill=0, dtype="uint8").astype(bool)
        area = m.sum() * km2_px
        if area < 2:
            continue
        props = f.get("properties") or {}
        name = next((str(props[k]) for k in NAME_KEYS if props.get(k)), "District")
        out.append(_feature(mapping(g.simplify(0.002)), name, (m & flood).sum() * km2_px, area, "district"))
    return out


def compute(bbox, flood, km2_px):
    """Returns (GeoJSON FeatureCollection, kind)."""
    kind, feats = "grid", None
    if os.path.exists(DISTRICTS_PATH):
        try:
            feats = district_zones(DISTRICTS_PATH, bbox, flood, km2_px)
            kind = "district" if feats else "grid"
        except Exception:
            feats = None
    if not feats:
        feats, kind = grid_zones(bbox, flood, km2_px), "grid"
    return {"type": "FeatureCollection", "features": feats}, kind
