"""Synthetic profiles and temporary files only."""

import io
import os
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

from drink_lab import harmony as h, store
from drink_lab.__main__ import DEMO, main
from drink_lab.fusion import fit_pls
from drink_lab.fusion_demo import example
from drink_lab.intake import InvalidExport, parse, read_export
from test_intake import fixture, observation, pack, product, table


class SensorBlocks(unittest.TestCase):
    def test_paired_cross_term(self):
        x = [[-1, -1], [-1, 1], [1, -1], [1, 1]]
        y = [5, 1, 1, 5]
        additive = fit_pls(x, y, (1, 1))
        cross = fit_pls(x, y, (1, 1), (0, 1))
        for pair, score in zip(x, y):
            self.assertAlmostEqual(additive.predict(pair), 3)
            self.assertAlmostEqual(cross.predict(pair), score)

    def test_block_scaling_and_zero_variance(self):
        x = [[1, 3], [2, 1], [3, 4], [4, 2]]
        y = [3, 1, 5, 4]
        original = fit_pls(x, y, (1, 1))
        doubled = fit_pls([[a, a, 10*t+2] for a, t in x], y, (2, 1))
        for a, t in x:
            self.assertAlmostEqual(original.predict([a, t]), doubled.predict([a, a, 10*t+2]))
        constant = fit_pls([[1], [1]], [0, 4], (1,))
        self.assertEqual(constant.predict([1]), 2)

    def test_reject_incomplete_blocks(self):
        for x in ([[0, 1]], [[0], [1]], [[0, 1], [2, float("nan")]]):
            with self.assertRaises(ValueError):
                fit_pls(x, [1, 2], (1, 1))

    def test_comparison_uses_common_terms_and_separate_scores(self):
        export = read_export(DEMO)
        result = h.comparison(export, {1: {"harmony": 0}, 2: {"harmony": 4}}, 1, 2)
        self.assertIn("종합 거리 1.58점", result)
        self.assertIn("향·맛 조화 직접 평가  0 → 4 (+4점)", result)
        self.assertNotIn("전체 선호 직접 평가", result)
        export.samples[1].observations[-1]["quality"] = "상충"
        self.assertIn("종합 거리 보류", h.comparison(export, {}, 1, 2))

    def test_quality_missing_duplicate_zero_and_stage(self):
        for change in ({"quality": "확인 필요"}, {"perceived": "응답 혼재"},
                       {"intensity_5": ""}, {"stage": "맛"}):
            data = parse(table(observation(**change)))
            self.assertFalse(h.profile(data.samples[0])["향"])
            self.assertIn("조합 분석 보류", h.describe(data, {}, 1))
        data = parse(table(observation(), observation(), observation(stage="맛", intensity_5=0)))
        p = h.profile(data.samples[0])
        self.assertEqual(p["향"], {})
        self.assertEqual(p["맛"], {"감귤": 0})
        with self.assertRaises(InvalidExport):
            h.describe(data, {}, 1, "감귤", "감귤")

    def test_no_indirect_harmony(self):
        data = read_export(DEMO)
        result = h.describe(data, {1: dict(aroma=5, taste=5, overall=5)}, 1)
        self.assertIn("향·맛 조화 미평가", result)
        self.assertIn("감귤(향) · 개별 선호 4/5", result)
        self.assertIn("쓴맛(맛) · 지속 18초", result)
        self.assertNotIn("탐색용 예측", result)
        result = h.describe(data, {1: dict(aroma=4, taste=5, harmony=2)}, 1)
        self.assertIn("− 향·맛 개별 선호 평균  -2.5점", result)
        self.assertIn("전체 선호 미평가", result)
        self.assertIn("주종과 배치", result)


class Calibration(unittest.TestCase):
    def setUp(self):
        self.data, self.ratings = example()

    def run_pair(self, target="harmony"):
        return h.analyze(self.data, self.ratings, 1, "감귤", "쓴맛", target)

    def test_demo_estimates_only_supported_target(self):
        result = self.run_pair()
        self.assertEqual(len(result.batches), 16)
        self.assertLess(result.errors[2], min(result.errors[:2]))
        self.assertAlmostEqual(result.estimate, 4, delta=0.1)
        self.assertIsNone(self.run_pair("overall").estimate)
        text = h.describe(self.data, self.ratings, 1)
        self.assertIn("차이의 차이 -8점", text)
        self.assertIn("차이의 차이 +0점", text)
        self.assertIn("가상 자료", text)
        self.assertNotIn(1, self.ratings)

    def test_one_vote_per_batch_and_target_batch_excluded(self):
        original = self.run_pair()
        for i in range(20, 30):
            sample = deepcopy(self.data.samples[1])
            sample.sample = i
            self.data.samples.append(sample)
            self.ratings[i] = self.ratings[2].copy()
        self.assertEqual(original, self.run_pair())
        for s in self.data.samples[17:]:
            s.batch_group = 1
            self.ratings[s.sample]["harmony"] = 5
        self.assertEqual(original, self.run_pair())

    def test_no_cross_category_or_unverified_pairs(self):
        self.data.samples[1].category = "와인"
        self.data.samples[2].batch_group = None
        self.data.samples[3].observations[0]["quality"] = "상충"
        self.data.samples[4].observations[1]["intensity_5"] = None
        self.assertEqual(len(self.run_pair().batches), 12)
        self.data.samples[0].category = None
        self.assertFalse(self.run_pair().batches)

    def test_direct_scores_take_priority(self):
        self.ratings[1] = {"harmony": 0}
        result = self.run_pair()
        self.assertIsNone(result.estimate)
        self.assertEqual(len(result.batches), 17)
        self.assertIn("직접 평가", result.reason)
        self.assertEqual(h.grid(result)[4, 1], (2, 2))

    def test_hold_insufficient_constant_and_extrapolated(self):
        self.data.samples[0].observations[0]["intensity_5"] = 0
        self.assertIn("범위", self.run_pair().reason)
        for scores in self.ratings.values():
            scores["harmony"] = 2
        self.assertIn("변동", self.run_pair().reason)
        self.ratings.clear()
        self.assertFalse(self.run_pair().errors)
        self.assertIsNone(self.run_pair().estimate)

    def test_collinear_inputs_do_not_claim_a_cross_effect(self):
        for s in self.data.samples:
            s.observations[1]["intensity_5"] = s.observations[0]["intensity_5"]
        self.assertIn("네 조합", self.run_pair().reason)
        self.assertIsNone(self.run_pair().estimate)

    def test_sparse_four_cell_contrast_without_training(self):
        self.ratings = {i: self.ratings[i] for i in [2, 5, 14, 17]}
        self.assertFalse(self.run_pair().errors)
        self.assertIn("차이의 차이 -8점", h.describe(self.data, self.ratings, 1))


class Ballots(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.db = Path(tmp.name) / "private.db"
        self.data = parse(pack(fixture()))
        store.save(self.data, self.db)

    def test_old_database_edit_clear_and_duplicate(self):
        before = self.db.read_bytes()
        self.assertEqual(store.ratings(1, self.db), {})
        self.assertEqual(self.db.read_bytes(), before)
        scores = {"harmony": 0, "overall": 5, "texture": 3}
        store.rate(1, 1, scores, self.db)
        self.assertEqual(store.load(1, self.db), self.data)
        self.assertEqual(store.save_snapshot(self.data, self.db)[0], 1)
        self.assertEqual(store.ratings(1, self.db), {1: scores})
        store.rate(1, 1, {"finish": 2}, self.db)
        self.assertEqual(store.ratings(1, self.db), {1: {"finish": 2}})
        store.rate(1, 1, {}, self.db)
        self.assertEqual(store.ratings(1, self.db), {})

    def test_separate_imports_product_and_missing_samples(self):
        store.save(parse(table(observation(), product())), self.db)
        store.rate(1, 1, {"aroma": 0}, self.db)
        self.assertFalse(store.ratings(2, self.db))
        for i, n in [(2, 2), (2, 3), (5, 1)]:
            with self.assertRaises(InvalidExport):
                store.rate(i, n, {"taste": 2}, self.db)
        demo, _ = example()
        with self.assertRaises(InvalidExport):
            store.save(demo, self.db)

    def test_no_invalid_labels_or_values(self):
        for scores in [{"raw_note": 1}, {"taste": True}, {"overall": 2.5},
                       {"aroma": -1}, {"finish": 6}, {"harmony": "raw text"}]:
            with self.assertRaises(InvalidExport):
                store.rate(1, 1, scores, self.db)
        self.assertEqual(store.ratings(1, self.db), {})

    def test_cli_save_patch_clear_bad_key_and_demo(self):
        args = ["--show", "1", "--harmony", "1", "--rate"]
        with patch.object(store, "default_db", return_value=self.db), \
             redirect_stdout(io.StringIO()) as out, redirect_stderr(io.StringIO()):
            self.assertEqual(main(["--fusion-demo"]), 0)
            self.assertIn("탐색용 예측", out.getvalue())
            self.assertEqual(main([*args, "aroma=4", "harmony=0"]), 0)
            self.assertEqual(main([*args, "taste=5", "aroma=-"]), 0)
            self.assertEqual(main([*args, "taste=3", "extra=1"]), 1)
            self.assertEqual(main(["--demo", "--harmony", "1", "--pair", "사과", "쓴맛"]), 1)
        self.assertEqual(store.ratings(1, self.db), {1: {"taste": 5, "harmony": 0}})

    @unittest.skipUnless(os.environ.get("DIG_DRINK_TEST_TK") == "1", "Hidden Tk test")
    def test_worksheet_demo_and_rating_reopen(self):
        import tkinter as tk
        from drink_lab.viewer import Viewer
        root = tk.Tk()
        root.withdraw()
        self.addCleanup(root.destroy)
        view = Viewer(root, DEMO, self.db)
        view.fusion_demo()
        root.update_idletasks()
        sheet = view.sheet
        self.assertEqual(len(sheet.results["harmony"].batches), 16)
        self.assertEqual(view.tabs.select(), str(sheet))
        with patch.object(sheet.chart, "winfo_width", return_value=290), \
             patch.object(sheet.chart, "winfo_height", return_value=320):
            for key in ("overall", "harmony"):
                sheet.target.set(key)
                sheet.draw()
                self.assertEqual(sum(sheet.chart.type(k) == "rectangle"
                                     for k in sheet.chart.find_all()), 36)
        sheet.fields["harmony"].set("2")
        sheet.apply_button.invoke()
        self.assertIsNone(sheet.results["harmony"].estimate)
        self.assertFalse(store.ratings(1, self.db))
        path = self.db.parent / "fixture.json"
        path.write_bytes(pack(fixture()))
        view.open_file(path)
        self.assertTrue(sheet.apply_button.instate(["disabled"]))
        view.save_button.invoke()
        sheet.fields["harmony"].set("0")
        sheet.apply_button.invoke()
        view.history.current(0)
        view.reopen()
        self.assertEqual(sheet.fields["harmony"].get(), "0")
        sheet.sample.current(1)
        sheet.refresh_sample()
        self.assertEqual(sheet.fields["harmony"].get(), "")
        path.write_bytes(b"bad")
        view.open_file(path)
        self.assertFalse(view.ballots)
        self.assertFalse(sheet.results)
        self.assertEqual(sheet.sample.get(), "")
        self.assertTrue(sheet.apply_button.instate(["disabled"]))
