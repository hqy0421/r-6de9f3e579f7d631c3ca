"""Printable folder score and cut guides at physical size."""

from xml.etree import ElementTree as ET

from bookmend.case.documents import atomic_text


def _label(root, x, y, text, size=3):
    item = ET.SubElement(root, "text", x=str(x), y=str(y),
                         attrib={"font-size": str(size), "font-family": "sans-serif", "fill": "#203e32"})
    item.text = str(text)


def folder_svg(pattern):
    if not pattern.fits:
        raise ValueError("Folder template exceeds the entered stock.")
    padding = 9
    width = max(pattern.total_length + 2 * padding, 106)
    height = pattern.total_width + 35
    root = ET.Element("svg", xmlns="http://www.w3.org/2000/svg", width=f"{width}mm", height=f"{height}mm",
                      viewBox=f"0 0 {width} {height}")
    _label(root, 8, 7, "BookMend protective folder", 4)
    _label(root, 8, 13, pattern.spec.name, 3.2)
    _label(root, 8, 18, f"Central base: {pattern.panel_length} × {pattern.panel_width} mm")
    shape = ET.SubElement(root, "g", transform=f"translate({padding} 22)")
    points = " ".join(f"{x},{y}" for x, y in pattern.outline)
    ET.SubElement(shape, "polygon", points=points, fill="none", stroke="#1b3b31", attrib={"stroke-width": ".42"})
    for guide in pattern.guides:
        ET.SubElement(shape, "line", x1=str(guide.x1), y1=str(guide.y1), x2=str(guide.x2), y2=str(guide.y2),
                      stroke="#58806a", attrib={"stroke-width": ".4", "stroke-dasharray": "1.5 1", "data-fold": guide.description})
    base_x = pattern.outline[0][0]
    base_y = pattern.outline[2][1]
    _label(shape, base_x + 3, base_y + 5, "Object base")
    _label(shape, base_x + 3, pattern.spec.tuck + 5, "Lid")
    bottom = height - 8
    ET.SubElement(root, "line", x1="8", x2="58", y1=str(bottom), y2=str(bottom),
                  stroke="#1b3b31", attrib={"stroke-width": ".5"})
    for x in (8, 58):
        ET.SubElement(root, "line", x1=str(x), x2=str(x), y1=str(bottom - 2), y2=str(bottom + 2), stroke="#1b3b31")
    _label(root, 8, bottom + 5, "50 mm. Print at actual size. Dashed lines are folds.", 2.8)
    return ET.tostring(root, encoding="unicode")


def write_folder(path, pattern):
    atomic_text(path, folder_svg(pattern))
