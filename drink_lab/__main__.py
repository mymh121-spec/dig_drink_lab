"""Run with python -m drink_lab. No arguments opens the local viewer."""

import argparse
import sqlite3
import sys
from pathlib import Path

from . import store
from .intake import InvalidExport, read_export
from .report import compare, preview

DEMO = Path(__file__).with_name("demo.json")


def main(argv=None):
    parser = argparse.ArgumentParser(description="dig_drink 시음 자료를 이 PC에서 확인합니다.")
    source = parser.add_mutually_exclusive_group()
    source.add_argument("file", nargs="?", type=Path, help="원본 JSON 또는 CSV")
    source.add_argument("--demo", action="store_true", help="가상 물결 에일 예시")
    source.add_argument("--list", action="store_true", help="저장한 기록 목록")
    source.add_argument("--show", type=int, help="저장 번호로 다시 보기")
    parser.add_argument("--compare", nargs=2, type=int, metavar=("A", "B"), help="파일의 시료 두 개 비교")
    parser.add_argument("--save", action="store_true", help="검증한 개인 자료를 로컬 DB에 저장")
    args = parser.parse_args(argv)
    if args.save and not args.file:
        parser.error("--save에는 실제 내보내기 파일이 필요합니다.")
    if args.compare and not (args.file or args.demo or args.show is not None):
        parser.error("비교할 자료를 선택하세요.")
    try:
        if args.list:
            rows = store.history(store.default_db())
            for i, date, schema, count in rows:
                print(f"#{i} · {date} UTC · {schema} · 시료 {count}건")
            if not rows:
                print("저장한 기록이 없습니다.")
            return 0
        if args.show is not None:
            export = store.load(args.show, store.default_db())
        elif args.file or args.demo:
            export = read_export(args.file or DEMO)
        else:
            from .viewer import launch
            launch(DEMO)
            return 0
        delta = compare(export, *args.compare) if args.compare else ""
        print(preview(export))
        if delta:
            print("\n" + delta)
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
