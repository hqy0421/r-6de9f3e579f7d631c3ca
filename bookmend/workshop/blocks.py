"""Workshop dialog: pick a spine segment and plan remnant bracket blocks."""

from pathlib import Path
import tkinter as tk
from tkinter import ttk

from bookmend.fitting.blocks import (
    THICK,
    THIN,
    load_remnants,
    plan_blocks,
    target_from_reading,
)
from bookmend.handoff.pattern import write_pattern_report, write_pattern_svg
from bookmend.workshop.panes import Pane


class PatternPane(Pane):
    """Choose one surveyed segment and find thin/thick remnant stacks."""

    def __init__(self, owner, remnants=None):
        super().__init__(
            owner,
            "Diagnostic gap pattern · remnant test blocks",
            "For the selected spine segment, stack same-batch leftover slips into a "
            "thin block below and a thick block above the critical clearance. A slip "
            "with suitable gauge but too short to contact the segment is excluded. "
            "The segment-numbered pattern exports even when the formal trial is blocked.",
            "1000x780",
        )
        self.owner = owner
        self.survey = owner.job.survey
        self.pool = tuple(remnants if remnants is not None else load_remnants())
        self.plan = None

        controls = self.row()
        labels = [
            f"{index + 1:02d} · {reading.start}–{reading.end} mm · "
            f"critical {reading.before_um} µm"
            for index, reading in enumerate(self.survey.readings)
        ]
        self.segment_var, self.segment_picker = self.selection(
            controls, "Selected segment · 段号", labels, width=52,
        )
        self.segment_picker.bind("<<ComboboxSelected>>", lambda event: self._load_segment())
        batches = sorted({item.batch for item in self.pool if item.batch})
        self.batch_var, self.batch_picker = self.selection(
            controls, "Same batch", batches, width=20,
        )
        if batches:
            self.batch_picker.current(0)
        self.contact = self.entry(controls, "Contact length mm", "", width=10)

        tools = self.row()
        self.find_button = self.button(tools, "Find bracketing groups", self.calculate,
                                       "Export.TButton")
        self.load_button = self.button(tools, "Load remnants JSON…", self.load_remnant_file)
        self.svg_button = self.button(tools, "Export pattern SVG", self.export_svg)
        self.html_button = self.button(tools, "Save HTML note", self.export_html)
        self.svg_button.state(["disabled"])
        self.html_button.state(["disabled"])

        self.summary_var = tk.StringVar(value="Choose a segment and find the two groups.")
        ttk.Label(self.surface, textvariable=self.summary_var, wraplength=940,
                  justify="left", style="Field.TLabel").pack(anchor="w", pady=(4, 6))

        ttk.Label(self.surface, text="Bracketing groups (one usable stack per side)",
                  style="Section.TLabel").pack(anchor="w")
        self.group_tree = self.tree(self.surface, (
            ("side", 235), ("piece", 105), ("gauge", 85), ("length", 85),
            ("width", 85), ("batch", 150),
        ), 9)

        ttk.Label(self.surface, text="Not counted — gauge fits but the slip cannot reach",
                  style="Section.TLabel").pack(anchor="w", pady=(6, 0))
        self.excluded_tree = self.tree(self.surface, (
            ("remnant", 110), ("gauge", 80), ("length", 90), ("reason", 560),
        ), 4)

        self.segment_picker.current(self._initial_index())
        self._load_segment()
        if not self.pool:
            self.summary_var.set("No remnant records loaded. Use “Load remnants JSON…” "
                                  "or add samples/remnants.json next to the application.")

    def _initial_index(self) -> int:
        selected_x = getattr(self.owner, "selected_x", None)
        if selected_x is not None:
            for index, reading in enumerate(self.survey.readings):
                if reading.start <= selected_x < reading.end:
                    return index
        picker = getattr(self.owner, "reading_picker", None)
        if picker is not None and picker.current() >= 0:
            return picker.current()
        return 0

    def _selected_index(self) -> int:
        index = self.segment_picker.current()
        if index < 0 or index >= len(self.survey.readings):
            raise ValueError("Choose a segment from the list.")
        return index

    def _load_segment(self, event=None):
        reading = self.survey.readings[self._selected_index()]
        self.contact.set(str(reading.end - reading.start))

    def _required_length(self) -> int | None:
        raw = self.contact.get().strip()
        if not raw:
            return None
        try:
            return int(raw)
        except ValueError as error:
            raise ValueError("Contact length must be a whole number of millimetres.") from error

    def calculate(self):
        index = self._selected_index()
        target = target_from_reading(self.survey, index)
        batch = self.batch_var.get().strip() or None
        self.plan = plan_blocks(target, self.pool, self._required_length(), batch)
        self._paint_groups()
        self._paint_excluded()
        self.svg_button.state(["!disabled"])
        self.html_button.state(["!disabled"])
        self.summary_var.set(self._summary_text())
        if self.plan.complete:
            self.notice.set(
                f"{target.code}: thin {self.plan.thin.total_um} µm and thick "
                f"{self.plan.thick.total_um} µm clamp the {target.critical_um} µm critical value."
            )
        else:
            missing = "、".join("偏薄档 (thin)" if side == THIN else "偏厚档 (thick)"
                                for side in self.plan.missing_sides)
            self.notice.set(f"{target.code}: {missing} could not be assembled; the other tier is kept.")

    def _summary_text(self) -> str:
        plan = self.plan
        target = plan.target
        lines = [
            f"段号 {target.code}（第 {target.number} 段） · {target.survey} · "
            f"{target.start}–{target.end} mm · critical {target.critical_um} µm · "
            f"contact ≥ {plan.required_mm} mm · batch {plan.batch or 'all'}.",
        ]
        for side, name in ((THIN, "Thin 偏薄"), (THICK, "Thick 偏厚")):
            group = plan.group(side)
            if group is None:
                lines.append(f"{name}: MISSING — 缺{'偏薄' if side == THIN else '偏厚'}档 "
                             f"(no eligible stack strictly {'below' if side == THIN else 'above'} "
                             f"{target.critical_um} µm).")
            else:
                lines.append(
                    f"{name}: {group.total_um} µm ({group.delta_um:+d} µm vs critical) via "
                    f"{' + '.join(group.ids)} · effective length {group.length_mm} mm."
                )
        if plan.excluded:
            lines.append(f"{len(plan.excluded)} short slip(s) excluded because they cannot reach "
                         f"the {plan.required_mm} mm contact length.")
        lines.append("The pattern export is standalone and stays available while the formal trial is blocked.")
        return "\n".join(lines)

    def _paint_groups(self):
        rows = []
        for side, label in ((THIN, "Thin 偏薄"), (THICK, "Thick 偏厚")):
            group = self.plan.group(side)
            if group is None:
                rows.append((f"{side}-missing", (
                    f"{label} · MISSING 缺档", "—", "—", "—", "—",
                    f"No stack {('<' if side == THIN else '>')} critical among reachable slips",
                )))
                continue
            side_caption = f"{label} · total {group.total_um} µm ({group.delta_um:+d})"
            for piece in group.pieces:
                rows.append((f"{side}-{piece.id}", (
                    side_caption, piece.id, f"{piece.gauge_um} µm", piece.length_mm,
                    piece.width_mm or "—", piece.batch or "—",
                )))
        self.paint_rows(self.group_tree, rows)

    def _paint_excluded(self):
        rows = [
            (item.remnant.id, (
                item.remnant.id, f"{item.remnant.gauge_um} µm", f"{item.remnant.length_mm} mm",
                item.reason,
            ))
            for item in self.plan.excluded
        ]
        self.paint_rows(self.excluded_tree, rows)

    def load_remnant_file(self):
        path = self.open_file(".json", "Remnant pool JSON")
        if path is None:
            return
        self.pool = load_remnants(Path(path))
        batches = sorted({item.batch for item in self.pool if item.batch})
        self.batch_picker.configure(values=batches)
        if batches:
            self.batch_picker.current(0)
        self.plan = None
        self.svg_button.state(["disabled"])
        self.html_button.state(["disabled"])
        self.group_tree.delete(*self.group_tree.get_children())
        self.excluded_tree.delete(*self.excluded_tree.get_children())
        self.summary_var.set(f"Loaded {len(self.pool)} remnant slips from {path.name}.")
        self.notice.set(f"Remnant pool loaded: {len(self.pool)} slips.")

    def _require_plan(self):
        if self.plan is None:
            raise ValueError("Find the bracketing groups before exporting the pattern.")
        return self.plan

    def export_svg(self):
        plan = self._require_plan()
        path = self.save_file(
            f"bookmend-segment-{plan.target.code.lower()}-pattern.svg",
            ".svg", "Diagnostic pattern SVG",
        )
        if path is None:
            return
        write_pattern_svg(plan, path)
        self.notice.set(f"Segment pattern saved as {path.name} (independent of the trial state).")

    def export_html(self):
        plan = self._require_plan()
        path = self.save_file(
            f"bookmend-segment-{plan.target.code.lower()}-pattern.html",
            ".html", "Diagnostic pattern note",
        )
        if path is None:
            return
        write_pattern_report(plan, path)
        self.notice.set(f"Segment note saved as {path.name}.")


# Descriptive aliases for callers and tests that name the pane after the workflow.
BlockPane = PatternPane
RemnantPane = PatternPane
GapPatternPane = PatternPane
