"""Standalone diagnostic paper pattern for segment remnant test blocks.

Unlike :func:`bookmend.worksheet.make_sheet`, this pattern does not inspect the
trial assembly and is not gated on ``Fit.ready``.  When the formal repair blank
is stopped by trial fitting, the segment-numbered troubleshooting pattern can
still be produced on its own: it records the selected segment, its critical
clearance, the thin/thick remnant stacks that bracket it, the true-length
strip outlines at 1:1, and the slips that were rejected because they cannot
reach the contact length.

The SVG canvas uses millimetre user units at 1:1 (``width="210mm"`` with a
matching ``viewBox``), so the strip rectangles and the 20 mm scale line print
at real size when the viewer prints at 100 %.  Long bilingual lines are
wrapped to the content width (CJK characters may break between any two
glyphs); the page height grows with the wrapped content.
"""

from html import escape
from pathlib import Path
from xml.etree import ElementTree as ET

from bookmend.case.documents import atomic_text
from bookmend.fitting.blocks import (
    THICK,
    THIN,
    BlockGroup,
    BlockPlan,
    load_remnants,
    plan_blocks,
    target_from_reading,
)


NS = "http://www.w3.org/2000/svg"
INK = "#18332f"
MUTED = "#526c66"
GREEN = "#2d6d62"
GREEN_TINT = "#e2eee7"
RED = "#aa4e39"
RED_TINT = "#f4e3dc"
AMBER = "#b07a3c"
AMBER_TINT = "#f5e9d8"
PAPER = "#f1f5ef"

PAGE_WIDTH_MM = 210.0
MARGIN_MM = 8.0
CONTENT_WIDTH_MM = PAGE_WIDTH_MM - 2 * MARGIN_MM


def _element(parent, tag, **attributes):
    attrs = {name.replace("_", "-"): str(value) for name, value in attributes.items()}
    return ET.SubElement(parent, tag, attrs)


def _r(value) -> float:
    """Round geometry to 0.01 mm so serialized coordinates stay clean."""
    return round(float(value), 2)


def _text(parent, x, y, content, size=3.0, fill=INK, weight=None, anchor="start",
          identifier=None):
    attrs = {"x": _r(x), "y": _r(y), "font-size": size, "fill": fill,
             "font-family": "sans-serif", "text-anchor": anchor}
    if weight:
        attrs["font-weight"] = weight
    if identifier:
        attrs["id"] = identifier
    node = _element(parent, "text", **attrs)
    node.text = content
    return node


def _char_width(char: str, size: float) -> float:
    """Conservative advance estimate in mm for one glyph at ``size`` mm."""
    code = ord(char)
    if code > 0x2E7F or char in "—–":
        # CJK / full-width glyphs and dashes occupy roughly one em.
        return size
    return size * 0.60


def _text_width(content: str, size: float) -> float:
    return sum(_char_width(char, size) for char in content)


def _wrap_lines(text: str, size: float, max_width: float) -> list[str]:
    """Greedy wrap on spaces; over-long tokens (including CJK runs) break glyph-wise."""
    lines: list[str] = []
    line = ""
    for word in text.split(" "):
        candidate = word if not line else f"{line} {word}"
        if _text_width(candidate, size) <= max_width:
            line = candidate
            continue
        if line:
            lines.append(line)
            line = ""
        if _text_width(word, size) <= max_width:
            line = word
            continue
        buffer = ""
        for char in word:
            if buffer and _text_width(buffer + char, size) > max_width:
                lines.append(buffer)
                buffer = char
            else:
                buffer += char
        line = buffer
    if line:
        lines.append(line)
    return lines or [""]


def _paragraph(parent, x, top, content, size, max_width, fill=INK, weight=None,
               leading=None, identifier=None) -> float:
    """Draw wrapped text whose top is at ``top``; return consumed vertical mm."""
    lines = _wrap_lines(content, size, max_width)
    lead = leading if leading is not None else size * 1.6
    baseline = top + size * 0.82
    for index, line in enumerate(lines):
        _text(parent, x, baseline + index * lead, line, size, fill, weight=weight,
              identifier=identifier if index == 0 else None)
    return len(lines) * lead


def _clamp_bar(svg, y: float, width: float, plan: BlockPlan) -> float:
    """Draw the categorical thin–critical–thick clamp row."""
    target = plan.target
    gap = 6.0
    box_w = round((width - 2 * MARGIN_MM - 2 * gap) / 3, 2)
    box_h = 13.0
    xs = [MARGIN_MM + index * (box_w + gap) for index in range(3)]
    centers = [x + box_w / 2 for x in xs]
    mid_y = y + box_h / 2

    # Connectors spanning the full gaps between chips.
    _element(svg, "line", x1=_r(xs[0] + box_w), y1=_r(mid_y),
             x2=_r(xs[1]), y2=_r(mid_y), stroke=MUTED, stroke_width=0.3)
    _element(svg, "line", x1=_r(xs[1] + box_w), y1=_r(mid_y),
             x2=_r(xs[2]), y2=_r(mid_y), stroke=MUTED, stroke_width=0.3)

    def chip(index, fill, stroke, lines, text_fill, identifier, dashed=False):
        attrs = {"x": _r(xs[index]), "y": _r(y), "width": box_w, "height": box_h,
                 "rx": 1.2, "fill": fill, "stroke": stroke, "stroke-width": 0.4,
                 "id": identifier}
        if dashed:
            attrs["stroke-dasharray"] = "2.2 1.6"
        _element(svg, "rect", **attrs)
        for offset, (content, size, weight) in enumerate(lines):
            _text(svg, centers[index], y + 4.6 + offset * 4.6, content, size,
                  text_fill, weight=weight, anchor="middle")

    if plan.thin is not None:
        chip(0, GREEN_TINT, GREEN, (
            (f"偏薄 THIN", 2.8, "bold"),
            (f"{plan.thin.total_um} µm · {plan.thin.delta_um:+d}", 2.7, None),
        ), INK, "clamp-thin")
    else:
        chip(0, "#ffffff", RED, (
            ("缺偏薄档", 2.9, "bold"), ("NO THIN GROUP", 2.3, None),
        ), RED, "missing-thin", dashed=True)

    chip(1, INK, INK, (
        (f"临界 C · {target.code}", 2.8, "bold"),
        (f"{target.critical_um} µm", 2.9, "bold"),
    ), "#ffffff", "clamp-critical")

    if plan.thick is not None:
        chip(2, RED_TINT, RED, (
            (f"偏厚 THICK", 2.8, "bold"),
            (f"{plan.thick.total_um} µm · {plan.thick.delta_um:+d}", 2.7, None),
        ), INK, "clamp-thick")
    else:
        chip(2, "#ffffff", RED, (
            ("缺偏厚档", 2.9, "bold"), ("NO THICK GROUP", 2.3, None),
        ), RED, "missing-thick", dashed=True)

    return y + box_h + 7


def _draw_group(svg, y: float, width: float, plan: BlockPlan, side: str) -> float:
    group = plan.group(side)
    tag = "偏薄" if side == THIN else "偏厚"
    tint = GREEN_TINT if side == THIN else RED_TINT
    stroke = GREEN if side == THIN else RED
    section = _element(svg, "g", id=f"{side}-block", **{"data-side": side})
    text_width = width - MARGIN_MM - 11 - 8

    if group is not None:
        section.set("data-total-um", str(group.total_um))
        section.set("data-delta-um", str(group.delta_um))

        header = (
            f"{tag} · {('Thin block under' if side == THIN else 'Thick block over')} "
            f"critical — stack {group.total_um} µm vs {plan.target.critical_um} µm "
            f"({group.delta_um:+d} µm) · contact {group.length_mm}/{group.required_mm} mm"
        )
        header_lines = _wrap_lines(header, 3.1, text_width)
        band_h = 4.2 + len(header_lines) * 4.6
        _element(section, "rect", x=MARGIN_MM, y=_r(y), width=_r(width - 2 * MARGIN_MM),
                 height=_r(band_h), rx=1, fill=tint, stroke=stroke, stroke_width=0.35)
        for index, line in enumerate(header_lines):
            _text(section, 11, y + 4.0 + index * 4.6, line, 3.1, INK, weight="bold")
        cursor = y + band_h + 2.5

        for piece in group.pieces:
            label = (f"{piece.id} · {piece.title} · gauge {piece.gauge_um} µm · "
                     f"{piece.length_mm} × {piece.width_mm or '—'} mm · "
                     f"batch {piece.batch or '—'}")
            consumed = _paragraph(section, MARGIN_MM, cursor, label, 2.7,
                                  width - 2 * MARGIN_MM, fill=INK)
            cursor += consumed + 1.0

            rect_h = float(piece.width_mm) if piece.width_mm > 0 else 20.0
            rect_y = cursor + 0.5
            piece_group = _element(section, "g", id=f"piece-{piece.id}",
                                   **{"data-gauge-um": str(piece.gauge_um),
                                      "data-length-mm": str(piece.length_mm)})
            _element(piece_group, "rect", x=MARGIN_MM, y=_r(rect_y),
                     width=piece.length_mm, height=_r(rect_h), fill="#eef4ec",
                     stroke=GREEN, stroke_width=0.3)
            cy = rect_y + rect_h / 2
            arrow_end = MARGIN_MM + piece.length_mm - 4
            show_id = piece.length_mm >= 26 and rect_h >= 10
            # Keep the grain arrow clear of the in-strip ID label.
            arrow_x1 = (10.5 + _text_width(piece.id, 2.8) + 1.8) if show_id else 12.0
            _element(piece_group, "line", x1=_r(arrow_x1), y1=_r(cy), x2=_r(arrow_end),
                     y2=_r(cy), stroke=GREEN, stroke_width=0.25)
            _element(piece_group, "path",
                     d=f"M {_r(arrow_end - 2)} {_r(cy - 1.3)} l 2.4 1.3 l -2.4 1.3",
                     fill="none", stroke=GREEN, stroke_width=0.3)
            if show_id:
                _text(piece_group, 10.5, cy + 1.0, piece.id, 2.8, "#1d4439")
            cursor = rect_y + rect_h + 6.0

        equation = " + ".join(str(piece.gauge_um) for piece in group.pieces)
        equation_text = (
            f"Stack total {group.total_um} µm = {equation} · {len(group.pieces)} slip(s) · "
            f"effective block length {group.length_mm} mm (shortest slip) ≥ required "
            f"{group.required_mm} mm — length contact check passed"
        )
        consumed = _paragraph(section, MARGIN_MM, cursor, equation_text, 2.8,
                              width - 2 * MARGIN_MM, fill=INK, weight="bold")
        return cursor + consumed + 4.0

    relation = "strictly below" if side == THIN else "strictly above"
    title_line = (
        f"{tag} · {'缺偏薄档' if side == THIN else '缺偏厚档'} — "
        f"no usable {side} group is available; keep the other tier and mark this side missing."
    )
    detail_line = (
        f"No subset of same-batch slips with every length ≥ {plan.required_mm} mm "
        f"sums {relation} the {plan.target.critical_um} µm critical value."
    )
    title_lines = _wrap_lines(title_line, 3.1, text_width)
    detail_lines = _wrap_lines(detail_line, 2.6, text_width)
    box_h = 4.0 + len(title_lines) * 4.6 + 1.6 + len(detail_lines) * 4.0 + 3.0
    _element(section, "rect", x=MARGIN_MM, y=_r(y), width=_r(width - 2 * MARGIN_MM),
             height=_r(box_h), rx=1, fill="#ffffff", stroke=RED, stroke_width=0.4,
             **{"stroke-dasharray": "2.4 1.6"})
    for index, line in enumerate(title_lines):
        _text(section, 11, y + 4.2 + index * 4.6, line, 3.1, RED, weight="bold")
    detail_top = y + 4.2 + len(title_lines) * 4.6 + 1.2
    for index, line in enumerate(detail_lines):
        _text(section, 11, detail_top + 3.0 + index * 4.0, line, 2.6, MUTED)
    return y + box_h + 5


def _draw_excluded(svg, y: float, width: float, plan: BlockPlan) -> float:
    group = _element(svg, "g", id="excluded-pieces")
    heading = ("Not counted · 厚度合适但接触不到的纸片 "
                "(gauge fits, length cannot reach — excluded from both groups)")
    consumed = _paragraph(group, MARGIN_MM, y, heading, 3.1,
                          width - 2 * MARGIN_MM, fill=RED, weight="bold")
    y += consumed + 2.0
    for item in plan.excluded:
        remnant = item.remnant
        line = (
            f"• {remnant.id} · gauge {remnant.gauge_um} µm · "
            f"length {remnant.length_mm} mm < required {plan.required_mm} mm — {item.reason}"
        )
        consumed = _paragraph(group, 10, y, line, 2.6, width - 18, fill=MUTED)
        y += consumed + 1.0
    return y + 2.5


def make_pattern_svg(plan: BlockPlan) -> str:
    """Render the segment diagnostic paper pattern as a 1:1 SVG document."""
    target = plan.target
    width = PAGE_WIDTH_MM
    svg = ET.Element("svg", {
        "xmlns": NS,
        "width": f"{width:g}mm",
        "font-family": "sans-serif",
        "data-format": "bookmend-diagnostic-pattern",
        "data-segment": target.code,
        "data-segment-number": str(target.number),
        "data-critical-um": str(target.critical_um),
        "data-survey": target.survey,
    })

    cursor = 9.0
    _text(svg, MARGIN_MM, cursor + 4.2, "BookMend · Diagnostic clearance pattern",
          5.4, INK, weight="bold", identifier="pattern-title")
    cursor += 9.5

    heading = (
        f"排查纸样 · 段号 {target.code}（第 {target.number} 段） · "
        f"{target.survey or 'Survey sample'} · spine {target.start}–{target.end} mm"
    )
    cursor += _paragraph(svg, MARGIN_MM, cursor, heading, 3.5,
                         width - 2 * MARGIN_MM, identifier="segment-heading") + 1.8

    subtitle = (
        f"Critical clearance {target.critical_um} µm (untouched before-repair reading) · "
        f"contact length {plan.required_mm} mm · same-batch pool "
        f"{plan.batch or 'all supplied batches'} · "
        f"build the two stacks below and probe the segment"
    )
    cursor += _paragraph(svg, MARGIN_MM, cursor, subtitle, 2.8,
                         width - 2 * MARGIN_MM, fill=MUTED) + 2.2

    cursor = _clamp_bar(svg, cursor, width, plan)
    cursor = _draw_group(svg, cursor, width, plan, THIN)
    cursor = _draw_group(svg, cursor, width, plan, THICK)
    if plan.excluded:
        cursor = _draw_excluded(svg, cursor, width, plan)

    # 1:1 scale line on its own row; the standalone issuance note gets a second
    # row so the two footer texts can never collide.
    footer_y = cursor + 3.0
    _element(svg, "line", id="scale-line", x1=MARGIN_MM, y1=_r(footer_y),
             x2=28, y2=_r(footer_y), stroke=INK, stroke_width=0.3)
    for tick_x in (MARGIN_MM, 28):
        _element(svg, "line", x1=tick_x, x2=tick_x, y1=_r(footer_y - 1),
                 y2=_r(footer_y + 1), stroke=INK, stroke_width=0.3)
    _text(svg, 31, footer_y + 1.0, "20 mm · print at actual size and check this line",
          3.0, INK)
    note = (f"Segment {target.code} pattern · standalone sheet — issued even when "
            f"the formal trial is blocked")
    _paragraph(svg, MARGIN_MM, footer_y + 3.4, note, 2.6,
               width - 2 * MARGIN_MM, fill=MUTED)
    height = footer_y + 12.0

    svg.set("height", f"{_r(height):g}mm")
    svg.set("viewBox", f"0 0 {width:g} {_r(height):g}")
    ET.indent(svg)
    return ET.tostring(svg, encoding="unicode") + "\n"


def write_pattern_svg(plan: BlockPlan, destination: Path | str) -> None:
    """Atomically write the diagnostic pattern SVG (no trial-readiness gate)."""
    atomic_text(Path(destination), make_pattern_svg(plan))


def _table(header, rows):
    head = "".join(f"<th>{escape(str(cell))}</th>" for cell in header)
    body = "".join(
        "<tr>" + "".join(f"<td>{escape(str(cell))}</td>" for cell in row) + "</tr>"
        for row in rows
    )
    return f"<table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>"


def pattern_report(plan: BlockPlan) -> str:
    """Render the same plan as a printable HTML troubleshooting note."""
    target = plan.target

    def group_rows(group: BlockGroup | None, side: str):
        if group is None:
            return [(side, "MISSING — 缺档", "—", "—", "—",
                     "No eligible same-batch stack on this side.")]
        return [
            (side, piece.id, piece.stock or piece.label, f"{piece.gauge_um} µm",
             f"{piece.length_mm} × {piece.width_mm or '—'} mm", piece.batch or "—")
            for piece in group.pieces
        ]

    piece_table = _table(
        ("Side / 档位", "Remnant", "Stock / label", "Gauge", "Length × width", "Batch"),
        group_rows(plan.thin, "Thin 偏薄") + group_rows(plan.thick, "Thick 偏厚"),
    )
    bracket = _table(
        ("Side", "Stack total", "Vs critical", "Contact length", "Verdict"),
        [
            ("Thin 偏薄",
             f"{plan.thin.total_um} µm" if plan.thin else "—",
             f"{plan.thin.delta_um:+d} µm" if plan.thin else "missing",
             f"{plan.thin.length_mm} / {plan.required_mm} mm" if plan.thin else "—",
             "Enters the gap (under)" if plan.thin else plan.missing_note(THIN)),
            ("Critical 临界", f"{target.critical_um} µm", "0",
             f"segment {target.start}–{target.end} mm", "Boundary value"),
            ("Thick 偏厚",
             f"{plan.thick.total_um} µm" if plan.thick else "—",
             f"{plan.thick.delta_um:+d} µm" if plan.thick else "missing",
             f"{plan.thick.length_mm} / {plan.required_mm} mm" if plan.thick else "—",
             "Stops in the gap (over)" if plan.thick else plan.missing_note(THICK)),
        ],
    )
    excluded_table = _table(
        ("Remnant", "Gauge", "Length", "Reason not counted"),
        [(item.remnant.id, f"{item.remnant.gauge_um} µm", f"{item.remnant.length_mm} mm",
          item.reason) for item in plan.excluded],
    ) if plan.excluded else "<p>No slips were excluded by the contact-length rule.</p>"

    missing = plan.missing_sides
    banner = ""
    if missing:
        names = "、".join("偏薄档 (thin)" if side == THIN else "偏厚档 (thick)" for side in missing)
        banner = (f'<p class="missing">One side could not be assembled from the available '
                  f'same-batch remnants: <strong>{escape(names)}</strong>. The achievable tier '
                  f'is kept and the missing side is marked on the paper pattern.</p>')
    else:
        banner = "<p class='ok'>Both bracketing groups are available; the thin and thick blocks clamp the critical value.</p>"

    style = (
        "body{font:11pt system-ui,sans-serif;margin:12mm;color:#243f37}"
        "h1{margin:0 0 3mm}h2{margin:6mm 0 2mm}"
        "table{border-collapse:collapse;width:100%;margin:3mm 0}"
        "td,th{border:.25mm solid #a2b5aa;padding:2mm 3mm;text-align:left;"
        "font-variant-numeric:tabular-nums}"
        "th{background:#e3ece2}.missing{background:#f4e3dc;border:.3mm solid #aa4e39;"
        "padding:3mm}.ok{background:#e2eee7;border:.3mm solid #2d6d62;padding:3mm}"
        "@media print{body{margin:0}section{break-inside:avoid}}"
    )
    return (
        '<!doctype html><html lang="zh-CN"><meta charset="utf-8">'
        f"<title>Diagnostic pattern {escape(target.code)}</title>"
        f"<style>{style}</style><body>"
        f"<h1>BookMend diagnostic clearance pattern · 排查纸样 {escape(target.code)}</h1>"
        f"<p>{escape(target.survey)} · segment number {target.number} (段号 {escape(target.code)}) "
        f"· spine {target.start}–{target.end} mm · critical clearance "
        f"<strong>{target.critical_um} µm</strong> · contact length {plan.required_mm} mm</p>"
        f"{banner}<h2>Bracket summary</h2>{bracket}"
        f"<h2>Stack composition</h2>{piece_table}"
        f"<h2>Rejected slips — thickness suitable but cannot reach</h2>{excluded_table}"
        '<p class="sign">This segment pattern is issued independently of the formal cutting sheet; '
        "it remains available when the formal blank is stopped by trial fitting.</p>"
        "</body></html>"
    )


def write_pattern_report(plan: BlockPlan, destination: Path | str) -> None:
    """Atomically write the HTML troubleshooting note."""
    atomic_text(Path(destination), pattern_report(plan))


def plan_job_segment(job, index: int, remnants=None, required_length_mm=None,
                     batch: str | None = None) -> BlockPlan:
    """Convenience entry point: plan one of the current job's survey segments."""
    target = target_from_reading(job.survey, index)
    pool = load_remnants() if remnants is None else tuple(remnants)
    return plan_blocks(target, pool, required_length_mm, batch)


def make_job_pattern_svg(job, index: int, remnants=None, required_length_mm=None,
                         batch: str | None = None) -> str:
    """Build the pattern SVG directly from a bench job and segment ordinal."""
    return make_pattern_svg(plan_job_segment(job, index, remnants, required_length_mm, batch))
