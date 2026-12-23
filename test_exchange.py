"""Optional tests. The source tree is used only when explicitly selected for tests."""

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

from drink_lab import intake
from drink_lab.__main__ import DEMO
from drink_lab.report import compare, preview
from drink_lab.store import history, load, save


@unittest.skipUnless(os.environ.get("DIG_DRINK_TEST_SOURCE"), "Set DIG_DRINK_TEST_SOURCE to a trusted dig_drink checkout")
class Exchange(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        root = Path(os.environ["DIG_DRINK_TEST_SOURCE"]).resolve()
        if not (root / "lab_data.py").is_file():
            raise RuntimeError("The selected dig_drink checkout has no lab_data.py")
        sys.path.insert(0, str(root))
        cls.addClassCleanup(sys.path.remove, str(root))

    def test_contract(self):
        import lab_data
        import product_data
        self.assertEqual(set(lab_data._CSV_COLUMNS), set(intake.COLUMNS))
        for key, labels in lab_data._VALUES.items():
            self.assertEqual(set(labels), set(intake.LABELS[key]), key)
        for key, labels in product_data._VOCAB.items():
            self.assertEqual(set(labels.values()), intake.FACT_TERMS[key], key)
        self.assertEqual(product_data._BOUNDS, intake.BOUNDS)
        self.assertEqual(set(product_data._SOURCES), intake.FACT_SOURCE)

    def test_demo_files(self):
        from catalog import load_catalog
        from demo import demo_notebook
        from discovery import PrivateTastingStore
        from lab_data import save_samples
        with demo_notebook() as book:
            rows = PrivateTastingStore(book).lab_previews(load_catalog())
            selected = [p.sample for p in rows if p.label.drink == "가상 물결 에일"]
            for csv in (False, True):
                path = save_samples(book.path.parent / "lab", selected, demo=True, as_csv=csv)
                data = intake.read_export(path)
                self.assertTrue(data.demo)
                self.assertIn("18초 → 9초", compare(data, 1, 2))
                if csv:
                    self.assertEqual(data.samples[0].facts["abv_pct"]["value"], 5.4)
                    self.assertEqual(data.samples[1].facts["abv_pct"]["status"], "추정")
                    self.assertIsNone(data.samples[1].facts["abv_pct"]["value"])
                else:
                    self.assertEqual(data, intake.read_export(DEMO))
            all_rows = [p.sample for p in rows]
            path = save_samples(book.path.parent / "lab", all_rows, demo=True, as_csv=True)
            imported = intake.read_export(path)
            self.assertEqual(len(all_rows), len(imported.samples))
            self.assertEqual(sum(not r.observations for r in all_rows),
                             sum(not s.observations for s in imported.samples))

    def test_catalog_and_editions(self):
        from catalog import load_catalog
        from discovery import PrivateTastingStore
        from lab_data import save_samples
        from notebook import Notebook, Note
        with tempfile.TemporaryDirectory() as folder:
            home = Path(folder)
            book = Notebook(home / "synthetic.db")
            catalog = load_catalog()
            for product in catalog:
                link, _ = book.save_interest(product)
                for edition in ["", *(r.label for r in product.releases)]:
                    book.save(Note("2025-10", product.korean_name, "향: 바닐라", edition), interest_id=link)
            items = [p.sample for p in PrivateTastingStore(book).lab_previews(catalog)]
            before = book.path.read_bytes()
            path = save_samples(home / "export", items, as_csv=True)
            imported = intake.read_export(path)
            self.assertGreater(len(imported.samples), len(catalog))
            self.assertEqual(len(items), len(imported.samples))
            self.assertIn("캐스케이드 홉", preview(imported))
            self.assertTrue(all(s.facts["country"]["value"] for s in imported.samples))
            db = home / "lab.db"
            save(imported, db)
            self.assertEqual(imported, load(1, db))
            self.assertEqual(before, book.path.read_bytes())


@unittest.skipUnless(os.environ.get("DIG_DRINK_TEST_TK") == "1", "Set DIG_DRINK_TEST_TK=1 to test Tk")
class ViewerTest(unittest.TestCase):
    def test_open_compare_reopen_and_clear(self):
        import tkinter as tk
        from drink_lab.viewer import Viewer
        root = tk.Tk()
        root.withdraw()
        self.addCleanup(root.destroy)
        with tempfile.TemporaryDirectory() as folder:
            db = Path(folder) / "local.db"
            view = Viewer(root, DEMO, db)
            view.open_file(DEMO)
            root.update_idletasks()
            self.assertIn("18초 → 9초", view.text.get("1.0", "end"))
            self.assertTrue(view.save_button.instate(["disabled"]))
            self.assertFalse(db.exists())
            path = Path(folder) / "synthetic.json"
            fixture = json.loads(DEMO.read_text(encoding="utf-8"))
            fixture["demo"] = False
            path.write_text(json.dumps(fixture), encoding="utf-8")
            view.open_file(path)
            view.save_button.invoke()
            self.assertEqual(len(history(db)), 1)
            view.history.current(0)
            view.reopen()
            self.assertEqual(view.data, load(1, db))
            view.selectors[0].current(1)
            view.selectors[1].current(0)
            view.render()
            self.assertIn("9초 → 18초", view.text.get("1.0", "end"))
            path.write_bytes(b"{}")
            view.open_file(path)
            self.assertIsNone(view.data)
            self.assertTrue(view.save_button.instate(["disabled"]))
            self.assertEqual(view.text.get("1.0", "end-1c"), "")
