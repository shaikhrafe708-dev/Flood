"""Optional real-data extras for a region: weekly timeline frames, population + land cover, rainfall.
Run AFTER scripts/02_fetch_sentinel1.py. Usage: python scripts/05_fetch_extras.py assam_brahmaputra"""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from backend.app.gee import fetch_extras

if __name__ == "__main__":
    fetch_extras(sys.argv[1], lambda p, m: print(f"[{p}%] {m}"))
    print("done. Run an analysis in Real mode to use them.")
