"""자리 부호화(paper/simulation/scripts/place_cnf.py)로 센 변이 수가 족 수준 계산과 같은지 표본에서 본다.

논문의 E1은 작은 문서 전부를 Ganak 으로도 센다(e1_counter.py). 여기서는 외부 계수기 없이 돌도록 place_cnf.counted 로
표본만 본다. 부호화는 ses_core 를 부르지 않으므로, 어긋나면 둘 가운데 하나가 정의와 다르다.
"""
import os
import random
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "..", "paper", "simulation", "scripts")]

import bounded_docs  # noqa: E402
import place_cnf  # noqa: E402

from ses_core import folded, load_ses_dict  # noqa: E402
from ses_core.loader import LoadError  # noqa: E402


def both(d: dict) -> tuple:
    e = place_cnf.Encoding(d)
    n = len(e.names) - 1
    return place_cnf.counted(e.clauses, n), place_cnf.counted(e.clauses + e.wf, n)


@pytest.mark.parametrize("family", sorted(bounded_docs.FAMILIES))
def test_place_encoding_counts_what_the_family_level_analysis_counts(family):
    docs = list(bounded_docs.FAMILIES[family]())
    seen = 0
    for d in random.Random(20261223).sample(docs, min(150, len(docs))):
        try:
            doc = load_ses_dict(d)
        except LoadError:
            continue
        seen += 1
        assert both(d) == folded.count(doc), d
    assert seen or family == "F11"                     # F11 은 거부되어야 하는 문서만 모은 족이다


def test_the_comparison_notices_when_hiding_is_ignored():
    class NoHiding(place_cnf.Encoding):
        def covers(self, z, name):
            return False

    d = {"ses": "1.0", "name": "R", "entities": {
        "R": {"root": True, "aspects": {"a": {"parts": ["P"]}}, "specializations": {"s": {"alternatives": ["X", "Y"]}}},
        "X": {"extends": "R", "aspects": {"b": {"parts": ["P"]}}},
        "Y": {"extends": "R", "redefines": "*", "aspects": {"c": {"parts": ["P"]}}}, "P": {}}}
    e = NoHiding(d)
    assert both(d) == folded.count(load_ses_dict(d)) == (3, 3)       # X 에서 a 나 b, Y 에서 c
    assert place_cnf.counted(e.clauses, len(e.names) - 1) == 4       # 가림이 없으면 Y 에서 a 도 된다


def test_counting_definition_by_definition_gives_the_same_numbers():
    """정의마다 따로 부호화해 센 뒤 곱과 거듭제곱으로 이은 것(실험 E3의 기준선)이 도구와 같은 수를 낸다."""
    import by_definition
    seen = refused = 0
    for i, (_, _, d) in enumerate(bounded_docs.documents()):
        if i % 101:
            continue
        try:
            doc = load_ses_dict(d)
        except LoadError:
            continue
        try:
            got = by_definition.count(d, place_cnf.counted)
        except by_definition.NotApplicable:                  # selected 를 가진 제약은 정의마다 나누어 셀 수 없다
            refused += 1
            continue
        seen += 1
        assert got == folded.count(doc), d
    assert seen > 150 and refused > 50
