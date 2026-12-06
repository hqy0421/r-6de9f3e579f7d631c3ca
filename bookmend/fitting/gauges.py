"""A gauge check ledger using reference blocks independent of any repair case."""

from dataclasses import asdict, dataclass
from datetime import date
import csv
import io
import json
from pathlib import Path
from uuid import uuid4

from bookmend.case.documents import atomic_text, integer, list_value, object_value, read_payload, text


@dataclass(frozen=True)
class BenchReading:
    nominal_um: int
    actual_um: int

    @property
    def deviation(self):
        return self.actual_um - self.nominal_um


@dataclass(frozen=True)
class GaugeCheck:
    id: str
    label: str
    operator: str
    made: str
    tolerance: int
    measurements: tuple[BenchReading, ...]

    @property
    def accepted(self):
        return all(abs(item.deviation) <= self.tolerance for item in self.measurements)

    @property
    def worst(self):
        return max(self.measurements, key=lambda item: abs(item.deviation))


def gauge_check(raw):
    object_value(raw, ("id", "label", "operator", "made", "tolerance", "measurements"), "Gauge check")
    identifier = text(raw["id"], 45, "Gauge check ID")
    if not identifier.startswith("check-") or any(value not in "0123456789abcdef" for value in identifier[6:]):
        raise ValueError("Invalid gauge check ID.")
    label = text(raw["label"], 60, "Gauge name")
    operator = text(raw["operator"], 65, "Gauge operator")
    stamp = text(raw["made"], 10, "Date")
    if date.fromisoformat(stamp).isoformat() != stamp:
        raise ValueError("Use YYYY-MM-DD for the date.")
    tolerance = integer(raw["tolerance"], 1, 500, "Allowance in microns")
    rows = list_value(raw["measurements"], 10, "Reference blocks")
    if len(rows) < 2:
        raise ValueError("Include at least two different reference blocks.")
    values = []
    known = set()
    for row in rows:
        object_value(row, ("nominal_um", "actual_um"), "Gauge reading")
        nominal = integer(row["nominal_um"], 0, 10000, "Nominal length")
        actual = integer(row["actual_um"], 0, 10500, "Measured length")
        if nominal in known:
            raise ValueError("A reference block length is entered twice.")
        known.add(nominal)
        values.append(BenchReading(nominal, actual))
    return GaugeCheck(identifier, label, operator, stamp, tolerance, tuple(sorted(values, key=lambda row: row.nominal_um)))


def prepare_gauge(label, operator, when, tolerance, readings):
    return gauge_check({"id": "check-" + uuid4().hex, "label": label, "operator": operator,
                        "made": when, "tolerance": tolerance, "measurements": readings})


class GaugeLog:
    def __init__(self, path: Path):
        self.path = path

    def list(self):
        try:
            raw = read_payload(self.path, 290_000)
        except FileNotFoundError:
            return ()
        object_value(raw, ("schema", "checks"), "Gauge ledger")
        if raw["schema"] != 1:
            raise ValueError("The gauge ledger version is not supported.")
        values = tuple(gauge_check(check) for check in list_value(raw["checks"], 180, "Gauge checks"))
        if len({value.id for value in values}) != len(values):
            raise ValueError("Gauge ledger contains duplicate checks.")
        return values

    def save(self, candidate):
        entries = self.list()
        if any(entry.id == candidate.id for entry in entries):
            return candidate
        if len(entries) >= 180:
            raise ValueError("The gauge ledger has reached its limit.")
        self.path.parent.mkdir(parents=True, exist_ok=True)
        content = json.dumps({"schema": 1, "checks": [asdict(entry) for entry in (*entries, candidate)]},
                             ensure_ascii=False, indent=2) + "\n"
        if len(content.encode("utf-8")) > 290_000:
            raise ValueError("The gauge ledger has reached its size limit.")
        atomic_text(self.path, content)
        return candidate


def check_csv(report):
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer)
    safe = lambda value: "'" + value if value.lstrip().startswith(("=", "+", "-", "@")) else value
    writer.writerow(("Gauge name", safe(report.label)))
    writer.writerow(("Operator", safe(report.operator)))
    writer.writerow(("Date", report.made))
    writer.writerow(("Allowance (microns)", report.tolerance))
    writer.writerow(("Nominal (µm)", "Measured (µm)", "Signed deviation (µm)", "Check"))
    writer.writerows((row.nominal_um, row.actual_um, row.deviation,
                      "Accepted" if abs(row.deviation) <= report.tolerance else "Out of tolerance")
                     for row in report.measurements)
    return "\ufeff" + buffer.getvalue()


# Same-batch remnant bracket planning for segment diagnostic patterns.
from bookmend.fitting.blocks import (  # noqa: E402,F401
    BlockGroup,
    BlockPlan,
    Remnant,
    SegmentTarget,
    load_remnants,
    plan_blocks,
    plan_test_blocks,
    target_from_reading,
)
