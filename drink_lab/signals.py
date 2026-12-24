"""Shared sensory quality checks for comparisons, fusion and irritation analysis."""

from .intake import REVIEW

IRRITANTS = frozenset({"매운맛", "화끈거림", "따끔거림", "칼칼함", "얼얼함", "화한 느낌", "알싸함", "알코올 자극", "향신료 자극"})


def review(obs):
    if obs["quality"] in REVIEW:
        return obs["quality"]
    if "응답 혼재" in (obs["perceived"], obs["preference"]):
        return "상충"
    if obs["perceived"] == "잘 모르겠음" or obs["stage"] == "미구분":
        return "확인 필요"
    if obs["perceived"] == "못 느꼈음" and (obs["intensity_5"] or obs["duration_seconds"]):
        return "상충"
    if obs["term"] in IRRITANTS and obs["stage"] not in ("향", "질감"):
        return "확인 필요"
    return None


def by_stage(item):
    groups = {}
    for o in item.observations:
        groups.setdefault((o["term"], o["stage"]), []).append(o)
    return groups
