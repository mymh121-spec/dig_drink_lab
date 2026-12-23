"""Public panel benchmark. Overall appreciation only, never personal harmony labels."""

import numpy as np
from sklearn.linear_model import Ridge
from sklearn.model_selection import LeaveOneGroupOut
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from drink_lab.fusion import fit_pls
from experiments.beer_baseline import belgian_pairs, mixed_beers

# First aroma and first taste are the prespecified citrus x bitterness pair.
COLUMNS = {
    250: ("tasting_category_fine", ("A_hops_citrus", "A_hops_all", "A_malt_all", "A_esters_all"),
          ("bitternes", "sweetness", "acidity"), ("body", "co2"), "overall"),
    174: ("style", ("Hops aroma - citrus", "Hops aroma - overall", "Malt aroma - overall",
                    "Esters aroma - overall"), ("Bitterness", "Sweetness", "Acidity"),
          ("Body fullness", "Carbonation"), "Overall appreciation"),
}
MODELS = ("median", "aroma", "taste", "aroma+taste", "all", "all+cross", "block PLS", "block PLS+cross")


def evaluate(rows, columns):
    style, aroma, taste, feel, target = columns
    features = (*aroma, *taste, *feel)
    x = np.array([[r[k] for k in features] for r in rows], dtype=float)
    y = np.array([r[target] for r in rows], dtype=float)
    groups = np.array([r[style] for r in rows])
    if not np.isfinite(x).all() or not np.isfinite(y).all() or not all(groups):
        raise ValueError("Incomplete sensory panel")
    pred = np.full((len(rows), len(MODELS)), np.nan)
    a, t = len(aroma), len(taste)
    for tr, te in LeaveOneGroupOut().split(x, y, groups):
        pred[te, 0] = np.median(y[tr])
        z = StandardScaler().fit(x[tr]).transform(x)
        cross = z[:, 0] * z[:, a]
        for i, block in enumerate((x[:, :a], x[:, a:a+t], x[:, :a+t], x,
                                   np.column_stack([x, cross])), 1):
            model = make_pipeline(StandardScaler(), Ridge(alpha=1.0))
            pred[te, i] = model.fit(block[tr], y[tr]).predict(block[te])
        for i, interaction in enumerate((None, (0, a)), 6):
            pls = fit_pls(x[tr].tolist(), y[tr].tolist(), (a, t, len(feel)), interaction)
            pred[te, i] = [pls.predict(row) for row in x[te].tolist()]
    if not np.isfinite(pred).all():
        raise ValueError("Missing held-out predictions")
    errors = abs(pred - y[:, None])
    by_style = np.array([errors[groups == g].mean(axis=0) for g in sorted(set(groups))])
    return errors.mean(axis=0), by_style


def run():
    for count, rows in ((250, [panel for _, panel in belgian_pairs()]),
                        (174, [r for _, r, _ in mixed_beers()])):
        if len(rows) != count:
            raise ValueError("Unexpected panel size")
        mae, styles = evaluate(rows, COLUMNS[count])
        print(f"Overall appreciation | {count} beers, {len(styles)} held-out styles")
        for label, error, macro in zip(MODELS, mae, styles.mean(axis=0)):
            print(f"{label:20s} sample MAE {error:.6f}  style MAE {macro:.6f}")
        print(f"All vs aroma Ridge MAE reduction {100 * (1 - mae[4] / mae[1]):+.2f}%")
        print("Styles improved, all vs aroma Ridge:", int(sum(styles[:, 4] < styles[:, 1])))


if __name__ == "__main__":
    run()
