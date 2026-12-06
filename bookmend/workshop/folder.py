"""Create and preview a protective folder independently from the repair pattern."""

import tkinter as tk
from tkinter import ttk

from bookmend.fabrication.folder import Folder, clearance_notes, fold_layout
from bookmend.handoff.folder import write_folder
from bookmend.workshop.panes import Pane


class FolderPane(Pane):
    def __init__(self, owner, fit, accession):
        super().__init__(owner, "Storage folder outline",
                         "Create a one-piece storage cover from the actual volume dimensions and the entered stock size.",
                         "905x645")
        field = self.row()
        self.label = self.entry(field, "Mark this package as", accession or fit.survey.name, 27)
        self.length = self.entry(field, "Book length mm", fit.survey.height)
        self.width = self.entry(field, "Book width mm", 95)
        self.depth = self.entry(field, "Depth mm", fit.survey.saddle)
        second = self.row()
        self.extra = self.entry(second, "Working clearance mm", 3)
        self.tuck = self.entry(second, "Tuck flap mm", 13)
        self.long = self.entry(second, "Stock length mm", 310)
        self.wide = self.entry(second, "Stock width mm", 430)
        self.build = self.button(self.row(), "Preview folder", self.calculate, "Export.TButton")
        self.export = self.button(self.row(), "Export folder SVG", self.write)
        self.data = ttk.Label(self.surface, text="")
        self.data.pack(anchor="w")
        self.area = tk.Canvas(self.surface, background="#fff", height=280, highlightthickness=0)
        self.area.pack(fill="both", expand=True, pady=6)
        self.area.bind("<Configure>", lambda event: self.paint())
        self.guides = self.tree(self.surface, (
            ("Fold", 165), ("Start (mm)", 150), ("End (mm)", 150), ("Length mm", 110),
        ), 4)
        self.active = None
        for control in (self.label, self.length, self.width, self.depth, self.extra, self.tuck, self.long, self.wide):
            control.trace_add("write", lambda *_: self.invalidate())
        self.command(self.calculate)

    def values(self):
        return Folder.entered(
            self.label.get(), int(self.length.get()), int(self.width.get()), int(self.depth.get()),
            int(self.extra.get()), int(self.long.get()), int(self.wide.get()), int(self.tuck.get()),
        )

    def invalidate(self):
        self.active = None
        self.export.state(["disabled"])
        self.area.delete("all")
        self.guides.delete(*self.guides.get_children())
        self.data.configure(text="Check the entered dimensions.")

    def calculate(self):
        self.active = fold_layout(self.values())
        pattern = self.active
        self.data.configure(text=f"Central base {pattern.panel_length} × {pattern.panel_width} mm · "
                            f"flat blank {pattern.total_length} × {pattern.total_width} mm")
        self.export.state(["!disabled" if pattern.fits else "disabled"])
        self.paint_rows(self.guides, [
            (str(index), (line.description, f"{line.x1}, {line.y1}", f"{line.x2}, {line.y2}",
                          abs(line.x2 - line.x1) + abs(line.y2 - line.y1)))
            for index, line in enumerate(pattern.guides)
        ])
        self.notice.set("Folder fits the entered sheet." if pattern.fits else " ".join(clearance_notes(pattern)))
        self.paint()

    def paint(self):
        self.area.delete("all")
        if self.active is None or self.area.winfo_width() < 40:
            return
        pattern = self.active
        outline = pattern.outline
        length = max(pattern.total_length, pattern.spec.sheet_length)
        width = max(pattern.total_width, pattern.spec.sheet_width)
        scale = min((self.area.winfo_width() - 28) / length, (self.area.winfo_height() - 28) / width)
        if scale <= 0:
            return
        def point(x, y):
            return 14 + x * scale, 13 + y * scale

        self.area.create_rectangle(*point(0, 0), *point(pattern.spec.sheet_length, pattern.spec.sheet_width),
                                   fill="#f2efe4", outline="#769c88")
        coordinates = [axis for x, y in outline for axis in point(x, y)]
        self.area.create_polygon(*coordinates, fill="#c6ded1" if pattern.fits else "#e9c8bb", outline="#446c58")
        for line in pattern.guides:
            self.area.create_line(*point(line.x1, line.y1), *point(line.x2, line.y2), dash=(3, 2), fill="#466d59")

    def write(self):
        if self.active is None or not self.active.fits:
            raise ValueError("Check a folder that fits before exporting.")
        path = self.save_file("bookmend-storage-folder.svg", ".svg", "Folder cutting outline")
        if path is not None:
            write_folder(path, self.active)
            self.notice.set(f"Storage-folder outline saved as {path.name}.")
