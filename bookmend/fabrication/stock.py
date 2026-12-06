"""Allocate already-selected blanks to finite, actual material sheet sizes."""

from dataclasses import dataclass

from bookmend.case.documents import integer
from bookmend.fitting.bench import Fit


@dataclass(frozen=True)
class Stock:
    key: str
    length: int
    width: int
    count: int


@dataclass(frozen=True)
class Placement:
    key: str
    x: int
    y: int
    length: int
    width: int


@dataclass(frozen=True)
class StockSheet:
    stock: Stock
    number: int
    parts: tuple[Placement, ...]

    @property
    def consumed(self):
        return sum(p.length * p.width for p in self.parts)


@dataclass(frozen=True)
class StockSchedule:
    sheets: tuple[StockSheet, ...]
    leftovers: tuple[tuple[str, str], ...]
    margin: int
    gap: int

    @property
    def fits(self):
        return not self.leftovers


class _Shelf:
    def __init__(self, y, width, x):
        self.y = y
        self.width = width
        self.x = x


class _Sheet:
    def __init__(self, stock, number, margin, gap):
        self.stock = stock
        self.number = number
        self.margin = margin
        self.gap = gap
        self.shelves = []
        self.items = []
        self.at = margin

    def add(self, part):
        end = self.stock.length - self.margin
        for shelf in self.shelves:
            if part.width <= shelf.width and shelf.x + part.length <= end:
                self.items.append(Placement(part.key, shelf.x, shelf.y, part.length, part.width))
                shelf.x += part.length + self.gap
                return True
        if self.at + part.width > self.stock.width - self.margin or self.margin + part.length > end:
            return False
        y = self.at
        self.at += part.width + self.gap
        self.shelves.append(_Shelf(y, part.width, self.margin + part.length + self.gap))
        self.items.append(Placement(part.key, self.margin, y, part.length, part.width))
        return True

    def result(self):
        return StockSheet(self.stock, self.number, tuple(self.items))


def arrange_stock(fit: Fit, selection, margin: int, gap: int) -> StockSchedule:
    margin = integer(margin, 0, 20, "Working edge")
    gap = integer(gap, 0, 25, "Distance between blanks")
    materials = {part.material.key: part.material for part in fit.parts}
    stocks = {}
    for row in selection:
        if row.key not in materials or row.key in stocks:
            raise ValueError("Each selected material must have one stock entry.")
        stocks[row.key] = Stock(
            row.key, integer(row.length, 10, 2500, "Sheet length"),
            integer(row.width, 8, 1500, "Sheet width"), integer(row.count, 0, 40, "Sheets available"),
        )
    sheets = []
    blocked = []
    for material, parts in _parts_by_stock(fit).items():
        stock = stocks.get(material)
        used = []
        for part in parts:
            if part.problems:
                blocked.append((part.key, "; ".join(part.problems)))
                continue
            if stock is None:
                blocked.append((part.key, "No sheet of the selected material has been entered."))
                continue
            if part.length > stock.length - 2 * margin or part.width > stock.width - 2 * margin:
                blocked.append((part.key, "Blank is larger than the usable area in its grain direction."))
                continue
            if any(sheet.add(part) for sheet in used):
                continue
            if len(used) == stock.count:
                blocked.append((part.key, "Entered stock is exhausted in the current arrangement."))
                continue
            new_sheet = _Sheet(stock, len(used) + 1, margin, gap)
            new_sheet.add(part)
            used.append(new_sheet)
        sheets.extend(sheet.result() for sheet in used)
    return StockSchedule(tuple(sheets), tuple(blocked), margin, gap)


def _parts_by_stock(fit):
    result = {}
    for part in fit.parts:
        result.setdefault(part.material.key, []).append(part)
    for parts in result.values():
        parts.sort(key=lambda row: (-row.width, -row.length, row.key))
    return result


def totals(schedule: StockSchedule):
    return {
        "blanks": sum(len(sheet.parts) for sheet in schedule.sheets),
        "material_area": sum(sheet.stock.length * sheet.stock.width for sheet in schedule.sheets),
        "used_area": sum(sheet.consumed for sheet in schedule.sheets),
        "blocked": len(schedule.leftovers),
    }
