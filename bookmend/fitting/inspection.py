"""Summarize the actual fit without changing any component or survey reading."""

from dataclasses import dataclass

from bookmend.fitting.bench import Fit


@dataclass(frozen=True)
class PartUse:
    key: str
    role: str
    stock: str
    gauge: int
    length: int
    width: int
    overlap_mm: int
    shortage_mm: int
    least_slack: int | None
    issues: tuple[str, ...]


@dataclass(frozen=True)
class Inspection:
    used: tuple[PartUse, ...]
    tight_intervals: tuple
    width_mm: int
    ready: bool

    def from_stock(self, stock: str):
        return tuple(item for item in self.used if not stock or item.stock == stock)


def review_fit(fit: Fit):
    uses = []
    for part in fit.parts:
        bands = [band for band in fit.bands if part.key in band.part_keys]
        uses.append(PartUse(
            part.key, part.role, part.material.key, part.material.gauge_um, part.length,
            part.width, sum(band.end - band.start for band in bands if len(band.part_keys) > 1),
            sum(band.end - band.start for band in bands if band.slack < 0),
            min((band.slack for band in bands), default=None), part.problems,
        ))
    return Inspection(tuple(uses), tuple(band for band in fit.bands if band.slack < 0), fit.survey.height, fit.ready)


def materials_summary(result: Inspection):
    totals = {}
    for part in result.used:
        row = totals.setdefault(part.stock, {
            "stock": part.stock, "blanks": 0, "good": 0, "nominal_area": 0, "clearance_issues": 0,
        })
        row["blanks"] += 1
        row["good"] += not part.issues
        row["nominal_area"] += part.width * part.length
        row["clearance_issues"] += bool(part.shortage_mm)
    return sorted(totals.values(), key=lambda row: row["stock"])


def active_components(fit, first, last):
    if not 0 <= first < last <= fit.survey.height:
        raise ValueError("Choose a nonempty interval inside the spine.")
    clipped = []
    for band in fit.bands:
        start, end = max(first, band.start), min(last, band.end)
        if start >= end:
            continue
        clipped.append((start, end, band.trial_um, band.reserve_um, band.part_keys, band.slack))
    return clipped
