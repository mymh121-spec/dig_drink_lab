"""Synthetic data only. Exercise coverage, abstention and study-table reproduction."""

import io
import os
import random
import sqlite3
import tempfile
import unittest
from contextlib import closing, redirect_stdout, redirect_stderr
from pathlib import Path

from drink_lab import evidence, fusion_demo, harmony, integrated, simulation
from drink_lab.__main__ import DEMO, main
from drink_lab.intake import InvalidExport


class Stability(unittest.TestCase):
    def test_unseen_combinations(self):
        rows = [(1, 2, 1, 4), (1, 2, 2, 5), (2, 2, 1, 0), (1, 4, 1, 0)]
        seen = []
        for train, test in harmony.folds(rows):
            self.assertFalse({r[:2] for r in test} & {r[:2] for r in train})
            seen.extend(test)
        self.assertCountEqual(seen, rows)

    def test_300_renumberings_and_row_permutations(self):
        for seed in range(10):
            data, ratings = fusion_demo.example()
            rng = random.Random(seed)
            for ballot in ratings.values():
                score = ballot["harmony"] + rng.choice([-2, -1, -1, 0, 1, 1, 2])
                ballot["harmony"] = min(5, max(0, score))
            expected = harmony.analyze(data, ratings, 1, "감귤", "쓴맛")
            for ordering in range(30):
                reorder = random.Random(ordering)
                labels = list(range(1, 18))
                reorder.shuffle(labels)
                for sample in data.samples:
                    sample.batch_group = labels[sample.sample - 1]
                reorder.shuffle(data.samples)
                self.assertEqual(harmony.analyze(data, ratings, 1, "감귤", "쓴맛"), expected)


class Evidence(unittest.TestCase):
    def test_index_attribution_and_rebuild(self):
        with closing(evidence.build()) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM study").fetchone()[0], 12)
            self.assertEqual(db.execute("SELECT count(distinct name) FROM link").fetchone()[0], 13)
            self.assertFalse(db.execute("PRAGMA foreign_key_check").fetchall())
            with self.assertRaises(sqlite3.OperationalError):
                db.execute("DELETE FROM study")
        for s in evidence.STUDIES:
            self.assertTrue(s.reference.startswith("https://") and s.limit and s.location)
            self.assertIn(s.reference, evidence.render(s))
            self.assertEqual(evidence.search(s.code), [s])

    def test_search_and_matching(self):
        self.assertIn("B3", {s.code for s in evidence.search("감귤 향과 쓴맛")})
        self.assertNotIn("B6", {s.code for s in evidence.search("쓴맛")})
        self.assertIn("B7", {s.code for s in evidence.search("LINALOOL")})
        self.assertEqual(evidence.search("리날룰"), evidence.search("linalool"))
        self.assertEqual(evidence.search("linalool", "와인"), [])
        self.assertEqual(evidence.search("x' OR 1=1 --"), [])
        self.assertEqual(evidence.search("abc " * 21), [])
        self.assertIn("C2", {s.code for s in evidence.related("럼", ["칼칼함"])})
        self.assertNotIn("B6", {s.code for s in evidence.related("위스키", ["감귤"])})


class Joint(unittest.TestCase):
    def setUp(self):
        self.data, self.scores = integrated.example()
        self.focus = self.data.samples[0]
        self.terms = ("감귤", "쓴맛", "매운맛")

    def run_model(self, target="harmony"):
        return integrated.evaluate(self.data, self.scores, 1, self.terms, target)

    def test_signal_has_to_improve_held_out_error(self):
        result = self.run_model()
        self.assertAlmostEqual(result.estimate, 3)
        self.assertLess(result.errors[3], min(result.errors[:3]))
        self.assertEqual(len(result.batches), 32)
        self.assertIsNone(self.run_model("overall").estimate)
        self.assertNotIn(1, self.scores)
        self.scores[1] = {"harmony": 0}
        self.assertIsNone(self.run_model().estimate)
        self.assertIn("직접 평가 0/5", integrated.describe(self.data, self.scores, 1))

    def test_same_batch_and_other_category_excluded(self):
        self.data.samples[1].batch_group = self.focus.batch_group
        self.data.samples[2].category = "럼"
        self.data.samples[3].batch_group = self.data.samples[4].batch_group
        self.data.samples[5].observations[-1]["quality"] = "상충"
        result = self.run_model()
        self.assertEqual(len(result.batches), 28)
        self.data.samples.reverse()
        for s in self.data.samples:
            s.batch_group = 40 - s.batch_group
        self.assertEqual(result, self.run_model())

    def test_missing_conflicting_duplicate_or_unrelated(self):
        obs = self.focus.observations[-1]
        for key, value in (("quality", "상충"), ("intensity_5", None), ("term", "바디"),
                           ("perceived", "미평가"), ("perceived", "잘 모르겠음")):
            old = obs[key]
            obs[key] = value
            self.assertIsNone(integrated.selected(self.focus)[1][2])
            self.assertIn("강도가 모두 필요", integrated.describe(self.data, self.scores, 1))
            obs[key] = old
        self.focus.observations.append(obs.copy())
        self.assertFalse(integrated.axes(self.focus)["자극"])
        with self.assertRaises(InvalidExport):
            self.run_model()

    def test_abstain_on_unsupported_range_or_weak_design(self):
        self.focus.observations[-1]["intensity_5"] = 0
        self.assertIn("범위", self.run_model().reason)
        self.focus.observations[-1]["intensity_5"] = 3
        for sample in self.data.samples[1:]:
            sample.observations[-1]["intensity_5"] = 2
        self.assertIn("변동", self.run_model().reason)
        self.data.samples = self.data.samples[:10]
        self.assertIn("10개", self.run_model().reason)
        self.focus.category = None
        self.assertIn("주종", self.run_model().reason)


class Trials(unittest.TestCase):
    def test_table_3_and_interpolation(self):
        for index, dose in enumerate(simulation.DOSES):
            trial = simulation.cascade(0, dose)
            self.assertIn("연구 평균", trial.caption)
            self.assertNotIn("보간", trial.caption)
            for m in trial.metrics:
                self.assertAlmostEqual(m.candidate, simulation.AROMA[m.name][index])
        mid = simulation.cascade(800, 1200)
        self.assertIn("보간", mid.caption)
        self.assertAlmostEqual(mid.metrics[1].candidate, 7.05)
        self.assertAlmostEqual(mid.metrics[2].change, 1.5)
        self.assertIn("10.1002/jib.517", mid.report())
        for dose in (-1, 1601, float("nan"), float("inf"), True, 10**500):
            with self.assertRaises(InvalidExport):
                simulation.cascade(dose, 100)

    def test_lager_treatment_order_and_interaction(self):
        kettle, dry = simulation.METHODS
        result = simulation.lager("Saaz", kettle, "Boomerang", dry)
        m = {item.name: item for item in result.metrics}
        self.assertEqual(len(m), 9)
        self.assertEqual((m["40초 쓴맛"].base, m["40초 쓴맛"].candidate), (2.07, 2.33))
        self.assertAlmostEqual(m["40초 쓴맛"].interaction, .2)
        self.assertEqual((m["리날룰"].candidate, m["리날룰"].unit), (1205.3, "µg/L"))
        self.assertIn("CC BY-SA 4.0", simulation.LAGER["license"])
        self.assertEqual(simulation.LAGER["source"], evidence.search("B7")[0].reference)
        for v in simulation.VARIETIES:
            self.assertTrue(all(m.interaction is None for m in simulation.lager(v, kettle, v, dry).metrics))
        with self.assertRaises(InvalidExport):
            simulation.lager("unknown", kettle, "Gaia", dry)

    def test_four_observations_and_interpolation(self):
        data = simulation.example()
        scores = {n: {"overall": n} for n in range(1, 5)}
        for n, sample in enumerate(data.samples):
            sample.observations[0]["duration_seconds"] = n
        data.samples[1].observations[1]["quality"] = "확인 필요"
        for x, z, aroma, score in ((0, 0, 2, 1), (100, 0, 4, 2), (0, 100, 2, 3),
                                    (100, 100, 5, 4), (50, 50, 3.25, 2.5)):
            trial = simulation.personal(data, scores, [1, 2, 3, 4], x, z)
            m = {item.name: item for item in trial.metrics}
            self.assertEqual(m["향 · 감귤"].candidate, aroma)
            self.assertEqual(m["향 · 감귤"].interaction, 1)
            self.assertEqual(m["전체 선호"].candidate, score)
            self.assertEqual(m["향 · 감귤 지속"].candidate, score-1)
            self.assertEqual(m["자극 · 알싸함"].interaction, 0)
            self.assertNotIn("맛 · 쓴맛", m)

    def test_incomplete_conditions_are_rejected(self):
        data = simulation.example()
        for numbers in ([1, 2, 3, 3], [1, 2, 3], [1, 2, 3, 6]):
            with self.assertRaises(InvalidExport):
                simulation.personal(data, {}, numbers, 20, 30)
        for field, value in (("category", None), ("category", "진"), ("batch_group", 1), ("batch_group", None)):
            data = simulation.example()
            setattr(data.samples[1], field, value)
            with self.assertRaises(InvalidExport):
                simulation.personal(data, {}, [1, 2, 3, 4], 0, 100)
        data = simulation.example()
        with self.assertRaises(InvalidExport):
            simulation.personal(data, {}, [1, 2, 3, 4], 20, 101)
        for o in data.samples[-1].observations:
            o["intensity_5"] = None
        with self.assertRaises(InvalidExport):
            simulation.personal(data, {}, [1, 2, 3, 4], 50, 50)


class Interface(unittest.TestCase):
    def test_research_commands(self):
        for command, snippet in (("--integrated-demo --axes 감귤 쓴맛 매운맛", "3.0/5"),
                                 ("--evidence capsaicin", "캡사이신"),
                                 ("--cascade 100 386", "보간"),
                                 ("--lager Saaz kettle Boomerang dry", "1205.30"),
                                 ("--trial-demo --levels 50 50", "3.25")):
            with redirect_stdout(io.StringIO()) as output:
                self.assertEqual(main(command.split()), 0)
                self.assertIn(snippet, output.getvalue())
        with redirect_stderr(io.StringIO()) as errors:
            self.assertEqual(main(["--cascade", "nan", "1600"]), 1)
            self.assertNotIn("Traceback", errors.getvalue())

    @unittest.skipUnless(os.environ.get("DIG_DRINK_TEST_TK") == "1", "Hidden Tk test")
    def test_demo_search_simulation_and_reset(self):
        import tkinter as tk
        from drink_lab.viewer import Viewer
        with tempfile.TemporaryDirectory() as folder:
            root = tk.Tk()
            root.withdraw()
            self.addCleanup(root.destroy)
            viewer = Viewer(root, DEMO, Path(folder) / "test.db")
            ui = viewer.research
            ui.demo()
            root.update_idletasks()
            self.assertIn("3.0/5", ui.report.get("1.0", "end"))
            ui.related.invoke()
            self.assertEqual(viewer.tabs.select(), str(ui.library))
            ui.library.query.set("B7")
            self.assertIn("10.18832", ui.library.report.get("1.0", "end"))
            ui.library.simulate.invoke()
            self.assertEqual(viewer.tabs.select(), str(ui.trial))
            self.assertEqual(ui.trial.mode.current(), 1)
            ui.library.query.set("no-match")
            self.assertFalse(ui.library.matches)
            self.assertTrue(ui.library.simulate.instate(["disabled"]))
            viewer.sheet.fields["harmony"].set("1")
            viewer.sheet.apply_button.invoke()
            self.assertIn("직접 평가 1/5", ui.report.get("1.0", "end"))
            trial = ui.trial
            trial.mode.current(0)
            trial.switch()
            self.assertEqual(len(trial.table.get_children()), 3)
            trial.rates[0].set("nan")
            self.assertFalse(trial.table.get_children())
            for index, count in ((1, 9), (2, 3), (3, 0)):
                trial.mode.current(index)
                trial.switch()
                self.assertEqual(len(trial.table.get_children()), count)
            for i, role in enumerate(trial.roles):
                role.current(i)
            trial.run()
            self.assertTrue(trial.table.get_children())
            viewer.open_file(Path(folder) / "missing.json")
            self.assertFalse(ui.sample.get() or any(b.get() for b in trial.roles))
            self.assertFalse(trial.table.get_children())
            self.assertNotIn("직접 평가 1/5", ui.report.get("1.0", "end"))
