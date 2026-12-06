from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from xml.etree import ElementTree as ET

from bookmend.casework import load_bench
from bookmend.job import Job
from bookmend.worksheet import make_sheet, write_sheet


NS = {"svg": "http://www.w3.org/2000/svg"}


class BenchTests(unittest.TestCase):
    def setUp(self):
        catalog, surveys = load_bench()
        self.job = Job(surveys[0], catalog)

    def band_at(self, mm):
        return next(band for band in self.job.preview().bands if band.start <= mm < band.end)

    def change_first_guard(self, stock="kozo", lap=5, start=45):
        self.job.change_guard("G06", start, 69, 3, stock, lap)

    def test_original_reading_and_two_layer_overlap_in_trial(self):
        band = self.band_at(70)
        self.assertEqual((band.start, band.end), (67, 74))
        self.assertEqual((band.before_slack, band.slack), (-40, 30))
        self.assertEqual(band.part_keys, ("lining", "G06", "G19"))
        self.assertEqual(self.band_at(74).part_keys, ("lining", "G19"))
        self.assertTrue(self.job.preview().ready)

    def test_legal_cut_can_fail_assembly_only_in_overlap(self):
        self.change_first_guard("strong")
        fit = self.job.preview()
        guard = next(part for part in fit.parts if part.key == "G06")
        self.assertEqual(guard.problems, ())
        self.assertEqual(self.band_at(70).slack, -270)
        self.assertEqual(self.band_at(60).slack, 150)
        self.assertFalse(fit.ready)

    def test_grain_and_reversibility_affect_coverage(self):
        for stock, description in (("cross", "grain"), ("fixed", "released")):
            with self.subTest(stock=stock):
                self.change_first_guard(stock)
                fit = self.job.preview()
                self.assertEqual(fit.uncovered, ("G06",))
                self.assertNotIn("G06", self.band_at(70).part_keys)
                guard = next(part for part in fit.parts if part.key == "G06")
                self.assertIn(description, " ".join(guard.problems))
        self.job.configure("tissue", "normal", False)
        self.assertTrue(self.job.preview().ready)

    def test_tension_and_reading_revisions_hold_before_measurement(self):
        self.job.configure("tissue", "firm", True)
        self.assertEqual(self.band_at(70).slack, -20)
        self.assertFalse(self.job.preview().ready)
        self.job.change_trial_reading(1, 670)
        self.assertEqual(self.band_at(70).slack, 0)
        self.assertEqual(self.band_at(70).before_um, 160)
        self.assertEqual(self.job.original.readings[1].trial_um, 650)
        self.assertTrue(self.job.preview().ready)

    def test_insufficient_end_lap_does_not_silently_clip(self):
        self.change_first_guard(start=2)
        fit = self.job.preview()
        self.assertEqual(fit.uncovered, ("G06",))
        self.assertIn("Full end laps", fit.parts[1].problems[0])
        self.assertEqual(fit.parts[1].start, -3)

    def test_invalid_survey_edit_keeps_previous_draft(self):
        before = self.job.preview()
        with self.assertRaises(ValueError):
            self.change_first_guard("strong", start=80)
        with self.assertRaises(ValueError):
            self.job.change_trial_reading(1, -5)
        self.assertEqual(self.job.preview(), before)

    def test_svg_cut_geometry_follows_applied_lap(self):
        tree = ET.fromstring(make_sheet(self.job))
        self.assertTrue(tree.attrib["width"].endswith("mm"))
        guard = tree.find("svg:g[@id='G06']/svg:rect", NS)
        self.assertEqual((guard.attrib["width"], guard.attrib["height"]), ("8", "34"))
        self.change_first_guard(lap=3)
        tree = ET.fromstring(make_sheet(self.job))
        guard = tree.find("svg:g[@id='G06']/svg:rect", NS)
        self.assertEqual((guard.attrib["width"], guard.attrib["height"]), ("6", "30"))
        self.assertIsNotNone(tree.find("svg:g[@id='G06']/svg:path", NS))

    def test_blocked_export_does_not_replace_previous_sheet(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "bench.svg"
            write_sheet(self.job, path)
            previous = path.read_bytes()
            self.change_first_guard("strong")
            with self.assertRaisesRegex(ValueError, "trial conflicts"):
                write_sheet(self.job, path)
            self.assertEqual(path.read_bytes(), previous)
            self.assertEqual(list(Path(directory).iterdir()), [path])
