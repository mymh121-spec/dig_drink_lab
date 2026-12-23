"""Synthetic data only. No notebooks or equipment required."""

import io
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from copy import deepcopy
from pathlib import Path

from drink_lab import harmony, store, trigeminal as tri
from drink_lab.__main__ import DEMO, main
from drink_lab.intake import InvalidExport, parse
from drink_lab.report import compare, preview
from test_intake import observation, product, table


def stimulus(term="매운맛", **fields):
    return observation(**{"term": term, "stage": "질감", "intensity_5": "3", **fields})


def assess(*rows):
    return tri.assess(parse(table(*rows)).samples[0])


class IrritationModel(unittest.TestCase):
    def test_aroma_strong_abv_and_heat_do_not_establish_cause(self):
        fields = dict(abv_pct=48, abv_pct_source="메모", abv_pct_status="자동 추출")
        aroma = observation(term="후추", stage="향", **fields)
        self.assertEqual(assess(aroma).label, "자극 미기록")
        result = assess(aroma, stimulus(duration_seconds=90, **fields))
        self.assertEqual(result.label, "원인 미확인")
        self.assertEqual(result.descriptors, ("후추(향)",))
        self.assertFalse(result.spice or result.alcohol)

    def test_named_origin_and_zero_abv(self):
        for label, cause in [("알코올 자극", "알코올 후보"), ("향신료 자극", "향신료 후보")]:
            self.assertEqual(assess(stimulus(label)).label, cause)
        self.assertEqual(assess(stimulus(tri.SPICE), stimulus(tri.ALCOHOL)).label, "향신료·알코올 두 후보")
        result = assess(stimulus(tri.ALCOHOL, abv_pct="0", abv_pct_status="자동 추출", abv_pct_source="메모"))
        self.assertFalse(result.alcohol)
        self.assertIn("검토 필요", result.label)

    def test_spice_ingredient_needs_perceived_stimulus(self):
        fields = dict(ingredients="쌀 | 고추", ingredients_source="메모", ingredients_status="자동 추출")
        self.assertFalse(assess(observation(**fields)).spice)
        self.assertTrue(assess(stimulus("화끈거림", **fields)).spice)
        self.assertFalse(assess(stimulus(intensity_5="0", **fields)).spice)
        self.assertFalse(assess(stimulus(**fields),
                                stimulus(tri.SPICE, perceived="못 느꼈음", intensity_5="", **fields)).spice)
        self.assertFalse(assess(stimulus(ingredients="", ingredients_source="메모", ingredients_status="추정")).spice)

    def test_no_positive_inference_from_missing_reviewed_duplicate_or_wrong_stage(self):
        for fields in ({"perceived": "미평가"}, {"quality": "확인 필요"}, {"quality": "상충"},
                       {"perceived": "잘 모르겠음"}, {"perceived": "못 느꼈음", "intensity_5": ""},
                       {"stage": "향"}, {"stage": "맛"}, {"intensity_5": "0"}):
            self.assertFalse(assess(stimulus(tri.ALCOHOL, **fields)).alcohol, fields)
        self.assertFalse(assess(stimulus(tri.SPICE), stimulus(tri.SPICE)).spice)
        self.assertTrue(assess(stimulus("따끔거림"), stimulus("탄산감")).carbonation)
        data = parse(table(stimulus(stage="맛")))
        self.assertNotIn("매운맛", harmony.profile(data.samples[0])["맛"])

    def test_comparisons_require_known_comparable_batches(self):
        data = tri.example()
        self.assertEqual([tri.assess(s).label for s in data.samples],
                         ["자극 미기록", "향신료 후보", "알코올 후보", "향신료·알코올 두 후보", "원인 미확인"])
        self.assertIn("기재 향신료 차이 생강", compare(data, 5, 2))
        self.assertIn("도수 15% → 35%", compare(data, 5, 3))
        self.assertIn("비교 보류", compare(data, 5, 4))
        self.assertIn("공통 자극", compare(data, 1, 2))
        for key, value in (("batch_group", 5), ("batch_group", None), ("category", "진")):
            copy = deepcopy(data)
            setattr(copy.samples[1], key, value)
            self.assertIn("비교 보류", compare(copy, 5, 2))
        data.samples[1].facts["ingredients"]["status"] = "상충"
        self.assertIn("비교 보류", compare(data, 5, 2))
        self.assertIn("판정 보류", tri.describe(data, 2))

    def test_saved_analysis_recomputes_without_new_raw_fields(self):
        data = parse(table(stimulus("화끈거림", duration_seconds="9"), product()))
        self.assertIn("화끈거림 3/5 9초", preview(data))
        self.assertIn("삼차신경 감각", harmony.describe(data, {}, 1))
        with self.assertRaises(InvalidExport):
            tri.describe(data, 2)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "test.db"
            store.save(data, path)
            self.assertEqual(tri.describe(data, 1), tri.describe(store.load(1, path), 1))
            with self.assertRaises(InvalidExport):
                store.save(tri.example(), path)

    def test_cli_demo(self):
        with redirect_stdout(io.StringIO()) as output:
            self.assertEqual(main(["--trigeminal-demo", "--trigeminal", "4", "--compare", "5", "3"]), 0)
        self.assertIn("향신료·알코올 두 후보", output.getvalue())
        self.assertIn("매운맛 2 → 4", output.getvalue())

    @unittest.skipUnless(os.environ.get("DIG_DRINK_TEST_TK") == "1", "Hidden Tk test")
    def test_tk_demo_compare_and_error_cleanup(self):
        import tkinter as tk
        from drink_lab.viewer import Viewer
        root = tk.Tk()
        root.withdraw()
        self.addCleanup(root.destroy)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "missing"
            viewer = Viewer(root, DEMO, path)
            viewer.stimulus_demo()
            root.update_idletasks()
            self.assertEqual(viewer.tabs.select(), str(viewer.stimulus))
            self.assertTrue(viewer.save_button.instate(["disabled"]))
            first, second = viewer.stim_selectors
            first.set("5")
            second.set("2")
            viewer.render_stimulus()
            self.assertIn("기재 향신료 차이 생강", viewer.stim_text.get("1.0", "end"))
            viewer.open_file(path)
            self.assertNotIn("생강", viewer.stim_text.get("1.0", "end"))
            self.assertEqual((first.get(), second.get()), ("", ""))
            self.assertFalse(path.exists())
