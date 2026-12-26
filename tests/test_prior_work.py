"""논문의 관련 연구 절이 앞선 문헌에 대해 하는 말의 확인.

Park, Lee, Kim (1994)의 가지치기(paper/simulation/scripts/rases1994.py)와 Couretas (1998, 부록 2)의 세기다."""
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(HERE, "..", "paper", "simulation", "scripts")]

import rases1994 as R  # noqa: E402

from ses_core import folded, load_ses_dict  # noqa: E402


def test_the_transcription_gives_figure_6_of_the_article():
    """대조. B1, D1, G1 과 C-dec1 을 고르면 그림 6(b)의 표 셋이 그대로 나온다."""
    hits = [x for x in R.selections(R.ASP, R.SPEC, "A")
            if {t[2] for t in x[1]} == {"B1", "D1", "G1"} and any(t[1] == "C-dec1" for t in x[0])]
    assert len(hits) == 1
    asp, evar, acoup = R.prune(*hits[0], R.EVAR, R.ACOUP)
    assert asp == {("A", "A-dec", "B1"), ("A", "A-dec", "C"), ("B1", "B-dec", "D1"), ("B1", "B-dec", "E"),
                   ("C", "C-dec1", "B1"), ("C", "C-dec1", "G1")}
    assert evar == {("A", "v1"), ("B1", "v2"), ("B1", "v3"), ("B1", "v5"), ("C", "v4"), ("D1", "v7"), ("D1", "v9"),
                    ("G1", "v8"), ("G1", "v12")}
    assert acoup == {("A-dec", "A", "in", "B1", "in"), ("A-dec", "A", "in", "C", "in"),
                     ("A-dec", "B1", "out", "A", "out"), ("A-dec", "C", "out", "A", "out"),
                     ("B-dec", "B1", "in", "D1", "in"), ("B-dec", "D1", "out", "E", "in"),
                     ("B-dec", "E", "out", "B1", "out"), ("C-dec1", "C", "in", "B1", "in"),
                     ("C-dec1", "B1", "out", "G1", "in"), ("C-dec1", "G1", "out", "C", "out")}


def test_in_the_example_of_the_article_no_entity_keeps_two_aspects():
    runs = R.selections(R.ASP, R.SPEC, "A")
    assert len(runs) > 1
    assert all(not R.crowded(R.prune(*x)[0]) for x in runs)


def test_when_parent_and_alternative_both_have_an_aspect_two_remain():
    left = {tuple(sorted(t[2] for t in x[1])): R.crowded(R.prune(*x)[0])
            for x in R.selections(R.BOTH_ASP, R.BOTH_SPEC, "S")}
    assert left == {("Q",): {"Q": ["p-dec", "q-dec"]}, ("R",): {}}


def test_our_semantics_makes_the_same_case_a_choice():
    """R 에는 물려받은 분해 하나, Q 에는 후보 둘. 변이는 셋이고 모두 잘 짜였다."""
    doc = load_ses_dict({"ses": "1.0", "name": "S", "entities": {
        "S": {"root": True, "aspects": {"sDec": {"parts": ["P"]}}},
        "P": {"aspects": {"pDec": {"parts": ["X"]}}, "specializations": {"pSpec": {"alternatives": ["Q", "R"]}}},
        "Q": {"extends": "P", "aspects": {"qDec": {"parts": ["Y"]}}},
        "R": {"extends": "P"}, "X": {}, "Y": {}}})
    assert folded.count(doc) == (3, 3)


def _with_one_descriptor_each(rng: random.Random) -> tuple:
    """개체마다 분해 하나, 특수화 하나, 또는 아무것도 없는 SES 와, 분해에서 곱하고 특수화에서 더한 수."""
    ents: dict = {}

    def new(depth: int, base: str | None = None) -> tuple:
        name = f"E{len(ents)}"
        ents[name] = {} if base is None else {"extends": base}
        kind = rng.choice(("aspect", "aspect", "spec", "spec", "leaf")) if depth else "leaf"
        n = 1
        if kind == "aspect":
            parts = [new(depth - 1) for _ in range(rng.randint(1, 3))]
            ents[name]["aspects"] = {"a" + name: {"parts": [p for p, _ in parts]}}
            for _, c in parts:
                n *= c
        elif kind == "spec":
            alts = [new(depth - 1, name) for _ in range(rng.randint(2, 3))]
            ents[name]["specializations"] = {"s" + name: {"alternatives": [a for a, _ in alts]}}
            n = sum(c for _, c in alts)
        return name, n

    root, n = new(4)
    ents[root]["root"] = True
    return {"ses": "1.0", "name": root, "entities": ents}, n


def test_without_inheritance_of_decompositions_the_count_is_products_and_sums():
    """Couretas (1998)의 세기. 규칙, 제약, 복제가 없고 개체마다 서술 마디가 많아야 하나이면 우리의 수와 같다."""
    rng = random.Random(1998)
    seen = set()
    for _ in range(200):
        doc, n = _with_one_descriptor_each(rng)
        assert folded.count(load_ses_dict(doc)) == (n, n)
        seen.add(n)
    assert max(seen) > 100
