"""Generate a small PDF with headings, text, a table and a chart, for testing ingestion."""
import io
import sys

from PIL import Image, ImageDraw
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Image as RLImage, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle


def chart_png() -> io.BytesIO:
    img = Image.new("RGB", (600, 360), "white")
    d = ImageDraw.Draw(img)
    d.text((200, 10), "Quarterly revenue (USD M)", fill="black")
    for i, (q, v) in enumerate([("Q1", 12), ("Q2", 18), ("Q3", 25), ("Q4", 31)]):
        x = 80 + i * 130
        d.rectangle([x, 330 - v * 9, x + 70, 330], fill=(40, 90, 200))
        d.text((x + 25, 335), q, fill="black")
        d.text((x + 25, 315 - v * 9), str(v), fill="black")
    buf = io.BytesIO()
    img.save(buf, "PNG")
    buf.seek(0)
    return buf


def main(out: str) -> None:
    ss = getSampleStyleSheet()
    body = ("Acme Robotics builds warehouse automation systems. In fiscal year 2026 the company "
            "expanded into Europe and launched the Picker-X arm. ") * 6
    table = Table([["Region", "Revenue", "Growth"], ["North America", "$52M", "18%"],
                   ["Europe", "$24M", "64%"], ["Asia Pacific", "$10M", "22%"]])
    table.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.5, colors.black),
                               ("BACKGROUND", (0, 0), (-1, 0), colors.lightgrey)]))
    story = [
        Paragraph("Acme Robotics Annual Report 2026", ss["Title"]),
        Paragraph("1. Overview", ss["Heading1"]), Paragraph(body, ss["BodyText"]), Spacer(1, 12),
        Paragraph("2. Revenue by region", ss["Heading1"]), table, Spacer(1, 12),
        Paragraph("3. Quarterly performance", ss["Heading1"]),
        Paragraph("Revenue grew every quarter, as the chart below shows.", ss["BodyText"]),
        RLImage(chart_png(), width=360, height=216),
        PageBreak(),
        Paragraph("4. Outlook", ss["Heading1"]),
        Paragraph("For 2027 Acme expects 30% growth driven by Picker-X demand and a new Singapore office. " * 4,
                  ss["BodyText"]),
    ]
    SimpleDocTemplate(out, pagesize=A4).build(story)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "sample.pdf")
