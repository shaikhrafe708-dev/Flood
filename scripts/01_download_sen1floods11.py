"""Download the hand-labeled Sen1Floods11 data (about 1 GB) over plain HTTPS. No Google Cloud SDK needed.
Run from the floodwatch folder:   python scripts\\01_download_sen1floods11.py
Safe to re-run: files already downloaded are skipped, so you can stop and continue later."""
import csv, os, sys, time
from concurrent.futures import ThreadPoolExecutor
import requests

HOST = os.environ.get("SEN1FLOODS11_HOST", "https://storage.googleapis.com")
BUCKET = "sen1floods11"
DEST = os.path.join("data", "raw", "sen1floods11")
PARTS = {
    "S1Hand": "v1.1/data/flood_events/HandLabeled/S1Hand/",
    "LabelHand": "v1.1/data/flood_events/HandLabeled/LabelHand/",
    "splits": "v1.1/splits/flood_handlabeled/",
}
SPLITS = ["flood_train_data.csv", "flood_valid_data.csv", "flood_test_data.csv", "flood_bolivia_data.csv"]
S = requests.Session()


def list_objects(prefix):
    token = None
    while True:
        params = {"prefix": prefix, "maxResults": 1000}
        if token:
            params["pageToken"] = token
        r = S.get(f"{HOST}/storage/v1/b/{BUCKET}/o", params=params, timeout=60)
        r.raise_for_status()
        j = r.json()
        for it in j.get("items", []):
            if not it["name"].endswith("/"):
                yield it["name"], int(it.get("size", 0))
        token = j.get("nextPageToken")
        if not token:
            return


def fetch(job):
    name, size, folder = job
    dest = os.path.join(DEST, folder, os.path.basename(name))
    if os.path.exists(dest) and (size == 0 or os.path.getsize(dest) == size):
        return "skip", name
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    for attempt in range(4):
        try:
            with S.get(f"{HOST}/{BUCKET}/{name}", stream=True, timeout=120) as r:
                r.raise_for_status()
                with open(dest + ".part", "wb") as f:
                    for chunk in r.iter_content(1 << 20):
                        f.write(chunk)
            os.replace(dest + ".part", dest)
            return "ok", name
        except Exception as e:
            err = str(e)[:100]
            time.sleep(2 * (attempt + 1))
    return "fail", f"{name} ({err})"


def verify():
    print("\nChecking the download...")
    ok = True
    for csv_name in SPLITS:
        p = os.path.join(DEST, "splits", csv_name)
        if not os.path.exists(p):
            print(f"  MISSING split file: {csv_name}"); ok = False; continue
        rows = [r for r in csv.reader(open(p)) if len(r) >= 2 and r[0].strip()]
        missing = sum(1 for r in rows if not os.path.exists(os.path.join(DEST, "S1Hand", r[0].strip()))
                      or not os.path.exists(os.path.join(DEST, "LabelHand", r[1].strip())))
        print(f"  {csv_name}: {len(rows)} tiles, {missing} missing")
        ok = ok and missing == 0 and len(rows) > 0
    return ok


def main():
    jobs = []
    for folder, prefix in PARTS.items():
        try:
            items = list(list_objects(prefix))
        except Exception as e:
            print(f"Could not list '{prefix}': {e}\nCheck your internet connection and try again."); sys.exit(1)
        print(f"{folder}: {len(items)} files")
        if not items:
            print(f"  Nothing found at '{prefix}'. The dataset layout may have changed. Send me this message."); sys.exit(1)
        jobs += [(n, s, folder) for n, s in items]
    total = sum(j[1] for j in jobs) / 1e6
    print(f"Total about {total:,.0f} MB. Downloading (you can stop and re-run any time)...")
    done = failed = 0
    with ThreadPoolExecutor(6) as ex:
        for status, name in ex.map(fetch, jobs):
            done += 1
            if status == "fail":
                failed += 1; print("  FAILED:", name)
            if done % 50 == 0 or done == len(jobs):
                print(f"  {done}/{len(jobs)} files")
    if failed:
        print(f"{failed} file(s) failed. Just run this script again to retry them."); sys.exit(1)
    if verify():
        print("\nData is ready. Next: python -m ml.train --epochs 1 --iters 20")
    else:
        print("\nSome files are missing. Run this script again. If it persists, send me the lines above.")
        sys.exit(1)


if __name__ == "__main__":
    main()
