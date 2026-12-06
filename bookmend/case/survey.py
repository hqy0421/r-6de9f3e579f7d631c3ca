"""Survey and workshop material vocabulary used by the repair bench."""

import json
from dataclasses import dataclass
from pathlib import Path


RESERVE_UM = {"easy": 100, "normal": 200, "firm": 250}
SAMPLES = Path(__file__).resolve().parents[2] / "samples"


@dataclass(frozen=True)
class Loss:
    key: str
    leaf: str
    start: int
    end: int
    depth: int

    def validate(self, height: int) -> None:
        if not 0 <= self.start < self.end <= height:
            raise ValueError("Loss must have positive length within the spine.")
        if not 1 <= self.depth <= 30:
            raise ValueError("Missing depth must be 1–30 mm.")


@dataclass(frozen=True)
class Reading:
    start: int
    end: int
    before_um: int
    trial_um: int

    def validate(self) -> None:
        if not all(0 <= gap <= 5000 for gap in (self.before_um, self.trial_um)):
            raise ValueError("Clearance readings must be 0–5000 µm.")


@dataclass(frozen=True)
class Material:
    key: str
    label: str
    role: str
    grain: str
    gauge_um: int
    long_mm: int
    cross_mm: int
    rating: str
    reversible: bool


@dataclass(frozen=True)
class Survey:
    name: str
    height: int
    saddle: int
    readings: tuple[Reading, ...]
    losses: tuple[Loss, ...]

    def validate(self) -> None:
        if not 20 <= self.height <= 400 or not 1 <= self.saddle <= 60:
            raise ValueError("Spine or saddle size is outside the bench range.")
        cursor = 0
        for reading in self.readings:
            reading.validate()
            if reading.start != cursor or not cursor < reading.end <= self.height:
                raise ValueError("Readings must partition the spine from head to tail.")
            cursor = reading.end
        if cursor != self.height:
            raise ValueError("Readings must cover the entire spine.")
        if len({loss.key for loss in self.losses}) != len(self.losses):
            raise ValueError("Loss keys must be unique.")
        for loss in self.losses:
            loss.validate(self.height)


def _read(name: str) -> object:
    return json.loads((SAMPLES / name).read_text(encoding="utf-8"))


def load_bench() -> tuple[dict[str, Material], tuple[Survey, ...]]:
    catalog = {row["key"]: Material(**row) for row in _read("materials.json")}
    surveys = []
    for row in _read("surveys.json"):
        survey = Survey(
            name=row["name"],
            height=row["height"],
            saddle=row["saddle"],
            readings=tuple(Reading(**reading) for reading in row["readings"]),
            losses=tuple(Loss(**loss) for loss in row["losses"]),
        )
        survey.validate()
        surveys.append(survey)
    return catalog, tuple(surveys)
