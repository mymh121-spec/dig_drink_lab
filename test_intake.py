"""Offline tests using only fictional exports and temporary local databases."""

import csv
import io
import json
import sqlite3
import tempfile
import unittest
from contextlib import closing, redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

from drink_lab import store
from drink_lab.__main__ import DEMO, main
from drink_lab.intake import ANALYSIS, COLUMNS, InvalidExport, parse, read_export
from drink_lab.report import compare, preview


def fixture():
    data = json.loads(DEMO.read_text(encoding="utf-8"))
    data["demo"] = False
    return data


def pack(obj):
    return json.dumps(obj, ensure_ascii=False).encode()


def observation(sample=1, **changes):
    obs = fixture()["samples"][0]["observations"][0]
    return dict({"schema": ANALYSIS, "demo": 0, "draft": 0, "sample": sample, "batch_group": 1,
                 "row_type": "observation", "category": "맥주", **obs, "quality": "혼합"}, **changes)


def product(sample=2):
    return dict(schema=ANALYSIS, demo=0, draft=0, sample=sample, row_type="product",
                category="위스키", category_source="제품 표기", category_status="자동 추출",
                country="영국", country_source="연결 제품", country_status="카탈로그",
                abv_pct_source="메모", abv_pct_status="상충",
                casks="버번 | 올로로소 셰리", casks_source="출시판 자료", casks_status="카탈로그")


def table(*rows, columns=COLUMNS):
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=columns)
    writer.writeheader()
    writer.writerows(rows)
    return stream.getvalue().encode("utf-8-sig")


class Contract(unittest.TestCase):
    def test_demo_numbers_and_distinction_between_duration_and_intensity(self):
        data = read_export(DEMO)
        self.assertTrue(data.demo)
        self.assertIn("제품 정보만 0건 · 향미 항목 8개", preview(data))
        self.assertIn("쓴맛 강도와 지속 시간 2건", preview(data))
        report = compare(data, 1, 2)
        for text in ("시연", "강도 3/5 → 4/5", "선호 4/5 → 5/5", "강도 4/5 → 2/5",
                     "지속 18초 → 9초 (-9초)", "30초 시점", "안전성은 미확인"):
            self.assertIn(text, report)

    def test_generic_finish_does_not_become_bitter_duration(self):
        data = fixture()
        for row in data["samples"]:
            o = row["observations"][-1]
            row["observations"].append(dict(o, term="여운", stage="여운"))
            o["duration_seconds"] = None
        result = parse(pack(data))
        self.assertNotIn("쓴맛 강도와 지속 시간", preview(result))
        self.assertNotIn("쓴맛 지속 시간", compare(result, 1, 2))
        self.assertIn("여운(여운)  강도", compare(result, 1, 2))

    def test_zero_is_not_missing_and_legacy_numeric_preference_is_optional(self):
        obj = fixture()
        o = obj["samples"][0]["observations"][0]
        o.update(intensity_5=0, duration_seconds=0)
        del o["preference_5"]
        data = parse(pack(obj))
        self.assertIsNone(data.samples[0].observations[0]["preference_5"])
        self.assertIn("강도 0/5", preview(data))
        self.assertIn("지속 0초", preview(data))
        self.assertNotIn("선호 0/5", preview(data))

    def test_no_arbitrary_note_text_or_extra_fields(self):
        for key in ("term", "source", "preference", "raw_note", "phase"):
            data = fixture()
            data["samples"][0]["observations"][0][key] = "PRIVATE_SENTINEL"
            with self.assertRaises(InvalidExport) as exc:
                parse(pack(data))
            self.assertNotIn("PRIVATE_SENTINEL", str(exc.exception))

    def test_strict_flags_scales_and_numbers(self):
        for key, value in [("duration_seconds", 1000), ("duration_seconds", -1), ("intensity_5", True),
                           ("intensity_5", 1.0), ("preference_5", "0"), ("term", [])]:
            obj = fixture()
            obj["samples"][0]["observations"][0][key] = value
            with self.assertRaises(InvalidExport):
                parse(pack(obj))
        for fields in ({"demo": 0}, {"draft": "false"}, {"schema": "dig_drink.sensory.v2"},
                       {"samples": []}, {"file": "not exported"}):
            with self.assertRaises(InvalidExport):
                parse(pack({**fixture(), **fields}))
        for value in (True, 0, -1, 2, None):
            obj = fixture()
            obj["samples"][0]["sample"] = value
            with self.assertRaises(InvalidExport):
                parse(pack(obj))

    def test_malformed_or_oversized_file(self):
        for raw in (b"", b"\xff", b"[", b'{"demo":true,"demo":false}', b"a,b\n1,2"):
            with self.assertRaises(InvalidExport):
                parse(raw)
        with patch("drink_lab.intake.MAX_BYTES", 4), self.assertRaises(InvalidExport):
            read_export(DEMO)

    def test_same_batch_and_unknowns(self):
        obj = fixture()
        obj["samples"][1]["batch_group"] = 1
        data = parse(pack(obj))
        self.assertIn("시음 배치 1개 · 같은 배치 재시음 1건", preview(data))
        self.assertIn("같은 배치 재시음", compare(data, 1, 2))
        for s in obj["samples"]:
            s["batch_group"] = None
        data = parse(pack(obj))
        self.assertIn("배치 미상 2건", preview(data))
        self.assertIn("배치 관계 미확인", compare(data, 1, 2))

    def test_csv_product_only_with_provenance_and_review(self):
        data = parse(table(observation(), product()))
        facts = data.samples[1].facts
        self.assertEqual(["버번", "올로로소 셰리"], facts["casks"]["value"])
        self.assertIsNone(facts["abv_pct"]["value"])
        self.assertIn("도수(%)  값 보류 · 상충 · 메모", preview(data))
        self.assertIn("시음 1건 · 제품 정보만 1건", preview(data))
        with self.assertRaises(InvalidExport):
            compare(data, 1, 2)

    def test_csv_group_and_zero(self):
        data = parse(table(observation(intensity_5="0", preference_5="0"),
                           observation(2, batch_group=2, intensity_5="2", preference_5="5"),
                           observation(term="쓴맛", stage="맛", duration_seconds="0")))
        self.assertEqual(len(data.samples), 2)
        self.assertEqual(data.samples[0].observations[1]["duration_seconds"], 0)
        self.assertIn("선호 0/5 → 5/5 (+5점)", compare(data, 1, 2))

    def test_comparison_marks_uncertain_origin_and_different_strength(self):
        a = observation(country="한국", country_source="메모", country_status="자동 추출",
                        abv_pct="5.4", abv_pct_status="자동 추출", abv_pct_source="메모")
        b = dict(a, sample=2, country="", country_status="추정", abv_pct="4")
        report = compare(parse(table(a, b)), 1, 2)
        self.assertIn("제품 정보가 다른 항목 · 도수(%)", report)
        self.assertIn("동일 조건인지 확인 불가 · 생산국", report)

    def test_duplicate_or_malformed_headers_and_row_combinations(self):
        invalid = [
            table(columns=(*COLUMNS, "memo")), table(columns=(*COLUMNS, "demo")),
            table(columns=COLUMNS[:-1]), table(), table(observation(), observation(draft=1)),
            table(observation(), observation(batch_group=2)), table(observation(), product(1)),
            table(observation(schema="dig_drink.analysis.v2")), table(observation(category="unlisted")),
            table(observation(), observation(country="미국", country_status="카탈로그", country_source="연결 제품")),
            table(observation(quality="unknown")), table(observation(intensity_5="3.5")),
            table(observation(row_type="product")), table(product(), product()),
        ]
        for raw in invalid:
            with self.assertRaises(InvalidExport):
                parse(raw)

    def test_csv_bounded_product_data(self):
        data = parse(table(dict(product(), abv_pct="0.0", abv_pct_status="자동 추출")))
        self.assertEqual(data.samples[0].facts["abv_pct"]["value"], 0)
        for change in [dict(abv_pct="50"), dict(country="private"), dict(casks_source="=Private"),
                       dict(country_source=""), dict(country_status="private"),
                       dict(abv_pct="101", abv_pct_status="카탈로그"),
                       dict(volume_ml="-1", volume_ml_source="메모", volume_ml_status="자동 추출")]:
            with self.assertRaises(InvalidExport):
                parse(table(dict(product(), **change)))

    def test_uncertain_conflicting_or_ambiguous_labels_do_not_generate_deltas(self):
        for fields in ({"quality": "상충"}, {"quality": "확인 필요"}, {"stage": "맛"},
                       {"preference": "응답 혼재"}, {"perceived": "못 느꼈음"}):
            data = parse(table(observation(), observation(2, **fields)))
            self.assertIn("공통 수치가 없습니다", compare(data, 1, 2))
        duplicate = parse(table(observation(), observation(), observation(2)))
        self.assertIn("공통 수치가 없습니다", compare(duplicate, 1, 2))


class LocalHistory(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        self.db = self.home / "local" / "records.db"

    def test_demo_and_draft_are_never_saved(self):
        for data in (read_export(DEMO), parse(pack(dict(fixture(), draft=True))),
                     parse(table(observation(demo=1))), parse(table(observation(draft=1)))):
            with self.assertRaises(InvalidExport):
                store.save(data, self.db)
        self.assertEqual(store.history(self.db), [])
        self.assertFalse(self.db.parent.exists())

    def test_duplicate_and_reopen_including_csv(self):
        for n, data in enumerate([parse(pack(fixture())), parse(table(observation(), product()))], 1):
            store.save(data, self.db)
            self.assertEqual(data, store.load(n, self.db))
            data.samples.reverse()
            self.assertIn("이미 저장", store.save(data, self.db))
        self.assertEqual(len(store.history(self.db)), 2)

    def test_partial_overlap_does_not_merge_files_or_batches(self):
        store.save(parse(pack(fixture())), self.db)
        self.assertIn("같은 시음 항목", store.save(parse(table(*[
            observation(**o) for o in fixture()["samples"][0]["observations"]])), self.db))
        revised = fixture()
        revised["samples"][0]["observations"][0]["intensity_5"] = 0
        store.save(parse(pack(revised)), self.db)
        self.assertEqual(len(store.history(self.db)), 3)
        self.assertEqual(store.load(1, self.db).samples[0].observations[0]["intensity_5"], 3)
        self.assertEqual(store.load(3, self.db).samples[0].observations[0]["intensity_5"], 0)

    def test_write_failure_rolls_back_entire_import(self):
        data = parse(pack(fixture()))
        store.save(data, self.db)
        with closing(sqlite3.connect(self.db)) as db:
            db.execute("CREATE TRIGGER fail BEFORE INSERT ON samples WHEN NEW.sample=2 "
                       "BEGIN SELECT RAISE(ABORT,'simulated'); END")
        data.samples[0].batch_group = 42
        with self.assertRaises(sqlite3.IntegrityError):
            store.save(data, self.db)
        self.assertEqual(len(store.history(self.db)), 1)

    def test_cli_preview_then_explicit_save(self):
        path = self.home / "PRIVATE_SENTINEL.dig-drink-lab.json"
        path.write_bytes(pack(fixture()))
        with patch("drink_lab.store.default_db", return_value=self.db), redirect_stdout(io.StringIO()) as out:
            self.assertEqual(main([str(path), "--compare", "1", "2"]), 0)
            self.assertFalse(self.db.exists())
            self.assertEqual(main([str(path), "--save"]), 0)
            self.assertEqual(main(["--list"]), 0)
            self.assertEqual(main(["--show", "1"]), 0)
            self.assertNotIn("PRIVATE_SENTINEL", out.getvalue())
            self.assertNotIn(b"PRIVATE_SENTINEL", self.db.read_bytes())
            path.write_bytes(b"{")
            with redirect_stderr(io.StringIO()) as err:
                self.assertEqual(main([str(path), "--save"]), 1)
                self.assertNotIn("PRIVATE_SENTINEL", err.getvalue())
            self.assertEqual(len(store.history(self.db)), 1)


if __name__ == "__main__":
    unittest.main()
