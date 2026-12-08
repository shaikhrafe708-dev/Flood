"""Tiny SQLite log of analysis runs (history panel / report tables)."""
import os, sqlite3, time

DB = os.path.join("data", "floodwatch.db")


def _conn():
    os.makedirs("data", exist_ok=True)
    c = sqlite3.connect(DB)
    c.execute("""CREATE TABLE IF NOT EXISTS runs(
        id INTEGER PRIMARY KEY AUTOINCREMENT, region TEXT, mode TEXT, method TEXT,
        ts REAL, flooded_km2 REAL, permanent_km2 REAL, severity TEXT, seconds REAL)""")
    return c


def add_run(region, mode, method, stats, seconds):
    with _conn() as c:
        c.execute("INSERT INTO runs(region,mode,method,ts,flooded_km2,permanent_km2,severity,seconds) VALUES(?,?,?,?,?,?,?,?)",
                  (region, mode, method, time.time(), stats["flooded_km2"], stats["permanent_water_km2"],
                   stats["severity"], seconds))


def list_runs(limit=50):
    with _conn() as c:
        rows = c.execute("SELECT region,mode,method,ts,flooded_km2,permanent_km2,severity,seconds "
                         "FROM runs ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
    keys = ["region", "mode", "method", "ts", "flooded_km2", "permanent_km2", "severity", "seconds"]
    return [dict(zip(keys, r)) for r in rows]
