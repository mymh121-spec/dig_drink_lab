"""Single-component PLS1 for paired sensory blocks, implemented with the standard library."""

from dataclasses import dataclass
from math import isfinite, sqrt
from statistics import fmean, pstdev


def _dot(a, b):
    return sum(x * y for x, y in zip(a, b, strict=True))


def _terms(row, means, scales, interaction):
    z = [(x - mu) / sd if sd else 0.0
         for x, mu, sd in zip(row, means, scales, strict=True)]
    if interaction is not None:
        i, j = interaction
        z.append(z[i] * z[j])
    return z


@dataclass(frozen=True)
class PLS:
    means: tuple
    scales: tuple
    interaction: tuple | None
    offset: float
    coefficients: tuple

    def predict(self, row):
        if not all(isfinite(x) for x in row):
            raise ValueError("Missing measurement")
        return self.offset + _dot(_terms(row, self.means, self.scales, self.interaction),
                                  self.coefficients)


def fit_pls(rows, targets, widths, interaction=None):
    """Train on complete rows. Scale variables and equalize block energy on this split.

    The optional product of two standardized inputs is an additional one-column
    block. A single component makes the fit deterministic without model selection.
    """
    if (len(rows) != len(targets) or len(rows) < 2 or not widths
            or any(type(k) is not int or k < 1 for k in widths)
            or any(len(row) != sum(widths) for row in rows)
            or any(not isfinite(x) for row in rows for x in row)
            or any(not isfinite(y) for y in targets)):
        raise ValueError("Expected complete, finite, paired blocks")
    cols = list(zip(*rows))
    means = tuple(map(fmean, cols))
    scales = tuple(map(pstdev, cols))
    augmented = [_terms(r, means, scales, interaction) for r in rows]
    factors = [1 / sqrt(k) for k in widths for _ in range(k)]
    if interaction is not None:
        sd = pstdev(r[-1] for r in augmented)
        factors.append(1 / sd if sd else 0.0)
    centers = tuple(map(fmean, zip(*augmented)))
    x = [[(v - center) * f for v, center, f in zip(row, centers, factors)]
         for row in augmented]
    mean_y = fmean(targets)
    y = [v - mean_y for v in targets]
    # First PLS direction is proportional to X.T @ y. Its length cancels in OLS.
    w = [_dot(col, y) for col in zip(*x)]
    t = [_dot(row, w) for row in x]
    energy = _dot(t, t)
    slope = _dot(t, y) / energy if energy > 1e-20 else 0.0
    coefs = tuple(slope * weight * f for weight, f in zip(w, factors))
    return PLS(means, scales, interaction, mean_y - _dot(centers, coefs), coefs)
