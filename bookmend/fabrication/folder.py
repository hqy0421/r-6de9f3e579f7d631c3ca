"""Physical one-piece box insert and score-line geometry for storage handoff."""

from dataclasses import dataclass

from bookmend.case.documents import integer, text


@dataclass(frozen=True)
class Folder:
    name: str
    book_length: int
    book_width: int
    book_depth: int
    clearance: int
    sheet_length: int
    sheet_width: int
    tuck: int

    @classmethod
    def entered(cls, name, length, width, depth, clearance, sheet_length, sheet_width, tuck):
        return cls(
            text(name, 67, "Folder label"),
            integer(length, 20, 410, "Object length"), integer(width, 20, 380, "Object width"),
            integer(depth, 2, 95, "Object depth"), integer(clearance, 0, 16, "Extra handling clearance"),
            integer(sheet_length, 80, 1500, "Stock length"), integer(sheet_width, 80, 1500, "Stock width"),
            integer(tuck, 6, 55, "Tuck"),
        )


@dataclass(frozen=True)
class Score:
    x1: int
    y1: int
    x2: int
    y2: int
    description: str


@dataclass(frozen=True)
class Pattern:
    spec: Folder
    outline: tuple[tuple[int, int], ...]
    guides: tuple[Score, ...]
    panel_length: int
    panel_width: int
    total_length: int
    total_width: int

    @property
    def fits(self):
        return self.total_length <= self.spec.sheet_length and self.total_width <= self.spec.sheet_width


def fold_layout(spec):
    length = spec.book_length + 2 * spec.clearance
    width = spec.book_width + 2 * spec.clearance
    depth = spec.book_depth + spec.clearance
    # Central base, lid above, tuck beyond the lid; margins form independent side flaps.
    base_x = depth
    top = spec.tuck + width + depth
    floor = top + width
    after = base_x + length
    total_x = after + depth
    total_y = floor + depth
    outline = (
        (base_x, 0), (after, 0), (after, top), (total_x, top), (total_x, floor),
        (after, floor), (after, total_y), (base_x, total_y), (base_x, floor),
        (0, floor), (0, top), (base_x, top),
    )
    guides = (
        Score(base_x, spec.tuck, after, spec.tuck, "Tuck fold"),
        Score(base_x, spec.tuck + width, after, spec.tuck + width, "Lid hinge"),
        Score(base_x, top, after, top, "Base hinge"),
        Score(base_x, floor, after, floor, "End flap"),
        Score(base_x, top, base_x, floor, "Left flap"),
        Score(after, top, after, floor, "Right flap"),
    )
    return Pattern(spec, outline, guides, length, width, total_x, total_y)


def clearance_notes(pattern):
    messages = []
    too_long = pattern.total_length - pattern.spec.sheet_length
    too_wide = pattern.total_width - pattern.spec.sheet_width
    if too_long > 0:
        messages.append(f"Stock needs {too_long} mm more along its length.")
    if too_wide > 0:
        messages.append(f"Stock needs {too_wide} mm more across its width.")
    return tuple(messages)
