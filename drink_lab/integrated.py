"""Same-sample aroma / taste / irritation, with held-out tests of added value."""

from collections import defaultdict
from itertools import product

from . import evidence, harmony, trigeminal
from .intake import ANALYSIS, Export, Sample, require
from .signals import IRRITANTS

AXES = ("향", "맛", "자극")


def axes(item):
    """Use observed intensities. Texture without explicit irritation is not a substitute."""
    p = harmony.profile(item)
    irritation = {term: score for term, score in p["질감"].items() if term in IRRITANTS}
    return {"향": p["향"], "맛": p["맛"], "자극": irritation}


def selected(item, terms=None):
    groups = axes(item)
    if terms is None:
        terms = tuple(harmony.choices(group)[0] if group else None for group in groups.values())
    require(len(terms) == 3 and all(k is None or k in group for k, group in zip(terms, groups.values())),
            "이 시료에서 수치가 확인된 향·맛·자극 항목을 선택하세요.")
    return tuple(terms), tuple(group.get(k) for k, group in zip(terms, groups.values()))


def evaluate(export, ballots, number, terms, target):
    require(target in ("harmony", "overall"), "지원하지 않는 평가입니다.")
    focus = harmony.tasting(export, number)
    terms, x = selected(focus, terms)
    if None in x:
        return harmony.Analysis((), reason="향·맛·자극 강도가 모두 필요합니다.")
    if not focus.category or focus.batch_group is None:
        return harmony.Analysis((), reason="시료의 주종과 배치 번호가 필요합니다.")
    measured = target in ballots.get(number, {})
    grouped = defaultdict(list)
    for item in export.samples:
        if item.category != focus.category or item.batch_group is None:
            continue
        if not measured and item.batch_group == focus.batch_group:
            continue
        y = ballots.get(item.sample, {}).get(target)
        if y is None:
            continue
        channels = axes(item)
        values = tuple(channels[stage].get(k) for stage, k in zip(AXES, terms))
        if None not in values:
            grouped[item.batch_group].append((*values, y))
    rows = harmony.batch_rows(grouped)
    if len(rows) < harmony.MIN_BATCHES:
        return harmony.Analysis(rows, reason=f"같은 항목과 직접 평가가 있는 배치 {harmony.MIN_BATCHES}개부터 검증합니다.")
    if any(len(set(c)) < 2 for c in zip(*rows)):
        return harmony.Analysis(rows, reason="강도 세 항목과 평가 각각에 변동이 필요합니다.")
    pairs = {row[:2] for row in rows}
    if not harmony.rectangle(pairs):
        return harmony.Analysis(rows, reason="향과 맛 두 수준씩을 교차한 네 조합이 필요합니다.")
    # The last two fits differ only in whether measured irritation is included.
    errors = harmony.validate_response(rows, ((2, False), (2, True), (3, True)))
    if measured:
        return harmony.Analysis(rows, errors, reason="직접 평가가 있어 예측을 생략합니다.")
    if not harmony.rectangle(pairs, x[:2]) or not min(r[2] for r in rows) <= x[2] <= max(r[2] for r in rows):
        return harmony.Analysis(rows, errors, reason="자료의 강도 범위를 벗어나 예측을 보류합니다.")
    if round(errors[-1], 2) >= round(min(errors[:-1]), 2):
        return harmony.Analysis(rows, errors, reason="자극을 포함한 모델의 개선이 부족해 예측을 보류합니다.")
    estimate = harmony.fit_response(rows, 3, True).predict(x)
    return harmony.Analysis(rows, errors, min(5.0, max(0.0, estimate)))


def describe(export, ballots, number, terms=None):
    focus = harmony.tasting(export, number)
    harmony.validate(ballots.get(number, {}))
    terms, x = selected(focus, terms)
    lines = [f"시료 {number} · {focus.category or '주종 미상'} · 배치 {focus.batch_group or '미상'}"]
    if export.demo or export.draft:
        lines.append("가상 자료 또는 초안 · 실제 제품의 효과를 뜻하지 않습니다.")
    for axis, term, value in zip(AXES, terms, x):
        lines.append(f"{axis}   {term} {value}/5" if term else f"{axis}   확인된 수치 없음")
    assessment = trigeminal.assess(focus)
    lines.append(f"자극 해석   {assessment.label} · 상세 근거는 삼차신경 감각 탭에서 확인")
    if assessment.held:
        lines.append("검토 전 제외   " + ", ".join(assessment.held))
    for target in ("harmony", "overall"):
        result = evaluate(export, ballots, number, terms, target)
        actual = ballots.get(number, {}).get(target)
        rating = "미평가" if actual is None else f"직접 평가 {actual}/5"
        lines.append(f"\n{harmony.RATINGS[target]} · {rating} · 분석 배치 {len(result.batches)}개")
        if result.errors:
            base, pair, cross, joint = result.errors
            lines.append(f"  검증 MAE   중앙값 {base:.2f}   향+맛 {pair:.2f}   교차항 추가 {cross:.2f}   자극 추가 {joint:.2f}")
            lines.append(f"  자극 추가에 따른 오차 변화 {joint-cross:+.2f}점 · 음수일 때 오차 감소")
        lines.append(f"  탐색용 예측 {result.estimate:.1f}/5" if result.estimate is not None else "  " + result.reason)
    lines.append("\n관련 논문 · 성분이 실제 들어 있다는 뜻은 아닙니다.")
    related = evidence.related(focus.category, [t for t in terms if t])
    for s in related[:5]:
        lines.append(f"  {s.code} · {s.title}   |   {s.limit}")
    if not related:
        lines.append("  주종과 평가 항목에 맞는 등록 근거가 없습니다.")
    lines.append("같은 파일에서 향·맛 조합별로 검증합니다. 조합과 평가는 연관성을 보여 주며 원인을 확정하지 않습니다.")
    return "\n".join(lines)


def example():
    """A known synthetic irritation signal and a separate, non-informative target."""
    from .fusion_demo import _observation
    samples, ballots = [], {}
    for n, (a, t, i) in enumerate([(4, 2, 3), *product((1, 2, 4, 5), (1, 2, 4, 5), (1, 5))], 1):
        obs = [_observation("향", "감귤", a), _observation("맛", "쓴맛", t), _observation("질감", "매운맛", i)]
        for row in obs:
            row["quality"] = "직접 평가"
        samples.append(Sample(n, n, "맥주", obs))
        if n > 1:
            ballots[n] = {"harmony": 6 - i, "overall": a}
    return Export(ANALYSIS, True, False, samples), ballots
