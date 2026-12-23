# 향미 연구 근거와 오픈소스 선택

2026년 12월 23일 기준. [개발 일정](../ROADMAP.md) · [공개 데이터 예비 실험](../experiments/README.md) · [향 보존·질감·식품 안전에 관한 후속 연구](FLAVOR_TWIN.md)

첫 질문은 **감귤 향을 살리면서 마신 뒤에 남는 쓴맛을 줄일 방법이 있는가**다. 연구마다 바꾼 조건과 측정한 결과가 다르다. 아래 표의 적용 범위까지 함께 보관한다. 초록과 공개 설명으로 확인한 논문은 수치 규칙으로 승격하기 전에 원문 표와 방법을 추가 대조한다.

## 1. 먼저 적용할 연구

| ID | 논문과 자료 | 확인한 내용 | 개발에 반영할 결정 |
| --- | --- | --- | --- |
| B1 | [2024, Nature Communications · 맥주의 성분과 향미 예측](https://www.nature.com/articles/s41467-024-46346-0) · [자료 v5](https://zenodo.org/records/23765927) | 벨기에 맥주 250종의 화학 분석, 훈련 패널, 소비자 평가를 연계했다. 모델이 지목한 성분을 이용한 별도 검증도 수행했다. | 제품 간 연관성, 모델 예측, 직접 변경한 시험을 별도 근거로 저장한다. 공개 S1·S4를 첫 예측 과제로 사용했다. |
| B2 | [2026, Nature Communications · 알코올감을 구성하는 감각](https://www.nature.com/articles/s41467-026-79234-w) · [공개 자료](https://zenodo.org/records/23353985) | 174종 중 비알코올군 38종을 포함한다. 향, 질감, 온감이 서로 다른 역할을 했다. | `ABV`, 체감 알코올, 바디감, 온감을 구분한다. 공개 표의 Alcohol과 Body fullness를 다음 대상 후보로 둔다. 온감은 별도 측정값이 있을 때만 평가한다. |
| B3 | [Oladokun 외, 2016 · 홉 향과 쓴맛의 시간적 변화](https://doi.org/10.1016/j.foodres.2016.05.018) | 초기 쓴맛 수준에 따라 홉 향 추출물이 쓴맛의 강도와 성격에 미치는 효과가 달랐다. | 감귤 향이 강해져도 쓴맛이 남을 가능성을 함께 보여 준다. 향 추출물 시험을 끓임 종료 시점의 홉 증량 계수로 쓰지 않는다. |
| B4 | [Oladokun 외, 2016 · 홉 쓴맛 성분과 폴리페놀](https://pubmed.ncbi.nlm.nih.gov/27006233/) | 성분 분포가 다른 맥주 10종에서 즉각적이거나 점차 강해지는 등 쓴맛의 양상이 달랐다. | 분석값, 최초 강도, 이후 강도, 지속 시간, 거친 느낌을 분리한다. IBU 한 값으로 여운을 추정하지 않는다. |
| B5 | [Takoi 외, 2010 · 감귤 향 성분의 상호작용](https://doi.org/10.1002/j.2050-0416.2010.tb00428.x) | 리날룰이 있는 조건에서 게라니올과 β-시트로넬롤을 함께 보아야 할 이유를 제시했다. | 세 성분을 예비 비교에 포함했다. 이후에는 개별 성분 제거와 상호작용항 추가를 각각 평가한다. 이성질체가 불명확하면 원문 이름을 유지한다. |
| B6 | [Lafontaine·Shellhammer, 2018 · 캐스케이드 드라이호핑](https://doi.org/10.1002/jib.517) | 반복한 파일럿 시험에서 투입량과 감각·분석 결과의 관계가 비선형이었다. | 투입 방법과 로트를 필수 조건으로 둔다. 드라이호핑 연구로 끓임 투입 효과를 확정하거나 투입량 증감률을 향미 증감률로 옮기지 않는다. |

**첫 근거 카드의 예** — B3의 대상은 맥주, 변경 변수는 홉 향 추출물, 비교 조건은 기본 쓴맛 수준, 결과는 지각된 쓴맛의 강도와 성격이다. 페일 에일의 마지막 홉 양을 바꾸는 요청에는 ‘간접 근거’로 연결한다. 사용자에게는 “향을 바꾸면 쓴맛이 더 강하게 느껴질 수도 있어 두 항목을 함께 평가합니다”라고 표시한다. 배합량, 점수, 확률은 비워 둔다.

## 2. 후속 연구와 시작 조건

| ID | 연구 | 언제, 어디에 적용할지 |
| --- | --- | --- |
| E1 | [칵테일 7종의 혼합비와 쌍대 선호](https://www.sciencedirect.com/science/article/abs/pii/S095032931830973X) | 두 시료 중 어느 쪽을 선호하는지 수집할 때 참고한다. 비율 합이 1인 블렌딩과 독립적으로 바꿀 수 있는 홉 양을 서로 다른 실험으로 처리한다. |
| E2 | [Daulton 외, NeurIPS 2021 · 잡음이 있는 다목적 베이지안 최적화](https://proceedings.neurips.cc/paper/2021/hash/11704817e347269b7254e744b5e22dac-Abstract.html) | 서로 다른 배합과 독립 반복이 늘면 다음 실험 후보를 고르는 데 활용한다. 실제 시음에 앞서 같은 횟수의 격자·무작위 탐색과 비교한다. |
| E3 | [Lee 외, Science 2023 · 분자 구조와 냄새의 관계](https://pubmed.ncbi.nlm.nih.gov/37651511/) | 개별 향기 분자를 검색하고 미지 성분의 설명 후보를 찾는 용도다. 단일 분자의 냄새에서 혼합 음료의 맛과 선호를 바로 계산하지 않는다. |
| E4 | [2023, Foods · 위스키 희석과 휘발성 성분](https://www.mdpi.com/2304-8158/12/6/1276) | 25종의 성분 분석과 6종의 패널 평가 범위를 구분한다. 동일 원액의 희석 조건별 향을 비교하는 두 번째 주종 실험에 활용한다. |
| E5 | [2024, Communications Chemistry · 위스키 분자 조성과 향 예측](https://www.nature.com/articles/s42004-024-01373-2) | 미국·스코틀랜드 위스키 16종의 연구다. 원산지 구분과 향 묘사 예측을 분리하고, 소표본 결과를 다른 원액의 품질 점수로 사용하지 않는다. |
| E6 | [2025, 한국식품저장유통학회 · 시판 막걸리 향기 연구](https://www.ekosfop.or.kr/archive/view_article?pid=kjfp-32-2-301) | 6종에 대한 관능 특성 10개와 GC-MS·GC-O·향기활성값을 국내 주류용 용어집에 반영한다. 역치와 농도의 단위, 측정 매질이 일치할 때만 향기활성값을 계산한다. |
| E7 | [2025, IEEE · 맥주 제조 공정 샘플링의 디지털 트윈](https://ieeexplore.ieee.org/abstract/document/11273266) · [공개 원고](https://arxiv.org/abs/2508.18452) | 실제 시료와 측정값을 대응시키는 방법만 참고한다. 향미 개선의 검증은 [같은 원액에서 조건을 바꾼 시험](FLAVOR_TWIN.md)으로 진행한다. |

실험 설계에는 NIST의 [두 수준 완전요인 실험](https://www.itl.nist.gov/div898/handbook/pri/section3/pri3331.htm)과 [블록 설계](https://www.itl.nist.gov/div898/handbook/pri/section3/pri332.htm)를 참고한다. 저장소에서 제안한 시간 간격·평가 기준·개발 일정은 프로젝트에서 검증할 선택이다.

## 3. 오픈소스 도입 순서

표의 라이선스는 소스 저장소 또는 배포본의 표기다. 데이터셋, 모델 가중치, 개별 제품 설명의 이용 조건은 별도로 기록한다. 첫 실행에 사용한 패키지는 [별도 환경 파일](../experiments/requirements.txt)에 고정했다.

| 단계 | 도구 · 라이선스 | 구체적인 사용처와 판단 |
| --- | --- | --- |
| 사용함 | [openpyxl](https://pypi.org/project/openpyxl/3.1.5/) MIT · [NumPy](https://github.com/numpy/numpy/blob/main/LICENSE.txt) BSD-3-Clause | 2024년 통합문서를 읽기 전용으로 열어 키를 맞추고 수치와 결측을 검사했다. CSV는 표준 라이브러리를 쓴다. |
| 사용함 | [scikit-learn](https://github.com/scikit-learn/scikit-learn) BSD-3-Clause | [그룹 단위 검증](https://scikit-learn.org/1.7/modules/cross_validation.html), 표준화, Ridge를 실행했다. 다음에는 같은 분할에서 ExtraTrees를 비교한다. |
| 사용함 | [SQLite](https://sqlite.org/copyright.html) 퍼블릭 도메인 · [FTS5](https://sqlite.org/fts5.html) | 로컬 근거 목록과 한국어 검색에 사용한다. Python 내장 SQLite에서 FTS5 검색을 시험했다. 공개 근거와 개인 기록은 DB 파일을 분리한다. |
| 1차 | [SciPy](https://github.com/scipy/scipy) BSD-3-Clause | 독립 블록 단위 재표집과 [선형 제약 검사](https://docs.scipy.org/doc/scipy/reference/optimize.linprog-highs.html)에 활용한다. 단순 고정량은 먼저 정수 단위로 검사한다. |
| 1차 | [BeerJSON](https://github.com/beerjson/beerjson) MIT · [DotBeer](https://github.com/Brewken/DotBeer) MPL-2.0 | 배합 가져오기는 BeerJSON부터 한다. 실측 이력 구조는 DotBeer를 참고한다. 두 형식의 원본 파일은 로컬에만 둔다. |
| 반복 자료 확보 후 | [statsmodels](https://github.com/statsmodels/statsmodels) BSD-3-Clause | 여러 제조 배치와 시음자의 반복 관측을 [혼합효과 모형](https://www.statsmodels.org/stable/mixed_linear.html)으로 비교한다. 한 사람의 반복 응답을 여러 사람으로 세지 않는다. |
| 비선형 모델 검증 후 | [SHAP](https://github.com/shap/shap) MIT | 검증 표본에서 어떤 입력이 모델 출력을 움직였는지 표시한다. 입력값을 직접 바꿨을 때의 효과는 실험 결과로만 판단한다. |
| 분자 검색 확장 | [RDKit](https://github.com/rdkit/rdkit) BSD-3-Clause · [Pyrfume](https://github.com/pyrfume/pyrfume) MIT | 구조가 확인된 성분의 이성질체와 별칭을 검토하고 냄새 설명 후보를 찾는다. [개별 데이터 출처](https://github.com/pyrfume/pyrfume-data)마다 사용 범위를 확인한다. |
| 배합 후보가 많아진 뒤 | [BoTorch](https://github.com/meta-pytorch/botorch) MIT | [다목적 최적화](https://botorch.org/docs/multi_objective)의 qLogNEHVI를 소규모 후보 대조 실험에만 사용한다. PyTorch는 선택 의존성으로 둔다. |
| 계측 연동 | [Eclipse Paho MQTT Python](https://github.com/eclipse-paho/paho.mqtt.python/blob/master/LICENSE.txt) EPL-2.0 또는 EDL-1.0 | 시계열 CSV 재생부터 개발하고 실제 센서가 연결될 때만 메시지를 구독한다. 장치 제어는 첫 범위에서 제외한다. |

### 형식과 검색을 확인하면서 발견한 차이

- [BeerJSON 3 예제](https://github.com/beerjson/beerjson/blob/2e95f052c238336f3d610db2ba02d381fafa9e00/tests/generic/recipes.json)는 배치 5 gal, 홉 항목 2개, Tinseth 추정 35 IBU를 담고 있다. 첫 홉의 시간 단위는 일이다. 모든 투입 시점을 끓임 종료 전 분으로 해석하면 안 된다. 추정 IBU는 실측 모델 입력에 자동으로 넣지 않는다.
- [DotBeer 페일 에일 예제](https://github.com/Brewken/DotBeer/blob/02f039e7480f609bcc68aeb52b4b1c59a45bba4b/examples/recipes/AmericanPaleAle.beer)는 최종 비중 목표 1.011, 실측 1.010, 계산 도수 5.4%를 구분한다. [BrewLog](https://github.com/Brewken/DotBeer/blob/02f039e7480f609bcc68aeb52b4b1c59a45bba4b/docs/Recipe.md#brewlog)의 세 구분을 내부 값에 유지한다. 주석이 있는 예제이므로 엄격한 JSON 파서로 바로 읽을 수 없다. 두 형식 모두 예제와 명세를 대조했고 왕복 변환기는 향후 작업이다.
- Windows SQLite 3.37.2의 기본 FTS5에서 가상 문장 ‘감귤 향은 좋았지만 쓴맛이 길다’를 검색했다. `감귤`은 1건, `쓴맛`은 0건, `쓴맛*`은 1건이었다. ‘쓴맛’처럼 짧은 표현은 표준 용어 ID와 별칭으로 먼저 연결하고 접두어 검색은 보조로 쓴다.
- 논문 검색은 주종·공정·목표·근거 종류 필터부터 구현한다. 향후 질문 20개를 고정해 상위 3개 결과에 적용 가능한 근거가 있는지 평가한다. 한국어와 영어의 표현 차이로 실패한 질의가 남을 때만 임베딩을 비교한다. 개인 시음 원문은 검색 서버나 외부 모델에 전송하지 않는다.
