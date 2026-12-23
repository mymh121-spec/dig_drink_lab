"""One local snapshot per validated export. Never join sample numbers across files."""

import hashlib
import json
import os
import sqlite3
from contextlib import closing
from dataclasses import asdict
from pathlib import Path

from .intake import Export, Sample, require


def default_db():
    root = Path(os.environ.get("LOCALAPPDATA") or Path.home() / ".local" / "share")
    location = (root / "dig_drink_lab" / "tastings.sqlite3").resolve()
    require(not str(location).startswith("\\\\") and not location.is_relative_to(Path(__file__).resolve().parents[1]),
            "저장소 밖의 로컬 데이터 폴더가 필요합니다.")
    return location


def _encode(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _digest(value):
    return hashlib.sha256(_encode(value).encode()).hexdigest()


def _observations(item):
    return sorted(item.observations, key=_encode)


def fingerprint(export):
    # Reordered CSV observation rows or JSON keys still represent the same snapshot.
    items = [{**asdict(s), "observations": _observations(s)}
             for s in sorted(export.samples, key=lambda s: s.sample)]
    return _digest([export.schema, items])


def _signature(item):
    # A possible overlap is not evidence of a shared physical batch.
    if not item.observations:
        return None
    return _digest(sorted(({k: v for k, v in o.items() if k != "quality"}
                           for o in item.observations), key=_encode))


def _create(db):
    db.executescript("""
        CREATE TABLE IF NOT EXISTS imports (
            id INTEGER PRIMARY KEY, schema_name TEXT NOT NULL,
            fingerprint TEXT UNIQUE NOT NULL, saved_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS samples (
            import_id INTEGER NOT NULL REFERENCES imports(id), sample INTEGER NOT NULL,
            batch_group INTEGER, category TEXT, signature TEXT,
            observations TEXT NOT NULL, facts TEXT NOT NULL,
            PRIMARY KEY (import_id, sample)
        );
        CREATE INDEX IF NOT EXISTS sensory_matches ON samples(signature);
    """)


def save(export: Export, path: Path):
    """Only called on explicit save. Demo and draft files never create a DB."""
    require(not export.demo and not export.draft, "시연·초안 자료는 미리보기만 가능합니다.")
    key = fingerprint(export)
    path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("PRAGMA foreign_keys=ON")
        _create(db)
        result = db.execute("INSERT INTO imports(schema_name,fingerprint) VALUES (?,?) "
                            "ON CONFLICT(fingerprint) DO NOTHING", (export.schema, key))
        if not result.rowcount:
            existing = db.execute("SELECT id FROM imports WHERE fingerprint=?", (key,)).fetchone()[0]
            return f"이미 저장한 자료입니다. 기록 #{existing} 유지"
        number = result.lastrowid
        db.executemany("INSERT INTO samples VALUES (?,?,?,?,?,?,?)", (
            (number, s.sample, s.batch_group, s.category, _signature(s),
             _encode(s.observations), _encode(s.facts)) for s in export.samples
        ))
        overlaps = [r[0] for r in db.execute("""
            SELECT DISTINCT old.import_id FROM samples old JOIN samples new
            ON old.signature = new.signature
            WHERE new.import_id=? AND old.import_id<>? ORDER BY old.import_id""", (number, number))]
    message = f"기록 #{number} 저장 완료"
    if overlaps:
        message += "\n같은 시음 항목이 있는 기록 " + ", ".join(f"#{i}" for i in overlaps)
        message += " · 동일 시음 여부를 알 수 없어 별도로 보관합니다."
    return message


def _reader(path):
    return closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True))


def history(path: Path):
    if not path.exists():
        return []
    with _reader(path) as db:
        return db.execute("""
            SELECT id, saved_at, schema_name, count(*) FROM imports
            JOIN samples ON id=import_id GROUP BY id ORDER BY id DESC
        """).fetchall()


def load(number: int, path: Path):
    require(path.exists(), "저장된 자료가 없습니다.")
    with _reader(path) as db:
        record = db.execute("SELECT schema_name FROM imports WHERE id=?", (number,)).fetchone()
        require(record, "해당 기록이 없습니다.")
        items = [Sample(i, group, category, json.loads(obs), json.loads(facts))
                 for i, group, category, obs, facts in db.execute("""
                    SELECT sample, batch_group, category, observations, facts
                    FROM samples WHERE import_id=? ORDER BY sample""", (number,))]
    return Export(record[0], False, False, items)
