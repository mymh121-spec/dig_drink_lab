"""Deterministic fictional grid with an interaction, separate from the upstream demo."""

from itertools import product

from .intake import Export, SENSORY, Sample


def _observation(stage, term, level):
    return dict(term=term, stage=stage, perceived="느꼈음", preference="미평가",
                intensity=None, intensity_5=level, preference_5=None, weight=None,
                duration=None, duration_seconds=None, source="직접 평가", quality=None)


def example():
    # First sample has no ballot. Sixteen virtual batches have an invented contrast effect.
    samples, ballots = [], {}
    for i, (a, t) in enumerate([(4, 1), *product((1, 2, 4, 5), repeat=2)], 1):
        obs = [_observation("향", "감귤", a), _observation("맛", "쓴맛", t),
               _observation("질감", "바디", 3), _observation("질감", "탄산감", 2)]
        samples.append(Sample(i, i, "맥주", obs))
        if i != 1:
            ballots[i] = dict(aroma=4, taste=4, harmony=3 - round((a-3)*(t-3)/2),
                              texture=3, finish=3, overall=a)
    return Export(SENSORY, True, False, samples), ballots
