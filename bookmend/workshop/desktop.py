"""Tk controls and an aligned head-to-tail assembly map."""

from datetime import date
from pathlib import Path
import os
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from bookmend.casework import RESERVE_UM, load_bench
from bookmend.job import Job
from bookmend.worksheet import write_sheet
from bookmend.case.documents import CaseNotes, open_case
from bookmend.case.handoff import ReturnBook
from bookmend.case.materiallog import MaterialLog
from bookmend.case.photos import PhotoBook
from bookmend.fitting.gauges import GaugeLog
from bookmend.workshop.blocks import PatternPane
from bookmend.workshop.cases import CoverPane, IntakePane
from bookmend.workshop.folder import FolderPane
from bookmend.workshop.gauges import GaugePane
from bookmend.workshop.inspection import InspectionPane
from bookmend.workshop.inventory import InventoryPane
from bookmend.workshop.packing import StockPane, TrayPane
from bookmend.workshop.photos import PhotoPane
from bookmend.workshop.returning import ReturnPane


INK = "#18332f"
MUTED = "#526c66"
PAPER = "#f1f5ef"
WHITE = "#ffffff"
GREEN = "#568c79"
RED = "#aa4e39"
AMBER = "#cd9a60"


def _entry(parent, caption, variable, width):
    group = ttk.Frame(parent)
    ttk.Label(group, text=caption, style="Field.TLabel").pack(anchor="w")
    ttk.Entry(group, textvariable=variable, width=width).pack(fill="x")
    return group


def _select(parent, caption, variable, values, width):
    group = ttk.Frame(parent)
    ttk.Label(group, text=caption, style="Field.TLabel").pack(anchor="w")
    combo = ttk.Combobox(group, state="readonly", textvariable=variable, values=values, width=width)
    combo.pack(fill="x")
    return group, combo


class BenchWindow(ttk.Frame):
    def __init__(self, root):
        super().__init__(root, padding=(22, 14))
        self.catalog, self.surveys = load_bench()
        self.base_catalog = dict(self.catalog)
        inventory_path = Path(os.environ.get("BOOKMEND_INVENTORY", Path.home() / ".bookmend" / "material-log.json"))
        self.material_log = MaterialLog(inventory_path, self.catalog)
        self.gauge_log = GaugeLog(inventory_path.with_suffix(".gauges.json"))
        self.return_book = ReturnBook(inventory_path.with_suffix(".returns.json"))
        self.photo_book = PhotoBook(inventory_path.with_suffix(".photos.json"))
        root.title("BookMend · Binding repair bench")
        root.geometry("1130x770")
        root.minsize(1010, 690)
        root.configure(background=PAPER)

        style = ttk.Style(root)
        style.theme_use("clam")
        style.configure("TFrame", background=PAPER)
        style.configure("TLabel", background=PAPER, foreground=INK, font=("TkDefaultFont", 10))
        style.configure("Title.TLabel", font=("TkDefaultFont", 25, "bold"))
        style.configure("Section.TLabel", font=("TkDefaultFont", 12, "bold"))
        style.configure("Field.TLabel", foreground=MUTED, font=("TkDefaultFont", 9))
        style.configure("TCheckbutton", background=PAPER, foreground=INK)
        style.configure("TButton", padding=(9, 5))
        style.configure("Export.TButton", background="#d1e6d9", foreground=INK)
        style.configure("Treeview", rowheight=24, background=WHITE, foreground=INK, fieldbackground=WHITE)
        style.configure("Treeview.Heading", background="#dfe9e0", foreground=INK)
        self.pack(fill="both", expand=True)

        self.sample = tk.StringVar()
        self.lining = tk.StringVar()
        self.tension = tk.StringVar()
        self.reversible = tk.BooleanVar()
        self.loss_key = tk.StringVar()
        self.start = tk.StringVar()
        self.end = tk.StringVar()
        self.depth = tk.StringVar()
        self.lap = tk.StringVar()
        self.stock = tk.StringVar()
        self.reading_key = tk.StringVar()
        self.trial_gap = tk.StringVar()
        self.result = tk.StringVar()
        self.detail = tk.StringVar()
        self.notice = tk.StringVar()

        self._toolbar()
        self._workshop_tools()
        self._map()
        self._editors()
        self._results()
        self.sample.set(self.surveys[0].name)
        self._open_sample()

    def _toolbar(self):
        header = ttk.Frame(self)
        header.pack(fill="x", pady=(0, 10))
        ttk.Label(header, text="BookMend", style="Title.TLabel").pack(side="left")
        ttk.Label(header, text="Binding repair bench", style="Field.TLabel").pack(side="left", padx=14)
        self.export_button = ttk.Button(
            header, text="Export cutting SVG", command=self._export, style="Export.TButton",
        )
        self.export_button.pack(side="right")

        options = ttk.Frame(self)
        options.pack(fill="x", pady=(0, 10))
        sample, self.sample_picker = _select(
            options, "Survey sample", self.sample, [item.name for item in self.surveys], 23,
        )
        sample.pack(side="left", padx=(0, 14))
        self.sample_picker.bind("<<ComboboxSelected>>", self._open_sample)
        lining, self.lining_picker = _select(
            options, "Back lining", self.lining, self._materials("lining"), 16,
        )
        lining.pack(side="left", padx=(0, 14))
        self.lining_picker.bind("<<ComboboxSelected>>", self._policy)
        tension, self.tension_picker = _select(
            options, "Tension", self.tension, tuple(RESERVE_UM), 12,
        )
        tension.pack(side="left", padx=(0, 12))
        self.tension_picker.bind("<<ComboboxSelected>>", self._policy)
        ttk.Checkbutton(
            options, text="Reversible interface", variable=self.reversible, command=self._policy,
        ).pack(side="left", anchor="s", pady=2)

    def _map(self):
        self.canvas = tk.Canvas(self, height=205, background=WHITE, highlightthickness=0)
        self.canvas.pack(fill="x")
        self.canvas.bind("<Configure>", lambda event: self._draw())
        self.canvas.bind("<Button-1>", self._pick_band)
        status = ttk.Frame(self)
        status.pack(fill="x", pady=(7, 11))
        ttk.Label(status, textvariable=self.result, style="Section.TLabel").pack(side="left")
        ttk.Label(status, textvariable=self.detail, style="Field.TLabel").pack(side="right")

    def _workshop_tools(self):
        frame = ttk.Frame(self)
        frame.pack(fill="x", pady=(0, 7))
        buttons = (
            ("Open case", self._open_case_file),
            ("Save case", lambda: CoverPane(self, self.job, self.case_notes)),
            ("Survey intake", lambda: IntakePane(self, self.job.original)),
            ("Inventory", lambda: InventoryPane(self, self.material_log)),
            ("Stock plan", lambda: StockPane(self, self.fit)),
            ("Tray check", lambda: TrayPane(self, self.fit)),
            ("Fit inspection", lambda: InspectionPane(self, self.fit, self.case_notes)),
        )
        for caption, action in buttons:
            ttk.Button(frame, text=caption, command=action).pack(side="left", padx=(0, 5))
        self.pattern_button = ttk.Button(
            frame, text="Diagnostic pattern", command=self._open_pattern,
            style="Export.TButton",
        )
        self.pattern_button.pack(side="left", padx=(0, 5))
        self.gap_pattern_button = self.pattern_button
        more = ttk.Menubutton(frame, text="More tools")
        listing = tk.Menu(more, tearoff=False)
        listing.add_command(label="Gauge verification", command=lambda: GaugePane(self, self.gauge_log))
        listing.add_command(label="Segment remnant pattern", command=self._open_pattern)
        listing.add_command(label="Storage folder", command=lambda: FolderPane(self, self.fit, self.case_notes.accession))
        listing.add_command(label="Photograph envelope", command=lambda: PhotoPane(self, self.photo_book, self.case_notes))
        listing.add_command(label="Return checklist", command=lambda: ReturnPane(
            self, self.return_book, self.fit.survey.name, self.case_notes,
        ))
        more.configure(menu=listing)
        more.pack(side="left")

    def _open_case_file(self):
        chosen = filedialog.askopenfilename(parent=self, filetypes=[("BookMend case", "*.json")])
        if not chosen:
            return
        try:
            notes, job = open_case(Path(chosen))
        except (OSError, ValueError, TypeError, KeyError) as error:
            self.notice.set(f"Could not open case. {error}")
            return
        self.install_job(job, notes)
        self.notice.set(f"Opened case file {Path(chosen).name}.")

    def merge_catalog(self, appeared):
        # Existing material records remain tied to the working case.
        self.catalog = {**appeared, **self.catalog}
        self.job.catalog = dict(self.catalog)
        self.stock_picker.configure(values=self._materials("guard"))
        self.lining_picker.configure(values=self._materials("lining"))
        self._refresh()
        self.notice.set("Registered material choices updated for this case.")

    def _editors(self):
        editors = ttk.Frame(self)
        editors.pack(fill="x", pady=(0, 9))
        guard = ttk.Frame(editors)
        guard.pack(side="left")
        ttk.Label(guard, text="Page edge & guard", style="Section.TLabel").grid(
            row=0, columnspan=7, sticky="w", pady=(0, 4),
        )
        loss, self.loss_picker = _select(guard, "Loss", self.loss_key, (), 7)
        loss.grid(row=1, column=0, padx=(0, 7))
        self.loss_picker.bind("<<ComboboxSelected>>", self._load_loss)
        for column, (label, variable) in enumerate(
            (("Start mm", self.start), ("End mm", self.end), ("Depth mm", self.depth), ("Lap mm", self.lap)), 1,
        ):
            _entry(guard, label, variable, 8).grid(row=1, column=column, padx=(0, 7))
        stock, self.stock_picker = _select(guard, "Guard stock", self.stock, self._materials("guard"), 10)
        stock.grid(row=1, column=5, padx=(0, 7))
        self.guard_button = ttk.Button(guard, text="Apply guard", command=self._apply_guard)
        self.guard_button.grid(row=1, column=6, sticky="s")

        measure = ttk.Frame(editors)
        measure.pack(side="right")
        ttk.Label(measure, text="Trial clearance", style="Section.TLabel").grid(
            row=0, columnspan=3, sticky="w", pady=(0, 4),
        )
        reading, self.reading_picker = _select(measure, "Spine interval", self.reading_key, (), 12)
        reading.grid(row=1, column=0, padx=(0, 7))
        self.reading_picker.bind("<<ComboboxSelected>>", self._load_reading)
        _entry(measure, "Reading µm", self.trial_gap, 9).grid(row=1, column=1, padx=(0, 7))
        self.reading_button = ttk.Button(measure, text="Apply reading", command=self._apply_reading)
        self.reading_button.grid(row=1, column=2, sticky="s")

    def _results(self):
        ttk.Label(self, textvariable=self.notice, style="Field.TLabel").pack(fill="x", pady=(0, 7))
        table = ttk.Frame(self)
        table.pack(fill="both", expand=True)
        self.parts = ttk.Treeview(
            table, columns=("part", "material", "cut", "check"), show="headings", height=5,
        )
        self.parts.tag_configure("issue", foreground=RED)
        self.parts.tag_configure("ok", foreground=INK)
        columns = (
            ("part", "Part / location", 140), ("material", "Stock", 220),
            ("cut", "Width × length", 160), ("check", "Cutting check", 450),
        )
        for key, caption, width in columns:
            self.parts.heading(key, text=caption, anchor="w")
            self.parts.column(key, width=width, stretch=key == "check")
        scroll = ttk.Scrollbar(table, orient="vertical", command=self.parts.yview)
        self.parts.configure(yscrollcommand=scroll.set)
        self.parts.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")

    def _materials(self, role):
        return [key for key, material in self.catalog.items() if material.role == role]

    def _open_sample(self, event=None):
        survey = next(item for item in self.surveys if item.name == self.sample.get())
        default = CaseNotes(survey.name, "Bench conservator", date.today().isoformat(), "")
        self.install_job(Job(survey, {**self.base_catalog, **self.catalog}), default)

    def install_job(self, job, notes):
        self.job = job
        self.case_notes = notes
        self.catalog = dict(job.catalog)
        survey = job.survey
        self.sample.set(survey.name)
        self.lining.set(self.job.lining)
        self.tension.set(self.job.tension)
        self.reversible.set(self.job.reversible)
        self.stock_picker.configure(values=self._materials("guard"))
        self.lining_picker.configure(values=self._materials("lining"))
        self.loss_picker.configure(values=[loss.key for loss in survey.losses])
        if survey.losses:
            self.loss_picker.current(0)
            self.guard_button.state(["!disabled"])
            self._load_loss()
        else:
            self.guard_button.state(["disabled"])
            for variable in (self.loss_key, self.start, self.end, self.depth, self.stock, self.lap):
                variable.set("")
        self.reading_picker.configure(values=[f"{r.start}–{r.end} mm" for r in survey.readings])
        self.reading_picker.current(0)
        self._load_reading()
        self.selected_x = None
        self.notice.set("Select a trial band to inspect its layers and clearance.")
        self._refresh()

    def _load_loss(self, event=None):
        loss = next(item for item in self.job.survey.losses if item.key == self.loss_key.get())
        choice = self.job.guards[loss.key]
        for variable, value in (
            (self.start, loss.start), (self.end, loss.end), (self.depth, loss.depth),
            (self.stock, choice.stock), (self.lap, choice.lap),
        ):
            variable.set(value)

    def _load_reading(self, event=None):
        item = self.job.survey.readings[self.reading_picker.current()]
        self.trial_gap.set(item.trial_um)

    def _policy(self, event=None):
        self.job.configure(self.lining.get(), self.tension.get(), self.reversible.get())
        self.notice.set("Assembly requirements updated.")
        self._refresh()

    def _apply_guard(self):
        try:
            self.job.change_guard(
                self.loss_key.get(), int(self.start.get()), int(self.end.get()),
                int(self.depth.get()), self.stock.get(), int(self.lap.get()),
            )
        except ValueError as error:
            self.notice.set(f"Guard has not changed. {error}")
            return
        self.notice.set(f"{self.loss_key.get()} updated in the trial.")
        self._refresh()

    def _apply_reading(self):
        try:
            self.job.change_trial_reading(self.reading_picker.current(), int(self.trial_gap.get()))
        except ValueError as error:
            self.notice.set(f"Reading has not changed. {error}")
            return
        self.notice.set(f"Trial reading updated for {self.reading_key.get()}.")
        self._refresh()

    def _refresh(self):
        self.fit = self.job.preview()
        blocked = sum(band.slack < 0 for band in self.fit.bands)
        before = min(band.before_slack for band in self.fit.bands)
        after = min(band.slack for band in self.fit.bands)
        self.result.set("Trial fits · ready to cut" if self.fit.ready else "Trial blocked")
        self.detail.set(f"Minimum margin  {before:+d} → {after:+d} µm   ·   "
                        f"{blocked} tight bands   ·   {len(self.fit.uncovered)} uncovered losses")
        self.export_button.state(["!disabled" if self.fit.ready else "disabled"])
        self.parts.delete(*self.parts.get_children())
        leaves = {item.key: item.leaf for item in self.fit.survey.losses}
        for part in self.fit.parts:
            location = leaves.get(part.key, "Full spine")
            status = "  ".join(part.problems) if part.problems else "Stock and dimensions accepted"
            self.parts.insert("", "end", iid=part.key, tags=("issue" if part.problems else "ok",), values=(
                f"{part.key} · {location}", part.material.label, f"{part.width} × {part.length} mm", status,
            ))
        self._draw()

    def _axis(self):
        start = 146
        return start, max(1, self.canvas.winfo_width() - start - 29)

    def _draw(self):
        if not hasattr(self, "fit") or self.canvas.winfo_width() < 180:
            return
        canvas = self.canvas
        canvas.delete("all")
        left, span = self._axis()
        height = self.fit.survey.height

        def x(mm):
            return left + span * mm / height

        def label(px, py, text, fill=MUTED, anchor="w"):
            canvas.create_text(px, py, text=text, fill=fill, anchor=anchor, font=("TkDefaultFont", 10))

        label(18, 24, "SPINE", INK)
        label(x(0), 24, "HEAD / 0 mm")
        label(x(height), 24, f"TAIL / {height} mm", anchor="e")
        for y, caption in ((68, "Before repair"), (115, "Trial assembly"), (163, "Mapped losses")):
            label(18, y + 12, caption, INK)
            canvas.create_rectangle(x(0), y, x(height), y + 24, width=0, fill="#e8efeb")
        for band in self.fit.bands:
            for y, slack in ((68, band.before_slack), (115, band.slack)):
                selected = y == 115 and self.selected_x is not None and band.start <= self.selected_x < band.end
                canvas.create_rectangle(
                    x(band.start), y, x(band.end), y + 24,
                    fill=RED if slack < 0 else GREEN, outline=INK if selected else WHITE, width=2 if selected else 1,
                )
                if x(band.end) - x(band.start) >= 54:
                    label((x(band.start) + x(band.end)) / 2, y + 12, f"{slack:+d}", WHITE, "center")
        bad = set(self.fit.uncovered)
        for loss in self.fit.survey.losses:
            canvas.create_rectangle(
                x(loss.start), 163, x(loss.end), 187, fill=RED if loss.key in bad else AMBER, outline=WHITE,
            )
            if x(loss.end) - x(loss.start) >= 32:
                label((x(loss.start) + x(loss.end)) / 2, 175, loss.key,
                      WHITE if loss.key in bad else INK, "center")

    def _pick_band(self, event):
        left, span = self._axis()
        mm = (event.x - left) * self.fit.survey.height / span
        if not (0 <= mm < self.fit.survey.height and 64 <= event.y <= 142):
            return
        self.focus_position(mm)

    def focus_position(self, mm):
        band = next(item for item in self.fit.bands if item.start <= mm < item.end)
        self.selected_x = mm
        self.notice.set(f"{band.start}–{band.end} mm · before {band.before_um} µm · trial {band.trial_um} µm · "
                        f"layers {band.stack_um} µm ({', '.join(band.part_keys) or 'none'}) · "
                        f"reserve {band.reserve_um} µm · margin {band.slack:+d} µm")
        self._draw()

    def _export(self):
        filename = filedialog.asksaveasfilename(
            parent=self, defaultextension=".svg", filetypes=[("SVG cutting sheet", "*.svg")],
            initialfile="bookmend-blanks.svg",
        )
        if not filename:
            return
        try:
            write_sheet(self.job, Path(filename))
        except (OSError, ValueError) as error:
            messagebox.showerror("Cutting sheet unavailable", str(error), parent=self)
            return
        self.notice.set(f"Cutting sheet saved as {Path(filename).name}.")

    def _open_pattern(self):
        PatternPane(self)


def main():
    root = tk.Tk()
    BenchWindow(root)
    root.mainloop()
