"""Within-export aroma/taste analysis. Human harmony and overall liking are separate targets."""

from collections import defaultdict
from dataclasses import dataclass
from itertools import combinations
from math import sqrt
from statistics import fmean, median

from .fusion import fit_pls
from .intake import require
from .signals import by_stage, review
from . import trigeminal

RATINGS = {"aroma": "향 선호", "taste": "맛 선호", "harmony": "향·맛 조화",
           "texture": "질감 선호", "finish": "여운 선호", "overall": "전체 선호"}
STAGES = ("향", "맛", "질감", "여운")
MIN_BATCHES = 10


def validate(scores):
    require(isinstance(scores, dict) and scores.keys() <= RATINGS.keys()
            and all(type(v) is int and 0 <= v <= 5 for v in scores.values()),
            "평가 항목과 0~5점 범위를 확인하세요.")


def tasting(export, number):
    sample = next((s for s in export.samples if s.sample == number), None)
    require(sample is not None and sample.observations, "시음 정보가 있는 시료를 선택하세요.")
    return sample


def profile(sample):
    """Keep a descriptor's aroma and taste separate. Missing values are not zeros."""
    result = {s: {} for s in STAGES}
    for (term, stage), rows in by_stage(sample).items():
        if stage in result and len(rows) == 1 and not review(rows[0]) and rows[0]["perceived"] != "미평가":
            value = rows[0]["intensity_5"]
            if value is not None:
                result[stage][term] = value
    return result


def choices(block):
    return sorted(block, key=lambda term: (-block[term], term))


def comparison(export, ratings, first, second):
    a, b = (profile(tasting(export, i)) for i in (first, second))
    lines = ["향미 비교 · 공통 항목의 강도 차이 (0~5점, 낮을수록 비슷함)"]
    distances = {}
    for stage in STAGES:
        left, right = a[stage], b[stage]
        common = left.keys() & right.keys()
        if common:
            distances[stage] = sqrt(fmean((left[k] - right[k]) ** 2 for k in common))
            lines.append(f"  {stage}  {distances[stage]:.2f}점 · 공통 {len(common)}/{len(left.keys() | right.keys())}개")
    if "향" in distances and "맛" in distances:
        rms = sqrt((distances["향"] ** 2 + distances["맛"] ** 2) / 2)
        lines.append(f"  향·맛 종합 거리 {rms:.2f}점 · 조화 평가는 별도")
    else:
        lines.append("  종합 거리 보류 · 두 시료에 공통인 향과 맛 강도가 모두 필요합니다.")
    for key, name in RATINGS.items():
        x, y = (ratings.get(i, {}).get(key) for i in (first, second))
        if x is not None and y is not None:
            lines.append(f"  {name} 직접 평가  {x} → {y} ({y-x:+d}점)")
    return "\n".join(lines)


@dataclass(frozen=True)
class Analysis:
    batches: tuple
    errors: tuple = ()
    estimate: float | None = None
    reason: str = ""


def fit_response(rows, width, cross=False):
    return fit_pls([r[:width] for r in rows], [r[-1] for r in rows], (1,) * width,
                   (0, 1) if cross else None)


def _bound(value):
    return min(5.0, max(0.0, value))


def folds(rows):
    """Hold every batch at the same aroma/taste coordinates out together."""
    groups = defaultdict(list)
    for row in sorted(rows):
        groups[row[:2]].append(row)
    for key, test in groups.items():
        yield [r for cell, values in groups.items() if cell != key for r in values], test


def validate_response(rows, models):
    """Same unseen input cells for all candidates, with training-only scaling."""
    errors = [[] for _ in range(len(models) + 1)]
    for train, test in folds(rows):
        typical = median(r[-1] for r in train)
        fits = [(width, fit_response(train, width, cross)) for width, cross in models]
        for row in test:
            predictions = [typical] + [fit.predict(row[:width]) for width, fit in fits]
            for err, value in zip(errors, predictions):
                err.append(abs(_bound(value) - row[-1]))
    return tuple(map(fmean, errors))


def batch_rows(grouped):
    return tuple(sorted(tuple(map(median, zip(*records))) for records in grouped.values()))


def analyze(export, ratings, number, aroma, taste, target="harmony"):
    """Estimate only unrated, in-range samples of a known kind and distinct batch."""
    require(target in ("harmony", "overall"), "분석할 평가 항목 오류")
    selected = tasting(export, number)
    blocks = profile(selected)
    require(aroma in blocks["향"] and taste in blocks["맛"], "해당 시료의 향과 맛 강도를 선택하세요.")
    if selected.category is None or selected.batch_group is None:
        return Analysis((), reason="주종과 배치 번호가 모두 필요합니다.")
    observed = target in ratings.get(number, {})
    grouped = defaultdict(list)
    for s in export.samples:
        if s.category != selected.category or s.batch_group is None:
            continue
        if not observed and s.batch_group == selected.batch_group:
            continue
        score = ratings.get(s.sample, {}).get(target)
        if score is None:
            continue
        p = profile(s)
        if aroma in p["향"] and taste in p["맛"]:
            grouped[s.batch_group].append((p["향"][aroma], p["맛"][taste], score))
    rows = batch_rows(grouped)
    if len(rows) < MIN_BATCHES:
        return Analysis(rows, reason=f"같은 주종에서 평가가 있는 배치 {MIN_BATCHES}개부터 검증합니다.")
    if any(len(set(c)) < 2 for c in zip(*rows)):
        return Analysis(rows, reason="향·맛 강도와 평가에 각각 변동이 필요합니다.")
    cells = grid(Analysis(rows))
    if not rectangle(cells):
        return Analysis(rows, reason="서로 다른 향과 맛 강도 두 수준씩을 교차한 네 조합이 필요합니다.")
    errors = validate_response(rows, ((2, False), (2, True)))
    if observed:
        return Analysis(rows, errors, reason="직접 평가가 있어 예측을 생략합니다.")
    x = blocks["향"][aroma], blocks["맛"][taste]
    if not rectangle(cells, x):
        return Analysis(rows, errors, reason="네 조합으로 확인된 강도 범위를 벗어났습니다.")
    if round(errors[2], 2) >= round(min(errors[:2]), 2):
        return Analysis(rows, errors, reason="교차항 모델이 두 기준보다 낫지 않아 예측을 보류합니다.")
    return Analysis(rows, errors, _bound(fit_response(rows, 2, True).predict(x)))


def grid(result):
    grouped = defaultdict(list)
    for a, t, y in result.batches:
        grouped[a, t].append(y)
    return {k: (median(v), len(v)) for k, v in grouped.items()}


def rectangle(cells, point=None):
    """Widest complete 2x2 by intensity span, chosen without looking at ratings."""
    a_levels = sorted({a for a, _ in cells})
    t_levels = sorted({t for _, t in cells})
    options = ((lo, hi, weak, strong)
               for lo, hi in combinations(a_levels, 2)
               for weak, strong in combinations(t_levels, 2)
               if (point is None or (lo <= point[0] <= hi and weak <= point[1] <= strong))
               and all((a, t) in cells for a in (lo, hi) for t in (weak, strong)))
    return max(options, key=lambda r: (r[1]-r[0]) * (r[3]-r[2]), default=None)


def _summary(result, name):
    lines = [f"{name} · 유효 배치 {len(result.batches)}개"]
    if result.batches:
        cells = grid(result)
        # Keep the report short while identifying the support for each displayed value.
        order = sorted(cells, key=lambda k: (-cells[k][0], k))
        for a, t in order[:3]:
            score, count = cells[a, t]
            lines.append(f"  향 {a:g} × 맛 {t:g}  →  평가 중앙값 {score:g}/5 · {count}배치")
        if len(order) > 3:
            lines.append(f"  {len(order)}개 조합 중 평가가 높은 순으로 3개 표시")
        bounds = rectangle(cells)
        if bounds:
            lo, hi, weak, strong = bounds
            low = cells[hi, weak][0] - cells[lo, weak][0]
            high = cells[hi, strong][0] - cells[lo, strong][0]
            lines.append(f"  향 {lo:g}→{hi:g}일 때 평가 차이 · 맛 {weak:g}에서 {low:+g}점, "
                         f"맛 {strong:g}에서 {high:+g}점 (차이의 차이 {high-low:+g}점)")
    if result.errors:
        m, a, x = result.errors
        lines.append(f"  조합별 검증 오차(MAE) · 중앙값 {m:.2f} / 향+맛 {a:.2f} / 교차항 포함 {x:.2f}점")
    if result.estimate is not None:
        lines.append(f"  {name} 탐색용 예측 {result.estimate:.1f}/5 · 직접 평가와 별도로 표시합니다.")
    else:
        lines.append("  " + result.reason)
    return lines


def describe(export, ratings, number, aroma=None, taste=None, *, analyses=None):
    selected = tasting(export, number)
    p = profile(selected)
    scores = ratings.get(number, {})
    validate(scores)
    lines = [f"시료 {number} · {selected.category or '주종 미상'} · 배치 {selected.batch_group or '미상'}"]
    if export.demo or export.draft:
        lines.append("시연·초안 · 이 화면의 평가는 저장되지 않습니다.")
    if export.demo:
        lines.append("가상 자료입니다. 조합과 평가는 실제 제품에 적용할 수 없습니다.")
    for stage, block in p.items():
        values = "  ".join(f"{k} {block[k]}/5" for k in choices(block))
        lines.append(f"{stage} 강도  {values or '확인된 수치 없음'}")
    if trigeminal.relevant(selected):
        lines.extend(trigeminal.summary(selected))
    lines.append("\n시료 전체에 대한 직접 평가")
    for group in (("aroma", "taste", "harmony"), ("texture", "finish", "overall")):
        lines.append(" · ".join(f"{RATINGS[k]} {scores[k] if k in scores else '미평가'}" for k in group))
    if {"aroma", "taste", "harmony"} <= scores.keys():
        gap = scores["harmony"] - (scores["aroma"] + scores["taste"]) / 2
        lines.append(f"조화 점수 − 향·맛 개별 선호 평균  {gap:+.1f}점")
        if scores["harmony"] < min(scores["aroma"], scores["taste"]):
            lines.append("함께 느낀 조화가 두 개별 선호보다 낮습니다. 어떤 향과 맛이 겹칠 때인지 비교해 보세요.")
        elif scores["harmony"] > max(scores["aroma"], scores["taste"]):
            lines.append("함께 느낀 조화가 두 개별 선호보다 높습니다.")
    elif "harmony" not in scores:
        lines.append("향과 맛이 함께 어울렸는지 별도로 평가하세요. 개별 선호만으로 조화를 채우지 않습니다.")
    if not p["향"] or not p["맛"]:
        require(aroma is None and taste is None, "비교할 향과 맛 강도가 없습니다.")
        lines.append("\n조합 분석 보류 · 같은 시료에 향과 맛의 강도 수치가 각각 필요합니다.")
    else:
        a = aroma if aroma is not None else choices(p["향"])[0]
        t = taste if taste is not None else choices(p["맛"])[0]
        require(a in p["향"] and t in p["맛"], "해당 시료의 향과 맛 강도를 선택하세요.")
        lines.append(f"\n{a}(향) {p['향'][a]} × {t}(맛) {p['맛'][t]} · 이 파일의 같은 주종끼리 비교")
        index = by_stage(selected)
        for term, stage in ((a, "향"), (t, "맛")):
            obs = index[term, stage][0]
            score, seconds = obs["preference_5"], obs["duration_seconds"]
            details = []
            if score is not None or obs["preference"] != "미평가":
                details.append("개별 선호 " + (f"{score}/5" if score is not None else obs["preference"]))
            if seconds is not None:
                details.append(f"지속 {seconds}초")
            if details:
                lines.append(f"  {term}({stage}) · " + " · ".join(details))
        for target in ("harmony", "overall"):
            result = analyze(export, ratings, number, a, t, target)
            if analyses is not None:
                analyses[target] = result
            lines.extend(_summary(result, RATINGS[target]))
    lines.append("\n다른 원료·질감·공정도 영향을 줄 수 있습니다. 배합 효과와 안전성을 판정하지 않습니다.")
    return "\n".join(lines)
