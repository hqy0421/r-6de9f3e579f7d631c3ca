"""Produce a local photo contact sheet for the repair folder."""

from html import escape


def contact_sheet(title, photos):
    if not photos:
        raise ValueError("Select repair photographs for the contact sheet.")
    style = (
        "body{margin:12mm;color:#214238;font:11pt system-ui,sans-serif}"
        "main{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:5mm}"
        "figure{margin:0;padding:3mm;border:1px solid #b0bdaf;break-inside:avoid}"
        "img{display:block;width:100%;max-height:90mm;object-fit:contain;background:#ecf0e6}"
        "p{margin:2mm 0}h2{font-size:12pt;margin:0 0 2mm}"
        "@media print{body{margin:0}main{display:block}figure{margin:3mm 0}}"
    )
    rows = []
    for photo in photos:
        width, height = photo.dimensions
        row = (
            f"<figure><h2>{escape(photo.phase)} · {escape(photo.accession)}</h2>"
            f'<img alt="{escape(photo.caption, quote=True)}" src="data:image/png;base64,{photo.png}">'
            f"<figcaption><p>{escape(photo.caption)}</p><p>{escape(photo.taken)} · {escape(photo.observer)} · "
            f"{width} × {height} px</p></figcaption></figure>"
        )
        rows.append(row)
    return (
        '<!doctype html><html lang="en"><meta charset="utf-8"><title>BookMend photo documentation</title>'
        f"<style>{style}</style><h1>{escape(title)}</h1><p>{len(photos)} bench photographs</p>"
        "<main>" + "".join(rows) + "</main></html>"
    )
