"""Enter gauge verification readings and see their signed physical deviation."""

from datetime import date
import tkinter as tk
from tkinter import ttk

from bookmend.case.documents import atomic_text
from bookmend.fitting.gauges import check_csv, prepare_gauge
from bookmend.workshop.panes import Pane


class GaugePane(Pane):
    def __init__(self, owner, ledger):
        super().__init__(owner, "Gauge block verification",
                         "Check a workshop gauge against known blocks before taking repair measurements.",
                         "890x680")
        self.ledger = ledger
        self.active = None
        fields = self.row()
        self.label = self.entry(fields, "Gauge label", "Bench feeler", 18)
        self.operator = self.entry(fields, "Operator", width=24)
        self.when = self.entry(fields, "Date", date.today().isoformat(), 13)
        self.tolerance = self.entry(fields, "Allowance µm", 30, 12)
        self.editor = ttk.LabelFrame(self.surface, padding=5, text="Reference blocks")
        self.editor.pack(fill="x")
        self.entry_rows = []
        self.add_pair(0, 6)
        self.add_pair(200, 218)
        self.add_pair(500, 493)
        tools = self.row()
        self.button(tools, "Add reference block", self.add_pair)
        self.inspect = self.button(tools, "Verify gauge", self.check, "Export.TButton")
        self.record = self.button(tools, "Save verified readings", self.save)
        self.download = self.button(tools, "Export gauge table", self.export)
        self.record.state(["disabled"])
        self.download.state(["disabled"])
        self.status = ttk.Label(self.surface)
        self.status.pack(anchor="w")
        self.details = self.tree(self.surface, (
            ("Reference µm", 112), ("Meter µm", 112), ("Deviation µm", 122), ("Status", 185),
        ), 5)
        ttk.Label(self.surface, text="Previous gauge checks", style="Section.TLabel").pack(anchor="w")
        filter_bar = self.row()
        self.search = self.entry(filter_bar, "Find gauge or operator", width=36)
        self.search.trace_add("write", lambda *_: self.command(self.history))
        self.exceptions = self.tick(filter_bar, "Show only failed checks")
        self.exceptions.trace_add("write", lambda *_: self.command(self.history))
        self.past = self.tree(self.surface, (
            ("Gauge", 160), ("Operator", 130), ("Date", 105), ("Peak signed deviation", 140), ("Check", 120),
        ), 6)
        self.past.bind("<<TreeviewSelect>>", lambda event: self.show_old())
        for field in (self.label, self.operator, self.when, self.tolerance):
            field.trace_add("write", lambda *_: self.invalidate())
        self.command(self.history)

    def add_pair(self, nominal="", actual=""):
        if len(self.entry_rows) == 10:
            raise ValueError("Limit a gauge check to ten reference blocks.")
        row = self.row(self.editor)
        reference = self.entry(row, "Known block µm", nominal)
        measured = self.entry(row, "What the gauge shows µm", actual)
        item = (row, reference, measured)
        self.entry_rows.append(item)
        for value in (reference, measured):
            value.trace_add("write", lambda *_: self.invalidate())
        self.button(row, "Remove", lambda: self.remove(item))
        self.invalidate()

    def remove(self, item):
        if len(self.entry_rows) <= 2:
            raise ValueError("Keep at least two reference blocks.")
        self.entry_rows.remove(item)
        item[0].destroy()
        self.invalidate()

    def invalidate(self):
        self.active = None
        if hasattr(self, "record"):
            self.record.state(["disabled"])
            self.download.state(["disabled"])
            self.status.configure(text="Verify the current readings first.")

    def candidate(self):
        recorded = [
            {"nominal_um": int(reference.get()), "actual_um": int(measured.get())}
            for _, reference, measured in self.entry_rows
        ]
        return prepare_gauge(self.label.get(), self.operator.get(), self.when.get(), int(self.tolerance.get()), recorded)

    def display(self, value, new=False):
        self.active = value
        self.download.state(["!disabled"])
        self.record.state(["!disabled" if new else "disabled"])
        report = (f"{value.label} · {value.operator} · {value.made} · worst {value.worst.deviation:+d} µm · "
                  f"{'passes' if value.accepted else 'outside allowance'}")
        self.status.configure(text=report)
        self.paint_rows(self.details, [
            (str(row.nominal_um), (row.nominal_um, row.actual_um, f"{row.deviation:+d}",
                                   "Accepted" if abs(row.deviation) <= value.tolerance else "Out of tolerance"))
            for row in value.measurements
        ])

    def check(self):
        candidate = self.candidate()
        self.display(candidate, True)
        self.notice.set("Checked current reference readings.")

    def history(self):
        search = self.search.get().strip().casefold()
        entries = self.ledger.list()
        self.index = {item.id: item for item in entries}
        rows = []
        for item in sorted(entries, key=lambda row: (row.made, row.id), reverse=True):
            if self.exceptions.get() and item.accepted:
                continue
            if search and search not in (item.label + " " + item.operator).casefold():
                continue
            rows.append((item.id, (item.label, item.operator, item.made, f"{item.worst.deviation:+d} µm",
                                  "Accepted" if item.accepted else "Out of tolerance")))
        self.paint_rows(self.past, rows)

    def show_old(self):
        chosen = self.past.selection()
        if chosen:
            self.display(self.index[chosen[0]])

    def save(self):
        if self.active is None:
            raise ValueError("Verify the current readings first.")
        self.ledger.save(self.active)
        self.record.state(["disabled"])
        self.history()
        self.notice.set("Gauge check saved to the equipment ledger.")

    def export(self):
        if self.active is None:
            raise ValueError("Verify or select a gauge check.")
        path = self.save_file("bookmend-gauge-check.csv", ".csv", "Gauge check")
        if path is not None:
            atomic_text(path, check_csv(self.active))
            self.notice.set(f"Saved gauge check to {path.name}.")
