"""Explainable irritation hypotheses from existing observations, never chemical identification."""

from dataclasses import dataclass

from .intake import ANALYSIS, REVIEW, Export, Sample, require
from .signals import IRRITANTS, by_stage, review

SPICES = frozenset({"향신료", "후추", "고추", "생강", "계피", "정향", "산초", "화자오"})
AROMAS = SPICES | {"육두구", "매운 향", "알코올 향"}
ALCOHOL, SPICE = "알코올 자극", "향신료 자극"


@dataclass(frozen=True)
class Assessment:
    label: str
    detected: dict
    descriptors: tuple
    absent: tuple
    held: tuple
    abv: float | None
    ingredients: frozenset | None
    spice: bool
    alcohol: bool
    carbonation: bool


def relevant(sample):
    return any(o["term"] in IRRITANTS | AROMAS for o in sample.observations)


def _fact(sample, key):
    fact = sample.facts.get(key)
    if not fact or fact["status"] in REVIEW:
        return None
    return fact["value"]


def assess(sample):
    """Separate what was felt, suggested origin, and product metadata."""
    detected, descriptors, absent, held = {}, [], [], []
    carbonation = False
    for (term, stage), rows in by_stage(sample).items():
        if term not in IRRITANTS | AROMAS | {"탄산감"}:
            continue
        o = rows[0]
        if len(rows) != 1 or review(o) or o["perceived"] == "미평가":
            held.append(term)
            continue
        if o["perceived"] == "못 느꼈음" or o["intensity_5"] == 0:
            if term in IRRITANTS and stage == "질감":
                absent.append(term)
            continue
        if term == "탄산감":
            carbonation = stage == "질감"
        elif term in IRRITANTS and stage == "질감":
            detected[term] = o
        elif stage in ("향", "맛", "여운"):
            descriptors.append(f"{term}({stage})")
        else:
            held.append(term)

    abv = _fact(sample, "abv_pct")
    materials = _fact(sample, "ingredients")
    ingredients = frozenset(materials) if materials else None
    spices = SPICES.intersection(ingredients or ())
    # A named cause is still the taster's attribution. A scent, ABV, duration or
    # ingredient list alone cannot establish that the person felt irritation.
    alcohol = ALCOHOL in detected and abv != 0
    spice = SPICE in detected or (bool(spices) and bool(detected)
                                  and SPICE not in absent and SPICE not in held)
    if not detected:
        if IRRITANTS.intersection(held):
            label = "자극 평가 검토 필요"
        elif absent:
            label = "기록된 자극 미감지"
        else:
            label = "자극 미기록"
    elif ALCOHOL in detected and abv == 0:
        label = "검토 필요 · 도수 0%와 알코올 자극 기록이 함께 있음"
    elif spice and alcohol:
        label = "향신료·알코올 두 후보"
    elif spice:
        label = "향신료 후보"
    elif alcohol:
        label = "알코올 후보"
    else:
        label = "원인 미확인"
    return Assessment(label, detected, tuple(descriptors), tuple(absent), tuple(held),
                      abv, ingredients, spice, alcohol, carbonation)


def _detail(term, obs):
    pieces = [term]
    if obs["intensity_5"] is not None:
        pieces.append(f"{obs['intensity_5']}/5")
    elif obs["intensity"]:
        pieces.append(obs["intensity"])
    if obs["duration_seconds"] is not None:
        pieces.append(f"{obs['duration_seconds']}초")
    pieces.append(f"({obs['source']})")
    return " ".join(pieces)


def summary(sample):
    r = assess(sample)
    lines = [f"삼차신경 감각 · {r.label}"]
    if r.detected:
        lines.append("  감지  " + " · ".join(_detail(k, v) for k, v in r.detected.items()))
    if r.descriptors:
        lines.append("  향미 표현  " + ", ".join(r.descriptors) + " · 원료 첨가나 자극의 증거로 쓰지 않음")
    if r.absent:
        lines.append("  미감지·강도 0  " + ", ".join(r.absent))
    if r.held:
        lines.append("  검토 전 제외  " + ", ".join(r.held))
    if r.detected:
        if SPICE in r.detected:
            lines.append("  향신료 단서  시음자가 향신료 자극으로 표현함")
        if ALCOHOL in r.detected:
            lines.append("  알코올 단서  시음자가 알코올감 또는 알코올 자극으로 표현함")
        if r.carbonation:
            lines.append("  탄산감도 기록됨 · 따끔거림에 다른 원인이 있을 수 있음")
    for key, label in (("ingredients", "향신료 원료"), ("abv_pct", "도수")):
        fact = sample.facts.get(key)
        if not fact:
            lines.append(f"  {label}  자료 없음")
            continue
        status = f"{fact['status']} · {', '.join(fact['sources'])}"
        if _fact(sample, key) is None:
            value = "판정 보류"
        elif key == "ingredients":
            value = ", ".join(sorted(SPICES & r.ingredients)) or "기재된 목록에 해당 항목 없음"
        else:
            value = f"{r.abv:g}%"
        lines.append(f"  {label}  {value} ({status})")
    if r.detected:
        lines.append("  도수·강도·지속 시간만으로 원인을 구별할 수 없습니다. 복합 작용도 가능합니다.")
    return lines


def example():
    """Five fictional records, including two comparisons with one listed difference."""
    from .fusion_demo import _observation

    samples = []
    for n, (abv, ginger, heat, cause) in enumerate((
        (15, False, None, None), (15, True, 4, SPICE), (35, False, 4, ALCOHOL),
        (35, True, 4, ALCOHOL), (15, False, 2, None),
    ), 1):
        obs = [_observation("향", "후추", 3)]
        if heat is not None:
            obs.append(_observation("질감", "매운맛", heat))
        if cause:
            obs.append(_observation("질감", cause, 3))
        for item in obs:
            item["quality"] = "직접 평가"
        facts = {"abv_pct": dict(value=abv, status="자동 추출", sources=["메모"]),
                 "ingredients": dict(value=["쌀", "생강"] if ginger else ["쌀"],
                                     status="자동 추출", sources=["메모"])}
        samples.append(Sample(n, n, "리큐르", obs, facts))
    return Export(ANALYSIS, True, False, samples)


def describe(export, number):
    sample = next((s for s in export.samples if s.sample == number), None)
    require(sample and sample.observations, "시음 정보가 있는 시료를 선택하세요.")
    lines = [f"시료 {number} · {sample.category or '주종 미상'} · 배치 {sample.batch_group or '미상'}"]
    if export.demo or export.draft:
        lines.append("시연·초안 · 실제 제품 판정에서 제외합니다.")
    lines.extend(summary(sample))
    if export.schema != ANALYSIS:
        lines.append("시음 JSON에는 원료와 도수가 없습니다. 분석용 CSV로 제품 정보도 확인하세요.")
    lines.append("시음 기록에 따른 원인 후보입니다. 특정 화합물의 존재와 안전성은 판단하지 않습니다.")
    return "\n".join(lines)


def contrast(a, b):
    """Describe paired observations only. Never feed a correlation back as a cause."""
    left, right = assess(a), assess(b)
    lines = [f"삼차신경 감각 · {left.label} → {right.label}"]
    if not a.category or a.category != b.category:
        return lines + ["자극 조건 비교 보류 · 같은 주종인지 확인하세요."]
    if not a.batch_group or not b.batch_group or a.batch_group == b.batch_group:
        return lines + ["자극 조건 비교 보류 · 확인된 서로 다른 배치가 필요합니다."]
    if any(r.abv is None or not r.ingredients for r in (left, right)):
        return lines + ["자극 조건 비교 보류 · 두 시료에 확인된 도수와 원료 목록이 필요합니다."]
    if any(r.abv == 0 and ALCOHOL in r.detected for r in (left, right)):
        return lines + ["자극 조건 비교 보류 · 도수 0%와 알코올 자극 기록을 확인하세요."]
    # Explicit 0s are comparable even though they cannot support a positive origin.
    def levels(s):
        return {term: rows[0]["intensity_5"] for (term, stage), rows in by_stage(s).items()
                if stage == "질감" and term in IRRITANTS and len(rows) == 1 and not review(rows[0])
                and rows[0]["perceived"] in ("느꼈음", "못 느꼈음") and rows[0]["intensity_5"] is not None}
    u, v = levels(a), levels(b)
    common = sorted(u.keys() & v.keys())
    if not common:
        return lines + ["자극 조건 비교 보류 · 공통 자극의 강도 수치가 없습니다."]
    changed = left.ingredients ^ right.ingredients
    if not changed and left.abv != right.abv:
        context = f"기재 원료 동일 · 도수 {left.abv:g}% → {right.abv:g}%"
    elif left.abv == right.abv and changed and changed <= SPICES:
        context = f"도수 {left.abv:g}% 동일 · 기재 향신료 차이 " + ", ".join(sorted(changed))
    else:
        return lines + ["자극 조건 비교 보류 · 도수와 향신료 중 한 조건의 차이를 분리할 수 없습니다."]
    lines.extend([context, " · ".join(f"{k} {u[k]} → {v[k]} ({v[k]-u[k]:+d}점)" for k in common),
                  "기재된 조건의 비교입니다. 배치 간 다른 차이가 있어 원인은 미확정입니다."])
    return lines
