"""Handoff checklist UI for shelving finished cases."""

from datetime import date
from tkinter import ttk

from bookmend.case.handoff import STEPS, Signoff, amend_card, draft_card, select_cards
from bookmend.handoff.reports import save_report
from bookmend.handoff.returncard import return_report
from bookmend.workshop.panes import Pane


class ReturnPane(Pane):
    def __init__(self, owner, book, name, notes):
        super().__init__(owner, "Return-to-shelf checklist",
                         "Keep the signed return checklist with the case and mark incomplete workshop steps.", "920x725")
        self.book = book
        self.name = name
        self.notes = notes
        self.record = None
        filters = self.row()
        self.keyword = self.entry(filters, "Find case, accession or destination", width=30)
        self.closed = self.tick(filters, "Include returned volumes")
        self.button(filters, "Refresh", self.reload)
        self.button(filters, "New draft", self.fresh)
        self.records = self.tree(self.surface, (
            ("Accession", 100), ("Volume title", 190), ("Destination", 145), ("Date", 105), ("Progress", 100),
        ), 6)
        self.records.bind("<<TreeviewSelect>>", self.pick)
        self.editor = ttk.LabelFrame(self.surface, padding=6, text="Return card")
        self.editor.pack(fill="x", pady=5)
        names = self.row(self.editor)
        self.title_query = self.entry(names, "Volume title", name, 27)
        self.number = self.entry(names, "Accession", notes.accession, 20)
        self.worker = self.entry(names, "Conservator", notes.contact, 18)
        second = self.row(self.editor)
        self.destination = self.entry(second, "Return location", "", 25)
        self.on = self.entry(second, "Return date", date.today().isoformat(), 12)
        self.comments = self.entry(second, "Outgoing note", "", 35)
        buttons = self.row(self.editor)
        self.update_button = self.button(buttons, "Save return card", self.commit, "Export.TButton")
        self.finish = self.button(buttons, "Mark returned", self.finalize)
        self.output = self.button(buttons, "Export sign-off sheet", self.export)
        self.working = self.tree(self.surface, (
            ("Handoff task", 235), ("Signed", 70), ("Initials", 95), ("Outstanding concern", 241),
        ), 6)
        self.working.bind("<<TreeviewSelect>>", self.focus_item)
        controls = self.row()
        self.is_checked = self.tick(controls, "Signed this item")
        self.initials = self.entry(controls, "Initials", width=12)
        self.concern = self.entry(controls, "Outstanding concern", width=38)
        self.update_item = self.button(controls, "Record selected step", self.register)
        self.keyword.trace_add("write", lambda *_: self.command(self.reload))
        self.closed.trace_add("write", lambda *_: self.command(self.reload))
        self.fresh()
        self.command(self.reload)

    def reload(self):
        values = select_cards(self.book.read(), self.keyword.get(), self.closed.get())
        self.visible_rows = {row.id: row for row in values}
        self.paint_rows(self.records, [
            (row.id, (row.accession, row.title, row.destination, row.on, "Returned" if row.handed else
                      f"{sum(item.checked for item in row.items)}/{len(row.items)} signed"))
            for row in values
        ])

    def values(self):
        return {
            "title": self.title_query.get(), "accession": self.number.get(), "worker": self.worker.get(),
            "destination": self.destination.get(), "on": self.on.get(), "comments": self.comments.get(),
        }

    def fresh(self):
        self.record = None
        for var, value in ((self.title_query, self.name), (self.number, self.notes.accession),
                           (self.worker, self.notes.contact), (self.on, date.today().isoformat()),
                           (self.destination, ""), (self.comments, "")):
            var.set(value)
        self.display()

    def display(self):
        enabled = self.record is not None and not self.record.handed
        self.update_button.state(["!disabled" if self.record is None or enabled else "disabled"])
        self.output.state(["!disabled" if self.record else "disabled"])
        self.finish.state(["!disabled" if enabled and self.record.complete else "disabled"])
        self.update_item.state(["!disabled" if enabled else "disabled"])
        self.paint_rows(self.working, [
            (row.task, (STEPS[row.task], "Yes" if row.checked else "No", row.initials, row.concern))
            for row in self.record.items
        ] if self.record else [])

    def pick(self, event=None):
        selected = self.records.selection()
        if not selected or selected[0] not in self.visible_rows:
            return
        chosen = self.visible_rows[selected[0]]
        if self.record == chosen:
            return
        self.record = chosen
        for control, value in ((self.title_query, chosen.title), (self.number, chosen.accession),
                               (self.worker, chosen.worker), (self.destination, chosen.destination),
                               (self.on, chosen.on), (self.comments, chosen.comments)):
            control.set(value)
        self.display()
        self.notice.set(f"Opened return card for {chosen.accession}.")

    def focus_item(self, event=None):
        chosen = self.working.selection()
        if self.record and chosen:
            row = next(item for item in self.record.items if item.task == chosen[0])
            self.is_checked.set(row.checked)
            self.initials.set(row.initials)
            self.concern.set(row.concern)

    def commit(self):
        if self.record:
            self.record = self.book.revise(self.record, amend_card(self.record, self.values()))
        else:
            self.record = self.book.add(draft_card(self.values()))
        self.display()
        self.reload()
        self.notice.set(f"Saved the return card for {self.record.accession}.")

    def register(self):
        selected = self.working.selection()
        if self.record is None or not selected:
            raise ValueError("Select a checklist row first.")
        entry = Signoff(selected[0], self.is_checked.get(), self.concern.get(), self.initials.get())
        self.record = self.book.revise(self.record, amend_card(self.record, self.values(), entry))
        self.display()
        self.reload()
        self.notice.set(f"Recorded {STEPS[entry.task].lower()}.")

    def finalize(self):
        if self.record is None:
            raise ValueError("Open the return card first.")
        self.record = self.book.revise(self.record, amend_card(self.record, self.values(), seal=True))
        self.display()
        self.reload()
        self.notice.set("Return recorded and signed.")

    def export(self):
        if self.record is None:
            raise ValueError("Save and select a return card.")
        path = self.save_file("bookmend-return-card.html", ".html", "Printable return card")
        if path is not None:
            save_report(path, return_report(self.record))
            self.notice.set(f"Return card saved to {path.name}.")
