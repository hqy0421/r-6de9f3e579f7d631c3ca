"""Common Tk tools for independent workshop dialogs."""

from pathlib import Path
import tkinter as tk
from tkinter import filedialog, ttk


class Pane(tk.Toplevel):
    def __init__(self, owner, title, description, size="880x670"):
        super().__init__(owner.winfo_toplevel())
        self.owner = owner
        self.transient(owner.winfo_toplevel())
        self.title(title)
        self.geometry(size)
        self.minsize(640, 430)
        self.surface = ttk.Frame(self, padding=13)
        self.surface.pack(fill="both", expand=True)
        ttk.Label(self.surface, text=title, style="Section.TLabel").pack(anchor="w")
        ttk.Label(self.surface, text=description, wraplength=640).pack(anchor="w", pady=(2, 9))
        self.notice = tk.StringVar()
        ttk.Label(self.surface, textvariable=self.notice, wraplength=695).pack(anchor="w", pady=(3, 7))
        self.bind("<Escape>", lambda event: self.destroy())

    def command(self, action):
        try:
            action()
        except (ValueError, OSError, KeyError) as error:
            self.notice.set(str(error))

    def button(self, host, title, action, style="TButton"):
        item = ttk.Button(host, text=title, command=lambda: self.command(action), style=style)
        item.pack(side="left", padx=(0, 6), pady=2)
        return item

    def row(self, parent=None):
        frame = ttk.Frame(parent or self.surface)
        frame.pack(fill="x", pady=2)
        return frame

    def entry(self, parent, title, value="", width=14, show=None):
        field = ttk.Frame(parent)
        field.pack(side="left", fill="x", padx=(0, 8))
        ttk.Label(field, text=title, style="Field.TLabel").pack(anchor="w")
        variable = tk.StringVar(value=str(value))
        editor = ttk.Entry(field, textvariable=variable, width=width, show=show or "")
        editor.pack(fill="x", anchor="w")
        return variable

    def selection(self, parent, title, items, value=None, width=14):
        field = ttk.Frame(parent)
        field.pack(side="left", padx=(0, 8))
        ttk.Label(field, text=title, style="Field.TLabel").pack(anchor="w")
        options = tuple(items)
        variable = tk.StringVar(value=value if value is not None else (options[0] if options else ""))
        editor = ttk.Combobox(field, values=options, state="readonly", textvariable=variable, width=width)
        editor.pack(anchor="w")
        return variable, editor

    def tick(self, parent, title, value=False):
        variable = tk.BooleanVar(value=value)
        ttk.Checkbutton(parent, text=title, variable=variable).pack(side="left", anchor="s", padx=3)
        return variable

    def tree(self, parent, headers, rows=8):
        frame = ttk.Frame(parent)
        frame.pack(fill="both", expand=True, pady=4)
        keys = tuple(label for label, _ in headers)
        grid = ttk.Treeview(frame, columns=keys, show="headings", height=rows, selectmode="browse")
        for label, width in headers:
            grid.heading(label, text=label, anchor="w")
            grid.column(label, width=width, minwidth=48, stretch=True)
        vertical = ttk.Scrollbar(frame, orient="vertical", command=grid.yview)
        horizontal = ttk.Scrollbar(frame, orient="horizontal", command=grid.xview)
        grid.configure(yscrollcommand=vertical.set, xscrollcommand=horizontal.set)
        frame.columnconfigure(0, weight=1)
        frame.rowconfigure(0, weight=1)
        grid.grid(row=0, column=0, sticky="nsew")
        vertical.grid(row=0, column=1, sticky="ns")
        horizontal.grid(row=1, column=0, sticky="ew")
        return grid

    def save_file(self, name, extension, type_label):
        path = filedialog.asksaveasfilename(
            parent=self, initialfile=name, defaultextension=extension, filetypes=[(type_label, "*" + extension)],
        )
        return Path(path) if path else None

    def open_file(self, extension, type_label):
        path = filedialog.askopenfilename(
            parent=self, defaultextension=extension,
            filetypes=[(type_label, "*" + extension), ("All files", "*.*")],
        )
        return Path(path) if path else None

    def paint_rows(self, tree, figures):
        selected = tree.selection()
        tree.delete(*tree.get_children())
        for key, row in figures:
            tree.insert("", "end", iid=key, values=row)
        if selected and tree.exists(selected[0]):
            tree.selection_set(selected[0])

    def spreadsheet(self, parent, name, code):
        group = ttk.LabelFrame(parent, text=name, padding=5)
        group.pack(fill="both", expand=True, pady=5)
        content = tk.Text(group, width=49, height=8, wrap="none", font=("TkFixedFont", 9))
        scroll = ttk.Scrollbar(group, orient="vertical", command=content.yview)
        content.configure(yscrollcommand=scroll.set)
        content.insert("1.0", code)
        content.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")
        return content
