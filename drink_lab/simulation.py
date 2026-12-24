"""Three independent virtual comparisons. Never transfer a panel score to a personal scale."""

import json
from dataclasses import dataclass
from math import isfinite
from pathlib import Path

from . import evidence, harmony
from .intake import require
from .signals import IRRITANTS, by_stage, review

LAGER = json.loads(Path(__file__).with_name("lagers_2024.json").read_text(encoding="utf-8"))
VARIETIES = tuple(LAGER["varieties"])
METHODS = ("끓임만", "드라이호핑 추가")
WARNING = "가상 비교용입니다. 제조 지시나 안전성 판정에는 사용할 수 없습니다."

# Lafontaine & Shellhammer (2018), doi:10.1002/jib.517, Table 3.
# Treatment rates (g/hL) and least-squares means on the original 0–15 scale.
DOSES = (0, 200, 386, 800, 1600)
AROMA = {"전체 홉 향": (3.0, 6.3, 8.1, 10.4, 12.3),
         "감귤 향": (1.9, 4.4, 5.8, 7.1, 7.0),
         "허브·차 향": (2.5, 4.3, 5.7, 7.4, 10.4)}


@dataclass(frozen=True)
class Metric:
    name: str
    base: float
    candidate: float
    unit: str
    interaction: float | None = None

    @property
    def change(self):
        return self.candidate - self.base


@dataclass(frozen=True)
class Scenario:
    title: str
    caption: str
    metrics: tuple
    notes: tuple

    def report(self):
        lines = [self.title, self.caption, ""]
        for m in self.metrics:
            diff = round(m.change, 8) or 0
            text = f"{m.name}   {m.base:.2f} → {m.candidate:.2f} {m.unit}   ({diff:+.2f})"
            if m.interaction is not None:
                text += f"   교호작용 {round(m.interaction, 8) or 0:+.2f}"
            lines.append(text)
        return "\n".join([*lines, "", *self.notes, WARNING])


def _check(value, maximum):
    require(type(value) in (float, int) and 0 <= value <= maximum and isfinite(value),
            f"0~{maximum} 범위의 유한한 숫자를 입력하세요.")


def _interpolate(x, values):
    for n, endpoint in enumerate(DOSES[1:]):
        if x <= endpoint:
            fraction = (x - DOSES[n]) / (endpoint - DOSES[n])
            return values[n] + fraction * (values[n+1] - values[n])
    raise ValueError("Outside study range")


def cascade(before, after):
    for x in (before, after):
        _check(x, DOSES[-1])
    metrics = tuple(Metric(k, _interpolate(before, v), _interpolate(after, v), "/15")
                    for k, v in AROMA.items())

    def label(x):
        return f"{x:g} g/hL · " + ("연구 평균" if x in DOSES else "구간 선형 보간")

    source = evidence.BY_CODE["B6"]
    return Scenario("캐스케이드 홉 양과 향 · B6", f"{label(before)} → {label(after)}", metrics,
                    (source.scope, source.finding, "측정 지점 0, 200, 386, 800, 1600 g/hL. 구간 밖 계산은 보류합니다.",
                     source.limit, source.location + " · " + source.reference))


def lager(before, start, after, end):
    require(before in VARIETIES and after in VARIETIES and start in METHODS and end in METHODS,
            "논문에 있는 홉 품종과 공정을 선택하세요.")

    def index(variety, method):
        return METHODS.index(method) * len(VARIETIES) + VARIETIES.index(variety)

    i, j, k, l = index(before, start), index(after, start), index(before, end), index(after, end)
    metrics = []
    for group, unit in (("sensory", "/5"), ("ug_per_l", "µg/L")):
        for key, y in LAGER[group].items():
            interaction = y[l]-y[k]-y[j]+y[i] if i != j and i != k else None
            metrics.append(Metric(key, y[i], y[l], unit, interaction))
    return Scenario("라거 · 홉 품종과 공정의 6개 연구 조건 · B7",
                    f"{before} / {start} → {after} / {end}", tuple(metrics),
                    ("표 3·4의 패널 및 분석 평균 비교입니다. 작은 차이가 유의한 효과를 의미하지 않습니다.",
                     "교호작용은 두 공정에서의 품종 차이를 뺀 값입니다. 두 조건을 모두 바꾸면 표시합니다.",
                     "40초 쓴맛은 그 시점의 강도입니다. 성분 농도에서 체감 향이나 선호를 환산하지 않습니다.",
                     f"Mikyška 외 (2024) · {LAGER['source']} · CC BY-SA 4.0"))


def _measurements(sample, scores):
    harmony.validate(scores)
    out = {}
    for (term, stage), items in by_stage(sample).items():
        if len(items) != 1 or review(items[0]) or items[0]["perceived"] == "미평가":
            continue
        o = items[0]
        axis = "자극" if stage == "질감" and term in IRRITANTS else stage
        if o["intensity_5"] is not None:
            out[f"{axis} · {term}", "/5"] = o["intensity_5"]
        if o["duration_seconds"] is not None:
            out[f"{axis} · {term} 지속", "초"] = o["duration_seconds"]
    for key, rating in scores.items():
        out[harmony.RATINGS[key], "/5"] = rating
    return out


def personal(export, ballots, numbers, material, process):
    """Bilinear interpolation within four explicitly assigned, observed settings."""
    _check(material, 100)
    _check(process, 100)
    require(len(numbers) == len(set(numbers)) == 4, "기준·원료만·공정만·둘 다의 시료 네 개를 다르게 고르세요.")
    samples = [harmony.tasting(export, n) for n in numbers]
    require(samples[0].category and len({s.category for s in samples}) == 1,
            "주종이 확인된 같은 주종의 시료만 사용할 수 있습니다.")
    groups = {s.batch_group for s in samples}
    require(None not in groups and len(groups) == 4, "배치 번호가 확인된 서로 다른 네 배치가 필요합니다.")
    measurements = [_measurements(s, ballots.get(s.sample, {})) for s in samples]
    common = set.intersection(*map(set, measurements))
    require(common, "네 시료에 함께 기록된 검증 가능한 수치가 없습니다.")
    x, z = material/100, process/100
    metrics = []
    for key in sorted(common):
        a, b, c, d = (m[key] for m in measurements)
        interaction = d - b - c + a
        value = a + (b-a)*x + (c-a)*z + interaction*x*z
        metrics.append(Metric(key[0], a, value, key[1], interaction))
    excluded = len(set.union(*map(set, measurements)) - common)
    tag = "관찰 지점" if x in (0, 1) and z in (0, 1) else "가정에 따른 이중 선형 보간"
    kind = "가상 예시·초안" if export.demo or export.draft else "로컬 기록"
    return Scenario(f"시료 네 개로 비교 · {kind} · {tag}",
                    f"원료 변화 {material:g}% / 공정 변화 {process:g}% · 시료 순서 " + " / ".join(map(str, numbers)),
                    tuple(metrics),
                    (f"네 조건에 공통으로 있는 항목만 사용했습니다. 일부 조건에서 빠진 항목 {excluded}개.",
                     "0%는 기준 수준, 100%는 선택한 변경 수준입니다. 배합비나 도수 자체를 뜻하지 않습니다.",
                     "교호작용은 전체 범위의 두 변화가 겹친 차이입니다. 중간값은 연속적인 조건에만 적용하세요.",
                     "시료 배정은 사용자 가정입니다. 반복이 없는 네 관찰로 인과 효과와 오차를 확정할 수 없습니다."))


def example():
    from .fusion_demo import _observation
    from .intake import Export, Sample, SENSORY
    samples = []
    for n, (a, t, h) in enumerate(((2, 4, 3), (4, 4, 2), (2, 2, 2), (5, 3, 1)), 1):
        obs = [_observation("향", "감귤", a), _observation("맛", "쓴맛", t), _observation("질감", "알싸함", h)]
        samples.append(Sample(n, n, "맥주", obs))
    return Export(SENSORY, True, False, samples)
