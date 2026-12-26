"""결정 집합을 정의 표 위에서 계산한다 (ses_core/folded.py 의 Restriction, docs/ses-platform/theory.md 7절).

펼친 나무를 가지치기한 결과(decisions.apply)와 대조한다.
1. 뜻 (정리 9): 결정을 따르는 변이가, 펼친 나무에서 그 결정이 배제한 노드를 고르지 않는 변이와 하나씩 대응한다.
2. 계산: 결정을 따르는 변이의 수와 남은 선택지를 열거하지 않고 낸 것이, 가지치기한 SES 에서 본 것과 같다.
3. 맞지 않는 결정은 두 길이 같은 글로 거부한다.
"""

import collections
import os
import random
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(__file__))

import bounded_docs  # noqa: E402
import bounded_check  # noqa: E402
from test_decisions import rand_choice, selection_points  # noqa: E402
from test_folded import pool, sample  # noqa: E402

from ses_core import LoadError, load_ses_dict  # noqa: E402
from ses_core import folded as F  # noqa: E402
from ses_core.algebra import AlgebraError, sem  # noqa: E402
from ses_core.algebra import ENT  # noqa: E402
from ses_core.diagnose import open_pairs  # noqa: E402
from ses_core.decisions import (Choice, DecisionSet, apply, choice_table, choices_on_definitions,  # noqa: E402
                                component_path, family, problems, witness)
from ses_core.folded import NO_DECOMPOSITION  # noqa: E402
from ses_core.skeleton import PUSHED, UNDECIDED, is_component, members, real_aspects  # noqa: E402
from ses_core.extension import Layered, violations  # noqa: E402
from ses_core.unfold import unfold_annotated, variable_domains  # noqa: E402

STATS: collections.Counter = collections.Counter()


def rand_decisions(rng, T, levels=("at", "at", "path")) -> DecisionSet:
    """정의나 자리를 가리키는 결정 몇 개와 변수의 결정."""
    ds = DecisionSet()
    for _ in range(rng.randint(1, 4)):
        c = rand_choice(rng, T, rng.choice(levels))
        if c is not None:
            ds = ds.decide(c)
    owners = [q for q in T.kinds if T.kind(q) == ENT and (q + (PUSHED,) in T.nodes or q + (UNDECIDED,) in T.nodes)]
    if owners and rng.random() < 0.3:                        # "분해를 내지 않는다"를 남기는 결정
        y = rng.choice(owners)
        fams = list(dict.fromkeys(family(a[-1]) for a in real_aspects(T, y)))
        keep = (NO_DECOMPOSITION,) if rng.random() < 0.5 else (rng.choice(fams), NO_DECOMPOSITION)
        where = dict(at=T.label(y)) if rng.random() < 0.5 else dict(path=component_path(T, y))
        ds = ds.decide(Choice(**where, aspect=keep))
    for q in T.specs(T.root):
        if q[-1].startswith("$") and rng.random() < 0.5:
            values = [c[-1] for c in T.children(q)]
            ds = ds.assign(q[-1][1:], *rng.sample(values, rng.randint(1, len(values))))
    return ds


def table_of(points) -> list:
    """표의 줄들. 순서까지 견준다."""
    return [(p.owner, p.kind, p.group, tuple(p.options)) for p in points]


@pytest.mark.parametrize("seed", range(600))
def test_decided_variants_are_the_variants_of_the_pruned_tree(seed):
    """정리 9. 결정을 따르는 변이와, 가지치기한 SES 의 변이가 하나씩 대응한다. 수와 선택 지점 표도 같다."""
    d, doc, functions = sample(seed)
    rng = random.Random(seed)
    S, ann = unfold_annotated(doc, functions)
    T = S.tree
    ds = rand_decisions(rng, T)
    assert problems(S, ds) == []
    R = apply(S, ds)
    theirs = set(sem(R)) if R is not None else set()
    theirs_wf = {V for V in theirs if not violations(Layered(S, ann.void), V)}
    s = F.Semantics(doc, functions)
    rest = F.Restriction(doc, ds)
    mine = [(s.nodes(sigma, kappa), s.well_formed(kappa)) for sigma, kappa in s.variants()
            if rest.obeys(s.root, sigma, kappa)]
    assert {V for V, _ in mine} == theirs and len(mine) == len(theirs)
    assert {V for V, ok in mine if ok} == theirs_wf
    assert F.count(doc, functions, ds) == (len(theirs), len(theirs_wf))          # 열거하지 않고 센 수
    domains = variable_domains(doc)
    assert table_of(choices_on_definitions(doc, ds, functions)) == table_of(choice_table(S, R, domains))
    # 구성원 사이의 열린 선택: 정의 표 위에서 본 것, 뜻을 그대로 열거한 것, 가지치기한 나무의 변이에서 본 것이 같다
    places = [c.path for c in ds.choose if c.path is not None]
    left = F.analyze(doc, functions, ds).open_pairs
    obeying = [(sigma, kappa) for sigma, kappa in s.variants() if rest.obeys(s.root, sigma, kappa)]
    assert set(left) == bounded_check.open_in(doc, s, obeying, places)
    assert set(open_pairs(doc, T, theirs, domains, places)) == set(left)
    STATS["open"] += bool(left)
    STATS["open_closed_by_decisions"] += bool(set(F.analyze(doc, functions).open_pairs) - set(left)) and bool(theirs)
    everything = sum(1 for _ in s.variants())
    STATS["docs"] += 1
    STATS["nothing_to_decide" if not everything else "emptied" if not theirs
          else "partial" if len(theirs) < everything else "no_effect"] += 1
    STATS["variants"] += len(theirs)
    STATS["ill"] += len(theirs) - len(theirs_wf)
    for c in ds.choose:
        STATS[c.key[0]] += 1
        STATS[c.kind] += 1
        STATS["abstain"] += NO_DECOMPOSITION in c.aspect
    STATS["variables"] += bool(ds.variables)


@pytest.mark.parametrize("seed", range(300))
def test_place_decisions_exclude_stuck_components_on_the_enumeration_path(seed):
    """정의 15의 자리 조항: "분해를 내지 않는다"를 남기지 않은 자리의 결정은 정하지 못하는 구성요소를 금한다.
    규칙이 없는 무작위 문서에는 정하지 못하는 구성요소가 없어서 위 시험이 열거하는 길(Restriction.obeys)의 이 조항을
    보지 못했다(변이 R16이 살아남았다). 규칙을 단 문서에서 자리의 결정만으로 두 길을 견준다."""
    from test_diagnose import ruled_document
    d = ruled_document(seed)
    doc = load_ses_dict(d)
    rng = random.Random(seed)
    S, ann = unfold_annotated(doc)
    T = S.tree
    stuck_at = [q for q in T.kinds if T.kind(q) == ENT and q + (UNDECIDED,) in T.nodes]
    if not stuck_at:
        return
    ds = DecisionSet()
    for y in rng.sample(stuck_at, min(2, len(stuck_at))):
        fams = list(dict.fromkeys(family(a[-1]) for a in real_aspects(T, y)))
        ds = ds.decide(Choice(path=component_path(T, y), aspect=tuple(fams)))      # 모든 분해, "~" 없이
    if problems(S, ds):
        return
    R = apply(S, ds)
    theirs = set(sem(R)) if R is not None else set()
    s = F.Semantics(doc)
    rest = F.Restriction(doc, ds)
    mine = [s.nodes(sigma, kappa) for sigma, kappa in s.variants() if rest.obeys(s.root, sigma, kappa)]
    assert set(mine) == theirs and len(mine) == len(theirs)
    STATS["stuck_place_docs"] += 1
    STATS["stuck_place_removed"] += sum(1 for _ in s.variants()) - len(mine)


def spoil(rng, T, ds: DecisionSet) -> DecisionSet:
    """결정 하나를 문서에 맞지 않게 바꾼다."""
    kind = rng.randrange(6)
    points = selection_points(T)
    y, what, group, options = rng.choice(points)
    label = T.label(y)
    if kind == 0:
        return ds.decide(Choice(at="Nowhere", aspect=("a",)))                          # 없는 정의
    if kind == 1:
        return ds.decide(Choice(path=(T.label(T.root), "nowhere"), aspect=("a",)))     # 없는 자리
    if kind == 2:
        return ds.decide(Choice(at=label, specialization="zz", alternative=("A",)))    # 없는 선택 지점
    if kind == 3:
        return ds.assign("no_such_variable", 1)
    if what == "specialization":                                                       # 없는 선택지
        return ds.decide(Choice(at=label, specialization=group, alternative=(options[0], "Nope")))
    if what == "multi_aspect":
        return ds.decide(Choice(at=label, multi_aspect=group, count=(options[0], 99)))
    return ds.decide(Choice(at=label, aspect=(options[0], "nope")))


@pytest.mark.parametrize("seed", range(200))
def test_decisions_that_do_not_fit_are_refused_alike(seed):
    """낡은 결정(가리키는 곳, 선택 지점, 남길 선택지가 문서에 없다)은 두 길이 같은 글로 거부한다."""
    d, doc, functions = sample(seed)
    rng = random.Random(seed)
    S, _ = unfold_annotated(doc, functions)
    if not selection_points(S.tree):
        return
    ds = spoil(rng, S.tree, rand_decisions(rng, S.tree))
    theirs = None
    try:
        apply(S, ds)
    except AlgebraError as e:
        theirs = str(e)
    mine = None
    try:
        F.Restriction(doc, ds)
    except AlgebraError as e:
        mine = str(e)
    assert theirs is not None and mine == theirs
    STATS["refused"] += 1


def single_decisions(T) -> list:
    """나무가 내는 선택 지점마다, 정의로도 자리로도 가리킨, 선택지 하나나 둘을 남기는 결정 전부."""
    out = []
    seen = set()
    for y, kind, group, options in selection_points(T):
        keeps = [(o,) for o in options] + ([tuple(options[:2]), tuple(options[-2:])] if len(options) > 2 else [])
        for where in (dict(at=T.label(y)), dict(path=component_path(T, y))):
            for keep in dict.fromkeys(keeps):
                what = {"specialization": dict(specialization=group, alternative=keep),
                        "multi_aspect": dict(multi_aspect=group, count=keep),
                        "aspect": dict(aspect=keep)}[kind]
                c = Choice(**where, **what)
                if (c.key, keep) not in seen:
                    seen.add((c.key, keep))
                    out.append(c)
    for y in T.kinds:                                        # 분해를 내지 않는다는 결정. 표시가 없는 곳에서는 맞지 않는다
        if T.kind(y) != ENT or not real_aspects(T, y):
            continue
        first = family(real_aspects(T, y)[0][-1])
        for where in (dict(at=T.label(y)), dict(path=component_path(T, y))):
            for keep in ((NO_DECOMPOSITION,), (first, NO_DECOMPOSITION)):
                c = Choice(**where, aspect=keep)
                if (c.key, keep) not in seen:
                    seen.add((c.key, keep))
                    out.append(c)
    return out


def outcome(run):
    """(값, None) 또는 (None, 거부하는 글)."""
    try:
        return run(), None
    except AlgebraError as e:
        return None, str(e)


@pytest.mark.parametrize("family", list(bounded_docs.FAMILIES))
def test_every_single_decision_of_small_documents(family):
    """작은 문서의 전수 검사(bounded_docs.py)의 53번째 문서마다, 그 문서가 내는 결정 하나하나를 견준다.

    결정마다 남은 변이의 수, 핵 적격인 수, 선택 지점 표가 가지치기한 SES 에서 본 것과 같다.
    """
    for i, d in enumerate(bounded_docs.FAMILIES[family]()):
        if i % 53:
            continue
        try:
            doc = load_ses_dict(d)
        except LoadError as e:                               # 판 0.6의 상속 조건(W6', 5-R, W8, redefines)이 거부한 문서
            assert any(f"({t})" in str(e) for t in bounded_check.REJECTIONS), e
            STATS["small_rejected"] += 1
            continue
        S, ann = unfold_annotated(doc)
        T = S.tree
        core = Layered(S, ann.void)
        domains = variable_domains(doc)
        everything = F.count(doc)[0]
        STATS["small_docs"] += 1
        for c in single_decisions(T):
            ds = DecisionSet().decide(c)
            where = f"{family}/{i} {c.to_dict()}"
            R, refused = outcome(lambda: apply(S, ds))
            if refused is not None:                          # 맞지 않는 결정: 같은 글로 거부한다
                assert outcome(lambda: F.count(doc, None, ds)) == (None, refused), where
                STATS["small_refused"] += 1
                continue
            theirs = sem(R) if R is not None else []
            wf = sum(1 for V in theirs if not violations(core, V))
            assert F.count(doc, None, ds) == (len(theirs), wf), where
            assert table_of(choices_on_definitions(doc, ds)) == table_of(choice_table(S, R, domains)), where
            STATS["small_decisions"] += 1
            STATS["small_emptied"] += bool(everything) and not theirs
            STATS["small_must_give"] += c.kind == "aspect" and 0 < len(theirs) < everything
            STATS["small_abstain"] += NO_DECOMPOSITION in c.aspect and bool(theirs)


@pytest.mark.parametrize("seed", range(200))
def test_a_witness_is_obeyed_by_exactly_its_variant(seed):
    """도구가 변이마다 내는 결정 집합(decisions.witness)을 정의 표 위의 계산이 받고, 정확히 그 변이 하나를 센다.

    증거에는 "분해를 내지 않는다"는 결정이 든다. 펼친 나무의 노드를 가리킨 결정이 든 증거는 여기서 다루지 않는다.
    """
    d, doc, functions = sample(seed)
    S, ann = unfold_annotated(doc, functions)
    T = S.tree
    core = Layered(S, ann.void)
    domains = variable_domains(doc)
    for V in sem(S)[:12]:
        ds = witness(T, V, domains)
        STATS["witnesses"] += 1
        if any(c.node is not None for c in ds.choose):
            STATS["witness_with_node"] += 1
            continue
        assert F.count(doc, functions, ds) == (1, int(not violations(core, V)))
        STATS["witness_abstain"] += any(NO_DECOMPOSITION in c.aspect for c in ds.choose)


def test_decisions_outside_the_names_of_the_document_are_refused_alike():
    """이름이 아닌 것을 가리킨 결정. 변수를 specialization 인 것처럼 가리키거나, 남길 값을 하나도 적지 않은 것."""
    d = {"ses": "1.0", "name": "R", "variables": {"v": {"type": "int", "range": [1, 2]}},
         "entities": {"R": {"root": True, "specializations": {"s": {"alternatives": ["A", "B"]}}},
                      "A": {"extends": "R"}, "B": {"extends": "R"}}}
    doc = load_ses_dict(d)
    S, _ = unfold_annotated(doc)
    for ds in (DecisionSet().decide(Choice(at="R", specialization="$v", alternative=("1",))),
               DecisionSet().decide(Choice(path=("R",), specialization="$v", alternative=("1",))),
               DecisionSet().decide(Choice(at="$v", specialization="s", alternative=("A",))),
               DecisionSet(variables={"v": ()}),
               DecisionSet().decide(Choice(at="R", aspect=("~",)))):
        theirs = outcome(lambda: apply(S, ds))
        assert theirs[1] is not None and outcome(lambda: F.count(doc, None, ds)) == theirs, ds
    assert F.count(doc, None, DecisionSet().assign("v", "1")) == (2, 2)      # 값은 글로 적은 것으로 견준다


def merged(base: dict, alt: dict) -> dict:
    """뿌리 R 에 대안 E 가 합쳐진다. 둘 다 분해를 가질 수 있다."""
    return {"ses": "1.0", "name": "R",
            "entities": {"R": {"root": True, "aspects": base, "specializations": {"s": {"alternatives": ["D", "E"]}}},
                         "D": {"extends": "R"}, "E": {"extends": "R", "aspects": alt}, "P": {}, "Q": {}}}


def test_a_decision_on_a_decomposition_requires_that_member_to_give_it():
    """분해의 결정은 그 구성원이 그 분해를 내는 변이만 남긴다. 다른 구성원이 내거나 정할 수 없는 변이는 남지 않는다.

    판 0.6의 뜻(CF)으로 기대값을 다시 세웠다. 판 0.5에서는 우선순위가 E 의 후보를 갈랐다.
    """
    doc = load_ses_dict(merged({"a": {"parts": ["P"]}}, {"b": {"parts": ["Q"]}, "c": {"parts": ["Q"]}}))
    assert F.count(doc) == (4, 4)                            # D: a.  E: a, b, c 가 모두 후보다
    keep_a = DecisionSet().decide(Choice(at="R", aspect=("a",)))
    assert F.count(doc, None, keep_a) == (2, 2)              # R 이 a 를 내야 한다. E 의 b, c 가 빠진다
    keep_b = DecisionSet().decide(Choice(at="E", aspect=("b",)))
    assert F.count(doc, None, keep_b) == (2, 2)              # D 에는 E 가 없다. E 를 고르면 E 가 b 를 내야 한다
    here = DecisionSet().decide(Choice(path=("R",), aspect=("a",)))      # 그 자리의 구성요소에 대한 말이다
    assert F.count(doc, None, here) == (2, 2)
    none = DecisionSet().decide(Choice(at="E", aspect=(NO_DECOMPOSITION,)))   # E 는 분해를 내지 않는다
    assert F.count(doc, None, none) == (2, 2)                # D 와, E 를 골라 R 이 a 를 내는 것
    r_none = DecisionSet().decide(Choice(at="R", aspect=(NO_DECOMPOSITION,)))
    assert F.count(doc, None, r_none) == (2, 2)              # D 에서 R 은 a 를 내야 하므로 D 가 빠진다
    either = DecisionSet().decide(Choice(at="R", aspect=("a", NO_DECOMPOSITION)))     # a 를 내거나 내지 않는다
    assert F.count(doc, None, either) == (4, 4)
    both = keep_a.decide(Choice(at="R", specialization="s", alternative=("E",)))
    fam = F.analyze(doc, None, both)
    assert (fam.variants, fam.wellformed) == (1, 1)
    assert ("spec", "R", "s", "E") in fam.live and ("spec", "R", "s", "D") not in fam.live
    assert ("pushed", "E", "b") in fam.live
    # 규칙이 모두 거짓이면 분해를 정할 수 없다. 그런 변이만 가려내는 결정
    d = merged({"a": {"parts": ["P"], "rule": {"var": "v", "eq": 1}}}, {"b": {"parts": ["Q"], "rule": {"var": "v", "eq": 1}}})
    d["variables"] = {"v": {"type": "int", "range": [1, 2]}}
    ruled = load_ses_dict(d)
    assert F.count(ruled) == (5, 3)                          # v=1: D 의 a, E 의 a 와 b.  v=2: D 와 E 가 정하지 못한다
    stuck = DecisionSet().decide(Choice(at="R", aspect=(NO_DECOMPOSITION,))).decide(Choice(at="E", aspect=(NO_DECOMPOSITION,))) \
        .decide(Choice(at="R", specialization="s", alternative=("E",)))
    assert F.count(ruled, None, stuck) == (1, 0)


def abstainers(doc) -> tuple:
    """펼친 나무에서 (바탕, 구성원)의 쌍들과, 그 가운데 "분해를 내지 않는다"의 표시를 가진 것들."""
    T = unfold_annotated(doc)[0].tree
    pairs, marked = set(), set()
    for e in (q for q in T.kinds if T.kind(q) == ENT and is_component(T, q)):
        for y in members(T, e):
            pairs.add((T.label(e), T.label(y)))
            if any(a[-1] in (PUSHED, UNDECIDED) for a in T.aspects(y)):
                marked.add((T.label(e), T.label(y)))
    return pairs, marked


@pytest.mark.parametrize("seed", range(60))
def test_who_can_abstain_is_read_off_the_definitions(seed):
    """정의 표에서 본 것이 펼친 나무의 표시와 같은가. 길 위의 구성원, 길 옆의 구성원, 규칙을 가진 분해."""
    rng = random.Random(seed)
    names = ["P", *(f"Q{i}" for i in range(rng.randint(2, 6)))]
    x = {"parts": ["X"]}
    ents = {"R": {"root": True, "aspects": {"m": {"parts": ["P"]}}}, "X": {}}
    for i, n in enumerate(names):
        ents[n] = {"extends": rng.choice(names[:i])} if i else {}
        if rng.random() < 0.4:
            ents[n]["aspects"] = {f"d{i}": {**x, **({"rule": {"var": "v", "eq": 1}} if rng.random() < 0.15 else {})}}
    for i, n in enumerate(names[1:], 1):
        specs = ents[ents[n]["extends"]].setdefault("specializations", {})
        specs.setdefault(f"s{names.index(ents[n]['extends'])}{rng.randint(1, 2)}", {"alternatives": []})["alternatives"].append(n)
    doc = load_ses_dict({"ses": "1.0", "name": "R", "variables": {"v": {"type": "int", "range": [0, 1]}}, "entities": ents})
    pairs, marked = abstainers(doc)
    found = {(b, y) for b, y in pairs if F.decompositions(doc.entities[y]) and F.can_abstain(doc, b, y)}
    assert found == marked, (found ^ marked, ents)
    STATS["can_abstain"] += len(found)
    STATS["never_abstain"] += sum(bool(F.decompositions(doc.entities[y])) for _, y in pairs - found)


def test_decisions_are_counted_without_enumeration():
    """복제본이 1,000개까지인 풀. 결정을 따르는 변이의 수가 닫힌 식과 같다. 변이를 열거했다면 끝나지 않는다."""
    doc = load_ses_dict(pool(1000, 3))
    two = DecisionSet().decide(Choice(at="Leaf", specialization="k", alternative=("K0", "K1")))
    assert F.count(doc, None, two)[0] == sum(2 ** n for n in range(1, 1001))
    few = two.decide(Choice(at="R", multi_aspect="m", count=(10, 20)))
    assert F.count(doc, None, few) == (2 ** 10 + 2 ** 20,) * 2
    first = few.decide(Choice(path=("R", "Leaf_0"), specialization="k", alternative=("K2",)))
    assert F.count(doc, None, first) == (0, 0)               # 두 결정이 맞선다. 첫 복제본에 남는 대안이 없다
    first = DecisionSet().decide(Choice(at="R", multi_aspect="m", count=(10,))) \
        .decide(Choice(path=("R", "Leaf_0"), specialization="k", alternative=("K2",)))
    assert F.count(doc, None, first) == (3 ** 9,) * 2
    table = {row[:3]: dict(row[3]) for row in table_of(choices_on_definitions(doc, first))}
    assert table[("Leaf", "alternative", "k")] == {"K0": True, "K1": True, "K2": True}
    assert [n for n, alive in table[("R", "count", "m")].items() if alive] == [10]


def test_a_decision_on_one_replica_does_not_list_the_replicas():
    """자리 하나를 가리킨 결정 아래에서도 복제본의 이름을 늘어놓지 않는다.

    전에는 개수마다 이름을 모두 만들어, 범위가 8,000 인 풀에서 결정 하나에 20초가 넘게 걸렸다.
    """
    import time
    six = load_ses_dict(pool(6, 2))
    third = DecisionSet().decide(Choice(path=("R", "Leaf_2"), specialization="k", alternative=("K0",)))
    # 개수가 3 이상일 때만 셋째 복제본이 있다. 그때 그 복제본은 한 가지다
    assert F.count(six, None, third) == (sum(2 ** n if n < 3 else 2 ** (n - 1) for n in range(1, 7)),) * 2
    with pytest.raises(AlgebraError, match="가리키는 곳이 대상에 없다"):
        F.count(six, None, DecisionSet().decide(Choice(path=("R", "Leaf_6"), specialization="k", alternative=("K0",))))
    with pytest.raises(AlgebraError, match="가리키는 곳이 대상에 없다"):
        F.count(six, None, DecisionSet().decide(Choice(path=("R", "Leaf_02"), specialization="k", alternative=("K0",))))
    big = load_ses_dict(pool(8000, 2))
    first = DecisionSet().decide(Choice(path=("R", "Leaf_0"), specialization="k", alternative=("K0",)))
    started = time.time()
    assert F.count(big, None, first)[0] == 2 ** 8000 - 1     # 1 에서 8000 까지 n 마다 2 의 (n-1) 제곱
    assert time.time() - started < 5
    d = pool(40, 2)
    d["entities"]["R"]["multi_aspects"]["m"]["naming"] = "{part}_{i}_of_{n}"
    named = load_ses_dict(d)
    one = DecisionSet().decide(Choice(path=("R", "Leaf_3_of_7"), specialization="k", alternative=("K0",)))
    assert F.count(named, None, one)[0] == sum(2 ** n for n in range(1, 41)) - 2 ** 7 + 2 ** 6


def test_the_choice_table_has_no_rows_for_definitions_that_are_never_placed():
    """개수가 늘 0 인 multi-aspect 의 부분은 어디에도 놓이지 않는다. 그 선택 지점은 표에 없다. 펼친 표와 같다."""
    d = {"ses": "1.0", "name": "R",
         "entities": {"R": {"root": True, "multi_aspects": {"m": {"part": "P", "cardinality": 0}},
                            "specializations": {"s": {"alternatives": ["A", "B"]}}},
                      "A": {"extends": "R"}, "B": {"extends": "R"},
                      "P": {"specializations": {"k": {"alternatives": ["P1", "P2"]}}},
                      "P1": {"extends": "P"}, "P2": {"extends": "P"}}}
    doc = load_ses_dict(d)
    S, _ = unfold_annotated(doc)
    mine = table_of(choices_on_definitions(doc))
    assert mine == table_of(choice_table(S, apply(S, DecisionSet()), variable_domains(doc)))
    assert [row[:3] for row in mine] == [("R", "alternative", "s")]
    with pytest.raises(AlgebraError, match="가리키는 곳이 대상에 없다"):
        F.count(doc, None, DecisionSet().decide(Choice(at="P", specialization="k", alternative=("P1",))))


def test_a_node_decision_is_not_computed_on_the_definitions():
    """펼친 나무의 노드를 가리킨 결정은 그 표현에 딸린 것이다. 정의 표 위에서는 거부한다."""
    doc = load_ses_dict(pool(2, 2))
    ds = DecisionSet().decide(Choice(node=("R",), multi_aspect="m", count=(1,)))
    with pytest.raises(AlgebraError, match="node"):
        F.count(doc, None, ds)
    assert F.count(doc, None, DecisionSet()) == F.count(doc)


def test_decision_samples_are_not_vacuous():
    if not STATS["docs"]:
        pytest.skip("앞의 시험과 함께 실행할 때만 센다")
    assert STATS["docs"] == 600 and STATS["partial"] >= 200 and STATS["emptied"] >= 80 and STATS["no_effect"] >= 50, STATS
    # 판 0.6에서 부적격 변이는 후보의 규칙이 모두 거짓일 때만 생긴다. 판 0.5의 우선순위 다툼이 없어져 81개에서 13개로 줄었다
    assert STATS["variants"] >= 1000 and STATS["ill"] >= 10, STATS
    assert STATS["at"] >= 400 and STATS["path"] >= 200, STATS
    assert STATS["specialization"] >= 200 and STATS["aspect"] >= 100 and STATS["multi_aspect"] >= 50, STATS
    assert STATS["variables"] >= 100 and STATS["refused"] >= 150, STATS
    assert STATS["open"] >= 20 and STATS["open_closed_by_decisions"] >= 20, STATS
    assert STATS["abstain"] >= 30 and STATS["witnesses"] >= 500 and STATS["witness_abstain"] >= 50, STATS
    assert STATS["can_abstain"] >= 60 and STATS["never_abstain"] >= 15, STATS
    if STATS["small_docs"]:                                  # 작은 문서의 시험도 함께 돌았을 때
        assert STATS["small_docs"] >= 650 and STATS["small_decisions"] >= 8000 and STATS["small_emptied"] >= 500, STATS
        assert STATS["small_must_give"] >= 300, STATS
        assert STATS["small_refused"] >= 300 and STATS["small_abstain"] >= 300, STATS
