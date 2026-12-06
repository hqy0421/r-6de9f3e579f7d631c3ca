"""Tests for same-batch remnant bracket planning and the segment pattern sheet."""

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from xml.etree import ElementTree as ET

from bookmend.case.survey import load_bench
from bookmend.fitting.blocks import (
    Remnant,
    SegmentTarget,
    load_remnants,
    plan_blocks,
    target_from_reading,
)
from bookmend.handoff.pattern import (
    make_job_pattern_svg,
    make_pattern_svg,
    pattern_report,
    write_pattern_svg,
)
from bookmend.job import Job


NS = {"s": "http://www.w3.org/2000/svg"}
SVG_NS = "{http://www.w3.org/2000/svg}"


def remnant(rid, gauge, length, batch="b1", **kwargs):
    return Remnant(id=rid, gauge_um=gauge, length_mm=length, batch=batch, **kwargs)


def segment(number=2, start=65, end=105, critical=160):
    return SegmentTarget(number=number, start=start, end=end, critical_um=critical)


def svg_texts(root):
    return " ".join(node.text or "" for node in root.iter(SVG_NS + "text"))


def svg_ids(root):
    return [node.get("id") for node in root.iter() if node.get("id")]


class BracketPlannerTests(unittest.TestCase):
    def test_shipped_pool_brackets_the_critical_s2_segment(self):
        catalog, surveys = load_bench()
        self.assertIn("kozo", catalog)
        remnants = load_remnants()
        self.assertEqual(len(remnants), 17)
        target = target_from_reading(surveys[0], 1)  # 65–105 mm, 160 µm
        self.assertEqual((target.start, target.end, target.critical_um), (65, 105, 160))

        plan = plan_blocks(target, remnants)
        self.assertTrue(plan.complete)
        self.assertEqual(plan.missing_sides, ())

        self.assertEqual(plan.thin.total_um, 155)
        self.assertEqual(plan.thin.delta_um, -5)
        self.assertEqual(set(plan.thin.ids), {"RM-05", "RM-09"})
        self.assertEqual(plan.thin.length_mm, 40)  # RM-09 is exactly the segment length
        self.assertTrue(plan.thin.adequate_length)

        self.assertEqual(plan.thick.total_um, 165)
        self.assertEqual(plan.thick.delta_um, +5)
        self.assertEqual(set(plan.thick.ids), {"RM-01", "RM-06"})
        self.assertEqual(plan.thick.length_mm, 45)
        self.assertTrue(plan.thick.adequate_length)

        excluded_ids = {item.remnant.id for item in plan.excluded}
        self.assertEqual(excluded_ids, {"RM-11", "RM-12", "RM-13", "RM-14"})
        # The two near-critical decoys are precisely the "right gauge, cannot reach" slips.
        for rid in ("RM-11", "RM-12"):
            item = next(row for row in plan.excluded if row.remnant.id == rid)
            self.assertIn("contact", item.reason)
            self.assertFalse(rid in plan.thin.ids or rid in plan.thick.ids)
        # An exact 160 stack exists but is not a bracketing side.
        self.assertTrue(plan.exact)
        self.assertEqual(plan.exact[0].total_um, 160)

    def test_length_boundary_is_inclusive(self):
        pool = [remnant("edge", 90, 40), remnant("other", 70, 50)]
        plan = plan_blocks(segment(critical=160), pool)
        self.assertEqual(plan.thin.total_um, 90)
        self.assertEqual(set(plan.thin.ids), {"edge"})
        self.assertEqual(plan.excluded, ())

    def test_right_gauge_but_too_short_is_never_counted(self):
        pool = [
            remnant("too-short-near-thin", 95, 20),   # would be the tight thin at 95
            remnant("long-a", 60, 40),
            remnant("long-b", 30, 40),
            remnant("too-short-near-thick", 105, 25),  # would be the tight thick at 105
            remnant("long-c", 120, 45),
        ]
        plan = plan_blocks(segment(critical=100), pool)
        self.assertEqual(plan.thin.total_um, 90)       # 60 + 30 from reachable slips
        self.assertEqual(set(plan.thin.ids), {"long-a", "long-b"})
        self.assertEqual(plan.thick.total_um, 120)
        self.assertEqual(plan.thick.ids, ("long-c",))
        excluded = {item.remnant.id for item in plan.excluded}
        self.assertEqual(excluded, {"too-short-near-thin", "too-short-near-thick"})

    def test_tightest_bracket_is_chosen(self):
        pool = [
            remnant("a100", 100, 40), remnant("a90", 90, 40),
            remnant("b110", 110, 40), remnant("b80", 80, 40),
            remnant("heavy", 400, 60),
        ]
        plan = plan_blocks(segment(critical=200), pool)
        # 110+80 = 190 and 100+90 = 190 tie; deterministic tie-break picks a100+a90.
        self.assertEqual(plan.thin.total_um, 190)
        self.assertEqual(set(plan.thin.ids), {"a100", "a90"})
        # Closest strictly-above sum is 110+90 = 200? No: 110+90=200 exact; 120? none.
        # Available >200: 100+110=210 (a100+b110), 90+110=200 exact, 100+?80=180,
        # 90+80=170, singles <=110 and heavy=400.
        self.assertEqual(plan.thick.total_um, 210)
        self.assertEqual(set(plan.thick.ids), {"a100", "b110"})

    def test_missing_thick_side_is_reported(self):
        pool = [remnant("thin-one", 120, 40), remnant("thin-two", 80, 40)]
        plan = plan_blocks(segment(critical=500), pool)
        self.assertIsNotNone(plan.thin)
        self.assertEqual(plan.thin.total_um, 200)
        self.assertIsNone(plan.thick)
        self.assertEqual(plan.missing_sides, ("thick",))
        self.assertIn("缺偏厚档", plan.missing_note("thick"))

    def test_missing_thin_side_when_critical_is_zero(self):
        plan = plan_blocks(segment(critical=0), [remnant("r", 120, 40)])
        self.assertIsNone(plan.thin)
        self.assertEqual(plan.thick.total_um, 120)
        self.assertEqual(plan.missing_sides, ("thin",))

    def test_empty_pool_marks_both_sides_missing(self):
        plan = plan_blocks(segment(), [])
        self.assertIsNone(plan.thin)
        self.assertIsNone(plan.thick)
        self.assertEqual(plan.missing_sides, ("thin", "thick"))
        self.assertFalse(plan.complete)

    def test_batch_filter_restricts_the_same_batch_pool(self):
        pool = [
            remnant("b1-thin", 90, 40, batch="batch-one"),
            remnant("b1-thick", 210, 40, batch="batch-one"),
            remnant("b2-only", 5, 40, batch="batch-two"),
        ]
        plan = plan_blocks(segment(critical=160), pool, batch="batch-one")
        self.assertEqual(plan.thin.ids, ("b1-thin",))
        self.assertEqual(plan.thick.ids, ("b1-thick",))
        self.assertTrue(all(piece.batch == "batch-one" for group in (plan.thin, plan.thick)
                            for piece in group.pieces))

    def test_planner_accepts_a_survey_reading_directly(self):
        catalog, surveys = load_bench()
        reading = surveys[0].readings[1]  # Estuary ledger, 65–105 mm, 160 µm
        plan = plan_blocks(reading, load_remnants())
        self.assertEqual(plan.target.critical_um, 160)
        self.assertEqual(plan.target.length_mm, 40)

    def test_rejects_bad_contact_length(self):
        with self.assertRaises(ValueError):
            plan_blocks(segment(), [remnant("r", 100, 40)], required_length_mm=0)


class PatternDocumentTests(unittest.TestCase):
    def setUp(self):
        catalog, self.surveys = load_bench()
        self.remnants = load_remnants()
        self.plan = plan_blocks(target_from_reading(self.surveys[0], 1), self.remnants)
        self.partial = plan_blocks(target_from_reading(self.surveys[0], 2), self.remnants)

    def test_svg_is_valid_and_carries_segment_number_and_groups(self):
        root = ET.fromstring(make_pattern_svg(self.plan))
        self.assertEqual(root.attrib["data-segment"], "S02")
        self.assertEqual(root.attrib["data-segment-number"], "2")
        self.assertEqual(root.attrib["data-critical-um"], "160")
        ids = svg_ids(root)
        for identifier in ("segment-heading", "clamp-critical", "clamp-thin", "clamp-thick",
                          "thin-block", "thick-block", "excluded-pieces", "scale-line",
                          "piece-RM-05", "piece-RM-09", "piece-RM-01", "piece-RM-06"):
            self.assertIn(identifier, ids)
        texts = svg_texts(root)
        for token in ("排查纸样", "段号 S02", "65–105 mm", "160 µm", "155 µm",
                      "165 µm", "RM-11", "20 mm"):
            self.assertIn(token, texts)
        # Strip outlines are at 1:1 millimetre scale.
        for pid, length in (("piece-RM-09", "40"), ("piece-RM-05", "41"),
                            ("piece-RM-06", "45"), ("piece-RM-01", "46")):
            group = next(node for node in root.iter() if node.get("id") == pid)
            rect = group.find(SVG_NS + "rect")
            self.assertEqual(rect.attrib["width"], length)

    def test_svg_marks_the_missing_side(self):
        root = ET.fromstring(make_pattern_svg(self.partial))
        self.assertIn("missing-thick", svg_ids(root))
        self.assertIn("缺偏厚档", svg_texts(root))
        self.assertIsNotNone(root.find(".//s:g[@id='thin-block']", NS))

    def test_write_pattern_svg_works_without_any_job_and_is_atomic(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "segment-S02-pattern.svg"
            write_pattern_svg(self.plan, path)
            self.assertTrue(path.exists())
            ET.parse(path)  # well-formed
            self.assertEqual(path.read_text(encoding="utf-8"), make_pattern_svg(self.plan))
            # Replacing an existing pattern leaves no temp files behind.
            write_pattern_svg(self.plan, path)
            self.assertEqual(list(Path(directory).iterdir()), [path])

    def test_html_report_lists_groups_exclusions_and_missing_banner(self):
        html = pattern_report(self.plan)
        for token in ("S02", "160 µm", "RM-05", "RM-09", "RM-01", "RM-06", "RM-11",
                      "排查纸样", "Contact length"):
            self.assertIn(token, html)
        partial_html = pattern_report(self.partial)
        self.assertIn("缺偏厚档", partial_html)
        self.assertIn("kept", partial_html.lower())

    def test_job_pattern_is_available_while_formal_trial_is_blocked(self):
        job = Job(self.surveys[0], load_bench()[0])
        job.change_guard("G06", 45, 69, 3, "strong", 5)
        self.assertFalse(job.preview().ready)  # formal cutting export is locked
        svg = make_job_pattern_svg(job, 1, self.remnants)
        root = ET.fromstring(svg)
        self.assertEqual(root.attrib["data-critical-um"], "160")
        self.assertIn("thin-block", svg_ids(root))
        self.assertIn("thick-block", svg_ids(root))
        # The blocked formal sheet still refuses export; the pattern does not.
        from bookmend.worksheet import make_sheet
        with self.assertRaisesRegex(ValueError, "trial conflicts"):
            make_sheet(job)


if __name__ == "__main__":
    unittest.main()
