"""Printable workshop administration documents and current physical stock sketches."""

from html import escape
from xml.etree import ElementTree as ET

from bookmend.case.documents import atomic_text
from bookmend.fitting.inspection import materials_summary
from bookmend.fabrication.stock import totals


def _cells(values, tag):
    return "".join(f"<{tag}>{escape(str(value))}</{tag}>" for value in values)


def _table(header, rows):
    titles = _cells(header, "th")
    figures = "".join("<tr>" + _cells(row, "td") + "</tr>" for row in rows)
    return f"<table><thead><tr>{titles}</tr></thead><tbody>{figures}</tbody></table>"


def _document(title, body, locale="en"):
    style = (
        "body{font:11pt system-ui,sans-serif;margin:12mm;color:#243f37}"
        "h1{margin:0 0 4mm}h2{margin-top:6mm}table{border-collapse:collapse;width:100%;margin:4mm 0}"
        "td,th{border:.25mm solid #a2b5aa;padding:2mm 3mm;text-align:left;font-variant-numeric:tabular-nums}"
        "th{background:#e3ece2}tr{break-inside:avoid}thead{display:table-header-group}.sign{border-bottom:1px solid;"
        "margin-top:8mm;color:#526d61}svg{display:block;max-width:100%;height:auto}"
        "@media print{body{margin:0}section{break-inside:avoid}}"
    )
    return (
        f'<!doctype html><html lang="{locale}"><meta charset="utf-8"><title>{escape(title)}</title>'
        f"<style>{style}</style><body><h1>{escape(title)}</h1>{body}</body></html>"
    )


def inspection_report(survey, review, accession, conservator):
    header = f"<p>{escape(survey.name)} · {escape(accession)} · {escape(conservator)}</p>"
    state = "<p>Original bench state: " + ("ready to cut" if review.ready else "trial blocked") + ".</p>"
    parts = _table(
        ("Part", "Stock", "Length × width mm", "Layers overlap mm", "Tight length mm", "Least clearance µm", "Cut notes"),
        [
            (row.key, row.stock, f"{row.length} × {row.width}", row.overlap_mm, row.shortage_mm,
             row.least_slack if row.least_slack is not None else "—", "; ".join(row.issues) or "Accepted")
            for row in review.used
        ],
    )
    materials = _table(
        ("Stock", "Planned blanks", "Cut checked", "Nominal area mm²", "Parts in tight bands"),
        [(row["stock"], row["blanks"], row["good"], row["nominal_area"], row["clearance_issues"])
         for row in materials_summary(review)],
    )
    trouble = _table(
        ("Head–tail mm", "Installed layers", "Clearance µm"),
        [(f"{band.start}–{band.end}", ", ".join(band.part_keys) or "—", band.slack)
         for band in review.tight_intervals],
    )
    return _document(
        "BookMend fit inspection", header + state + "<h2>Components</h2>" + parts +
        "<h2>Material totals</h2>" + materials + "<h2>Tight intervals</h2>" + trouble +
        '<p class="sign">Bench sign-off</p>',
    )


def stock_pattern(stock_sheet):
    root = ET.Element("svg", xmlns="http://www.w3.org/2000/svg",
                      width=f"{stock_sheet.stock.length}mm", height=f"{stock_sheet.stock.width}mm",
                      viewBox=f"0 0 {stock_sheet.stock.length} {stock_sheet.stock.width}")
    ET.SubElement(root, "rect", x="0", y="0", width=str(stock_sheet.stock.length), height=str(stock_sheet.stock.width),
                  fill="#f3f1df", stroke="#455e51")
    for row in stock_sheet.parts:
        element = ET.SubElement(root, "g", {"data-component": row.key})
        ET.SubElement(element, "rect", x=str(row.x), y=str(row.y), width=str(row.length), height=str(row.width),
                      fill="#dce8d9", stroke="#42705c", attrib={"stroke-width": ".45"})
        ET.SubElement(element, "text", x=str(row.x + 1), y=str(row.y + min(row.width - 1, 5)),
                      attrib={"font-size": "4", "font-family": "sans-serif", "fill": "#23483c"}).text = row.key
    return ET.tostring(root, encoding="unicode")


def stock_report(title, schedule):
    figures = totals(schedule)
    values = (
        f"<p>{figures['blanks']} blanks placed · {figures['blocked']} need attention · "
        f"{figures['used_area']} mm² in {figures['material_area']} mm² of used stock.</p>"
        f"<p>Working edge {schedule.margin} mm; between blanks {schedule.gap} mm.</p>"
    )
    sections = []
    for sheet in schedule.sheets:
        heading = escape(f"{sheet.stock.key} · sheet {sheet.number}")
        notes = _table(("Component", "Along grain mm", "Across grain mm", "Size mm"),
                       [(row.key, row.x, row.y, f"{row.length} × {row.width}") for row in sheet.parts])
        sections.append(f"<section><h2>{heading}</h2>{stock_pattern(sheet)}{notes}</section>")
    unfinished = _table(("Still unplaced", "Reason"), schedule.leftovers) if schedule.leftovers else ""
    return _document(f"{title} · stock planning", values + unfinished + "".join(sections))


def inventory_report(catalog, lots, movements, amounts):
    entries = _table(("Lot", "Stock", "Dimensions mm", "Received", "On shelf", "Location", "Supplier"), [
        (row.id, catalog[row.stock].label, f"{row.length} × {row.width}", row.purchased,
         amounts[row.id], row.shelf, row.supplier)
        for row in sorted(lots.values(), key=lambda item: item.id)
    ])
    history = _table(("Lot", "Date", "Change", "Reason"), [
        (item.lot, item.on, f"{item.units:+d}", item.why)
        for item in sorted(movements, key=lambda value: (value.on, value.id), reverse=True)
    ])
    return _document("BookMend stock inventory", "<h2>On hand</h2>" + entries + "<h2>Movement log</h2>" + history)


def save_report(path, markup):
    atomic_text(path, markup)
