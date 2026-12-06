"""Same-batch remnant stacks that bracket a surveyed clearance critical value.

The bench surveys a spine as ordered intervals (segments).  A segment whose
untouched clearance sits on a decision boundary is checked with two temporary
test blocks built by stacking leftover paper slips from one batch:

* the **thin** block stacks to strictly less than the critical clearance and
  should still enter the gap;
* the **thick** block stacks to strictly more than the critical clearance and
  should stop.

A slip only counts when its own length reaches the contact length required by
the selected segment.  A slip with the right gauge but too short to reach the
segment is recorded as excluded and never participates in a group.

The planner returns the tightest bracket achievable from the finite remnant
pool (closest sum on each side), with deterministic tie-breaking.  When one
side has no feasible stack the corresponding group is ``None`` and the plan
names the missing side instead of fabricating a group.
"""

from dataclasses import dataclass, field
import json
from pathlib import Path

from bookmend.case.documents import integer, text
from bookmend.case.survey import SAMPLES


THIN = "thin"
THICK = "thick"
SIDES = (THIN, THICK)

SIDE_TITLE = {
    THIN: "Thin block (under the critical clearance)",
    THICK: "Thick block (over the critical clearance)",
}
SIDE_TAG = {
    THIN: "偏薄",
    THICK: "偏厚",
}
MISSING_NOTE = {
    THIN: "缺偏薄档 · no usable thin (under-critical) group",
    THICK: "缺偏厚档 · no usable thick (over-critical) group",
}


@dataclass(frozen=True)
class Remnant:
    """One physical leftover paper slip from a workshop batch."""

    id: str
    gauge_um: int
    length_mm: int
    batch: str = ""
    stock: str = ""
    label: str = ""
    width_mm: int = 0

    @property
    def title(self) -> str:
        return self.label or self.stock or self.id


@dataclass(frozen=True)
class SegmentTarget:
    """The selected spine segment and the critical clearance it must bracket."""

    number: int
    start: int
    end: int
    critical_um: int
    survey: str = ""
    code: str = ""

    def __post_init__(self):
        if not self.code:
            object.__setattr__(self, "code", f"S{self.number:02d}")

    @property
    def length_mm(self) -> int:
        return self.end - self.start

    @property
    def segment_label(self) -> str:
        return f"{self.code} · {self.start}–{self.end} mm"


@dataclass(frozen=True)
class ExcludedPiece:
    remnant: Remnant
    reason: str


@dataclass(frozen=True)
class BlockGroup:
    """One stacking group on one side of the critical value."""

    side: str
    pieces: tuple[Remnant, ...]
    total_um: int
    required_mm: int
    critical_um: int
    length_mm: int = 0

    def __post_init__(self):
        if not self.length_mm:
            object.__setattr__(
                self, "length_mm", min((piece.length_mm for piece in self.pieces), default=0)
            )

    @property
    def ids(self) -> tuple[str, ...]:
        return tuple(piece.id for piece in self.pieces)

    @property
    def delta_um(self) -> int:
        return self.total_um - self.critical_um

    @property
    def adequate_length(self) -> bool:
        return self.length_mm >= self.required_mm and bool(self.pieces)

    @property
    def side_tag(self) -> str:
        return SIDE_TAG.get(self.side, self.side)


@dataclass(frozen=True)
class BlockPlan:
    """The two (possibly one-sided) bracketing groups for one segment."""

    target: SegmentTarget
    required_mm: int
    eligible: tuple[Remnant, ...]
    excluded: tuple[ExcludedPiece, ...]
    thin: BlockGroup | None
    thick: BlockGroup | None
    batch: str | None = None
    exact: tuple[BlockGroup, ...] = field(default_factory=tuple)

    @property
    def complete(self) -> bool:
        return self.thin is not None and self.thick is not None

    @property
    def missing_sides(self) -> tuple[str, ...]:
        return tuple(side for side in SIDES if self.group(side) is None)

    def group(self, side: str) -> BlockGroup | None:
        if side == THIN:
            return self.thin
        if side == THICK:
            return self.thick
        raise ValueError(f"Unknown block side: {side!r}")

    def missing_note(self, side: str) -> str:
        return MISSING_NOTE[side]


def target_from_reading(survey, index: int) -> SegmentTarget:
    """Build a segment target from a survey reading by its 0-based ordinal."""
    if not 0 <= index < len(survey.readings):
        raise ValueError("Choose a segment that exists in the current survey.")
    reading = survey.readings[index]
    return SegmentTarget(
        number=index + 1,
        start=reading.start,
        end=reading.end,
        critical_um=reading.before_um,
        survey=getattr(survey, "name", ""),
    )


def target_at_position(survey, mm: float) -> SegmentTarget:
    """Resolve the segment containing a head-to-tail position in millimetres."""
    for index, reading in enumerate(survey.readings):
        if reading.start <= mm < reading.end:
            return target_from_reading(survey, index)
    raise ValueError("The position is outside the surveyed spine intervals.")


def _as_target(target) -> SegmentTarget:
    if isinstance(target, SegmentTarget):
        return target
    # Duck-typed Reading: the untouched before-repair clearance is the critical value.
    if hasattr(target, "before_um") and hasattr(target, "start") and hasattr(target, "end"):
        number = getattr(target, "number", 0) or 0
        return SegmentTarget(
            number=number,
            start=target.start,
            end=target.end,
            critical_um=target.before_um,
            survey=getattr(target, "survey", ""),
        )
    raise ValueError("A segment target or survey reading is required.")


def remnant_from(raw: dict) -> Remnant:
    """Validate one remnant record (sample file or user-supplied JSON)."""
    if not isinstance(raw, dict):
        raise ValueError("Each remnant must be an object.")
    identifier = text(raw.get("id", ""), 40, "Remnant id")
    gauge = integer(raw.get("gauge_um"), 1, 10_000, "Remnant gauge")
    length = integer(raw.get("length_mm"), 5, 2500, "Remnant length")
    width_raw = raw.get("width_mm", 0)
    width = integer(width_raw if width_raw is not None else 0, 0, 1500, "Remnant width")
    batch = text(raw.get("batch", ""), 60, "Remnant batch", optional=True)
    stock = text(raw.get("stock", ""), 40, "Remnant stock key", optional=True)
    label = text(raw.get("label", ""), 120, "Remnant label", optional=True)
    return Remnant(identifier, gauge, length, batch, stock, label, width)


def load_remnants(path: str | Path | None = None) -> tuple[Remnant, ...]:
    """Load the same-batch remnant pool.

    Defaults to the shipped ``samples/remnants.json``.  A missing default file
    yields an empty pool so callers (and tests) can supply their own records.
    """
    source = Path(path) if path is not None else SAMPLES / "remnants.json"
    if not source.exists():
        if path is None:
            return ()
        raise FileNotFoundError(f"Remnant file not found: {source}")
    raw = json.loads(source.read_text(encoding="utf-8"))
    if isinstance(raw, dict) and "remnants" in raw:
        rows = raw["remnants"]
    else:
        rows = raw
    if not isinstance(rows, list) or len(rows) > 200:
        raise ValueError("Remnant pool must be a list of at most 200 slips.")
    remnants = tuple(remnant_from(row) for row in rows)
    if len({item.id for item in remnants}) != len(remnants):
        raise ValueError("Remnant ids must be unique.")
    return remnants


def _rank(ids: tuple[str, ...]) -> tuple[int, tuple[str, ...]]:
    return (len(ids), tuple(sorted(ids)))


def _reachable_sums(remnants: tuple[Remnant, ...]) -> dict[int, tuple[str, ...]]:
    """Subset-sum reachability with one deterministic representative per sum.

    The stored id tuple is the best-ranked subset (fewest pieces, then
    lexicographically smallest id set) reaching that exact thickness.  Sum
    reachability itself is exact, so the closest bracket on each side is always
    found.
    """
    dp: dict[int, tuple[str, ...]] = {0: ()}
    for remnant in remnants:
        for total, ids in tuple(dp.items()):
            candidate = ids + (remnant.id,)
            new_total = total + remnant.gauge_um
            current = dp.get(new_total)
            if current is None or _rank(candidate) < _rank(current):
                dp[new_total] = candidate
    return dp


def _resolve(ids: tuple[str, ...], by_id: dict[str, Remnant], side: str,
             target: SegmentTarget, required: int) -> BlockGroup:
    pieces = tuple(sorted((by_id[identifier] for identifier in ids),
                          key=lambda item: (item.gauge_um, item.length_mm, item.id)))
    total = sum(piece.gauge_um for piece in pieces)
    return BlockGroup(side, pieces, total, required, target.critical_um)


def _best_group(remnants, dp, by_id, target, required, side) -> BlockGroup | None:
    critical = target.critical_um
    if side == THIN:
        candidates = (sum_value for sum_value in dp if 0 < sum_value < critical)
        best_sum = max(candidates, default=None)
    else:
        candidates = (sum_value for sum_value in dp if sum_value > critical)
        best_sum = min(candidates, default=None)
    if best_sum is None:
        return None
    return _resolve(dp[best_sum], by_id, side, target, required)


def plan_blocks(target, remnants, required_length_mm: int | None = None,
                batch: str | None = None) -> BlockPlan:
    """Find the tightest thin/thick groups that bracket ``target``.

    Parameters
    ----------
    target:
        A :class:`SegmentTarget` or a survey ``Reading`` (uses ``before_um``).
    remnants:
        The candidate leftover slips (the same-batch pool).
    required_length_mm:
        Minimum slip/block contact length.  Defaults to the segment span
        (``end - start``), i.e. every counted slip must reach across the
        selected segment.
    batch:
        Optional batch id filter; ``None`` uses every supplied remnant.
    """
    segment = _as_target(target)
    required = segment.length_mm if required_length_mm is None else integer(
        required_length_mm, 1, 4000, "Required contact length"
    )
    if not 0 <= segment.start < segment.end <= 4000 or segment.length_mm <= 0:
        raise ValueError("The selected segment must have a positive length.")
    integer(segment.critical_um, 0, 10_000, "Critical clearance")

    pool = tuple(
        item for item in remnants
        if batch is None or not item.batch or item.batch == batch
    )
    if len(pool) > 200:
        raise ValueError("A bracket plan uses at most 200 remnant slips.")

    eligible: list[Remnant] = []
    excluded: list[ExcludedPiece] = []
    for remnant in pool:
        if remnant.length_mm < required:
            excluded.append(ExcludedPiece(
                remnant,
                f"{remnant.id} is {remnant.length_mm} mm long but the segment needs "
                f"{required} mm of contact; its {remnant.gauge_um} µm gauge cannot reach.",
            ))
        else:
            eligible.append(remnant)

    eligible_tuple = tuple(eligible)
    by_id = {item.id: item for item in eligible_tuple}
    dp = _reachable_sums(eligible_tuple)

    thin = _best_group(eligible_tuple, dp, by_id, segment, required, THIN)
    thick = _best_group(eligible_tuple, dp, by_id, segment, required, THICK)

    exact_groups: list[BlockGroup] = []
    if segment.critical_um in dp and segment.critical_um > 0:
        exact_groups.append(_resolve(dp[segment.critical_um], by_id, THIN, segment, required))

    return BlockPlan(
        target=segment,
        required_mm=required,
        eligible=eligible_tuple,
        excluded=tuple(excluded),
        thin=thin,
        thick=thick,
        batch=batch,
        exact=tuple(exact_groups),
    )


# Readable aliases for callers that name the workflow "test blocks" or "brackets".
RemnantPiece = Remnant
Offcut = Remnant
Scrap = Remnant
GapSegment = SegmentTarget
ClearanceSegment = SegmentTarget
TestBlock = BlockGroup
BlockStack = BlockGroup
StackGroup = BlockGroup
PatternPlan = BlockPlan
BracketPlan = BlockPlan
RemnantPlan = BlockPlan
RejectedPiece = ExcludedPiece

plan_test_blocks = plan_blocks
plan_remnant_blocks = plan_blocks
bracket_segment = plan_blocks
find_bracket_groups = plan_blocks
