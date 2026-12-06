"""Local inventory with material records and separately recorded stock movements."""

from dataclasses import asdict, dataclass
from datetime import date
import json
from pathlib import Path
from uuid import uuid4

from bookmend.case.documents import (
    STOCK_ID, atomic_text, integer, list_value, material_from, object_value, read_payload, text, token,
)


MAX_INVENTORY_SIZE = 850_000
MAX_STOCKS = 100
MAX_MOVES = 1400


@dataclass(frozen=True)
class Lot:
    id: str
    stock: str
    label: str
    supplier: str
    shelf: str
    purchased: str
    length: int
    width: int
    opening: int
    note: str


@dataclass(frozen=True)
class Movement:
    id: str
    lot: str
    on: str
    units: int
    why: str


def _date(value, label):
    value = text(value, 10, label)
    try:
        calendar = date.fromisoformat(value)
    except ValueError as exc:
        raise ValueError(f"{label} must be YYYY-MM-DD.") from exc
    if calendar.isoformat() != value:
        raise ValueError(f"{label} must be YYYY-MM-DD.")
    return value


def _lot(raw):
    object_value(raw, ("id", "stock", "label", "supplier", "shelf", "purchased", "length",
                       "width", "opening", "note"), "Inventory lot")
    return Lot(
        token(raw["id"], STOCK_ID, "Lot key"), token(raw["stock"], STOCK_ID, "Material key"),
        text(raw["label"], 70, "Lot label"), text(raw["supplier"], 65, "Supplier", optional=True),
        text(raw["shelf"], 45, "Storage shelf"), _date(raw["purchased"], "Receipt date"),
        integer(raw["length"], 5, 2500, "Physical sheet length"),
        integer(raw["width"], 5, 1500, "Physical sheet width"),
        integer(raw["opening"], 0, 10000, "Opening quantity"), text(raw["note"], 140, "Lot note", optional=True),
    )


def _move(raw):
    object_value(raw, ("id", "lot", "on", "units", "why"), "Inventory movement")
    quantity = integer(raw["units"], -10000, 10000, "Sheet change")
    if not quantity:
        raise ValueError("Enter a nonzero adjustment.")
    return Movement(
        token(raw["id"], STOCK_ID, "Event key"), token(raw["lot"], STOCK_ID, "Lot key"), _date(raw["on"], "Event date"),
        quantity, text(raw["why"], 100, "Reason for the movement"),
    )


class MaterialLog:
    def __init__(self, path: Path, materials):
        self.path = path
        self.default = dict(materials)

    def read(self):
        try:
            raw = read_payload(self.path, MAX_INVENTORY_SIZE)
        except FileNotFoundError:
            return dict(self.default), {}, ()
        object_value(raw, ("schema", "materials", "lots", "movements"), "Inventory")
        if raw["schema"] != 1:
            raise ValueError("Inventory schema is not supported.")
        registered = list_value(raw["materials"], MAX_STOCKS, "Custom materials")
        physical = list_value(raw["lots"], MAX_STOCKS, "Material lots")
        history = list_value(raw["movements"], MAX_MOVES, "Inventory movements")
        catalog = dict(self.default)
        for row in registered:
            value = material_from(row)
            if value.key in catalog:
                raise ValueError("Material key is duplicated: " + value.key)
            catalog[value.key] = value
        lots = {}
        for row in physical:
            entry = _lot(row)
            if entry.id in lots or entry.stock not in catalog:
                raise ValueError("Lot identity is duplicated or uses unknown material.")
            lots[entry.id] = entry
        moves = tuple(_move(raw) for raw in history)
        check_totals(lots, moves)
        return catalog, lots, moves

    def write(self, catalog, lots, moves):
        check_totals(lots, moves)
        custom = [asdict(value) for key, value in catalog.items() if key not in self.default]
        if len(lots) > MAX_STOCKS or len(custom) > MAX_STOCKS or len(moves) > MAX_MOVES:
            raise ValueError("Inventory capacity has been reached.")
        raw = {"schema": 1, "materials": custom, "lots": [asdict(item) for item in lots.values()],
               "movements": [asdict(item) for item in moves]}
        data = json.dumps(raw, ensure_ascii=False, indent=2) + "\n"
        if len(data.encode("utf-8")) > MAX_INVENTORY_SIZE:
            raise ValueError("Inventory exceeds the size limit.")
        self.path.parent.mkdir(parents=True, exist_ok=True)
        atomic_text(self.path, data)

    def add_material(self, raw):
        catalog, lots, moves = self.read()
        entry = material_from(raw)
        if entry.key in catalog:
            raise ValueError("That material key already exists.")
        catalog[entry.key] = entry
        self.write(catalog, lots, moves)
        return entry

    def add_lot(self, raw):
        catalog, lots, moves = self.read()
        entry = _lot(raw)
        if entry.id in lots or entry.stock not in catalog:
            raise ValueError("Choose a new lot key and an existing material.")
        material = catalog[entry.stock]
        if entry.length > material.long_mm or entry.width > material.cross_mm:
            raise ValueError("Lot sheet size exceeds the dimensions registered for this material.")
        lots[entry.id] = entry
        self.write(catalog, lots, moves)
        return entry

    def record(self, lot, on, units, why):
        catalog, lots, moves = self.read()
        if lot not in lots:
            raise ValueError("Choose an existing lot to adjust.")
        entry = _move({"id": "m-" + uuid4().hex[:24], "lot": lot, "on": on, "units": units, "why": why})
        if entry.on < lots[lot].purchased:
            raise ValueError("A movement cannot precede receipt of the lot.")
        self.write(catalog, lots, (*moves, entry))
        return entry


def check_totals(lots, moves):
    ids = set()
    totals = {key: value.opening for key, value in lots.items()}
    for index, row in sorted(enumerate(moves), key=lambda pair: (pair[1].on, pair[0])):
        if row.id in ids or row.lot not in lots or row.on < lots[row.lot].purchased:
            raise ValueError("Inventory movement references an invalid lot or date.")
        ids.add(row.id)
        totals[row.lot] += row.units
        if not 0 <= totals[row.lot] <= 10000:
            raise ValueError(f"Movement would leave an invalid balance for {row.lot} on {row.on}.")
    return totals


def describe_lots(lots, moves, query="", in_stock=False):
    amounts = check_totals(lots, moves)
    term = query.casefold().strip()
    return [
        (entry, amounts[entry.id]) for entry in sorted(lots.values(), key=lambda item: item.id)
        if (not term or term in " ".join((entry.stock, entry.id, entry.label, entry.shelf, entry.supplier)).casefold())
        and (not in_stock or amounts[entry.id] > 0)
    ]
