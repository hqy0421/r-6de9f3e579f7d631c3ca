"""Portable working cases for the repair bench."""

from dataclasses import asdict, dataclass
from datetime import date
import json
import os
from pathlib import Path
import re
from tempfile import NamedTemporaryFile

from bookmend.case.job import GuardChoice, Job
from bookmend.case.survey import Loss, Material, Reading, RESERVE_UM, Survey


MAX_CASE_BYTES = 740_000
STOCK_ID = re.compile(r"[a-z][a-z0-9-]{0,31}")
PART_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9-]{0,31}")


def object_value(raw, keys, label):
    if not isinstance(raw, dict) or set(raw) != set(keys):
        raise ValueError(f"{label} fields do not match the case format.")
    return raw


def list_value(raw, limit, label):
    if not isinstance(raw, list) or len(raw) > limit:
        raise ValueError(f"{label} must contain at most {limit} items.")
    return raw


def integer(raw, low, high, label):
    if type(raw) is not int or not low <= raw <= high:
        raise ValueError(f"{label} must be between {low} and {high}.")
    return raw


def text(raw, limit, label, optional=False):
    if (not isinstance(raw, str) or len(raw) > limit or any(ord(c) < 32 for c in raw)
            or not optional and not raw.strip()):
        raise ValueError(f"{label} must be one line of at most {limit} characters.")
    return raw.strip()


def token(value, pattern, label):
    if not isinstance(value, str) or not pattern.fullmatch(value):
        raise ValueError(f"{label} is not a valid key.")
    return value


@dataclass(frozen=True)
class CaseNotes:
    accession: str
    contact: str
    bench_date: str
    summary: str


def read_notes(raw):
    object_value(raw, ("accession", "contact", "bench_date", "summary"), "Repair cover")
    entered = text(raw["bench_date"], 10, "Bench date")
    try:
        actual = date.fromisoformat(entered)
    except ValueError as error:
        raise ValueError("Bench date must be a calendar date.") from error
    if actual.isoformat() != entered:
        raise ValueError("Bench date must use YYYY-MM-DD.")
    return CaseNotes(
        text(raw["accession"], 65, "Accession or case label"),
        text(raw["contact"], 75, "Conservator"),
        entered,
        text(raw["summary"], 230, "Repair cover note", optional=True),
    )


def material_from(raw):
    object_value(raw, ("key", "label", "role", "grain", "gauge_um", "long_mm", "cross_mm", "rating", "reversible"), "Material")
    if raw["role"] not in ("guard", "lining") or raw["grain"] not in ("length", "cross"):
        raise ValueError("Stock role or grain is unknown.")
    if raw["rating"] not in tuple(RESERVE_UM) or type(raw["reversible"]) is not bool:
        raise ValueError("Stock tension or reversible rating is unknown.")
    return Material(
        token(raw["key"], STOCK_ID, "Stock key"), text(raw["label"], 70, "Material label"),
        raw["role"], raw["grain"], integer(raw["gauge_um"], 1, 2500, "Material gauge"),
        integer(raw["long_mm"], 5, 2500, "Maximum length"),
        integer(raw["cross_mm"], 3, 1500, "Maximum width"), raw["rating"], raw["reversible"],
    )


def survey_from(raw):
    object_value(raw, ("name", "height", "saddle", "readings", "losses"), "Survey")
    height = integer(raw["height"], 20, 400, "Spine height")
    readings = []
    for row in list_value(raw["readings"], 150, "Clearance intervals"):
        object_value(row, ("start", "end", "before_um", "trial_um"), "Clearance interval")
        readings.append(Reading(
            integer(row["start"], 0, height - 1, "Interval start"),
            integer(row["end"], 1, height, "Interval end"),
            integer(row["before_um"], 0, 5000, "Before reading"),
            integer(row["trial_um"], 0, 5000, "Trial reading"),
        ))
    losses = []
    for row in list_value(raw["losses"], 130, "Losses"):
        object_value(row, ("key", "leaf", "start", "end", "depth"), "Loss")
        losses.append(Loss(
            token(row["key"], PART_ID, "Loss key"), text(row["leaf"], 60, "Leaf reference"),
            integer(row["start"], 0, height - 1, "Loss start"),
            integer(row["end"], 1, height, "Loss end"), integer(row["depth"], 1, 30, "Loss depth"),
        ))
    value = Survey(text(raw["name"], 92, "Survey name"), height, integer(raw["saddle"], 1, 60, "Saddle"),
                   tuple(readings), tuple(losses))
    value.validate()
    return value


def _catalog(raw):
    entries = list_value(raw, 150, "Stock")
    found = {}
    for row in entries:
        material = material_from(row)
        if material.key in found:
            raise ValueError("Duplicate material key: " + material.key)
        found[material.key] = material
    if not found:
        raise ValueError("A case must carry its stock characteristics.")
    return found


def _mapping(raw, candidate):
    if not isinstance(raw, dict) or set(raw) != {loss.key for loss in candidate.survey.losses}:
        raise ValueError("Guard selections must correspond to the recorded losses.")
    guards = {}
    for key, row in raw.items():
        object_value(row, ("stock", "lap"), "Guard")
        stock = token(row["stock"], STOCK_ID, "Guard stock")
        if stock not in candidate.catalog:
            raise ValueError(f"Guard {key} uses an unknown stock key.")
        guards[key] = GuardChoice(stock, integer(row["lap"], 0, 30, "Guard lap"))
    return guards


def _unpack(raw):
    object_value(raw, ("format", "version", "notes", "source", "working", "stock", "guards", "settings"), "Case")
    if raw["format"] != "bookmend-case" or type(raw["version"]) is not int or raw["version"] != 1:
        raise ValueError("This file is not a BookMend v1 case.")
    notes = read_notes(raw["notes"])
    source = survey_from(raw["source"])
    working = survey_from(raw["working"])
    if (source.height, source.saddle) != (working.height, working.saddle):
        raise ValueError("Original and working surveys must describe the same spine.")
    if [(row.start, row.end, row.before_um) for row in source.readings] != [
            (row.start, row.end, row.before_um) for row in working.readings]:
        raise ValueError("Working survey does not retain the original readings.")
    if [(item.key, item.leaf) for item in source.losses] != [(item.key, item.leaf) for item in working.losses]:
        raise ValueError("Original leaf references and loss identities must be retained.")
    job = Job(source, _catalog(raw["stock"]))
    job.survey = working
    job.guards = _mapping(raw["guards"], job)
    controls = object_value(raw["settings"], ("lining", "tension", "reversible"), "Case settings")
    if type(controls["reversible"]) is not bool:
        raise ValueError("Case reversible setting must be yes or no.")
    if controls["tension"] not in tuple(RESERVE_UM):
        raise ValueError("Case tension setting is unknown.")
    stock = token(controls["lining"], STOCK_ID, "Lining")
    job.configure(stock, controls["tension"], controls["reversible"])
    job.preview()
    return notes, job


def atomic_text(path: Path, value: str):
    temp = None
    try:
        with NamedTemporaryFile("w", encoding="utf-8", newline="", dir=path.parent, delete=False) as writer:
            temp = Path(writer.name)
            writer.write(value)
            writer.flush()
            os.fsync(writer.fileno())
        temp.replace(path)
    finally:
        if temp is not None:
            temp.unlink(missing_ok=True)


def read_payload(path: Path, limit: int = MAX_CASE_BYTES):
    with path.open("rb") as source:
        data = source.read(limit + 1)
    if len(data) > limit:
        raise ValueError("This local document exceeds the size limit.")
    try:
        return json.loads(data.decode("utf-8-sig"))
    except (UnicodeDecodeError, json.JSONDecodeError, RecursionError) as error:
        raise ValueError("This document is not valid UTF-8 JSON.") from error


def write_case(path: Path, notes: CaseNotes, job: Job):
    value = {
        "format": "bookmend-case", "version": 1, "notes": asdict(notes),
        "source": asdict(job.original), "working": asdict(job.survey),
        "stock": [asdict(item) for item in job.catalog.values()],
        "guards": {key: asdict(choice) for key, choice in job.guards.items()},
        "settings": {"lining": job.lining, "tension": job.tension, "reversible": job.reversible},
    }
    body = json.dumps(value, ensure_ascii=False, indent=2) + "\n"
    if len(body.encode("utf-8")) > MAX_CASE_BYTES:
        raise ValueError("This case exceeds the size limit.")
    _unpack(json.loads(body))
    atomic_text(path, body)


def open_case(path: Path):
    return _unpack(read_payload(path))
