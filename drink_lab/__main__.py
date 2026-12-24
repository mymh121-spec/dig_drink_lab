"""Run with python -m drink_lab. No arguments opens the local viewer."""

import argparse
import sqlite3
import sys
from pathlib import Path

from . import evidence, harmony, integrated, simulation, store, trigeminal
from .fusion_demo import example
from .intake import InvalidExport, read_export, require
from .report import compare, preview

DEMO = Path(__file__).with_name("demo.json")


def main(argv=None):
    parser = argparse.ArgumentParser(description="dig_drink 시음 자료를 이 PC에서 확인합니다.")
    source = parser.add_mutually_exclusive_group()
    source.add_argument("file", nargs="?", type=Path, help="원본 JSON 또는 CSV")
    source.add_argument("--demo", action="store_true", help="가상 물결 에일 예시")
    source.add_argument("--fusion-demo", action="store_true", help="향과 맛을 조합한 가상 실험")
    source.add_argument("--trigeminal-demo", action="store_true", help="자극 구분 가상 시료 5개")
    source.add_argument("--integrated-demo", action="store_true", help="향·맛·자극 가상 실험")
    source.add_argument("--trial-demo", action="store_true", help="원료와 공정의 가상 시료 4개")
    source.add_argument("--evidence", metavar="QUERY", help="논문·성분 검색")
    source.add_argument("--cascade", nargs=2, type=float, metavar=("FROM", "TO"), help="홉 양 비교 (g/hL)")
    source.add_argument("--lager", nargs=4, metavar=("HOP1", "PROCESS1", "HOP2", "PROCESS2"),
                        help="라거 비교 (Saaz, Boomerang, Gaia / kettle, dry)")
    source.add_argument("--list", action="store_true", help="저장한 기록 목록")
    source.add_argument("--show", type=int, help="저장 번호로 다시 보기")
    parser.add_argument("--compare", nargs=2, type=int, metavar=("A", "B"), help="파일의 시료 두 개 비교")
    parser.add_argument("--save", action="store_true", help="검증한 개인 자료를 로컬 DB에 저장")
    analysis = parser.add_mutually_exclusive_group()
    analysis.add_argument("--harmony", type=int, metavar="N", help="시료 N의 향·맛 조화 분석")
    analysis.add_argument("--trigeminal", type=int, metavar="N", help="시료 N의 향신료·알코올 자극 분석")
    analysis.add_argument("--integrated", type=int, metavar="N", help="시료 N의 향·맛·자극 통합 분석")
    analysis.add_argument("--trial", nargs=4, type=int, metavar=("BASE", "MATERIAL", "PROCESS", "BOTH"),
                          help="원료와 공정을 바꾼 네 시료의 가상 비교")
    parser.add_argument("--levels", nargs=2, type=float, metavar=("MATERIAL", "PROCESS"), help="변화 수준 0~100")
    parser.add_argument("--axes", nargs=3, metavar=("AROMA", "TASTE", "IRRITATION"), help="통합 분석 항목")
    parser.add_argument("--pair", nargs=2, metavar=("AROMA", "TASTE"), help="향과 맛 용어 선택")
    parser.add_argument("--rate", nargs="+", metavar="KEY=SCORE",
                        help="--show와 --harmony로 지정한 시료만 수정. 예: aroma=4 taste=3 harmony=2")
    args = parser.parse_args(argv)
    if args.save and not args.file:
        parser.error("--save에는 실제 내보내기 파일이 필요합니다.")
    analyzing = args.compare or any(a is not None for a in (
        args.harmony, args.trigeminal, args.integrated, args.trial))
    if not analyzing:
        if args.fusion_demo:
            args.harmony = 1
        elif args.integrated_demo:
            args.integrated = 1
        elif args.trial_demo:
            args.trial = [1, 2, 3, 4]
    elif not (args.file or args.demo or args.fusion_demo or args.trigeminal_demo
              or args.integrated_demo or args.trial_demo or args.show is not None):
        parser.error("비교할 자료를 선택하세요.")
    if args.axes and args.integrated is None:
        parser.error("--axes에는 --integrated가 필요합니다.")
    if args.levels and args.trial is None:
        parser.error("--levels에는 --trial이 필요합니다.")
    if args.pair and args.harmony is None:
        parser.error("--pair에는 --harmony가 필요합니다.")
    if args.rate and (args.show is None or args.harmony is None or args.compare or args.pair):
        parser.error("평가 저장은 --show 번호 --harmony 시료 --rate 항목=점수 형식입니다.")
    try:
        ratings = {}
        if args.evidence is not None:
            studies = evidence.search(args.evidence)
            print("\n\n".join(map(evidence.render, studies)) or "등록된 근거를 찾지 못했습니다.")
            return 0
        if args.cascade:
            print(simulation.cascade(*args.cascade).report())
            return 0
        if args.lager:
            methods = dict(zip(("kettle", "dry"), simulation.METHODS))
            a, b, c, d = args.lager
            print(simulation.lager(a, methods.get(b, b), c, methods.get(d, d)).report())
            return 0
        if args.list:
            rows = store.history(store.default_db())
            for i, date, schema, count in rows:
                print(f"#{i} · {date} UTC · {schema} · 시료 {count}건")
            if not rows:
                print("저장한 기록이 없습니다.")
            return 0
        if args.show is not None:
            export = store.load(args.show, store.default_db())
            ratings = store.ratings(args.show, store.default_db())
        elif args.fusion_demo:
            export, ratings = example()
        elif args.trigeminal_demo:
            export = trigeminal.example()
        elif args.integrated_demo:
            export, ratings = integrated.example()
        elif args.trial_demo:
            export = simulation.example()
        elif args.file or args.demo:
            export = read_export(args.file or DEMO)
        else:
            from .viewer import launch
            launch(DEMO)
            return 0
        if args.rate:
            harmony.tasting(export, args.harmony)
            scores = ratings.get(args.harmony, {}).copy()
            changed = set()
            for item in args.rate:
                key, _, value = item.partition("=")
                require(key in harmony.RATINGS and key not in changed and value in (*"012345", "-"),
                        "항목과 점수(0~5 또는 삭제 기호 -)를 확인하세요.")
                changed.add(key)
                if value == "-":
                    scores.pop(key, None)
                else:
                    scores[key] = int(value)
            store.rate(args.show, args.harmony, scores, store.default_db())
            ratings[args.harmony] = scores
            print(f"기록 #{args.show} · 시료 {args.harmony} 평가 반영")
        delta = compare(export, *args.compare) if args.compare else ""
        if args.harmony is not None:
            print(harmony.describe(export, ratings, args.harmony, *(args.pair or [])))
        elif args.trigeminal is not None:
            print(trigeminal.describe(export, args.trigeminal))
        elif args.integrated is not None:
            print(integrated.describe(export, ratings, args.integrated, args.axes))
        elif args.trial:
            print(simulation.personal(export, ratings, args.trial, *(args.levels or [50, 50])).report())
        else:
            print(preview(export))
        if delta:
            print("\n" + delta)
            print(harmony.comparison(export, ratings, *args.compare))
        if args.save:
            print(store.save(export, store.default_db()))
        return 0
    except InvalidExport as exc:
        print(f"자료 확인 필요 · {exc}", file=sys.stderr)
    except (OSError, sqlite3.Error):
        print("로컬 파일 또는 저장소를 열 수 없습니다. 위치와 접근 권한을 확인하세요.", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
