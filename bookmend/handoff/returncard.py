"""Print an auditable return card with the checked handoff steps."""

from html import escape

from bookmend.case.handoff import STEPS
from bookmend.handoff.reports import _document, _table


def return_report(card):
    fields = _table(
        ("Accession", "Prepared by", "Return location", "Date", "State"),
        [(card.accession, card.worker, card.destination, card.on, "Returned" if card.handed else "In progress")],
    )
    outcomes = _table(
        ("Workshop check", "Signed", "Initials", "Unresolved work"),
        [(STEPS[row.task], "Yes" if row.checked else "No", row.initials or "—", row.concern or "—")
         for row in card.items],
    )
    note = "<p>" + escape(card.comments) + "</p>" if card.comments else ""
    return _document(
        card.title + " · return card", fields + note + "<h2>Handoff checks</h2>" + outcomes +
        '<p class="sign">Received by and date</p><p class="sign">Shelf or container reference</p>',
    )
