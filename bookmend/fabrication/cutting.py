"""Draft guard and lining blanks and validate each against its material."""

from dataclasses import dataclass

from bookmend.casework import RESERVE_UM, Loss, Material, Survey


@dataclass(frozen=True)
class Part:
    key: str
    role: str
    start: int
    end: int
    width: int
    material: Material
    problems: tuple[str, ...]

    @property
    def length(self) -> int:
        return self.end - self.start


def _blank(key, role, start, end, width, material, tension, reversible, problems=()):
    issues = list(problems)
    if material.role != role:
        issues.append("Stock is rated for a different kind of blank.")
    if material.grain != "length":
        issues.append("Stock grain must run along the spine.")
    if RESERVE_UM[material.rating] < RESERVE_UM[tension]:
        issues.append("Stock rating is below the selected tension.")
    if reversible and not material.reversible:
        issues.append("Stock cannot be released by the bench's reversible method.")
    if end - start > material.long_mm or width > material.cross_mm:
        issues.append("Blank exceeds the available stock dimensions.")
    return Part(key, role, start, end, width, material, tuple(issues))


def cut_guard(
    survey: Survey, loss: Loss, material: Material, lap: int, tension: str, reversible: bool,
) -> Part:
    start, end = loss.start - lap, loss.end + lap
    problems = []
    if lap < 3:
        problems.append("Guard needs at least 3 mm of lap.")
    if start < 0 or end > survey.height:
        problems.append("Full end laps do not fit between head and tail.")
    return _blank(
        loss.key, "guard", start, end, loss.depth + lap,
        material, tension, reversible, problems,
    )


def cut_lining(survey: Survey, material: Material, tension: str, reversible: bool) -> Part:
    return _blank(
        "lining", "lining", 0, survey.height, survey.saddle, material, tension, reversible,
    )
