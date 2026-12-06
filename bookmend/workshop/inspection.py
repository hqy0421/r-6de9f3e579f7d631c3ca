"""Filter actual bench results by material or physical interval."""

from tkinter import ttk

from bookmend.fitting.inspection import active_components, materials_summary, review_fit
from bookmend.handoff.reports import inspection_report, save_report
from bookmend.workshop.panes import Pane


class InspectionPane(Pane):
    def __init__(self, owner, fit, notes):
        super().__init__(owner, "Fit inspection sheet",
                         "See where the chosen parts share space, and use the trace table to return to a bench interval.")
        self.fit = fit
        self.notes = notes
        self.review = review_fit(fit)
        control = self.row()
        self.stock, field = self.selection(control, "Limit by material", ("All", *sorted({row.stock for row in self.review.used})))
        field.bind("<<ComboboxSelected>>", lambda event: self.paint_parts())
        self.overlaps = self.tick(control, "Show only overlapping blanks")
        self.overlaps.trace_add("write", lambda *_: self.paint_parts())
        self.tight = self.tick(control, "Show only tight positions or stock issues")
        self.tight.trace_add("write", lambda *_: self.paint_parts())
        self.button(control, "Save fit report", self.save, "Export.TButton")
        self.parts = self.tree(self.surface, (
            ("Part", 65), ("Stock", 90), ("Width × length mm", 105), ("Overlap mm", 85),
            ("Tight mm", 75), ("Min margin µm", 95), ("Material check", 150),
        ), 6)
        self.parts.bind("<<TreeviewSelect>>", lambda event: self.part_focus())
        ttk.Label(self.surface, text="All currently planned material", style="Field.TLabel").pack(anchor="w")
        self.stock_notes = self.tree(self.surface, (
            ("Stock", 100), ("Items", 60), ("Cut checks passed", 120),
            ("Nominal area mm²", 120), ("Picked parts in tight space", 140),
        ), 4)
        ruler = self.row()
        self.first = self.entry(ruler, "Start x mm", 0)
        self.end = self.entry(ruler, "End x mm", self.fit.survey.height)
        self.button(ruler, "Review interval", self.scan)
        self.button(ruler, "Find selected interval in bench", self.go)
        self.bands = self.tree(self.surface, (
            ("Start", 70), ("End", 70), ("Clearance µm", 100), ("Layer keys", 210),
            ("Reserve µm", 100), ("Margin µm", 110),
        ), 7)
        self.paint_parts()
        self.paint_stock()
        self.scan()

    def paint_parts(self):
        values = self.review.from_stock("" if self.stock.get() == "All" else self.stock.get())
        if self.overlaps.get():
            values = [row for row in values if row.overlap_mm > 0]
        if self.tight.get():
            values = [row for row in values if row.shortage_mm or row.issues]
        self.paint_rows(self.parts, [
            (row.key, (row.key, row.stock, f"{row.width} × {row.length}", row.overlap_mm, row.shortage_mm,
                       row.least_slack if row.least_slack is not None else "—", "; ".join(row.issues) or "Accepted"))
            for row in values
        ])

    def paint_stock(self):
        self.paint_rows(self.stock_notes, [
            (row["stock"], (row["stock"], row["blanks"], row["good"], row["nominal_area"], row["clearance_issues"]))
            for row in materials_summary(self.review)
        ])

    def part_focus(self):
        selected = self.parts.selection()
        if not selected:
            return
        part = next(row for row in self.fit.parts if row.key == selected[0])
        first = max(0, part.start)
        last = min(self.fit.survey.height, part.end)
        if first < last:
            self.first.set(first)
            self.end.set(last)
            self.scan()

    def scan(self):
        first, last = int(self.first.get()), int(self.end.get())
        result = active_components(self.fit, first, last)
        self.paint_rows(self.bands, [
            (str(start), (start, end, gap, ", ".join(parts) or "—", reserve, margin))
            for start, end, gap, reserve, parts, margin in result
        ])
        tight = sum(end - start for start, end, _, _, _, margin in result if margin < 0)
        accepted = last - first - tight
        self.notice.set(f"{len(result)} fitted intervals · {accepted} mm with enough clearance · {tight} mm tight.")

    def go(self):
        selected = self.bands.selection()
        if not selected:
            raise ValueError("Choose a position in the interval table.")
        if self.fit.survey != self.owner.fit.survey:
            raise ValueError("The bench changed. Open its current fit inspection and select the interval again.")
        first, end, *_ = self.bands.item(selected[0], "values")
        self.owner.focus_position((int(first) + int(end)) / 2)
        self.notice.set("Highlighted the selected physical position in the bench.")
        self.owner.winfo_toplevel().lift()

    def save(self):
        path = self.save_file("bookmend-fit.html", ".html", "Printable fit inspection")
        if path is not None:
            save_report(path, inspection_report(self.fit.survey, self.review, self.notes.accession, self.notes.contact))
            self.notice.set(f"Fit report saved to {path.name}.")
