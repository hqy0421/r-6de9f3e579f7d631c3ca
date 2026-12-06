from dataclasses import asdict
from pathlib import Path
import tkinter as tk
import unittest
from tempfile import TemporaryDirectory
from unittest.mock import patch
from xml.etree import ElementTree as ET

from bookmend.case.documents import CaseNotes, open_case, write_case
from bookmend.case.handoff import STEPS, ReturnBook, Signoff, amend_card, draft_card
from bookmend.case.intake import csv_text, intake
from bookmend.case.job import Job
from bookmend.case.materiallog import MaterialLog, check_totals
from bookmend.case.photos import PhotoBook
from bookmend.case.survey import load_bench
from bookmend.fabrication.folder import Folder, fold_layout
from bookmend.fabrication.measure import Tray, trial_tray
from bookmend.fabrication.stock import Stock, arrange_stock
from bookmend.fitting.gauges import GaugeLog, prepare_gauge
from bookmend.handoff.folder import folder_svg
from bookmend.handoff.tray import tray_report
from bookmend.workshop.desktop import BenchWindow
from bookmend.workshop.gauges import GaugePane
from bookmend.workshop.packing import StockPane
from bookmend.workshop.photos import PhotoPane


class WorkshopTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name)
        self.stock, self.surveys = load_bench()
        self.job = Job(self.surveys[0], self.stock)
        self.cover = CaseNotes("Archive 203", "Bench worker", "2026-12-04", "Practice case")

    def test_portable_case_preserves_original_and_recomputes_actual_trial(self):
        self.job.change_guard("G06", 70, 80, 9, "strong", 6)
        self.job.change_trial_reading(0, 180)
        target = self.path / "case.json"
        write_case(target, self.cover, self.job)
        cover, restored = open_case(target)
        self.assertEqual(cover, self.cover)
        self.assertEqual(restored.preview(), self.job.preview())
        self.assertEqual(restored.original, self.surveys[0])
        original = target.read_bytes()
        with self.assertRaises(ValueError):
            write_case(target, CaseNotes("", "", "2026-12-04", ""), self.job)
        self.assertEqual(target.read_bytes(), original)

    def test_intake_partitions_readings_and_retains_quoted_leaf(self):
        survey = self.surveys[0]
        data = csv_text(survey, "readings")
        losses = csv_text(survey, "losses").replace("G06,6r", 'G06,"6r, deckled"')
        new = intake(survey.name, survey.height, survey.saddle, data, losses)
        self.assertEqual(new.readings, survey.readings)
        self.assertEqual(len(new.losses), len(survey.losses))
        with self.assertRaises(ValueError):
            intake(survey.name, survey.height, survey.saddle, data.replace("0,", "1,", 1), losses)

    def test_inventory_historical_overdraw_does_not_write(self):
        journal = MaterialLog(self.path / "stock.json", self.stock)
        journal.add_lot({"id": "kozo-a", "stock": "kozo", "label": "Drawer stock", "supplier": "",
                         "shelf": "P2", "purchased": "2026-12-03", "length": 42, "width": 24,
                         "opening": 2, "note": ""})
        journal.record("kozo-a", "2026-12-04", 3, "Received more")
        before = journal.path.read_bytes()
        with self.assertRaises(ValueError):
            journal.record("kozo-a", "2026-12-03", -3, "More than available that day")
        self.assertEqual(journal.path.read_bytes(), before)
        _, lots, moves = journal.read()
        self.assertEqual(check_totals(lots, moves)["kozo-a"], 5)

    def test_stock_planning_is_directional_and_does_not_replace_materials(self):
        fit = self.job.preview()
        selections = [
            Stock(key, item.long_mm, item.cross_mm, 4)
            for key, item in self.stock.items() if key in {part.material.key for part in fit.parts}
        ]
        schedule = arrange_stock(fit, selections, 0, 1)
        self.assertTrue(schedule.fits)
        for sheet in schedule.sheets:
            for blank in sheet.parts:
                self.assertEqual(next(item.length for item in fit.parts if item.key == blank.key), blank.length)
                self.assertLessEqual(blank.x + blank.length, sheet.stock.length)
        self.assertEqual(self.job.preview(), fit)

    def test_folder_and_tray_use_physical_dimensions(self):
        folder = Folder.entered("BX-95", 150, 95, 12, 3, 330, 405, 14)
        pattern = fold_layout(folder)
        self.assertEqual(pattern.panel_length, 156)
        self.assertEqual(pattern.total_length, 186)
        self.assertTrue(pattern.fits)
        tree = ET.fromstring(folder_svg(pattern))
        self.assertEqual(len(tree.findall(".//{*}line[@data-fold]")), 6)
        tray = Tray.entered("Storage tray", 205, 70, 4, 2)
        offered = trial_tray(self.job.preview(), tray, None, True)
        self.assertTrue(offered[0].inverted)
        self.assertTrue(offered[0].fits)
        self.assertIn("Quarter turn", tray_report(tray, offered))

    def test_return_book_requires_all_signoffs_before_final_state(self):
        table = ReturnBook(self.path / "returns.json")
        base = table.add(draft_card({"title": "Bound volume", "accession": "Archive 203", "worker": "B.L.",
                                     "destination": "M9", "on": "2026-12-04", "comments": ""}))
        with self.assertRaises(ValueError):
            amend_card(base, {}, seal=True)
        current = base
        for key in STEPS:
            after = amend_card(current, {}, Signoff(key, True, "", "B.L."))
            current = table.revise(current, after)
        final = table.revise(current, amend_card(current, {}, seal=True))
        self.assertTrue(final.handed)
        with self.assertRaises(ValueError):
            table.revise(base, amend_card(base, {}, Signoff("source", True, "", "K.")))

    def test_native_stock_gauge_and_photo_dialogs(self):
        root = tk.Tk()
        self.addCleanup(root.destroy)
        with patch.dict("os.environ", {"BOOKMEND_INVENTORY": str(self.path / "native-inventory.json")}):
            body = BenchWindow(root)
        stock = StockPane(body, body.fit)
        stock.compute.invoke()
        root.update()
        self.assertTrue(stock.canvas.find_all())
        self.assertFalse(stock.export.instate(["disabled"]))
        photo_file = self.path / "spine.png"
        image = tk.PhotoImage(master=root, width=64, height=36)
        image.put("#315141", to=(0, 0, 64, 36))
        image.write(str(photo_file), format="png")
        photos = PhotoPane(body, PhotoBook(self.path / "photos.json"), self.cover)
        photos.caption.set("Physical stage reference")
        with patch("bookmend.workshop.photos.filedialog.askopenfilename", return_value=str(photo_file)):
            photos.pick_file.invoke()
        root.update()
        self.assertTrue(photos.canvas.find_all())
        self.assertEqual(photos.selected().dimensions, (64, 36))
        calibration = GaugePane(body, GaugeLog(self.path / "gauge.json"))
        calibration.operator.set("Bench worker")
        calibration.inspect.invoke()
        calibration.record.invoke()
        self.assertFalse(calibration.download.instate(["disabled"]))
        self.assertEqual(len(calibration.ledger.list()), 1)
        self.assertTrue(calibration.ledger.list()[0].accepted)
