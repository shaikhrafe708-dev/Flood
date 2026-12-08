"""Download before/after Sentinel-1 (band 1 = VV, band 2 = VH, dB) GeoTIFFs for a pilot region.
First time: `earthengine authenticate`, then `set GEE_PROJECT=your-project-id`.
Usage: python scripts/02_fetch_sentinel1.py assam_brahmaputra"""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from backend.app.gee import fetch_region

if __name__ == "__main__":
    fetch_region(sys.argv[1], lambda p, m: print(f"[{p}%] {m}"))
    print("done")
