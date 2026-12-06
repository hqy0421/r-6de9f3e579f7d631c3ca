"""Print-size equipment cards and physical rectangle checks, separate from fitting."""

from dataclasses import dataclass

from bookmend.case.documents import integer, text


@dataclass(frozen=True)
class Tray:
    title: str
    width: int
    length: int
    padding: int
    wipe_mm: int

    @classmethod
    def entered(cls, name, width, length, padding, wipe):
        return cls(
            text(name, 55, "Tray name"), integer(width, 15, 1000, "Usable tray width"),
            integer(length, 30, 1500, "Usable tray length"),
            integer(padding, 0, 70, "Free handling space"), integer(wipe, 0, 20, "Cleaning lane"),
        )


@dataclass(frozen=True)
class TrayUse:
    name: str
    area_width: int
    area_length: int
    object_width: int
    object_length: int
    length_margin: int
    width_margin: int
    inverted: bool

    @property
    def fits(self):
        return min(self.length_margin, self.width_margin) >= 0


def trial_tray(fit, tray, key=None, may_turn=False):
    if key:
        item = next((row for row in fit.parts if row.key == key), None)
        if item is None:
            raise ValueError("Choose a current guard or lining from this trial.")
        label, width, length = item.key, item.width, item.length
    else:
        label = fit.survey.name
        width, length = fit.survey.saddle, fit.survey.height
    area_width = tray.width - 2 * tray.padding
    area_length = tray.length - 2 * tray.padding - tray.wipe_mm
    if min(area_width, area_length) <= 0:
        raise ValueError("Leave usable space inside the tray after its reservations.")
    poses = [TrayUse(label, area_width, area_length, width, length,
                    area_length - length, area_width - width, False)]
    if may_turn:
        poses.append(TrayUse(label, area_width, area_length, length, width,
                            area_length - width, area_width - length, True))
    return sorted(poses, key=lambda row: (not row.fits, -min(row.length_margin, row.width_margin), row.inverted))


def tray_notes(rows):
    first, *remaining = rows
    if first.fits:
        return ("Turn the part by a quarter turn in the tray." if first.inverted
                else "The part fits along the length of the tray.")
    direction = []
    if first.length_margin < 0:
        direction.append(f"{-first.length_margin} mm short along the tray")
    if first.width_margin < 0:
        direction.append(f"{-first.width_margin} mm short across the tray")
    message = ", ".join(direction) + "."
    if remaining:
        message += " Neither placement fits."
    return message
