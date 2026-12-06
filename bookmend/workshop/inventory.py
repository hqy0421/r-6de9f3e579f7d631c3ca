"""Material register, lots, and stock movements in the native workshop."""

from datetime import date
from tkinter import ttk

from bookmend.case.materiallog import check_totals, describe_lots
from bookmend.case.survey import RESERVE_UM
from bookmend.handoff.reports import inventory_report, save_report
from bookmend.workshop.panes import Pane


class InventoryPane(Pane):
    def __init__(self, owner, registry):
        super().__init__(owner, "Material inventory",
                         "Register the real material specifications, label lots and track whole sheets in and out.",
                         "975x750")
        self.registry = registry
        self.tabs = ttk.Notebook(self.surface)
        self.tabs.pack(fill="both", expand=True)
        self.stock_tab = ttk.Frame(self.tabs, padding=9)
        self.lot_tab = ttk.Frame(self.tabs, padding=9)
        self.move_tab = ttk.Frame(self.tabs, padding=9)
        self.tabs.add(self.stock_tab, text="Stock specification")
        self.tabs.add(self.lot_tab, text="Lots & location")
        self.tabs.add(self.move_tab, text="Receipt and issue")
        self.stock_controls()
        self.lot_controls()
        self.move_controls()
        tools = self.row()
        self.button(tools, "Refresh inventory", self.refresh)
        self.button(tools, "Use material catalog in the open trial", self.adopt)
        self.print = self.button(tools, "Save stock ledger", self.export, "Export.TButton")
        self.catalog = {}
        self.lots = {}
        self.movements = ()
        self.command(self.refresh)

    def stock_controls(self):
        people = self.row(self.stock_tab)
        self.stock_key = self.entry(people, "New key", width=15)
        self.stock_label = self.entry(people, "Descriptive label", width=28)
        self.role, _ = self.selection(people, "Role", ("guard", "lining"))
        self.grain, _ = self.selection(people, "Grain", ("length", "cross"))
        spec = self.row(self.stock_tab)
        self.gauge = self.entry(spec, "Gauge µm", 130)
        self.long = self.entry(spec, "Maximum along-grain mm", 300, 20)
        self.cross = self.entry(spec, "Maximum across-grain mm", 110, 20)
        self.rating, _ = self.selection(spec, "Tension rating", RESERVE_UM)
        self.reversible = self.tick(spec, "Release rated", True)
        self.add_stock = self.button(self.row(self.stock_tab), "Register material", self.register_stock, "Export.TButton")
        self.stock_rows = self.tree(self.stock_tab, (
            ("Key", 100), ("Material", 155), ("Role", 75), ("Grain", 75), ("Gauge µm", 80),
            ("Length × width mm", 115), ("Tension", 80), ("Release", 80),
        ), 11)

    def lot_controls(self):
        line = self.row(self.lot_tab)
        self.lot_key = self.entry(line, "New lot key", width=15)
        self.lot_stock, self.lot_options = self.selection(line, "Registered material", (), width=18)
        self.lot_label = self.entry(line, "Label on package", width=23)
        self.supplier = self.entry(line, "Supplier", width=16)
        details = self.row(self.lot_tab)
        self.rack = self.entry(details, "Shelf or drawer", width=17)
        self.received = self.entry(details, "Receipt date", date.today().isoformat())
        self.cut_length = self.entry(details, "Sheet length mm", 300)
        self.cut_width = self.entry(details, "Sheet width mm", 110)
        self.sheets = self.entry(details, "Opening sheets", 10)
        summary = self.row(self.lot_tab)
        self.lot_note = self.entry(summary, "Material notes", width=48)
        self.add_lot = self.button(summary, "Register lot", self.register_lot, "Export.TButton")
        search = self.row(self.lot_tab)
        self.query = self.entry(search, "Filter lot, stock, shelf, supplier", width=38)
        self.query.trace_add("write", lambda *_: self.command(self.show_lots))
        self.available = self.tick(search, "Only show stock on hand")
        self.available.trace_add("write", lambda *_: self.command(self.show_lots))
        self.lot_rows = self.tree(self.lot_tab, (
            ("Lot", 100), ("Package", 128), ("Material", 103), ("Length × width", 109), ("On hand", 75),
            ("Shelf", 115), ("Received", 100),
        ), 9)
        self.lot_rows.bind("<<TreeviewSelect>>", self.select_lot)
        self.lot_details = ttk.Label(self.lot_tab, text="")
        self.lot_details.pack(anchor="w")

    def move_controls(self):
        line = self.row(self.move_tab)
        self.move_lot, self.move_options = self.selection(line, "Lot", (), width=19)
        self.move_lot.trace_add("write", lambda *_: self.command(self.show_moves))
        self.move_day = self.entry(line, "Movement date", date.today().isoformat())
        self.units = self.entry(line, "Sheets + or –", -1)
        second = self.row(self.move_tab)
        self.reason = self.entry(second, "Reason or repair accession", width=46)
        self.add_move = self.button(second, "Record movement", self.register_move, "Export.TButton")
        self.balance = ttk.Label(self.move_tab, text="")
        self.balance.pack(anchor="w", pady=4)
        self.move_rows = self.tree(self.move_tab, (
            ("Date", 100), ("Lot", 135), ("Change", 86), ("Full note", 355),
        ), 13)

    def refresh(self):
        self.catalog, self.lots, self.movements = self.registry.read()
        self.stock_list()
        self.show_lots()
        self.show_moves()
        self.notice.set(f"{len(self.catalog)} materials · {len(self.lots)} physical lots · {len(self.movements)} movements.")

    def stock_list(self):
        values = sorted(self.catalog)
        self.lot_options.configure(values=values)
        if self.lot_stock.get() not in self.catalog and values:
            self.lot_options.current(0)
        self.paint_rows(self.stock_rows, [
            (key, (key, row.label, row.role, row.grain, row.gauge_um, f"{row.long_mm} × {row.cross_mm}",
                   row.rating, "Yes" if row.reversible else "No"))
            for key, row in sorted(self.catalog.items())
        ])

    def show_lots(self):
        picked = self.move_lot.get()
        ids = sorted(self.lots)
        self.move_options.configure(values=["", *ids])
        if picked not in self.lots and ids:
            self.move_options.current(1)
        self.paint_rows(self.lot_rows, [
            (row.id, (row.id, row.label, row.stock, f"{row.length} × {row.width} mm", balance, row.shelf, row.purchased))
            for row, balance in describe_lots(self.lots, self.movements, self.query.get(), self.available.get())
        ])

    def select_lot(self, event=None):
        selected = self.lot_rows.selection()
        if not selected:
            self.lot_details.configure(text="")
            return
        row = self.lots[selected[0]]
        self.move_lot.set(row.id)
        self.lot_details.configure(text=f"Supplier: {row.supplier or '—'}    Notes: {row.note or '—'}")

    def show_moves(self):
        picked = self.move_lot.get()
        rows = [event for event in self.movements if not picked or event.lot == picked]
        self.paint_rows(self.move_rows, [
            (item.id, (item.on, item.lot, f"{item.units:+d}", item.why))
            for item in sorted(rows, key=lambda row: (row.on, row.id), reverse=True)
        ])
        totals = check_totals(self.lots, self.movements)
        self.balance.configure(text=(f"{picked} · {totals[picked]} whole sheets on hand"
                                     if picked in totals else f"{sum(totals.values())} total whole sheets"))

    def register_stock(self):
        entry = self.registry.add_material({
            "key": self.stock_key.get(), "label": self.stock_label.get(), "role": self.role.get(),
            "grain": self.grain.get(), "gauge_um": int(self.gauge.get()), "long_mm": int(self.long.get()),
            "cross_mm": int(self.cross.get()), "rating": self.rating.get(), "reversible": self.reversible.get(),
        })
        self.refresh()
        self.stock_key.set("")
        self.stock_label.set("")
        self.notice.set(f"Registered {entry.label}.")

    def register_lot(self):
        entry = self.registry.add_lot({
            "id": self.lot_key.get(), "stock": self.lot_stock.get(), "label": self.lot_label.get(),
            "supplier": self.supplier.get(), "shelf": self.rack.get(), "purchased": self.received.get(),
            "length": int(self.cut_length.get()), "width": int(self.cut_width.get()),
            "opening": int(self.sheets.get()), "note": self.lot_note.get(),
        })
        self.refresh()
        self.move_lot.set(entry.id)
        self.lot_key.set("")
        self.notice.set(f"Lot {entry.id} is on the inventory.")

    def register_move(self):
        row = self.registry.record(self.move_lot.get(), self.move_day.get(), int(self.units.get()), self.reason.get())
        self.refresh()
        self.reason.set("")
        self.notice.set(f"Recorded {row.units:+d} sheets for {row.lot}.")

    def adopt(self):
        self.refresh()
        self.owner.merge_catalog(self.catalog)
        self.notice.set("Registered material keys are available in the current workbench.")

    def export(self):
        catalog, lots, moves = self.registry.read()
        path = self.save_file("bookmend-inventory.html", ".html", "Printable inventory")
        if path is not None:
            save_report(path, inventory_report(catalog, lots, moves, check_totals(lots, moves)))
            self.notice.set(f"Inventory document saved to {path.name}.")
