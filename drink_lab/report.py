"""Descriptive feedback only. A tasting is not a chemical measurement or a trial arm."""

from collections import Counter

from .intake import FACT_LABELS, REVIEW, SCALES, SENSORY, require

METRICS = {"intensity_5": ("강도", "/5"), "preference_5": ("선호", "/5"),
           "duration_seconds": ("지속", "초")}


def review(obs):
    if obs["quality"] in REVIEW:
        return obs["quality"]
    if "응답 혼재" in (obs["perceived"], obs["preference"]):
        return "상충"
    if obs["perceived"] == "잘 모르겠음" or obs["stage"] == "미구분":
        return "확인 필요"
    if obs["perceived"] == "못 느꼈음" and (obs["intensity_5"] or obs["duration_seconds"]):
        return "상충"
    return None


def _name(key):
    return f"{key[0]}({key[1]})"


def _fields(obs):
    parts = ["감지 " + obs["perceived"], "선호 " + obs["preference"]]
    parts.extend(obs[k] for k in ("intensity", "weight", "duration") if obs[k])
    for key, (label, unit) in METRICS.items():
        if obs[key] is not None:
            parts.append(f"{label} {obs[key]}{unit}")
    parts.append(obs["source"])
    status = review(obs) or obs["quality"]
    if status:
        parts.append(status)
    return " · ".join(parts)


def _by_stage(item):
    groups = {}
    for o in item.observations:
        groups.setdefault((o["term"], o["stage"]), []).append(o)
    return groups


def research_notes(samples):
    """Count paired evidence at sample level. Do not pool scores across releases."""
    citrus = bitter = paired = body = 0
    for item in samples:
        valid = {key: rows[0] for key, rows in _by_stage(item).items()
                 if len(rows) == 1 and not review(rows[0])}
        aroma = valid.get(("감귤", "향"), {})
        taste = valid.get(("쓴맛", "맛"), {})
        has_aroma = aroma.get("intensity_5") is not None
        has_taste = taste.get("intensity_5") is not None
        citrus += has_aroma and aroma.get("preference_5") is not None
        paired += has_aroma and has_taste
        bitter += has_taste and taste.get("duration_seconds") is not None
        body += ("바디", "질감") in valid and ("탄산감", "질감") in valid
    result = ["", "연구에 참고할 수 있는 기록 · 같은 시료 안에서 확인한 항목"]
    if paired:
        result.append(f"  감귤 향과 쓴맛 강도 {paired}건 · 홉 향과 쓴맛의 관계(B3)")
    if citrus:
        result.append(f"  감귤 향 강도와 선호 {citrus}건 · 더 강할 때 더 좋아했는지 따로 비교")
    if bitter:
        result.append(f"  쓴맛 강도와 지속 시간 {bitter}건 · 쓴맛의 시간 변화(B4)")
    if body:
        result.append(f"  바디감과 탄산감 {body}건 · 질감 비교 후보")
    if not any((paired, citrus, bitter, body)):
        result.append("  공통 수치나 질감 기록이 부족합니다. 확인된 제품 정보와 개별 항목만 표시합니다.")
    result.append("  다음 단계 · 실험 조건과 레시피 버전 연결 전까지는 관찰 기록으로 유지합니다.")
    return result


def preview(export):
    samples = export.samples
    observations = [o for s in samples for o in s.observations]
    count = sum(bool(s.observations) for s in samples)
    batches = Counter(s.batch_group for s in samples if s.observations and s.batch_group is not None)
    flags = [name for name, flag in (("시연", export.demo), ("초안", export.draft)) if flag]
    held = sum(bool(review(o)) for o in observations)
    held_facts = sum(f["status"] in REVIEW for s in samples for f in s.facts.values())
    lines = [
        f"{export.schema} · " + ("·".join(flags) + " / 저장 불가" if flags else "개인 기록"),
        f"시료 {len(samples)}건 · 시음 {count}건 · 제품 정보만 {len(samples)-count}건 · 향미 항목 {len(observations)}개",
        f"시음 배치 {len(batches)}개 · 같은 배치 재시음 {sum(batches.values())-len(batches)}건"
        f" · 배치 미상 {count-sum(batches.values())}건",
        f"검토 필요 · 향미 {held}개 · 제품 정보 {held_facts}개",
    ]
    if observations:
        lines.append("수치가 없는 항목 · " + " · ".join(
            f"{METRICS[k][0]} {sum(o[k] is None for o in observations)}개" for k in SCALES))
    if export.schema == SENSORY:
        lines.append("JSON에는 제품 상세와 CSV 품질 표시가 없습니다. 누락된 정보는 추정하지 않습니다.")
    lines.append("이 파일 안에서만 비교합니다. 성분 예측 모델 학습과 안전성 판정에는 사용하지 않습니다.")
    if observations:
        lines.extend(research_notes(samples))
    for s in sorted(samples, key=lambda item: item.sample):
        batch = "배치 미상" if s.batch_group is None else f"배치 {s.batch_group}"
        summary = f"시료 {s.sample} · {s.category or '주종 미상'} · {batch}"
        lines.extend(["", summary if s.observations else summary + " · 제품 정보만"])
        for k in FACT_LABELS:
            if k not in s.facts:
                continue
            fact = s.facts[k]
            value = fact["value"]
            if isinstance(value, list):
                value = ", ".join(value)
            label = "값 보류" if value is None else str(value)
            lines.append(f"  {FACT_LABELS[k]}  {label} · {fact['status']} · {', '.join(fact['sources'])}")
        for o in s.observations:
            lines.append(f"  {_name((o['term'], o['stage']))}  {_fields(o)}")
    return "\n".join(lines)


def compare(export, first, second):
    """User-selected, within-file differences. Never infer time order or treatment."""
    index = {s.sample: s for s in export.samples}
    require(first != second and first in index and second in index, "서로 다른 시료 번호 두 개를 선택하세요.")
    a, b = index[first], index[second]
    require(a.observations and b.observations, "제품 정보만 있는 시료는 향미 비교에서 제외합니다.")
    if None in (a.batch_group, b.batch_group):
        relation = "배치 관계 미확인"
    elif a.batch_group == b.batch_group:
        relation = "같은 배치 재시음"
    else:
        relation = "서로 다른 배치 번호"
    lines = [f"시료 {first} → {second} · {relation} · 선택 순서 기준"]
    if export.demo or export.draft:
        lines.append("시연·초안 비교입니다. 실측 분석에서 제외합니다.")
    if not a.category or not b.category:
        lines.append("주종 미확인 · 동일 제품 여부를 확인하세요.")
    elif a.category != b.category:
        lines.append("주종이 달라 직접 비교에 주의하세요.")
    unknown, different = [], []
    for field, label in FACT_LABELS.items():
        if field == "category" or (field not in a.facts and field not in b.facts):
            continue
        x, y = (s.facts.get(field, {}).get("value") for s in (a, b))
        if x is None or y is None:
            unknown.append(label)
        elif (set(x) != set(y) if isinstance(x, list) else x != y):
            different.append(label)
    if different:
        lines.append("제품 정보가 다른 항목 · " + ", ".join(different))
    if unknown:
        lines.append("동일 조건인지 확인 불가 · " + ", ".join(unknown))
    left, right = _by_stage(a), _by_stage(b)
    differences = {}
    held = []
    for key in sorted(left.keys() | right.keys()):
        l, r = left.get(key, []), right.get(key, [])
        if len(l) != 1 or len(r) != 1 or review(l[0]) or review(r[0]):
            held.append(_name(key))
            continue
        before, after = l[0], r[0]
        values = []
        for field, (label, unit) in METRICS.items():
            x, y = before[field], after[field]
            if x is None or y is None:
                continue
            delta = y - x
            differences[key, field] = delta
            values.append(f"{label} {x}{unit} → {y}{unit} ({delta:+d}{'초' if unit == '초' else '점'})")
        if values:
            lines.append(f"{_name(key)}  " + " · ".join(values))
        else:
            held.append(_name(key))
    if not differences:
        lines.append("비교 가능한 공통 수치가 없습니다.")
    if held:
        lines.append("수치 비교 보류(누락·중복·검토 필요) · " + ", ".join(held))
    if any(term == "쓴맛" and field == "duration_seconds" for (term, _), field in differences):
        lines.append("쓴맛 지속 시간은 30초 시점의 쓴맛 강도와 별개입니다.")
    if (("감귤", "향"), "intensity_5") in differences and (("쓴맛", "맛"), "intensity_5") in differences:
        lines.append("다음 확인 항목 · 같은 조건의 감귤 향, 30초 뒤 쓴맛, 전체 선호")
    lines.append("시료 번호는 날짜나 대조군을 뜻하지 않습니다. 배합 변경 효과와 안전성은 미확인입니다.")
    return "\n".join(lines)
