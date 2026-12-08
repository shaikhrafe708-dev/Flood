"""One-page-plus PDF report for a result (reportlab)."""
import io, os
from PIL import Image
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Image as RLImage, KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from . import pipeline
from .regions import REGIONS

SEV = {"low": "#2e9e5b", "moderate": "#c99a1c", "high": "#d9741a", "severe": "#c8323a"}


def _local(url, rid, mode):
    return os.path.join(pipeline.out_dir(rid, mode), url.split("/")[-1].split("?")[0])


def _composite(r):
    """After-event radar scene with the flood in teal on top."""
    rid, mode = r["region"], r["mode"]
    sar = Image.open(_local(r["images"]["after"], rid, mode)).convert("RGBA")
    fl = Image.open(_local(r["images"]["flood"], rid, mode)).convert("RGBA").resize(sar.size)
    return Image.alpha_composite(sar, fl).convert("RGB")


def _rl_image(pil, width):
    buf = io.BytesIO(); pil.save(buf, "PNG"); buf.seek(0)
    ratio = pil.height / pil.width
    return RLImage(buf, width=width, height=width * ratio)


def build_pdf(r):
    ss = getSampleStyleSheet()
    h1 = ParagraphStyle("h1", parent=ss["Title"], fontSize=20, leading=24, alignment=0, spaceAfter=2)
    h2 = ParagraphStyle("h2", parent=ss["Heading2"], fontSize=12.5, spaceBefore=12, spaceAfter=4)
    body = ParagraphStyle("b", parent=ss["BodyText"], fontSize=9.5, leading=13)
    small = ParagraphStyle("s", parent=body, fontSize=8, textColor=colors.HexColor("#555555"))
    s, reg = r["stats"], REGIONS[r["region"]]
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=16 * mm, bottomMargin=16 * mm,
                            title=f"FloodWatch India: {r['name']}", author="FloodWatch India")
    el = [Paragraph("FloodWatch India", small), Paragraph(f"Flood report: {r['name']}", h1),
          Paragraph(f"Area covered {s['region_area_km2']:,.0f} sq km. Detection method: "
                    f"{'U-Net deep learning model' if r['method'] == 'unet' else 'SAR threshold method'}. "
                    f"Data: Sentinel-1 radar{' (synthetic demo scene, not a real event)' if r['mode'] == 'demo' else ''}.", body)]
    if r["mode"] == "demo":
        t = Table([[Paragraph("<b>DEMO DATA.</b> These figures come from a synthetic scene generated to test the software. "
                             "Do not use them as real flood information.", body)]], colWidths=[174 * mm])
        t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#fff3d1")),
                               ("BOX", (0, 0), (-1, -1), 0.8, colors.HexColor("#c99a1c")), ("PADDING", (0, 0), (-1, -1), 6)]))
        el += [Spacer(1, 6), t]

    sev_col = colors.HexColor(SEV[s["severity"]])
    rows = [["Flooded area", f"{s['flooded_km2']:,.1f} sq km"], ["Share of the area", f"{s['flooded_pct']}%"],
            ["Permanent water", f"{s['permanent_water_km2']:,.1f} sq km"], ["Severity", s["severity"].capitalize()]]
    if r.get("rainfall_mm") is not None:
        rows.append(["Rainfall before and during the event", f"{r['rainfall_mm']} mm" + (" (synthetic)" if r["mode"] == "demo" else "")])
    t = Table(rows, colWidths=[80 * mm, 60 * mm])
    t.setStyle(TableStyle([("FONTSIZE", (0, 0), (-1, -1), 10), ("LINEBELOW", (0, 0), (-1, -1), 0.3, colors.HexColor("#cccccc")),
                           ("TEXTCOLOR", (1, 3), (1, 3), sev_col), ("FONTNAME", (1, 0), (1, -1), "Helvetica-Bold"),
                           ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4)]))
    el += [Paragraph("Key figures", h2), t]

    if r.get("alerts"):
        el.append(Paragraph("Alerts", h2))
        for a in r["alerts"]:
            el.append(Paragraph(f"<font color='{SEV[a['level']]}'><b>{a['title']}</b></font>. {a['detail']}", body))

    el += [Paragraph("Flood extent (radar scene after the event, flooded area in teal)", h2), _rl_image(_composite(r), 120 * mm)]

    ex = r.get("exposure")
    if ex:
        el += [KeepTogether([Paragraph("Estimated exposure", h2),
               Paragraph(f"About <b>{ex['people']:,}</b> people, <b>{ex['cropland_km2']:,.1f} sq km</b> of cropland and "
                         f"<b>{ex['builtup_km2']:,.1f} sq km</b> of built-up land fall inside the flooded area. "
                         f"Source: {ex['source']}. Treat these as indicative estimates.", body)])]

    feats = sorted((f["properties"] for f in r["zones"]["features"]), key=lambda p: -p["pct"])[:8]
    data = [["Zone", "Flooded (sq km)", "Zone area (sq km)", "Flooded %", "Risk"]] + [
        [p["name"], f"{p['flooded_km2']:,.1f}", f"{p['area_km2']:,.0f}", f"{p['pct']}%", p["severity"].capitalize()] for p in feats]
    zt = Table(data, repeatRows=1, colWidths=[56 * mm, 28 * mm, 32 * mm, 24 * mm, 24 * mm])
    style = [("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0e2233")), ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
             ("FONTSIZE", (0, 0), (-1, -1), 9), ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#cccccc"))]
    for i, p in enumerate(feats, 1):
        style.append(("TEXTCOLOR", (4, i), (4, i), colors.HexColor(SEV[p["severity"]])))
    zt.setStyle(TableStyle(style))
    kind = "districts" if r.get("zone_kind") == "district" else "grid zones"
    el += [KeepTogether([Paragraph(f"Most affected {kind}", h2), zt])]

    el += [Paragraph("Method and limits", h2),
           Paragraph("Radar (SAR) sees through cloud, so it works during monsoon. Water reflects little radar energy back to the "
                     "satellite and appears dark. Flooded land is open water after the event that was not open water before it. "
                     "Limits: dense vegetation, urban areas and steep terrain can hide or mimic water; scene dates are not continuous "
                     "(about one pass every 6 to 12 days); exposure figures use coarse population and land-cover maps.", body),
           Spacer(1, 8), Paragraph("Generated by FloodWatch India", small)]
    doc.build(el)
    return buf.getvalue()
