"""Views for physical stock and staging tray checks."""

import tkinter as tk
from tkinter import ttk

from bookmend.case.materiallog import describe_lots
from bookmend.fabrication.measure import Tray, tray_notes, trial_tray
from bookmend.fabrication.stock import Stock, arrange_stock, totals
from bookmend.handoff.reports import save_report, stock_report
from bookmend.handoff.tray import tray_report
from bookmend.workshop.panes import Pane


class StockPane(Pane):
    def __init__(self, owner, fit):
        super().__init__(owner, "Stock sheet plan",
                         "Place the blanks already chosen for this repair on finite sheets, with grain along their length.",
                         "960x725")
        self.fit = fit
        self.materials = {part.material.key: part.material for part in fit.parts}
        self.settings = {key: Stock(key, item.long_mm, item.cross_mm, 1) for key, item in self.materials.items()}
        field = self.row()
        self.stock, self.stock_picker = self.selection(field, "Applied stock", sorted(self.materials), width=15)
        self.length = self.entry(field, "Sheet length mm")
        self.width = self.entry(field, "Sheet width mm")
        self.count = self.entry(field, "Sheets")
        self.apply = self.button(field, "Set stock size", self.store)
        self.stock_picker.bind("<<ComboboxSelected>>", lambda event: self.load())
        available = self.row()
        self.lot, self.lot_picker = self.selection(available, "Inventory lot for this material", (), width=25)
        self.button(available, "Find lots", self.refresh_lots)
        self.use_lot = self.button(available, "Use available lot size", self.populate_lot)
        self.use_lot.state(["disabled"])
        self.available_lots = {}
        tools = self.row()
        self.edge = self.entry(tools, "Free edge mm", 5)
        self.gap = self.entry(tools, "Between parts mm", 2)
        self.compute = self.button(tools, "Arrange stock", self.calculate, "Export.TButton")
        self.export = self.button(tools, "Save workshop plan", self.export_plan)
        self.export.state(["disabled"])
        self.export_state = None
        self.settings_grid = self.tree(self.surface, (("Material", 120), ("Length × width mm", 125), ("Available", 90)), 5)
        self.settings_grid.bind("<<TreeviewSelect>>", self.choose_stock)
        self.sheet_grid = self.tree(self.surface, (("Stock", 125), ("Sheet", 70), ("Blanks", 140), ("Area used mm²", 112)), 4)
        self.sheet_grid.bind("<<TreeviewSelect>>", lambda event: self.repaint())
        self.numbers = ttk.Label(self.surface, text="")
        self.numbers.pack(anchor="w", pady=3)
        self.canvas = tk.Canvas(self.surface, height=160, background="#ffffff", highlightthickness=0)
        self.canvas.pack(fill="x", pady=3)
        self.canvas.bind("<Configure>", lambda event: self.repaint())
        self.unplaced = self.tree(self.surface, (("Blank to check", 100), ("Reason", 490)), 3)
        self.load()
        self.paint_settings()

    def paint_settings(self):
        figures = [
            (key, (key, f"{entry.length} × {entry.width}", entry.count))
            for key, entry in sorted(self.settings.items())
        ]
        self.paint_rows(self.settings_grid, figures)

    def choose_stock(self, event=None):
        if not self.settings_grid.selection():
            return
        key = self.settings_grid.selection()[0]
        self.stock.set(key)
        self.load()

    def load(self):
        entry = self.settings[self.stock.get()]
        self.length.set(entry.length)
        self.width.set(entry.width)
        self.count.set(entry.count)
        self.lot.set("")
        self.lot_picker.configure(values=())
        self.available_lots = {}
        self.use_lot.state(["disabled"])

    def refresh_lots(self):
        _, lots, adjustments = self.owner.material_log.read()
        selected = self.stock.get()
        self.available_lots = {row.id: (row, amount) for row, amount in describe_lots(lots, adjustments, in_stock=True)
                               if row.stock == selected}
        self.lot_picker.configure(values=tuple(self.available_lots))
        if self.available_lots:
            self.lot_picker.current(0)
        self.use_lot.state(["!disabled" if self.available_lots else "disabled"])
        self.notice.set(f"{len(self.available_lots)} inventory lots available for {selected}.")

    def populate_lot(self):
        if self.lot.get() not in self.available_lots:
            raise ValueError("Choose an available lot for the current material.")
        found, available = self.available_lots[self.lot.get()]
        self.length.set(found.length)
        self.width.set(found.width)
        self.count.set(min(40, available))
        self.store()

    def current(self):
        return Stock(self.stock.get(), int(self.length.get()), int(self.width.get()), int(self.count.get()))

    def store(self):
        item = self.current()
        if (not 10 <= item.length <= 2500 or not 8 <= item.width <= 1500 or not 0 <= item.count <= 40):
            raise ValueError("Enter an available width, length and 0–40 sheets.")
        self.settings[item.key] = item
        self.paint_settings()
        self.export_state = None
        self.export.state(["disabled"])
        self.notice.set("Stock dimensions saved for this plan. Arrange again to update positions.")

    def find_settings(self):
        tuned = dict(self.settings)
        row = self.current()
        tuned[row.key] = row
        return tuple(tuned.values()), int(self.edge.get()), int(self.gap.get())

    def calculate(self):
        data = self.find_settings()
        schedule = arrange_stock(self.fit, *data)
        self.settings = {key.key: key for key in data[0]}
        self.paint_settings()
        self.result = schedule
        self.export_state = data
        self.export.state(["!disabled"])
        self.paint_rows(self.sheet_grid, [
            (str(number), (sheet.stock.key, sheet.number, len(sheet.parts), sheet.consumed))
            for number, sheet in enumerate(schedule.sheets)
        ])
        self.paint_rows(self.unplaced, [
            (key, (key, reason)) for key, reason in schedule.leftovers
        ])
        if schedule.sheets:
            self.sheet_grid.selection_set("0")
        figures = totals(schedule)
        self.numbers.configure(text=f"{figures['blanks']} blanks placed · {figures['blocked']} to check · "
                              f"{figures['used_area']} / {figures['material_area']} mm² used")
        if self.fit.ready and schedule.fits:
            notice = "Placed all chosen blanks on the entered stock."
        elif not self.fit.ready:
            notice = "The trial is blocked. This report can be used for planning, while the formal cutting export stays locked."
        else:
            notice = "Some blanks remain unplaced in this arrangement."
        self.notice.set(notice)
        self.repaint()

    def repaint(self):
        self.canvas.delete("all")
        selected = self.sheet_grid.selection()
        if not selected or self.canvas.winfo_width() < 40 or not hasattr(self, "result"):
            return
        sheet = self.result.sheets[int(selected[0])]
        scale = min((self.canvas.winfo_width() - 20) / sheet.stock.length,
                    (self.canvas.winfo_height() - 16) / sheet.stock.width)
        if scale <= 0:
            return
        x0, y0 = 10, 8
        self.canvas.create_rectangle(x0, y0, x0 + scale * sheet.stock.length, y0 + scale * sheet.stock.width,
                                     fill="#f0ebd9", outline="#6e8b7d", width=1)
        for row in sheet.parts:
            x1, y1 = x0 + scale * row.x, y0 + scale * row.y
            x2, y2 = x1 + scale * row.length, y1 + scale * row.width
            self.canvas.create_rectangle(x1, y1, x2, y2, fill="#d0e5d7", outline="#588571",
                                         tags=("stock-" + row.key,))
            if x2 - x1 >= 28 and y2 - y1 > 10:
                self.canvas.create_text((x1 + x2) / 2, (y1 + y2) / 2, text=row.key, fill="#1d4439")

    def export_plan(self):
        if self.export_state is None or self.find_settings() != self.export_state:
            raise ValueError("Arrange the current settings before exporting.")
        path = self.save_file("bookmend-stock-plan.html", ".html", "Printable stock report")
        if path is not None:
            save_report(path, stock_report(self.fit.survey.name, self.result))
            self.notice.set(f"Saved stock plan to {path.name}.")


class TrayPane(Pane):
    def __init__(self, owner, fit):
        super().__init__(owner, "Staging tray clearance",
                         "Check a full spine or a selected blank against the actual tray and reserved handling lanes.",
                         "835x575")
        self.fit = fit
        station = self.row()
        self.tray = self.entry(station, "Tray name", "Bench tray", 27)
        self.key, _ = self.selection(station, "Object", ("Entire spine", *(part.key for part in fit.parts)), width=20)
        fixtures = self.row()
        self.width = self.entry(fixtures, "Tray width mm", 115)
        self.length = self.entry(fixtures, "Tray length mm", 260)
        self.margin = self.entry(fixtures, "Handling edge mm", 12)
        self.clean_lane = self.entry(fixtures, "Cleaning lane mm", 12)
        self.may_turn = self.tick(fixtures, "Allow quarter turn", True)
        actions = self.row()
        self.check = self.button(actions, "Check tray", self.calculate, "Export.TButton")
        self.export = self.button(actions, "Save setup note", self.save)
        self.details = self.tree(self.surface, (("Placement", 120), ("Part in tray mm", 145), ("Length mm left", 110),
                                                ("Width mm left", 110), ("Result", 140)), 3)
        self.canvas = tk.Canvas(self.surface, background="#fff", height=204, highlightthickness=0)
        self.canvas.pack(fill="x")
        self.canvas.bind("<Configure>", lambda event: self.draw())
        self.details.bind("<<TreeviewSelect>>", lambda event: self.draw())
        self.positions = ()
        self.saved_inputs = None
        for control in (self.tray, self.key, self.width, self.length, self.margin, self.clean_lane, self.may_turn):
            control.trace_add("write", lambda *_: self.invalidate())
        self.calculate()

    def inputs(self):
        tray = Tray.entered(self.tray.get(), int(self.width.get()), int(self.length.get()), int(self.margin.get()),
                            int(self.clean_lane.get()))
        value = self.key.get()
        return tray, None if value == "Entire spine" else value, self.may_turn.get()

    def invalidate(self):
        self.saved_inputs = None
        self.export.state(["disabled"])
        self.notice.set("Inputs changed. Check the tray again before using the setup note.")

    def calculate(self):
        tray, part, turned = self.inputs()
        self.result = tray
        self.positions = trial_tray(self.fit, tray, part, turned)
        self.saved_inputs = tray, part, turned
        self.export.state(["!disabled"])
        self.paint_rows(self.details, [
            (str(number), ("Turned" if row.inverted else "Along tray", f"{row.object_length} × {row.object_width}",
                           row.length_margin, row.width_margin, "Fits" if row.fits else "Too small"))
            for number, row in enumerate(self.positions)
        ])
        self.details.selection_set("0")
        self.notice.set(tray_notes(self.positions))
        self.draw()

    def save(self):
        if self.saved_inputs is None or self.saved_inputs != self.inputs():
            raise ValueError("Check the current tray dimensions first.")
        path = self.save_file("bookmend-tray-setup.html", ".html", "Printable tray setup")
        if path is not None:
            save_report(path, tray_report(self.result, self.positions))
            self.notice.set(f"Tray setup saved as {path.name}.")

    def draw(self):
        self.canvas.delete("all")
        if not self.positions or self.canvas.winfo_width() < 42:
            return
        selected = self.details.selection()
        row = self.positions[int(selected[0])] if selected else self.positions[0]
        tray = self.result
        length = max(tray.length, tray.padding + row.object_length)
        width = max(tray.width, tray.padding + row.object_width)
        rate = min((self.canvas.winfo_width() - 20) / length, (self.canvas.winfo_height() - 22) / width)
        if rate <= 0:
            return
        x = lambda value: 10 + value * rate
        y = lambda value: 10 + value * rate
        self.canvas.create_rectangle(x(0), y(0), x(tray.length), y(tray.width), fill="#e4ebdf", outline="#a1b7a7")
        after = tray.padding + row.area_length
        bottom = tray.padding + row.area_width
        self.canvas.create_rectangle(x(tray.padding), y(tray.padding), x(after), y(bottom), dash=(4, 3), outline="#477a68")
        self.canvas.create_rectangle(x(tray.padding), y(tray.padding),
                                     x(tray.padding + row.object_length), y(tray.padding + row.object_width),
                                     fill="#a6c2b0" if row.fits else "#c88069", outline="#466b58" if row.fits else "#973a27")
        if row.object_length * rate > 80:
            self.canvas.create_text(x(tray.padding + row.object_length / 2), y(tray.padding + row.object_width / 2),
                                    text=row.name, fill="#183a2c")
