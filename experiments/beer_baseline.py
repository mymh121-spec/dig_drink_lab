"""Feasibility check for two public beer datasets. Read local files only."""

import csv
import hashlib
from pathlib import Path

import numpy as np
from openpyxl import load_workbook
from sklearn.linear_model import Ridge
from sklearn.model_selection import LeaveOneGroupOut
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler


ROOT = Path(__file__).resolve().parents[1] / "data" / "raw"
AROMAS = ("linalool", "geraniol", "citronellol")


def checked_file(name, digest):
    path = ROOT / name
    if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
        raise ValueError(f"Unexpected data version: {path.name}")
    return path


def unique_index(records, key, count):
    index = {row[key]: row for row in records}
    if len(records) != count or len(index) != count or any(k in (None, "") for k in index):
        raise ValueError(f"Expected {count} unique {key} values")
    return index


def belgian_pairs():
    path = checked_file(
        "23765927/Supplemental Files and Figure source files.xlsx",
        "e0a10635c4fbc3c62dc7e06e553cce9fad98c768ea6af5c8adc8a836098d1474",
    )
    book = load_workbook(path, read_only=True, data_only=True)
    try:
        def table(sheet):
            rows = iter(book[sheet].values)
            header = next(rows)
            return unique_index([dict(zip(header, row)) for row in rows], "beer", 250)

        chem = table("Supplementary File S1")
        sensory = table("Supplementary File S4")
    finally:
        book.close()
    if chem.keys() != sensory.keys():
        raise ValueError("Chemistry and sensory sample IDs differ")
    for key, x in chem.items():
        y = sensory[key]
        if any(x[k] != y[k] for k in ("beer_id", "tasting_category_fine")):
            raise ValueError(f"Metadata mismatch for beer {key}")
        yield x, y


def belgian_beers():
    for x, y in belgian_pairs():
        # 'bitterness' is an analytical input. 'bitternes' is the panel target.
        yield x["tasting_category_fine"], x, (y["A_hops_citrus"], y["bitternes"])


def mixed_beers():
    path = checked_file(
        "23353985/FINAL DATASET.CSV",
        "a85129c1c7dc0e8cb5f9d9fde6b5ea2e548b8ac0852c3f6307026a874704c039",
    )
    with path.open(encoding="utf-8-sig", newline="") as stream:
        samples = unique_index(list(csv.DictReader(stream)), "sample", 174)
    for row in samples.values():
        yield row["style"], row, (row["Hops aroma - citrus"], row["Bitterness"])


def evaluate(year, records, fields):
    styles, chemistry, scores = zip(*records)
    groups = np.array(styles)
    x = np.array([[row[name] for name in (*fields, *AROMAS)] for row in chemistry], dtype=float)
    y = np.array(scores, dtype=float)
    if not np.isfinite(x).all() or not np.isfinite(y).all() or not all(styles):
        raise ValueError("Missing or non-finite values in selected fields")
    predictions = np.full((4, *y.shape), np.nan)
    for train, test in LeaveOneGroupOut().split(x, y, groups):
        predictions[0, test] = np.median(y[train], axis=0)
        for i, n in enumerate((3, 4, 7), start=1):
            model = make_pipeline(StandardScaler(), Ridge(alpha=1.0))
            model.fit(x[train, :n], y[train])
            predictions[i, test] = model.predict(x[test, :n])
    if not np.isfinite(predictions).all():
        raise ValueError("Incomplete held-out predictions")
    errors = np.abs(predictions - y)
    print(f"{year} | {len(y)} beers | {len(set(styles))} styles")
    print("MAE by sample       median    basic    +bitter   +aromas   vs median")
    for i, target in enumerate(("citrus", "bitterness")):
        mae = errors[:, :, i].mean(axis=1)
        print(f"{target:18}", " ".join(f"{v:8.4f}" for v in mae),
              f" {100 * (1 - mae[-1] / mae[0]):+8.2f}%")
    wins = [errors[-1, groups == g].mean(axis=0) < errors[0, groups == g].mean(axis=0)
            for g in sorted(set(styles))]
    print("Styles improved vs median (citrus, bitterness):", np.sum(wins, axis=0).tolist())
    pale = groups == "Pale Ale"
    if pale.any():
        print(f"Pale Ale only | {pale.sum()} beers | same held-out predictions")
        for i, target in enumerate(("citrus", "bitterness")):
            print(f"{target:18}", " ".join(f"{v:8.4f}" for v in errors[:, pale, i].mean(axis=1)))


if __name__ == "__main__":
    evaluate(2024, list(belgian_beers()), ("ethanol..v.v.", "pH", "color.EBC.", "bitterness"))
    evaluate(2026, list(mixed_beers()), ("ABV", "pH", "Color", "IBU"))
