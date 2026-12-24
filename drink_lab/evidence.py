"""Rebuild a small read-only SQLite index from curated, attributed research notes."""

import re
import sqlite3
from contextlib import closing
from dataclasses import dataclass
from unicodedata import normalize


@dataclass(frozen=True)
class Study:
    code: str
    title: str
    category: str
    reference: str
    location: str
    scope: str
    finding: str
    limit: str
    descriptors: str
    compounds: str


# Korean summaries and search terms, not abstracts or personal tasting data.
STUDIES = (
    Study("B1", "맥주 성분과 관능 예측 · Nature Communications 2024", "맥주",
          "https://doi.org/10.1038/s41467-024-46346-0", "S1·S4 / Zenodo 23765927 v5",
          "벨기에 맥주 250종의 성분과 관능 평가",
          "여러 분석값을 함께 사용해 감각과 선호를 예측했다. Lab은 이 중 감귤 향과 쓴맛을 별도로 검증했다.",
          "제품 사이의 예측 성능을 원료 변경의 효과로 바꾸지 않는다.",
          "감귤 홉 쓴맛 산미 바디 선호", "리날룰 게라니올 젖산 에탄올"),
    Study("B2", "저도수 맥주의 알코올감 · Nature Communications 2026", "맥주",
          "https://doi.org/10.1038/s41467-026-79234-w", "공개 관능·성분표 / Zenodo 23353985",
          "맥주 174종의 성분과 패널 평가",
          "바디감, 향, 알코올감이 전체 인상에 함께 관여했다.",
          "체감 알코올과 실제 도수, 입안의 열감을 따로 기록해야 한다.",
          "알코올 자극 화끈거림 바디 탄산감 저도수", "에탄올 글리세롤 이산화탄소"),
    Study("B3", "홉 향과 쓴맛의 상호작용 · Oladokun 외 2016", "맥주",
          "https://doi.org/10.1016/j.foodres.2016.05.018", "초록 · 향 추출물과 코집게 조건",
          "기본 쓴맛 수준을 달리한 맥주에 홉 향 추출물을 적용",
          "기본 쓴맛이 낮을 때 홉 향이 있는 시료의 쓴맛이 더 강하게 느껴졌다.",
          "감귤 향 한 종류나 실제 홉 투입량의 효과로 환산할 수 없다.",
          "홉 감귤 쓴맛 여운 향미 상호작용", ""),
    Study("B4", "홉 쓴맛 성분과 시간 변화 · Oladokun 외 2016", "맥주",
          "https://doi.org/10.1016/j.foodchem.2016.03.023", "초록 · PMID 27006233",
          "라거 34종의 성분 분석 후 10종 관능 비교",
          "성분 구성이 다른 제품에서 쓴맛이 느껴지는 시간 양상도 달랐다.",
          "IBU만으로 쓴맛의 지속 시간이나 특정 시점의 강도를 계산할 수 없다.",
          "쓴맛 떫은맛 여운 지속 시간 IBU", "이소알파산 폴리페놀"),
    Study("B5", "모노테르펜과 감귤 향 · Takoi 외 2010", "맥주",
          "https://doi.org/10.1002/j.2050-0416.2010.tb00428.x", "초록 · 향기 성분의 병용",
          "리날룰이 있는 조건에서 게라니올과 β-시트로넬롤 비교",
          "감귤 향을 해석할 때 세 성분의 조합을 함께 살필 근거가 있다.",
          "감귤 향만으로 세 성분의 농도나 쓴맛의 변화를 역산하지 않는다.",
          "감귤 홉 향 상호작용", "리날룰 게라니올 β-시트로넬롤"),
    Study("B6", "캐스케이드의 향 변화 · Lafontaine·Shellhammer 2018", "맥주",
          "https://doi.org/10.1002/jib.517", "표 3·4 / 그림 1 · 정적 드라이호핑",
          "2015년산 캐스케이드, 무홉 기초 맥주, 5개 조건",
          "홉 양에 따라 전체 홉 향과 허브·차 향이 증가했다. 감귤 향은 상단 두 조건의 차이가 뚜렷하지 않았다.",
          "이 연구의 관능 항목은 향이다. 쓴맛, 타 품종, 끓임 공정으로 외삽하지 않는다.",
          "감귤 허브 홉 홍차 캐스케이드 드라이호핑", "리날룰 미르센"),
    Study("B7", "라거 홉 품종과 공정 · Mikyška 외 2024", "맥주",
          "https://doi.org/10.18832/kp2024.70.943", "표 3·4 / 관능평가 방법 · CC BY-SA 4.0",
          "Saaz·Boomerang·Gaia, 끓임과 드라이호핑 추가 조건의 3년 시험",
          "품종과 공정별로 휘발성 성분과 초기·15초·40초의 쓴맛, 단맛, 바디감을 비교할 수 있다.",
          "작은 평균 차이는 유의한 효과를 보장하지 않는다. 40초 강도는 지속 시간이 아니다.",
          "홉 쓴맛 단맛 바디 여운 드라이호핑 사츠 자츠 부메랑 가이아 Saaz Boomerang Gaia",
          "리날룰 게라니올 미르센"),
    Study("B8", "역삼투와 향미 · Ramsey 외 2021", "맥주",
          "https://doi.org/10.1016/j.fochx.2021.100121", "초록 · PMID 34189455",
          "스타우트와 라거의 역삼투 탈알코올 전후 비교",
          "두 주종의 휘발성 성분, 쓴맛, 도수와 관능 변화를 따로 대조했다.",
          "물로 희석하거나 다른 방법으로 도수를 낮춘 결과에 그대로 적용할 수 없다.",
          "저도수 역삼투 바디 쓴맛", "에탄올 폴리페놀"),
    Study("E4", "위스키 희석과 향 방출 · Foods 2023", "위스키",
          "https://doi.org/10.3390/foods12061276", "초록 · 희석별 성분과 패널 평가",
          "위스키 25종을 분석하고 그중 6종을 관능 평가",
          "희석에 따른 휘발성 성분과 사람이 구별하는 향을 각각 관찰했다.",
          "일정 비율로 도수가 변해도 향의 강도가 같은 비율로 변한다고 볼 수 없다.",
          "희석 오크 바닐라 피트 스모키 알코올 향", "에탄올"),
    Study("C1", "에탄올 농도와 화끈거림 · Nolden·Hayes 2015", "공통",
          "https://doi.org/10.1007/s12078-015-9196-5", "초록 · PMID 27594968",
          "성인 100명의 에탄올 수용액 감각 평가",
          "농도에 따라 우세한 감각이 쓴맛에서 화끈거림으로 달라졌다.",
          "복합 음료에서 원인을 판정할 도수 경계값이나 개인의 안전 기준으로 쓸 수 없다.",
          "알코올 자극 화끈거림 칼칼함 따끔거림 매운맛 쓴맛", "에탄올"),
    Study("C2", "화학적 자극 감각과 수용체 · TRPs in Taste and Chemesthesis", "공통",
          "https://pmc.ncbi.nlm.nih.gov/articles/PMC4667542/", "리뷰 · TRPV1",
          "화학 자극 감각의 기전과 여러 자극 물질",
          "고추와 후추의 자극 성분은 일부 감각 경로를 공유한다.",
          "알싸한 느낌만으로 원료나 특정 화합물을 식별할 수 없다.",
          "후추 고추 향신료 자극 매운맛 얼얼함 알싸함 칼칼함 따끔거림 화끈거림 화한 느낌", "캡사이신 피페린"),
    Study("C3", "후추 향과 로툰돈 · Wood 외 2008", "와인",
          "https://pubmed.ncbi.nlm.nih.gov/18461961/", "초록 · 포도와 와인",
          "시라즈 포도와 와인의 후추 계열 향 비교",
          "포도 유래 로툰돈도 후추 향에 기여할 수 있다.",
          "후추 첨가나 구강 자극을 입증하지 않는다.", "후추 향신료 포도 매운 향", "로툰돈"),
)

ALIASES = {"에탄올": "ethanol 도수 ABV", "리날룰": "linalool 리나룰", "게라니올": "geraniol 제라니올",
           "β-시트로넬롤": "citronellol 시트로넬롤", "미르센": "myrcene 미르센",
           "폴리페놀": "polyphenols", "이소알파산": "iso-alpha iso-α isoalpha",
           "글리세롤": "glycerol 글리세린", "이산화탄소": "CO2", "젖산": "lactic acid",
           "캡사이신": "capsaicin", "피페린": "piperine", "로툰돈": "rotundone"}


BY_CODE = {s.code: s for s in STUDIES}


def _norm(s):
    return normalize("NFKC", s).casefold()


def build():
    """Public sources only. Each launch rebuilds the in-memory index, never the notebook."""
    db = sqlite3.connect(":memory:")
    db.executescript("""
        CREATE TABLE study(code TEXT PRIMARY KEY, category TEXT, searchable TEXT);
        CREATE TABLE chemical(name TEXT PRIMARY KEY, aliases TEXT);
        CREATE TABLE link(code TEXT REFERENCES study, name TEXT REFERENCES chemical,
                          PRIMARY KEY (code, name));
    """)
    db.executemany("INSERT INTO chemical VALUES(?,?)", ALIASES.items())
    for item in STUDIES:
        keys = item.compounds.split()
        # Exclude warnings, e.g. "bitterness was not measured", from topic matches.
        body = " ".join((item.code, item.title, item.category, item.reference, item.location,
                         item.scope, item.finding, item.descriptors, item.compounds,
                         *(ALIASES[k] for k in keys)))
        db.execute("INSERT INTO study VALUES(?,?,?)", (item.code, item.category, _norm(body)))
        db.executemany("INSERT INTO link VALUES(?,?)", [(item.code, k) for k in keys])
    db.commit()
    db.execute("PRAGMA query_only=ON")
    return db


def search(query="", category=""):
    words = [w for w in re.split(r"[\s,·+/]+", _norm(query)) if w]
    terms = [re.sub(r"(?<=.)(과|와)$", "", w) if w not in ("사과", "결과") else w for w in words]
    if len(terms) > 20:
        return []
    sql = "SELECT code FROM study WHERE (?='' OR category IN (?, '공통'))"
    sql += " AND instr(searchable, ?) > 0" * len(terms)
    with closing(build()) as db:
        matches = {row[0] for row in db.execute(sql, (category, category, *terms))}
    return [s for s in STUDIES if s.code in matches]


def related(category, terms):
    """Match explicit descriptors to compatible studies, not inferred molecules."""
    scored = [(sum(f" {k} " in f" {s.descriptors} " for k in set(terms)), s) for s in STUDIES
              if s.category in (category, "공통")]
    return [s for count, s in sorted(scored, key=lambda r: -r[0]) if count]


def render(s):
    return "\n".join([f"{s.code} · {s.title}  [{s.category}]", s.scope, s.finding,
                      f"관련 성분  {s.compounds or '특정 분자에 한정하지 않음'}",
                      "적용 한계  " + s.limit, s.location, s.reference])
