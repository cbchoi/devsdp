"""규범 문서의 두 명제를 표본에서 본다. 둘 다 2026-12-23의 증명 검토에서 나왔다(docs/ses-platform/theory.md 9.1절).

1. 따름정리 2.1: 제약에 selected 가 없으면 가림을 더 적어도 변이가 늘지 않는다. 두 조건이 필요하다는 반례도 본다.
2. 따름정리 5.2: 펼친 나무 T(D)는 표시 노드까지 넣어도 uniform 하다(이름표가 같은 노드의 아래는 같은 모양이다).
"""
import collections
import copy
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bounded_docs  # noqa: E402
from bounded_literal import literal_tree  # noqa: E402
from docgen import rand_document  # noqa: E402

from ses_core import folded, load_ses_dict  # noqa: E402
from ses_core.loader import LoadError  # noqa: E402


def with_hiding(rng: random.Random, d: dict, p: float) -> dict:
    """파생 정의마다 확률 p 로 redefines: "*" 를 단다."""
    d = copy.deepcopy(d)
    for body in d["entities"].values():
        if "extends" in body and rng.random() < p:
            body["redefines"] = "*"
    return d


def ruled(rng: random.Random, d: dict) -> dict:
    """제약을 빼고, 분해의 절반에 변수 규칙을 단다(정하지 못하는 구성요소가 생길 수 있게)."""
    d = copy.deepcopy(d)
    d.pop("constraints", None)
    d.setdefault("variables", {})["r"] = {"type": "int", "range": [1, 3]}
    for body in d["entities"].values():
        body.pop("redefines", None)
        for a in (body.get("aspects") or {}).values():
            if rng.random() < 0.5:
                a["rule"] = {"var": "r", "eq": rng.randint(1, 2)}
    return d


def test_more_hiding_never_adds_variants_without_selection_atoms():
    seen: collections.Counter = collections.Counter()
    for seed in range(300):
        rng = random.Random(seed)
        d = ruled(rng, rand_document(rng))
        some = with_hiding(rng, d, 0.5)
        try:
            n = [folded.count(load_ses_dict(x)) for x in (d, some, with_hiding(rng, some, 1.0))]
        except LoadError:                                    # 가리지 않으면 같은 이름이 겹치는 문서
            continue
        seen["docs"] += 1
        assert n[0][0] >= n[1][0] >= n[2][0], seed
        seen["fewer"] += n[0][0] > n[2][0]
        seen["wellformed the other way"] += n[0][1] < n[2][1]
    assert seen["docs"] > 150 and seen["fewer"] > 30, seen


def small(redefines, **more) -> tuple:
    a = {"extends": "X", **({"redefines": redefines} if redefines else {})}
    return folded.count(load_ses_dict({"ses": "1.0", "name": "X", "variables": {"v": {"type": "int", "range": [1, 2]}}, "entities": {
        "P": {}, "A": a, "X": {"root": True, "aspects": {"a": {"parts": ["P"], **more.pop("aspect", {})}},
                               "specializations": {"s": {"alternatives": ["A"]}}}}, **more}))


def test_both_conditions_of_the_hiding_corollary_are_needed():
    rule = {"aspect": {"rule": {"var": "v", "eq": 1}}}
    assert small(None, **copy.deepcopy(rule)) == (2, 1) and small("*", **copy.deepcopy(rule)) == (2, 2)      # 적격인 변이
    forbid = {"constraints": [{"name": "k", "require": {"not": {"selected": "X=a"}}}]}
    assert small(None, **forbid) == (0, 0) and small("*", **forbid) == (2, 2)                # selected 가 있는 제약


def shapes(kinds: dict, labels: dict) -> dict:
    below: dict = {}
    for u in kinds:
        for i in range(1, len(u) + 1):
            below.setdefault(u[:i], []).append((u[i:], kinds[u], labels.get(u)))
    out: dict = {}
    for u, name in labels.items():
        out.setdefault(name, []).append(frozenset(below[u]))
    return out


def test_the_unfolded_tree_with_markers_is_uniform():
    docs = [rand_document(random.Random(s)) for s in range(200)]
    for family in sorted(bounded_docs.FAMILIES):
        all_of_it = list(bounded_docs.FAMILIES[family]())
        docs += random.Random(7).sample(all_of_it, min(100, len(all_of_it)))
    repeated = 0
    for d in docs:
        try:
            doc = load_ses_dict(d)
        except LoadError:
            continue
        for name, found in shapes(*literal_tree(doc)).items():
            repeated += len(found) > 1
            assert len(set(found)) == 1, (name, d)
    assert repeated > 100
