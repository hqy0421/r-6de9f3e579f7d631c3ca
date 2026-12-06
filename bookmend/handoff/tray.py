"""Write a practical setup note for the station staging tray."""

from html import escape
from xml.etree import ElementTree as ET

from bookmend.fabrication.measure import tray_notes
from bookmend.handoff.reports import _document, _table


def diagram(tray, row):
    reach_x = max(tray.length, tray.padding + row.object_length)
    reach_y = max(tray.width, tray.padding + row.object_width)
    canvas = ET.Element("svg", xmlns="http://www.w3.org/2000/svg", viewBox=f"-2 -2 {reach_x + 4} {reach_y + 4}",
                        width=f"{reach_x}mm", height=f"{reach_y}mm")
    ET.SubElement(canvas, "rect", x="0", y="0", width=str(tray.length), height=str(tray.width),
                  fill="#f1efe1", stroke="#6f8d7d", attrib={"stroke-width": ".6"})
    ET.SubElement(canvas, "rect", x=str(tray.padding), y=str(tray.padding), width=str(row.area_length),
                  height=str(row.area_width), fill="#e1ecdf", stroke="#487d6a",
                  attrib={"stroke-width": ".45", "stroke-dasharray": "2 1"})
    ET.SubElement(canvas, "rect", x=str(tray.padding), y=str(tray.padding), width=str(row.object_length),
                  height=str(row.object_width), fill="#a7c8b7" if row.fits else "#e1a88f",
                  stroke="#345d4b", attrib={"stroke-width": ".46"})
    for x, color, marker in (
        (tray.padding, "#24533b", "Handling edge"), (tray.length - tray.padding - tray.wipe_mm, "#8b5d36", "Cleaning lane"),
    ):
        line = ET.SubElement(canvas, "line", x1=str(x), y1="0", x2=str(x), y2=str(tray.width), stroke=color,
                             attrib={"stroke-dasharray": "1.2 .9", "stroke-width": ".5"})
        ET.SubElement(line, "title").text = marker
    ET.SubElement(canvas, "title").text = ("Quarter-turned " if row.inverted else "Lengthwise ") + row.name
    return ET.tostring(canvas, encoding="unicode")


def tray_report(tray, options):
    choice = options[0]
    header = (
        f"<p>{escape(choice.name)} · {tray.length} × {tray.width} mm bench tray.</p>"
        f"<p>Leave {tray.padding} mm on each handling edge and {tray.wipe_mm} mm for the cleaning lane.</p>"
        f"<p>{escape(tray_notes(options))}</p>"
    )
    candidates = _table(
        ("Placement", "Length × width mm", "Along tray mm left", "Across tray mm left", "Fits"),
        [(("Quarter turn" if row.inverted else "Lengthwise"),
          f"{row.object_length} × {row.object_width}", row.length_margin, row.width_margin, "Yes" if row.fits else "No")
         for row in options],
    )
    panels = []
    for row in options:
        label = "Quarter turn" if row.inverted else "Lengthwise"
        panels.append(f"<section><h2>{label}</h2>{diagram(tray, row)}</section>")
    return _document(f"{tray.title} · staging check", header + candidates + "".join(panels))
