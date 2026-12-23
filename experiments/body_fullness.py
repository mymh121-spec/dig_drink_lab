"""Explore body fullness in published beers, including the low/no-alcohol subset.

Run with python -m experiments.body_fullness from the repository root.
No new data download, process controls or ingredient recommendations.
"""

from collections import Counter

import numpy as np
from sklearn.linear_model import Ridge
from sklearn.model_selection import LeaveOneGroupOut
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from experiments.beer_baseline import mixed_beers


FEATURES = ("ABV", "Real extract", "Density", "Glycerol", "Protein", "Dissolved CO2")
OUTCOME = "Body fullness"
GROUP = "low_non_alcohol"


def pale_ale_ranks(rows):
    pale = [row for row in rows if row["style"] == "Pale Ale"]
    print(f"Pale Ale, descending ranks among {len(pale)} samples")
    for item in pale:
        if item[GROUP] == "NABLAB":
            ranks = [1 + sum(float(other[col]) > float(item[col]) for other in pale)
                     for col in ("Hops aroma - citrus", OUTCOME)]
            print(f"Sample {item['sample']}: citrus {ranks[0]}, body {ranks[1]}")


def compare(rows):
    styles = np.array([r["style"] for r in rows])
    low = np.array([r[GROUP] == "NABLAB" for r in rows])
    x = np.array([[r[k] for k in FEATURES] for r in rows], dtype=float)
    y = np.array([r[OUTCOME] for r in rows], dtype=float)
    if not np.isfinite(x).all() or not np.isfinite(y).all():
        raise ValueError("Non-finite measurement")
    preds = np.full((len(rows), 4), np.nan)
    for train, test in LeaveOneGroupOut().split(x, y, styles):
        preds[test, 0] = np.median(y[train])
        # Only the study's BEER / NABLAB label, no laboratory measurements.
        for group in (True, False):
            idx = test[low[test] == group]
            same_group = train[low[train] == group]
            if idx.size and same_group.size:
                preds[idx, 1] = np.median(y[same_group])
        for i, n in enumerate((1, len(FEATURES)), start=2):
            fit = make_pipeline(StandardScaler(), Ridge(alpha=1.0))
            fit.fit(x[train, :n], y[train])
            preds[test, i] = fit.predict(x[test, :n])
    if not np.isfinite(preds).all():
        raise ValueError("Missing held-out estimates")
    errors = np.abs(preds - y[:, None])
    print("MAE           n    median    group    ABV   all six")
    for label, mask in (("all", np.ones(len(rows), dtype=bool)), ("BEER", ~low), ("NABLAB", low)):
        mae = errors[mask].mean(axis=0)
        print(f"{label:12} {mask.sum():3}", *(f"{v:8.4f}" for v in mae))


if __name__ == "__main__":
    rows = [r for _, r, _ in mixed_beers()]
    if Counter(r[GROUP] for r in rows) != {"BEER": 136, "NABLAB": 38}:
        raise ValueError("Unexpected sample groups")
    pale_ale_ranks(rows)
    compare(rows)
