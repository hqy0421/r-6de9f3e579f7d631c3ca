"""Pick, annotate, preview, and export the case's actual image documentation."""

from datetime import date
from math import ceil
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox

from bookmend.case.photos import PHASES, photo_search, read_local_png
from bookmend.handoff.contact import contact_sheet
from bookmend.handoff.reports import save_report
from bookmend.workshop.panes import Pane


class PhotoPane(Pane):
    def __init__(self, owner, photo_book, notes):
        super().__init__(owner, "Repair photograph envelope",
                         "Attach an actual PNG as evidence for a physical repair stage and prepare a contact sheet.",
                         "920x725")
        self.book = photo_book
        line = self.row()
        self.accession = self.entry(line, "File under accession", notes.accession, 21)
        self.phase, _ = self.selection(line, "Repair stage", PHASES)
        self.taken = self.entry(line, "Photo date", date.today().isoformat(), 13)
        self.worker = self.entry(line, "Photographer", notes.contact, 18)
        caption = self.row()
        self.caption = self.entry(caption, "Describe this image", "", 58)
        self.pick_file = self.button(caption, "Add PNG from disk", self.add, "Export.TButton")
        filters = self.row()
        self.filter_case = self.entry(filters, "Filter accession", notes.accession, 21)
        self.filter_phase, stage = self.selection(filters, "Filter stage", ("All", *PHASES))
        self.search = self.entry(filters, "Search caption, observer or file", width=26)
        self.button(filters, "Refresh list", self.refresh)
        self.entries = self.tree(self.surface, (
            ("Accession", 90), ("Stage", 108), ("Date", 90), ("Caption", 215), ("Image", 112),
        ), 7)
        self.entries.bind("<<TreeviewSelect>>", lambda event: self.command(self.show))
        self.canvas = tk.Canvas(self.surface, background="#edf0e7", height=250, highlightthickness=0)
        self.canvas.pack(fill="both", expand=True, pady=5)
        self.canvas.bind("<Configure>", lambda event: self.command(self.show))
        actions = self.row()
        self.report = self.button(actions, "Print visible contact sheet", self.contact)
        self.delete = self.button(actions, "Remove selected image", self.remove)
        self.pin = self.button(actions, "Pin for side-by-side view", self.pin_photo)
        self.clear = self.button(actions, "Clear pinned view", self.clear_pin)
        self.images = []
        self.anchored = None
        self.visible = {}
        for value in (self.filter_case, self.search):
            value.trace_add("write", lambda *_: self.command(self.refresh))
        stage.bind("<<ComboboxSelected>>", lambda event: self.command(self.refresh))
        self.command(self.refresh)

    def refresh(self):
        stage = self.filter_phase.get()
        data = photo_search(self.book.list(), self.filter_case.get(), "" if stage == "All" else stage, self.search.get())
        self.visible = {row.id: row for row in data}
        self.paint_rows(self.entries, [
            (row.id, (row.accession, row.phase, row.taken, row.caption, row.filename)) for row in data
        ])
        self.report.state(["!disabled" if data else "disabled"])
        self.show()

    def add(self):
        chosen = filedialog.askopenfilename(parent=self, filetypes=[("PNG photograph", "*.png")])
        if not chosen:
            return
        result = read_local_png(Path(chosen), self.accession.get(), self.phase.get(), self.taken.get(),
                                self.worker.get(), self.caption.get())
        self._decode(result)
        self.book.add(result)
        self.filter_case.set(result.accession)
        self.filter_phase.set("All")
        self.search.set("")
        self.refresh()
        self.entries.selection_set(result.id)
        self.show()
        self.caption.set("")
        self.notice.set(f"Added {result.filename} to {result.accession}.")

    def selected(self):
        values = self.entries.selection()
        return self.visible.get(values[0]) if values else None

    def _decode(self, entry):
        try:
            return tk.PhotoImage(master=self, data=entry.png, format="png")
        except tk.TclError as error:
            raise ValueError("Tk could not open the PNG file.") from error

    def show(self):
        item = self.selected()
        self.delete.state(["!disabled" if item else "disabled"])
        self.pin.state(["!disabled" if item and item != self.anchored else "disabled"])
        self.clear.state(["!disabled" if self.anchored else "disabled"])
        self.canvas.delete("all")
        self.images = []
        if item is None or self.canvas.winfo_width() < 50:
            return
        entries = (("Pinned", self.anchored), ("Selected", item)) if self.anchored and self.anchored != item else (("Selected", item),)
        room = self.canvas.winfo_width() / len(entries)
        max_height = self.canvas.winfo_height() - 52
        for index, (kind, photo) in enumerate(entries):
            self._draw_photo(photo, kind, room, max_height, index)
        if len(entries) > 1:
            self.canvas.create_line(room, 5, room, self.canvas.winfo_height() - 7, fill="#b4c9bc", dash=(3, 2))

    def _draw_photo(self, photo, kind, room, max_height, index):
        width, height = photo.dimensions
        scale = max(1, ceil(max(width / max(16, room - 18), height / max(16, max_height))))
        preview = self._decode(photo).subsample(scale)
        self.images.append(preview)
        center = room * (index + .5)
        self.canvas.create_image(center, max(13, max_height / 2), image=preview, anchor="center")
        self.canvas.create_text(center, max_height + 12, text=f"{kind} · {photo.phase} · {width} × {height} px",
                                fill="#2c4b3e", width=max(30, room - 8))
        self.canvas.create_text(center, max_height + 30, text=photo.caption, fill="#346052",
                                width=max(30, room - 8))

    def pin_photo(self):
        self.anchored = self.selected()
        self.show()
        if self.anchored:
            self.notice.set("This image is pinned. Select another phase to compare side by side.")

    def clear_pin(self):
        self.anchored = None
        self.show()
        self.notice.set("Removed the pinned view.")

    def remove(self):
        item = self.selected()
        if item is None or not messagebox.askyesno("Remove envelope copy", "Remove this photograph from the repair envelope?", parent=self):
            return
        self.book.remove(item)
        if self.anchored == item:
            self.anchored = None
        self.refresh()

    def contact(self):
        if not self.visible:
            raise ValueError("No photographs match the current selection.")
        path = self.save_file("bookmend-contact-sheet.html", ".html", "Photo contact sheet")
        if path is not None:
            save_report(path, contact_sheet("BookMend · " + (self.filter_case.get() or "workshop documentation"),
                                            tuple(self.visible.values())))
            self.notice.set(f"Contact sheet saved as {path.name}.")
