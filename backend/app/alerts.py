"""Plain-language alerts from the analysis result."""

ORDER = ["low", "moderate", "high", "severe"]


def build(stats, zones, exposure):
    alerts = []
    sev = stats["severity"]
    if sev in ("high", "severe"):
        alerts.append({"level": sev, "title": f"{sev.capitalize()} flooding across the region",
                       "detail": f"{stats['flooded_km2']:,.0f} km² under water, {stats['flooded_pct']}% of the area."})
    hot = sorted((f["properties"] for f in zones["features"] if f["properties"]["severity"] in ("high", "severe")),
                 key=lambda p: -p["pct"])
    if hot:
        names = ", ".join(p["name"] for p in hot[:3]) + (f" and {len(hot) - 3} more" if len(hot) > 3 else "")
        worst = ORDER[max(ORDER.index(p["severity"]) for p in hot)]
        alerts.append({"level": worst, "title": f"{len(hot)} zone{'s' if len(hot) > 1 else ''} at high risk",
                       "detail": f"Most affected: {names}."})
    if exposure and exposure["people"] >= 1000:
        alerts.append({"level": "high" if exposure["people"] >= 50000 else "moderate",
                       "title": f"About {exposure['people']:,} people live in flooded areas",
                       "detail": "Indicative estimate from population data."})
    if not alerts:
        alerts.append({"level": "low", "title": "No high-risk zones detected",
                       "detail": "Flooding is limited. Keep monitoring new scenes."})
    return alerts
