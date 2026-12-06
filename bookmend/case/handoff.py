"""Sign-off batches for returning repaired volumes from the bench."""

from dataclasses import asdict, dataclass
from datetime import date
import json
from pathlib import Path
from uuid import uuid4

from bookmend.case.documents import atomic_text, integer, list_value, object_value, read_payload, text


STEPS = {
    "source": "Original survey retained",
    "gauge": "Gauge checked at the bench",
    "parts": "Physical parts and stock counted",
    "sample": "Repair outcomes reviewed",
    "photos": "Documentation placed with the case",
    "wrapper": "Storage cover and shelf label prepared",
}


@dataclass(frozen=True)
class Signoff:
    task: str
    checked: bool
    concern: str
    initials: str


@dataclass(frozen=True)
class ReturnCard:
    id: str
    accession: str
    title: str
    worker: str
    destination: str
    on: str
    comments: str
    edition: int
    items: tuple[Signoff, ...]
    handed: bool

    @property
    def complete(self):
        return all(item.checked and not item.concern for item in self.items)


def _when(value):
    entered = text(value, 10, "Handoff date")
    if date.fromisoformat(entered).isoformat() != entered:
        raise ValueError("Use YYYY-MM-DD for the handoff date.")
    return entered


def _item(raw):
    object_value(raw, ("task", "checked", "concern", "initials"), "Handoff item")
    if not isinstance(raw["task"], str) or raw["task"] not in STEPS or type(raw["checked"]) is not bool:
        raise ValueError("Unexpected handoff checklist item.")
    concern = text(raw["concern"], 130, "Checklist note", optional=True)
    initials = text(raw["initials"], 25, "Checklist initials", optional=not raw["checked"])
    return Signoff(raw["task"], raw["checked"], concern, initials)


def read_card(raw):
    object_value(raw, ("id", "accession", "title", "worker", "destination", "on", "comments", "edition",
                       "items", "handed"), "Return card")
    identity = text(raw["id"], 50, "Return card ID")
    if not identity.startswith("return-") or len(identity.removeprefix("return-")) != 32:
        raise ValueError("Invalid return card ID.")
    try:
        int(identity.removeprefix("return-"), 16)
    except ValueError as error:
        raise ValueError("Invalid return card ID.") from error
    entries = tuple(_item(row) for row in list_value(raw["items"], len(STEPS), "Handoff checklist"))
    if {row.task for row in entries} != set(STEPS) or len(entries) != len(STEPS):
        raise ValueError("Checklist must cover each handoff step exactly once.")
    if type(raw["handed"]) is not bool:
        raise ValueError("Invalid return-card completion state.")
    result = ReturnCard(
        identity, text(raw["accession"], 65, "Accession number"),
        text(raw["title"], 92, "Volume title"), text(raw["worker"], 75, "Responsible person"),
        text(raw["destination"], 60, "Return location"), _when(raw["on"]),
        text(raw["comments"], 200, "Return note", optional=True),
        integer(raw["edition"], 1, 10000, "Card revision"), entries, raw["handed"],
    )
    if result.handed and not result.complete:
        raise ValueError("Check all handoff steps and clear unresolved concerns first.")
    return result


def draft_card(values):
    entries = [asdict(Signoff(step, False, "", "")) for step in STEPS]
    return read_card({**values, "id": "return-" + uuid4().hex, "items": entries, "edition": 1, "handed": False})


def amend_card(original, values, new_item=None, seal=False):
    if original.handed:
        raise ValueError("This returned volume has a final signed record.")
    candidate = {**asdict(original), **values, "edition": original.edition + 1, "handed": seal}
    candidate["items"] = [asdict(new_item if new_item and item.task == new_item.task else item)
                          for item in original.items]
    return read_card(candidate)


class ReturnBook:
    def __init__(self, path: Path):
        self.path = path

    def read(self):
        try:
            raw = read_payload(self.path, 580_000)
        except FileNotFoundError:
            return ()
        object_value(raw, ("format", "cards"), "Return book")
        if raw["format"] != 1:
            raise ValueError("This return book uses an unsupported format.")
        cards = tuple(read_card(card) for card in list_value(raw["cards"], 150, "Return cards"))
        if len({card.id for card in cards}) != len(cards):
            raise ValueError("Return book contains duplicate cards.")
        return cards

    def _write(self, cards):
        data = json.dumps({"format": 1, "cards": [asdict(card) for card in cards]}, ensure_ascii=False, indent=2) + "\n"
        if len(cards) > 150 or len(data.encode("utf-8")) > 580_000:
            raise ValueError("Return book is full.")
        self.path.parent.mkdir(parents=True, exist_ok=True)
        atomic_text(self.path, data)

    def add(self, card):
        cards = self.read()
        if any(item.id == card.id for item in cards):
            raise ValueError("A return card with that ID already exists.")
        self._write((*cards, card))
        return card

    def revise(self, previous, after):
        cards = self.read()
        record = next((item for item in cards if item.id == previous.id), None)
        if record is None or record.edition != previous.edition or record.handed:
            raise ValueError("This return card changed. Reopen it before continuing.")
        if after.id != record.id or after.edition != record.edition + 1:
            raise ValueError("Return card version is incorrect.")
        self._write(tuple(after if row.id == record.id else row for row in cards))
        return after


def select_cards(cards, keyword, closed):
    needle = keyword.casefold().strip()
    return tuple(
        card for card in sorted(cards, key=lambda value: (value.on, value.id), reverse=True)
        if (closed or not card.handed)
        and (not needle or needle in f"{card.title} {card.accession} {card.destination} {card.worker}".casefold())
    )
