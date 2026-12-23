"""Parse the two dig_drink v1 formats into file-scoped samples, never raw notes."""

import csv
import io
import json
import re
from dataclasses import dataclass, field
from pathlib import Path

from . import vocabulary as vocab

SENSORY = "dig_drink.sensory.v1"
ANALYSIS = "dig_drink.analysis.v1"
MAX_BYTES = 8 * 1024 * 1024
LABELS = {
    "term": vocab.TERMS,
    "stage": ("향", "맛", "질감", "여운", "미구분"),
    "perceived": ("미평가", "느꼈음", "못 느꼈음", "잘 모르겠음", "응답 혼재"),
    "preference": ("미평가", "좋았음", "중립", "아쉬웠음", "응답 혼재"),
    "intensity": (None, "강함", "보통", "약함"),
    "weight": (None, "가벼움", "중간", "무거움"),
    "duration": (None, "긺", "짧음"),
    "source": ("메모", "직접 평가", "메모+직접 평가"),
}
SCALES = {"intensity_5": 5, "preference_5": 5, "duration_seconds": 999}
OBS = (*LABELS, *SCALES)
QUALITY = ("상충", "확인 필요", "직접 평가", "혼합", "자동 추출")
REVIEW = {"추정", "상충", "범위 오류", "확인 필요"}
FACT_STATUS = REVIEW | {"카탈로그", "자동 추출", "자료 일치"}
FACT_SOURCE = {"연결 제품", "제품명 일치", "출시판 자료", "제품 표기", "메모"}
FACT_LABELS = {
    "category": "주종", "country": "생산국", "abv_pct": "도수(%)", "volume_ml": "용량(mL)",
    "vintage": "빈티지", "age_months": "숙성(개월)", "min_age_months": "최소 숙성(개월)",
    "ingredients": "원료", "casks": "숙성 캐스크", "finish_casks": "피니시 캐스크", "processes": "제조법",
}
FACT_TERMS = {
    "category": vocab.CATEGORY, "country": vocab.COUNTRY, "ingredients": vocab.INGREDIENTS,
    "casks": vocab.CASKS, "finish_casks": vocab.CASKS, "processes": vocab.PROCESSES,
}
BOUNDS = {"abv_pct": (0, 100), "volume_ml": (1, 100000), "vintage": (1000, 2199),
          "age_months": (1, 2400), "min_age_months": (1, 2400)}
COLUMNS = (
    "schema", "demo", "draft", "sample", "batch_group", "row_type", "category",
    "term", "stage", "perceived", "preference", "intensity", "intensity_5", "preference_5",
    "weight", "duration", "duration_seconds", "source", "quality",
    *(k for k in FACT_LABELS if k != "category"),
    *(k + suffix for k in FACT_LABELS for suffix in ("_source", "_status")),
)


@dataclass
class Sample:
    sample: int
    batch_group: int | None
    category: str | None
    observations: list[dict] = field(default_factory=list)
    facts: dict = field(default_factory=dict)


@dataclass
class Export:
    schema: str
    demo: bool
    draft: bool
    samples: list[Sample]


class InvalidExport(ValueError):
    """Messages may identify a position or a known field but never include the input."""


def require(condition, message):
    if not condition:
        raise InvalidExport(message)


def _object(pairs):
    result = dict(pairs)
    require(len(result) == len(pairs), "JSON에 중복된 필드가 있습니다.")
    return result


def _uint(text):
    require(re.fullmatch(r"[0-9]{1,10}", text), "정수 형식을 확인하세요.")
    return int(text)


def _sample(number, batch, category):
    require(type(number) is int and 0 < number <= 2147483647, "시료 번호 오류")
    require(batch is None or (type(batch) is int and 0 < batch <= 2147483647), "배치 그룹 오류")
    require(category is None or (type(category) is str and category in vocab.CATEGORY), "주종 오류")
    return Sample(number, batch, category)


def _observation(data, quality=None):
    require(type(data) is dict, "관찰 항목 형식 오류")
    # Early sensory.v1 exports did not carry numeric preference.
    item = {"preference_5": None, **data}
    require(item.keys() == set(OBS), "관찰 항목의 필드가 일치하지 않습니다.")
    for key, choices in LABELS.items():
        val = item[key]
        require((val is None or type(val) is str) and val in choices, f"{key} 허용값 오류")
    for key, maximum in SCALES.items():
        val = item[key]
        require(val is None or (type(val) is int and 0 <= val <= maximum), f"{key} 범위 오류")
    return {**item, "quality": quality}


def _json(text):
    data = json.loads(text, object_pairs_hook=_object)
    require(type(data) is dict and set(data) == {"schema", "demo", "draft", "samples"},
            "JSON 파일 필드 오류")
    require(data["schema"] == SENSORY, "지원하지 않는 JSON 버전입니다.")
    require(type(data["demo"]) is bool and type(data["draft"]) is bool, "시연·초안 표시 오류")
    require(type(data["samples"]) is list and data["samples"], "시료 목록이 비어 있거나 잘못됐습니다.")
    samples = {}
    for i, row in enumerate(data["samples"], 1):
        try:
            require(type(row) is dict and set(row) == {"sample", "batch_group", "category", "observations"},
                    "시료 필드 오류")
            item = _sample(row["sample"], row["batch_group"], row["category"])
            require(item.sample not in samples, "시료 번호 중복")
            obs = row["observations"]
            require(type(obs) is list and obs, "시음 항목이 없습니다.")
            item.observations = [_observation(o) for o in obs]
            samples[item.sample] = item
        except InvalidExport as exc:
            raise InvalidExport(f"JSON {i}번째 시료 · {exc}") from None
    return Export(SENSORY, data["demo"], data["draft"], list(samples.values()))


def _fact_value(key, text):
    if key in BOUNDS:
        if key == "abv_pct":
            require(re.fullmatch(r"[0-9]{1,3}(?:\.[0-9]{1,16})?", text), "도수 형식 오류")
            value = float(text)
        else:
            value = _uint(text)
        lo, hi = BOUNDS[key]
        require(lo <= value <= hi, f"{key} 범위 오류")
        return value
    values = text.split(" | ")
    require(all(v in FACT_TERMS[key] for v in values), f"{key} 허용값 오류")
    if key in ("category", "country"):
        require(len(values) == 1, f"{key} 중복")
        return values[0]
    return values


def _facts(row):
    facts = {}
    for key in FACT_LABELS:
        value, status, sources = row[key], row[key + "_status"], row[key + "_source"]
        if not status and not sources:
            # category can also be supplied by the sample itself.
            require(not value or key == "category", f"{key} 근거 누락")
            continue
        sources = sources.split(" | ")
        require(status in FACT_STATUS and all(s in FACT_SOURCE for s in sources), f"{key} 근거 오류")
        require((not value) == (status in REVIEW), f"{key} 상태와 값 불일치")
        facts[key] = {"status": status, "sources": sources,
                      "value": _fact_value(key, value) if value else None}
    return facts


def _csv(text):
    reader = csv.reader(io.StringIO(text, newline=""), strict=True)
    header = next(reader, [])
    require(len(header) == len(COLUMNS) and set(header) == set(COLUMNS),
            "분석 CSV 헤더가 다릅니다. 원본 내보내기 파일을 확인하세요.")
    samples = {}
    flags = None
    for values in reader:
        try:
            require(len(values) == len(header), "열 수 오류")
            row = dict(zip(header, values))
            require(row["schema"] == ANALYSIS, "지원하지 않는 CSV 버전입니다.")
            current = row["demo"], row["draft"]
            require(all(v in ("0", "1") for v in current) and flags in (None, current), "시연·초안 표시 오류")
            flags = current
            batch = _uint(row["batch_group"]) if row["batch_group"] else None
            item = _sample(_uint(row["sample"]), batch, row["category"] or None)
            item.facts = _facts(row)
            previous = samples.get(item.sample)
            if row["row_type"] == "product":
                require(previous is None and item.facts and not any(row[k] for k in (*OBS, "quality")),
                        "제품 전용 행에 중복 또는 시음 정보가 있습니다.")
            else:
                require(row["row_type"] == "observation" and row["quality"] in QUALITY,
                        "행 유형 또는 품질 표시 오류")
                if previous is not None:
                    require(previous.observations and previous.batch_group == item.batch_group
                            and previous.category == item.category and previous.facts == item.facts,
                            "같은 시료의 배치 또는 제품 정보가 일치하지 않습니다.")
                    item = previous
                obs = {k: row[k] or None for k in OBS}
                for key in SCALES:
                    if obs[key] is not None:
                        obs[key] = _uint(obs[key])
                item.observations.append(_observation(obs, row["quality"]))
            samples[item.sample] = item
        except InvalidExport as exc:
            raise InvalidExport(f"CSV {reader.line_num}행 · {exc}") from None
    require(samples, "빈 CSV입니다.")
    return Export(ANALYSIS, flags[0] == "1", flags[1] == "1", list(samples.values()))


def parse(data: bytes) -> Export:
    require(0 < len(data) <= MAX_BYTES, "빈 파일이거나 8 MiB를 초과합니다.")
    try:
        text = data.decode("utf-8-sig")
        return _json(text) if text.lstrip().startswith(("{", "[")) else _csv(text)
    except InvalidExport:
        raise
    except (ValueError, csv.Error, RecursionError):
        raise InvalidExport("UTF-8 JSON 또는 CSV 문법을 확인하세요.") from None


def read_export(path: Path) -> Export:
    require(not str(path).startswith(("\\\\", "//")) and not str(path.resolve()).startswith("\\\\"),
            "이 PC에 저장한 파일을 선택하세요.")
    with path.open("rb") as stream:
        return parse(stream.read(MAX_BYTES + 1))
