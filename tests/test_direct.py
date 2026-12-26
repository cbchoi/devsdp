"""결정이 끝난 변이 하나를 위에서 아래로 만드는 길 (docs/ses-platform/18_classic_parity.md 5절).

족 전체를 펼치는 길(unfold, 결정 집합의 적용, 변이 열거)과 같은 결과를 내는지를 본다.
- 만들어지면: 결정 집합을 적용한 족에서 합칠 수 있는 변이는 정확히 하나이고, 직접 만든 변이와 노드까지 같다.
  뼈대, 위반 목록, 해석, 계획도 같다. 합칠 수 없는 변이(분해가 둘 이상 선택된 것, K1)는 직접 만드는 길이
  내놓지 않는다.
- 만들 수 없다고 하면: 족 전체를 펼친 길에도 합칠 수 있는 변이가 없다.
- 결정이 모자라다고 하면: 아무것도 주장하지 않는다.
빠진 구성요소의 아래에 걸린 결정은 두 길 모두 쓰지 않는다(18 문서 5.3절).
그리고 족 전체를 펼칠 수 없는 크기에서 실제로 만들어지는지를 본다.
"""

import collections
import itertools
import json
import os
import random
import re
import sys
import time
from dataclasses import replace

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(__file__))

from docgen import rand_binding, rand_system_document  # noqa: E402
from test_executor import UNIT, library_of, named  # noqa: E402
from test_params import FUNCTIONS as VALUE_FUNCTIONS, with_values  # noqa: E402
from test_parity import decorated, redefined  # noqa: E402

from ses_core import direct, folded, load_ses, load_ses_dict  # noqa: E402
from ses_core import executor as X  # noqa: E402
from ses_core.algebra import AlgebraError, occurrences, sem  # noqa: E402
from ses_core.decisions import (Choice, DecisionSet, Override, apply, choice_table, component_path,  # noqa: E402
                                decide, load_decisions, patterns, with_overrides, witness)
from ses_core.direct import Contradiction, Undecided  # noqa: E402
from ses_core.executor import Binding  # noqa: E402
from ses_core.extension import Layered, interpret, violations  # noqa: E402
from ses_core.loader import _constraint  # noqa: E402
from ses_core.skeleton import GONE, HIDDEN, PUSHED, assignment, core_violations, skeleton  # noqa: E402
from ses_core.unfold import unfold_layered, variable_domains  # noqa: E402

EXAMPLES = os.path.join(os.path.dirname(__file__), "..", "docs", "ses-platform", "examples")
STATS: collections.Counter = collections.Counter()


def facts(L: Layered, V: frozenset) -> tuple:
    """변이에서 확장과 실행기가 보는 것 전부: 변수 값, 뼈대, 위반 목록, 해석."""
    T = L.ses.tree
    return (tuple(sorted(assignment(T, V).items())), skeleton(T, L.void, V), violations(L, V), interpret(L, V))


def mergeable(L: Layered, V: frozenset) -> bool:
    """병합체마다 분해가 하나 이하인가. 아니면 절차로는 만들 수 없는 변이다."""
    return not any(code == "K1" for code, _, _ in core_violations(L.ses.tree, L.void, V))


def classes(L: Layered, variants) -> set:
    """합칠 수 있는 변이들이 이루는 서로 다른 facts 의 모음. 없음이 된 곳에서만 다른 변이들은 하나로 모인다."""
    return {repr(facts(L, V)) for V in variants if mergeable(L, V)}


def document(kind: str, seed: int) -> tuple:
    """무작위 문서와 그 문서의 식이 부르는 함수들. 네 가지 생성기를 돌려 쓴다."""
    if kind == "plain":
        return load_ses_dict(rand_system_document(random.Random(seed))), None
    if kind == "rules":
        _, doc, functions = decorated(seed)
        return doc, functions
    if kind == "redefines":
        _, doc, functions = redefined(seed)
        return doc, functions
    _, doc = with_values(seed)
    return doc, VALUE_FUNCTIONS


KINDS = ("plain", "rules", "redefines", "values")


# ---------------------------------------------------------------------------
# 1. 변이를 정확히 재현하는 결정 집합에서: 직접 만든 것이 그 변이와 같다
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("kind", KINDS)
@pytest.mark.parametrize("seed", range(100))
def test_a_variant_named_by_its_witness_is_built_directly(kind, seed):
    """족의 변이 하나를 고르고, 그것을 재현하는 결정 집합으로 직접 만든다. 같은 것이 나와야 한다."""
    doc, functions = document(kind, seed)
    L = unfold_layered(doc, functions=functions)
    T = L.ses.tree
    rng = random.Random(seed)
    variants = sem(L.ses)
    for V in rng.sample(variants, min(3, len(variants))):
        ds = witness(T, V, variable_domains(doc))
        if not mergeable(L, V):
            with pytest.raises(Contradiction, match="분해"):
                direct.build(doc, ds, functions=functions)       # 합칠 수 없는 변이는 만들지 않는다
            STATS["witness_unmergeable"] += 1
            continue
        b = direct.build(doc, ds, functions=functions)
        assert b.variant == V                                    # 족의 변이와 노드까지 같다. 빠짐과 밀림의 표시도 같다
        assert facts(b.layered, b.variant) == facts(L, V)
        assert sem(b.layered.ses) == [b.variant]                 # 만든 것은 변이가 하나뿐인 SES다
        assert b.unused == ()                                    # 증거는 빠진 곳을 가리키지 않는다
        STATS["witness_built"] += 1
        STATS["witness_with_gone"] += any(n[-1] == GONE for n in V)
        STATS["witness_with_pushed"] += any(n[-1] == PUSHED for n in V)
        assert sem(apply(L.ses, ds)) == [V]


@pytest.mark.parametrize("seed", range(150))
def test_direct_plans_equal_the_plans_of_the_family(seed):
    """실행기를 붙였을 때의 계획과 실행 가능성도 같다."""
    rng = random.Random(seed)
    d = rand_system_document(rng)
    doc = load_ses_dict(d)
    L0 = unfold_layered(doc)
    b, mods = rand_binding(rng, d, "x")
    binding, library = Binding.from_dict(dict(b, time_unit=UNIT)), library_of(mods)
    L, ext = X.attach(L0, named("x"), binding, library)
    variants = sem(L.ses)
    for V in rng.sample(variants, min(3, len(variants))):
        if not mergeable(L, V):
            continue                                             # 합칠 수 없는 변이는 직접 만들지 않는다
        built = direct.build(doc, witness(L.ses.tree, V, variable_domains(doc)))
        LD, extD = X.attach(built.layered, named("x"), binding, library)
        assert X.plan(LD, extD, built.variant) == X.plan(L, ext, V)
        assert violations(X.alone(LD, extD), built.variant) == violations(X.alone(L, ext), V)
        assert X.executable(LD, extD, built.variant) == X.executable(L, ext, V)
        STATS["plans"] += 1
        STATS["plans_executable"] += X.executable(L, ext, V)


# ---------------------------------------------------------------------------
# 2. 사람이 적는 결정에서: 변수 값과 정의 수준, 구성요소 수준의 결정을 무작위로
# ---------------------------------------------------------------------------

def rand_decisions(rng: random.Random, doc, L: Layered) -> DecisionSet:
    """변수 값을 모두 정하고, 선택 지점 몇 곳에 정의 수준이나 구성요소 수준의 결정을 둔다. 서로 어긋날 수 있다."""
    T = L.ses.tree
    ds = DecisionSet()
    for name, domain in variable_domains(doc).items():
        ds = ds.assign(name, rng.choice(domain))
    points = [p for p in choice_table(L.ses, L.ses) if p.kind != "variable"]
    for point in rng.sample(points, min(len(points), rng.randint(0, 5))):
        option = rng.choice([o for o, _ in point.options])
        ds = ds.pick(point, option)                              # 정의 수준
        if rng.random() < 0.4:                                   # 같은 선택 지점을 구성요소 하나에서 다르게
            y = rng.choice(occurrences(T, point.owner))
            other = rng.choice([o for o, _ in point.options])
            what = {"aspect": dict(aspect=(other,)), "count": dict(multi_aspect=point.group, count=(other,)),
                    "alternative": dict(specialization=point.group, alternative=(other,))}[point.kind]
            ds = ds.decide(Choice(path=component_path(T, y), **what))
    return ds


def inferred(doc, functions, L, ds) -> None:
    """적힌 결정만으로는 모자랄 때. infer 는 족에 비추어 답한다.

    결정을 따르는 변이가 하나이면 그것을 만든다. 없으면 어긋났다고 한다. 여럿이면 묻는다."""
    R = apply(L.ses, ds)
    left = sem(R) if R is not None else []
    more = direct.completed(doc, ds, functions)
    assert (more is not None) == (len(left) == 1)                # 남은 변이가 하나일 때, 그때만 채운다
    try:
        b = direct.build(doc, ds, functions=functions, infer=True)
    except Undecided as e:
        assert len(left) >= 1                                    # 변이가 없는데 묻지 않는다
        STATS["infer_still_undecided"] += len(left) == 1         # 하나 남았는데도 채우지 못한 경우. 드물어야 한다
        STATS["infer_asked"] += len(left) > 1
        assert len(e.options) >= 2
        for o in e.options:                                      # 고르면 변이가 없어지는 선택지는 묻지 않는다
            assert apply(L.ses, direct._with(ds, e, o)) is not None, (e.where, e.kind, o)
        STATS["infer_asked_aspect"] += e.kind == "aspect"
        return
    except Contradiction as e:
        assert not any(mergeable(L, W) for W in left)            # 변이가 없거나, 남은 것이 모두 합칠 수 없다
        if not left and (found := re.search(r"다음 결정.*다\. (.*)", str(e))):
            named, lean, _ = direct._constraints_that_leave_none(doc, ds, functions)
            least, unsure = direct._least(lean, ds, functions)   # 함께 따를 수 없는 것들. 적은 제약과 함께 두면 변이가 없고 하나라도 빼면 있다
            S = unfold_layered(lean, functions=functions).ses
            assert named in str(e) and apply(S, least) is None and not unsure
            for less in [replace(least, choose=tuple(c for c in least.choose if c is not one)) for one in least.choose] + \
                        [replace(least, variables={k: v for k, v in least.variables.items() if k != one}) for one in least.variables]:
                assert apply(S, less) is not None, str(e)
            for one in lean.constraints:
                less = replace(lean, constraints=tuple(c for c in lean.constraints if c is not one))
                assert apply(unfold_layered(less, functions=functions).ses, least) is not None, str(e)
            assert all(f"{direct._place(c)} (" in found[1] for c in least.choose) and all(f"변수 {k} = " in found[1] for k in least.variables)
            assert found[1].count("(") + found[1].count("변수 ") == len(least.choose) + len(least.variables)
            STATS["least"] += 1
            STATS["least_with_constraints"] += bool(lean.constraints)
            STATS["least_fewer"] += len(least.choose) + len(least.variables) < len(ds.choose) + len(ds.variables)
        STATS["infer_contradiction"] += 1
        STATS["infer_empty"] += not left
        return
    assert [W for W in left if mergeable(L, W)] == [b.variant]   # 만든 것이 그 하나 남은 변이다
    assert set(b.unused) <= {c.key for c in ds.choose} | {o.key for o in ds.set}
    STATS["infer_built"] += 1


@pytest.mark.parametrize("kind", KINDS)
@pytest.mark.parametrize("seed", range(150))
def test_direct_build_agrees_with_the_family_under_random_decisions(kind, seed):
    doc, functions = document(kind, seed)
    L = unfold_layered(doc, functions=functions)
    rng = random.Random(seed * 7 + 1)
    for _ in range(4):
        ds = rand_decisions(rng, doc, L)
        try:
            patterns(L.ses, ds)
        except AlgebraError:
            STATS["random_stale"] += 1                           # 대상에 없는 선택지를 남기려는 결정. 여기서는 보지 않는다
            continue
        try:
            b = direct.build(doc, ds, functions=functions)
        except Undecided:
            STATS["random_undecided"] += 1
            inferred(doc, functions, L, ds)
            continue
        except Contradiction:
            R = apply(L.ses, ds)                                 # 만들 수 없다고 했으면 족에도 합칠 수 있는 변이가 없다
            assert R is None or not any(mergeable(L, W) for W in sem(R))
            STATS["random_contradiction"] += 1
            STATS["random_contradiction_empty"] += R is None
            continue
        R = apply(L.ses, ds)                                     # 결정 집합 전체. 쓰이지 않은 결정도 족을 비우지 않는다
        assert R is not None
        assert [W for W in sem(R) if mergeable(L, W)] == [b.variant]
        STATS["random_built"] += 1
        STATS["random_unused"] += bool(b.unused)
        STATS["random_with_gone"] += any(n[-1] == GONE for n in b.variant)


# ---------------------------------------------------------------------------
# 3. 손으로 만든 예
# ---------------------------------------------------------------------------

SHOP = {"ses": "1.0", "name": "Shop",
        "variables": {"n": {"type": "int", "range": [1, 3], "default": 2},
                      "mode": {"type": "enum", "values": ["a", "b"]}},
        "entities": {
            "Shop": {"root": True, "aspects": {"d": {"parts": ["Line", "Store"]}}},
            "Line": {"multi_aspects": {"cells": {"part": "Cell", "cardinality": {"var": "n"}, "naming": "c{i}"}}},
            "Cell": {"attributes": {"t": {"type": "int", "default": 1}},
                     "specializations": {"kind": {"alternatives": ["Fast", "Slow"], "default": "Slow"}}},
            "Fast": {"extends": "Cell", "attributes": {"t": {"type": "int", "default": 9}}},
            "Slow": {"extends": "Cell"},
            "Store": {"specializations": {
                "size": {"alternatives": ["Big", "Small", "NoStore"],
                         "select": {"when": {"var": "mode", "eq": "a"}, "then": "Big"}}},
                      "aspects": {"racks": {"parts": ["Rack"]}}},
            "Big": {"extends": "Store"}, "Small": {"extends": "Store"},
            "NoStore": {"extends": "Store", "stereotype": "void"},
            "Rack": {"specializations": {"r": {"alternatives": ["Steel", "Wood"]}}},
            "Steel": {"extends": "Rack"}, "Wood": {"extends": "Rack"}}}
ALL_FAST = Choice(at="Cell", specialization="kind", alternative=("Fast",))
STEEL = Choice(at="Rack", specialization="r", alternative=("Steel",))


def shop(**variables):
    return DecisionSet(variables={k: (v,) for k, v in variables.items()})


def test_undecided_choice_points_are_named():
    doc = load_ses_dict(SHOP)
    with pytest.raises(Undecided, match="변수 n") as e:
        direct.build(doc, shop(mode="a"))
    assert (e.value.where, e.value.kind, e.value.group, e.value.options) == ((), "variable", "n", [1, 2, 3])
    with pytest.raises(Undecided, match="Shop/Line/c0: specialization kind 의 대안") as e:
        direct.build(doc, shop(mode="a", n=2))
    assert (e.value.where, e.value.options) == (("Shop", "Line", "c0"), ["Fast", "Slow"])
    with pytest.raises(Undecided, match="Shop/Store/Rack") as e:           # 규칙이 Big 을 고른 뒤의 선택 지점
        direct.build(doc, shop(mode="a", n=2).decide(ALL_FAST))
    with pytest.raises(Undecided, match="Shop/Store: specialization size") as e:
        direct.build(doc, shop(mode="b", n=2).decide(ALL_FAST))            # 규칙이 정하지 않는 변수 값
    assert e.value.options == ["Big", "Small", "NoStore"]
    b = direct.build(doc, shop(mode="a", n=2).decide(ALL_FAST).decide(STEEL))
    sk = skeleton(b.layered.ses.tree, b.layered.void, b.variant)
    assert sorted(sk.parts["Line"].parts) == ["c0", "c1"] and sk.parts["Store"].labels == ("Store", "Big")
    assert b.sigma == {"n": 2, "mode": "a"} and b.unused == ()
    assert set(b.used) == {ALL_FAST.key, STEEL.key}


def test_a_removed_component_is_not_built_and_its_decisions_are_not_needed():
    doc = load_ses_dict(SHOP)
    none = Choice(at="Store", specialization="size", alternative=("NoStore",))
    b = direct.build(doc, shop(mode="b", n=1).decide(ALL_FAST).decide(none))     # Rack 의 종류를 묻지 않는다
    sk = skeleton(b.layered.ses.tree, b.layered.void, b.variant)
    assert sk.absent == ("Store",) and not any("Rack" in n for n in b.variant)
    again = direct.build(doc, shop(mode="b", n=1).decide(ALL_FAST).decide(none).decide(STEEL))
    assert again.variant == b.variant and again.unused == (STEEL.key,)          # 쓰이지 않은 결정을 알려 준다


def test_defaults_are_used_only_when_asked():
    doc = load_ses_dict(SHOP)
    big = Choice(at="Store", specialization="size", alternative=("Big",))
    ds = shop(mode="b").decide(big).decide(STEEL)
    with pytest.raises(Undecided):
        direct.build(doc, ds)
    b = direct.build(doc, ds, use_defaults=True)
    assert b.sigma["n"] == 2                                                    # 변수의 기본값
    sk = skeleton(b.layered.ses.tree, b.layered.void, b.variant)
    assert [sk.parts["Line"].parts[c].labels for c in ("c0", "c1")] == [("Cell", "Slow")] * 2   # specialization 의 기본값


def test_decisions_by_component_path_and_overrides_reach_single_replicas():
    doc = load_ses_dict(SHOP)
    ds = shop(mode="a", n=3).decide(STEEL).decide(ALL_FAST) \
        .decide(Choice(path=("Shop", "Line", "c1"), specialization="kind", alternative=("Fast", "Slow")))
    b = direct.build(doc, ds)                                                   # 정의 수준과 경로 수준은 모두 적용된다
    assert b.unused == ()
    ds = shop(mode="a", n=3).decide(STEEL) \
        .decide(Choice(path=("Shop", "Line", "c0"), specialization="kind", alternative=("Fast",))) \
        .decide(Choice(path=("Shop", "Line", "c1"), specialization="kind", alternative=("Slow",))) \
        .decide(Choice(path=("Shop", "Line", "c2"), specialization="kind", alternative=("Fast",))) \
        .override(Override("t", 5, path=("Shop", "Line", "c2"))) \
        .override(Override("t", 3, at="Cell")) \
        .override(Override("t", 7, path=("Shop", "Line", "c9")))
    b = direct.build(doc, ds)
    line = interpret(b.layered, b.variant)["attr"]["children"]["Line"]["children"]
    assert [line[c]["params"]["t"] for c in ("c0", "c1", "c2")] == [9, 3, 5]
    assert b.unused == (("set", "path", ("Shop", "Line", "c9"), "t"),)
    L = with_overrides(unfold_layered(doc), ds, skip_invalid=True)              # 족 전체를 펼친 길과 같다
    (V,) = sem(apply(L.ses, ds))
    assert facts(Layered(apply(L.ses, ds), L.void, L.extensions), V) == facts(b.layered, b.variant)


def test_contradictions_are_reported_where_they_arise():
    doc = load_ses_dict(SHOP)
    small = Choice(at="Store", specialization="size", alternative=("Small",))
    with pytest.raises(Contradiction, match="Shop/Store: specialization size 에 남는 대안이 없다"):
        direct.build(doc, shop(mode="a", n=1).decide(ALL_FAST).decide(small))    # 규칙은 Big, 결정은 Small
    d = dict(SHOP, constraints=[{"name": "no_fast_with_three", "when": {"var": "n", "eq": 3},
                                 "forbid": {"selected": "Cell/kind=Fast"}}])
    doc = load_ses_dict(d)
    with pytest.raises(Contradiction, match="제약 no_fast_with_three 을 어긴다"):
        direct.build(doc, shop(mode="a", n=3).decide(ALL_FAST).decide(STEEL))
    direct.build(doc, shop(mode="a", n=2).decide(ALL_FAST).decide(STEEL))


POOL = {"ses": "1.0", "name": "Plant", "variables": {"mode": {"type": "enum", "values": ["a", "b"]}, "n": {"type": "int", "range": [1, 4]}},
        "entities": {
            "Plant": {"root": True, "aspects": {"plantDec": {"parts": ["Pool"]}}}, "M1": {}, "M2": {},
            "Pool": {"multi_aspects": {"rep": {"part": "M1", "cardinality": {"var": "n"}}},
                     "specializations": {"kind": {"alternatives": ["Dual", "Plain", "Own", "Same", "Two"]}}},
            "Dual": {"extends": "Pool", "aspects": {"dualDec": {"parts": ["M1", "M2"], "rule": {"var": "mode", "eq": "a"}}}},
            "Same": {"extends": "Pool", "redefines": ["rep"], "aspects": {"rep": {"parts": ["M2"]}, "more": {"parts": ["M2"]}}},
            "Two": {"extends": "Pool", "multi_aspects": {"free": {"part": "M2", "cardinality": {"min": 1}}}},
            "Own": {"extends": "Pool", "redefines": ["rep"], "aspects": {"ownDec": {"parts": ["M2"]}}},
            "Plain": {"extends": "Pool"}}}
AT, ON, NODE = dict(at="Dual"), dict(path=("Plant", "Pool")), dict(node=("Plant", "plantDec", "Pool", "kind", "Dual"))
FALSE = "이 변수 값에서 [Dual/dualDec] 는 규칙이 거짓이어서 쓸 수 없다"
COUNT = "multi-aspect rep 의 개수는 문서와 변수 값으로 [2] 인데 결정 at/Pool 는 [3] 를 남긴다"
CONFLICT, RULE, ALONE = "결정들이 서로 어긋난다", "결정이 분해의 규칙과 어긋난다", "이 결정을 따르는 분해가 이 자리에 없다"


@pytest.mark.parametrize("kind, mode, chosen, says, named, silent", [
    # 정의의 결정 둘. 규칙은 걸리지 않았다. mode 가 b 여서 규칙이 거짓이어도 그렇다
    ("Dual", "a", [dict(at="Dual", aspect=("dualDec",)), dict(at="Pool", aspect=("rep",))], CONFLICT,
     ["at/Dual 는 Dual 의 분해 가운데 ['dualDec'] 를 쓰라고", "at/Pool 는 Pool 의 분해 가운데 ['rep'] 를 쓰라고", 'at/Pool 나 at/Dual 의 aspect 에 "~" 를 함께'],
     ["규칙", "path"]),
    # 규칙이 거짓인 쪽은 쓸 수 없다고 적고, 조언은 그대로 하면 풀리는 쪽만 든다
    ("Dual", "b", [dict(at="Dual", aspect=("dualDec",)), dict(at="Pool", aspect=("rep",))], CONFLICT,
     ["at/Dual", "at/Pool", FALSE, '써도 되면 at/Dual 의 aspect 에 "~" 를 함께'], [RULE]),
    ("Dual", "b", [dict(at="Pool", aspect=("rep",)), dict(ON, aspect=("dualDec",))], CONFLICT, [direct.BOTH_APPLY, FALSE], [direct.PER_PLACE, '"~"']),
    # 정의와 자리
    ("Dual", "a", [dict(AT, aspect=("dualDec",)), dict(ON, aspect=("rep",))], CONFLICT,
     ["path/Plant/Pool 는 이 구성요소를 나눌 분해로 ['rep'] 를", f"{direct.BOTH_APPLY}. {direct.PER_PLACE}", 'at/Dual 의 aspect 에 "~"'], ["규칙"]),
    ("Dual", "a", [dict(AT, aspect=("dualDec", "~")), dict(ON, aspect=("rep",)), dict(at="Pool", aspect=("~",))], CONFLICT,
     ["at/Pool 는 Pool 의 분해를 쓰지 말라고", "path/Plant/Pool"], ["at/Dual"]),
    # 노드를 가리킨 결정. at 의 결정이 없는데 그것을 지우라고 하지 않는다. 그 정의에 없는 이름은 쓰지 말라는 말이다(정의 15)
    ("Dual", "a", [dict(NODE, aspect=("dualDec",)), dict(ON, aspect=("rep",))], CONFLICT,
     ["node/Plant/plantDec/Pool/kind/Dual 는 Dual 의 분해 가운데 ['dualDec'] 를", "node, path 로 적은 결정은 모두 적용되고"], ["(at)", "at 의"]),
    ("Dual", "a", [dict(NODE, aspect=("rep",)), dict(at="Pool", aspect=("~",))], CONFLICT,
     ["Dual 의 분해를 쓰지 말라고 한다(Dual 에 분해 ['rep'] 가 없다)"], ["['rep'] 를 쓰라고", "(at)"]),
    # 둘 다 쓰지 말라고 했다. 걸리지 않은 결정은 적지 않는다
    ("Dual", "a", [dict(AT, aspect=("~",)), dict(at="Pool", aspect=("~",)), dict(at="Pool", multi_aspect="rep", count=(1,))], CONFLICT,
     ["Dual 의 분해를 쓰지 말라고", "Pool 의 분해를 쓰지 말라고"], ["개수", '"~"']),
    # 규칙이 까닭이다
    ("Dual", "b", [dict(AT, aspect=("dualDec",))], RULE, ["at/Dual", FALSE], [CONFLICT, "at/Pool"]),
    ("Dual", "b", [dict(AT, aspect=("dualDec", "~")), dict(at="Pool", aspect=("~",))], RULE,
     ["at/Pool 는 Pool 의 분해를 쓰지 말라고"], [CONFLICT, "at/Dual"]),
    # 결정 하나로 막힌다
    ("Plain", "a", [dict(at="Pool", aspect=("~",))], ALONE, ["후보 분해는 [Pool/rep] 이고"], [CONFLICT, "규칙"]),
    ("Own", "a", [dict(ON, aspect=("rep",))], ALONE, ["후보 분해는 [Own/ownDec] 이고", "[Pool/rep] 는 redefines 로 가려져"], [CONFLICT, "규칙"]),
    # 같은 이름으로 다시 적은 분해가 후보에 있으면 가려진 것은 상관이 없다
    ("Same", "a", [dict(ON, aspect=("rep",)), dict(at="Same", aspect=("more",))], CONFLICT, ["후보 분해는 [Same/rep, Same/more] 이고"], ["redefines"]),
    # 분해가 모두 가려진 구성원에 대한 정의의 결정에는 조건이 없다(정의 15). 막히지 않는다
    ("Own", "a", [dict(at="Own", aspect=("ownDec",)), dict(at="Pool", aspect=("rep",))], None, [], []),
    # 개수. 결정끼리 어긋난 것과 문서의 개수에 어긋난 것. 결정이 적은 개수에 문서가 허용하지 않는 것이 있으면 그것도 덧붙인다
    ("Plain", "a", [dict(at="Pool", multi_aspect="rep", count=(2,)), dict(ON, multi_aspect="rep", count=(3,))], CONFLICT,
     ["at/Pool 는 multi-aspect rep 의 개수로 [2] 를", "path/Plant/Pool 는 multi-aspect rep 의 개수로 [3] 를", "multi-aspect rep 의 개수는 문서와 변수 값으로 [2]이다"], ["인데"]),
    # 개수만 정한 결정은 규칙과 어긋난 것이 아니다. 다른 후보의 규칙이 거짓인 것은 덧붙이기만 한다
    ("Dual", "b", [dict(at="Pool", multi_aspect="rep", count=(3,))], COUNT, [FALSE], [CONFLICT, RULE]),
    ("Dual", "b", [dict(at="Pool", multi_aspect="rep", count=(2,)), dict(ON, multi_aspect="rep", count=(3,))], CONFLICT, [FALSE, "문서와 변수 값으로 [2]이다"], [RULE, "인데"]),
    ("Dual", "a", [dict(at="Pool", multi_aspect="rep", count=(3,)), dict(at="Pool", aspect=("rep",))], COUNT,
     ["Pool 의 분해 가운데 ['rep'] 를 쓰라고", '"~"'], [CONFLICT, "규칙"]),
    # 문서가 허용하는 개수를 두고 결정끼리 어긋난 것은 문서와 어긋났다고 하지 않는다
    ("Two", "a", [dict(ON, multi_aspect="rep", count=(3,)), dict(at="Two", multi_aspect="free", count=(2,)), dict(ON, multi_aspect="free", count=(3,))],
     COUNT.replace("at/Pool", "path/Plant/Pool"), ["at/Two 는 multi-aspect free 의 개수로 [2] 를", "path/Plant/Pool 는 multi-aspect free 의 개수로 [3] 를"], ["free 의 개수는 문서와"]),
])
def test_the_message_says_what_leaves_no_decomposition(kind, mode, chosen, says, named, silent):
    """남는 분해가 없는 까닭. 결정끼리 어긋난 것을 규칙의 탓이라고 하지 않고, 걸리지 않은 결정을 적지 않는다."""
    doc = load_ses_dict(POOL)
    ds = DecisionSet().assign("mode", mode).assign("n", 2).decide(Choice(at="Pool", specialization="kind", alternative=(kind,)))
    for what in chosen:
        ds = ds.decide(Choice(**what))
    if says is None:
        direct.build(doc, ds, infer=True)
        return
    with pytest.raises(Contradiction) as e:
        direct.build(doc, ds, infer=True)
    text = str(e.value)
    assert text.startswith(f"Plant/Pool: 남는 분해가 없다. {says}"), text
    assert all(x in text for x in named) and not any(x in text for x in silent), text


def test_the_message_tells_what_was_filled_in_from_what_was_written():
    """남은 변이들에서 P 의 분해가 쓰이지 않는다는 것은 도구가 찾은 것이다. 사람이 적은 결정이라고 하지 않고, 그것을 고치라고도 하지 않는다."""
    x = {"parts": ["X"]}
    doc = load_ses_dict({"ses": "1.0", "name": "Line", "constraints": [{"name": "c", "forbid": {"selected": {"at": "P", "aspect": "a"}}}], "entities": {
        "Line": {"root": True, "aspects": {"l": {"parts": [{"def": "P", "alias": "p0"}, {"def": "P", "alias": "p1"}]}}}, "X": {},
        "P": {"aspects": {"a": x}, "specializations": {"k": {"alternatives": ["D", "E"], "default": "D"}}},
        "D": {"extends": "P", "aspects": {"c": x}}, "E": {"extends": "P", "redefines": "*"}}})
    ds = DecisionSet().decide(Choice(path=("Line", "p0"), aspect=("a",)))
    with pytest.raises(Contradiction) as e:
        direct.build(doc, ds, use_defaults=True, infer=True)
    assert str(e.value).endswith("Line/p0: 남는 분해가 없다. 결정과 남은 변이들에서 정해진 것이 서로 어긋난다. 남은 변이들에서 정해진 것 at/P 는 P 의 분해를 쓰지 말라고 한다. "
                                 "결정 path/Line/p0 는 이 구성요소를 나눌 분해로 ['a'] 를 쓰라고 한다. "
                                 "이 자리의 후보 분해는 [P/a, D/c] 이고 그 가운데 꼭 하나를 쓴다"), str(e.value)
    assert str(e.value).startswith(direct.DEFAULTS_CLASH)
    direct.build(doc, ds.decide(Choice(at="P", specialization="k", alternative=("E",))))        # 글이 시키는 대로 하면 만들어진다


PLACES = {"ses": "1.0", "name": "R", "variables": {"v": {"type": "int", "range": [1, 3], "default": 1}}, "entities": {
    "R": {"root": True, "aspects": {"m": {"parts": ["First", "Pool"]}}}, "X": {},
    "First": {"aspects": {"one": {"parts": ["X"], "rule": {"var": "v", "eq": 1}}, "two": {"parts": ["X"], "rule": {"not": {"var": "v", "eq": 1}}}}},
    "Pool": {"aspects": {"own": {"parts": ["X"]}}, "specializations": {
        "k": {"alternatives": ["Dual", "Plain", "Third"], "select": {"when": {"var": "v", "eq": 3}, "then": "Third"}}}},
    "Dual": {"extends": "Pool", "aspects": {"b": {"parts": ["X"]}}}, "Plain": {"extends": "Pool"}, "Third": {"extends": "Pool"}}}
DUAL = dict(at="Pool", specialization="k", alternative=("Dual",))
RIVALS = [DUAL, dict(at="Dual", aspect=("b",)), dict(at="Pool", aspect=("own",))]
TOGETHER = "다음 결정들은 함께 따를 수 없다. "
NO_DUAL = {"name": "c1", "when": {"var": "v", "eq": 2}, "forbid": {"selected": "Pool/k=Dual"}}


@pytest.mark.parametrize("constraints, chosen, given, defaults, says", [
    # v 를 정하지 않아 막힌 자리까지 가지 못한다. 까닭이 아닌 결정은 적지 않는다
    ([], [dict(at="First", aspect=("one", "two")), *RIVALS], {}, False,
     TOGETHER + "at/Pool (k: ['Dual']), at/Dual (분해: ['b']), at/Pool (분해: ['own'])"),
    ([NO_DUAL], [DUAL], {"v": (2,)}, False,
     "결정을 따르는 어느 변이도 제약 c1 을 지키지 못한다. " + TOGETHER + "at/Pool (k: ['Dual']), 변수 v = [2]"),
    # 기본값(v=1)으로 만들어 가면 First 에서 먼저 막히지만, 기본값이 없어도 변이가 없고 그 까닭은 Pool 에 있다
    ([], [dict(at="First", aspect=("two",)), *RIVALS], {}, True, TOGETHER + "at/Pool (k: ['Dual']), at/Dual (분해: ['b']), at/Pool (분해: ['own'])"),
    # 결정 하나로 막힌다
    ([{"name": "c2", "forbid": {"selected": "Pool/k=Dual"}}], [DUAL], {}, False,
     "결정을 따르는 어느 변이도 제약 c2 을 지키지 못한다. 다음 결정을 따르는 변이가 없다. at/Pool (k: ['Dual'])"),
])
def test_what_cannot_hold_together_is_named_while_something_is_still_open(constraints, chosen, given, defaults, says):
    """정하지 않은 것이 남은 채로 변이가 없으면, 함께 따를 수 없는 결정들만 가려 적는다."""
    doc = load_ses_dict({**PLACES, "constraints": constraints})
    ds = DecisionSet(variables=given, choose=tuple(Choice(**x) for x in chosen))
    with pytest.raises(Contradiction) as e:
        direct.build(doc, ds, use_defaults=defaults, infer=True)
    assert str(e.value) == says and direct.why_none(doc, ds) == says


def test_what_was_not_checked_to_be_a_cause_is_said_so():
    """변수 값의 조합이 많으면 변수를 빼 보지 못한다. 그런 것은 까닭이 아닐 수 있다고 적는다."""
    d = json.loads(json.dumps(PLACES))
    d["variables"].update({f"w{i}": {"type": "int", "range": [1, 10]} for i in range(4)})
    d["entities"]["First"]["aspects"]["two"]["rule"] = {"any": [{"var": f"w{i}", "eq": 9} for i in range(4)]}
    ds = DecisionSet(variables={f"w{i}": (1,) for i in range(4)}, choose=tuple(Choice(**x) for x in RIVALS))
    text = direct.why_none(load_ses_dict(d), ds)
    head, tail = text.split(". 이 가운데 ")
    named = re.findall(r"변수 (w\d) = ", head)
    assert head.startswith(TOGETHER + "at/Pool (k: ['Dual']), at/Dual (분해: ['b']), at/Pool (분해: ['own']), 변수 w") and 0 < len(named) < 4
    assert tail == f"{', '.join(f'변수 {x}' for x in named)} 는 까닭이 아닐 수 있다. 셀 것이 많거나 셀 수 없어 빼 보지 못했다"


@pytest.mark.parametrize("chosen, v, says, silent", [
    # 선택 규칙은 v 가 3 이면 Third 만 남긴다
    ([dict(at="Pool", specialization="k", alternative=("Dual", "Third")), dict(path=("R", "Pool"), specialization="k", alternative=("Dual",))], 3,
     "문서의 선택 규칙은 ['Third'] 를 남기고, 결정 path/R/Pool 는 ['Dual'] 를 남긴다. 둘이 어긋난다", "at/Pool"),
    ([DUAL, dict(path=("R", "Pool"), specialization="k", alternative=("Plain",))], 2,
     "결정 at/Pool 는 ['Dual'] 를 남긴다, 결정 path/R/Pool 는 ['Plain'] 를 남긴다. " + f"{direct.BOTH_APPLY}. {direct.PER_PLACE}", "선택 규칙"),
    # 자리의 결정도 선택 규칙과 어긋난다. at 의 결정을 지워도 풀리지 않으므로 그렇게 하라고 하지 않는다
    ([DUAL, dict(path=("R", "Pool"), specialization="k", alternative=("Plain",))], 3, direct.BOTH_APPLY, direct.PER_PLACE),
    ([dict(path=("R", "Pool"), specialization="k", alternative=("Dual",)), dict(node=("R", "m", "Pool"), specialization="k", alternative=("Plain",))], 2,
     "node, path 로 적은 결정은 모두 적용되고", "(at)"),
])
def test_the_message_on_a_choice_point_names_what_is_in_the_way(chosen, v, says, silent):
    with pytest.raises(Contradiction) as e:
        direct.build(load_ses_dict(PLACES), DecisionSet(variables={"v": (v,)}, choose=tuple(Choice(**x) for x in chosen)))
    assert says in str(e.value) and silent not in str(e.value), str(e.value)


def test_a_choice_point_blocked_by_what_the_tool_filled_in_gives_no_advice():
    """도구가 채운 것이 걸리면 결정이라고 부르지 않고, at 의 결정을 지우라고 하지 않는다."""
    found, own = Choice(**DUAL), Choice(path=("R", "Pool"), specialization="k", alternative=("Plain",))
    options = ["Dual", "Plain", "Third"]
    text = direct._clash([found, own], "alternative", options, options, (own,))
    assert text == ("이 자리에 걸린 결정과 남은 변이들에서 정해진 것이 서로 어긋난다. "
                    "남은 변이들에서 정해진 것 at/Pool 는 ['Dual'] 를 남긴다, 결정 path/R/Pool 는 ['Plain'] 를 남긴다")
    # 사람의 결정만으로 막히면 그것만 적는다. 다른 순서로 적은 것도 사람의 결정이다
    loose = replace(found, alternative=("Dual", "Plain"))
    for here in ([loose, own], [own, loose]):
        text = direct._clash(here, "alternative", ["Third"], options, (own,))
        assert text == "문서의 선택 규칙은 ['Third'] 를 남기고, 결정 path/R/Pool 는 ['Plain'] 를 남긴다. 둘이 어긋난다"
    assert direct._named(Choice(at="P", aspect=("b", "a")), (Choice(at="P", aspect=("a", "b")),)) == "결정 at/P"


BODY = {"parts": ["X"]}
ONE = {"root": True, "aspects": {"m": {"parts": ["P"]}}}


def told_by(entities: dict, chosen: list, build=True, **extra) -> tuple:
    """(문서, 결정 집합, 조립이 막힌 까닭의 글). build 가 거짓이면 변이가 없는 까닭의 글이다."""
    values, functions = extra.pop("values", {}), extra.pop("functions", None)
    how = {k: extra.pop(k) for k in ("infer", "use_defaults") if k in extra}
    doc = load_ses_dict({"ses": "1.0", "name": "R", "entities": {"R": ONE, "X": {}, **entities}, **extra})
    ds = DecisionSet(variables={k: (v,) for k, v in values.items()}, choose=tuple(Choice(**c) for c in chosen))
    if not build:
        assert direct._family(doc, ds, functions).variants == 0
        return doc, ds, direct.why_none(doc, ds, functions)
    with pytest.raises(Contradiction) as e:
        direct.build(doc, ds, functions=functions, **how)
    return doc, ds, str(e.value)


@pytest.mark.parametrize("v, after", [(1, ". 문서의 선택 규칙은 이 변수 값에서 ['E1'] 를 남긴다"), (2, "")])
def test_one_decision_does_not_clash_with_itself(v, after):
    """한 결정이 이 자리에 없는 대안만 남겼다. 같은 이름의 specialization 을 가진 다른 대안의 것이다. 어긋날 상대가 없다."""
    text = told_by({
        "P": {"specializations": {"k": {"alternatives": ["D", "E"]}}},
        "D": {"extends": "P", "specializations": {"s": {"alternatives": ["D1"]}}}, "D1": {"extends": "D"},
        "E": {"extends": "P", "specializations": {"s": {"alternatives": ["E1", "E2"], "select": {"when": {"var": "v", "eq": 1}, "then": "E1"}}}},
        "E1": {"extends": "E"}, "E2": {"extends": "E"}},
        [dict(at="P", specialization="k", alternative=("E",)), dict(path=("R", "P"), specialization="s", alternative=("D1",))],
        variables={"v": {"type": "int", "range": [1, 2]}}, values={"v": v})[2]
    assert text == ("R/P: specialization s 에 남는 대안이 없다. "
                    "결정 path/R/P 는 ['D1'] 를 남기는데 이 자리에서 고를 수 있는 것은 ['E1', 'E2'] 이다" + after)


def test_the_counts_the_document_allows_are_said_once():
    here = [dict(path=("R", "P"), multi_aspect="r", count=c) for c in ((3, 9), (2, 9))]
    many = {"P": {"multi_aspects": {"r": {"part": "X", "cardinality": {"min": 1, "max": 4}}}}}
    assert told_by(many, here)[2] == (
        "R/P: 남는 분해가 없다. 결정 path/R/P 는 multi-aspect r 의 개수로 [3, 9] 를 남긴다; 결정 path/R/P 는 multi-aspect r 의 개수로 [2, 9] 를 남긴다; "
        "multi-aspect r 의 개수는 문서와 변수 값으로 1 이상 4 이하이다")
    assert told_by(many, [dict(path=("R", "P"), multi_aspect="r", count=(9,))])[2] == (
        "R/P: 남는 분해가 없다. multi-aspect r 의 개수는 문서와 변수 값으로 1 이상 4 이하 인데 결정 path/R/P 는 [9] 를 남긴다")


def test_all_that_must_be_eased_together_are_named():
    """한 정의에 대한 세 결정이 둘씩은 맞고 셋은 어긋난다. 셋 모두에 "~" 를 적어야 다른 정의의 분해를 쓸 수 있다."""
    node = ("R", "m", "P", "k", "D")
    doc, ds, text = told_by({"P": {"aspects": {"a": BODY}, "specializations": {"k": {"alternatives": ["D"]}}},
                             "D": {"extends": "P", "aspects": {"b": BODY, "c": BODY, "d": BODY}}},
                            [dict(at="D", aspect=("b", "c")), dict(node=node, aspect=("c", "d")), dict(at="D", aspect=("b", "d"))])
    assert text.endswith('써도 되면 at/D, node/R/m/P/k/D 로 적은 결정 3개 모두의 aspect 에 "~" 를 함께 적는다'), text
    for eased in ((0, 1), (0, 2), (1, 2), (0, 1, 2)):
        choose = tuple(replace(c, aspect=(*c.aspect, "~")) if i in eased else c for i, c in enumerate(ds.choose))
        assert ("남는 분해가 없다" in stopped(doc, replace(ds, choose=choose))) == (len(eased) == 2)


def test_deleting_a_decision_is_not_advised_when_the_tool_can_fill_it_in_again():
    """기본값 때문에 막힌 것은 기본값과 달라야 하는 것을 적으면 풀린다. at 의 결정을 지우면 도구가 같은 것을 다시 채워 또 막힐 수 있다."""
    parts = {"R": {"root": True, "aspects": {"m": {"parts": [{"def": "P", "alias": "p0"}, {"def": "P", "alias": "p1"}]}}}}
    either = {"k": {"alternatives": ["D", "E"], "default": "D"}}
    how = dict(infer=True, use_defaults=True)
    text = told_by({**parts, "P": {"aspects": {"a": BODY}, "specializations": either},
                    "D": {"extends": "P", "aspects": {"c": BODY, "e": BODY}}, "E": {"extends": "P", "aspects": {"c": BODY}}},
                   [dict(path=("R", "p0"), aspect=("c",)), dict(at="D", aspect=("~",))], **how)[2]
    assert text.startswith(direct.DEFAULTS_CLASH) and text.endswith(direct.BOTH_APPLY), text
    text = told_by({**parts, "P": {"specializations": either}, "E": {"extends": "P", "specializations": {"s": {"alternatives": ["E1", "E2"]}}},
                    "D": {"extends": "P", "specializations": {"s": {"alternatives": ["D1", "D2"]}}},
                    "E1": {"extends": "E"}, "E2": {"extends": "E"}, "D1": {"extends": "D"}, "D2": {"extends": "D"}},
                   [dict(path=("R", "p0"), specialization="s", alternative=("D1", "E1")), dict(at="D", specialization="s", alternative=("D2",))], **how)[2]
    assert text.startswith(direct.DEFAULTS_CLASH) and text.endswith(direct.BOTH_APPLY), text


def test_a_place_without_a_decomposition_is_not_why_no_variant_is_left():
    """분해를 정할 수 없는 구성요소를 가진 것도 변이다. 변이가 없는 까닭은 그 아래에서 어긋난 결정들이다."""
    d = {"R": {"root": True, "aspects": {"m": {"parts": ["F", "P"]}}}, "F": {"aspects": {"two": {**BODY, "rule": {"var": "v", "eq": 2}}}},
         "P": {"aspects": {"own": BODY}, "specializations": {"k": {"alternatives": ["D"]}}}, "D": {"extends": "P", "aspects": {"b": BODY}}}
    chosen = [dict(at="D", aspect=("b",)), dict(at="P", aspect=("own",))]
    v = dict(variables={"v": {"type": "int", "range": [1, 2]}}, values={"v": 1})
    assert told_by(d, chosen, **v)[2].startswith("R/F: 분해를 정할 수 없다")
    assert told_by(d, chosen, build=False, **v)[2] == TOGETHER + "at/D (분해: ['b']), at/P (분해: ['own'])"


@pytest.mark.parametrize("top, work, unsure", [(3, None, ""), (2000, None, ""), (2000, 2000, ". 이 가운데 at/H (분해: ['x']), at/G (k: ['G1']) 는 까닭이 아닐 수 있다. 셀 것이 많거나 셀 수 없어 빼 보지 못했다")])
def test_what_fails_for_different_reasons_at_different_values_is_named_whole(monkeypatch, top, work, unsure):
    """v 가 1 이면 G 의 결정이, 크면 F 의 결정이 막는다. 한 값에서 가린 것으로는 모자라므로 모든 값에서 가린다. H 의 결정과 G 의 대안은 상관이 없다.

    세는 일에는 한도가 있다. 그것을 넘으면 빼 보지 못한 것을 까닭이 아닐 수 있다고 적는다. 같은 자리의 까닭인 결정과 섞이지 않게 무엇을
    정한 결정인지도 적는다."""
    if work:
        monkeypatch.setattr(direct, "CAUSE_WORK", work)
        monkeypatch.setattr(direct, "CAUSE_TIMES", 0)
    low, high = {"var": "v", "le": 1}, {"not": {"var": "v", "le": 1}}
    one = {"aspects": {"low": {**BODY, "rule": low}, "high": {**BODY, "rule": high}}}
    text = told_by({"R": {"root": True, "aspects": {"m": {"parts": ["F", "G", "H"]}}}, "F": one, "H": {"aspects": {"x": BODY, "y": BODY}},
                    "G": {**one, "specializations": {"k": {"alternatives": ["G1", "G2"]}}}, "G1": {"extends": "G"}, "G2": {"extends": "G"}},
                   [dict(at="G", specialization="k", alternative=("G1",)), dict(at="H", aspect=("x",)), dict(at="F", aspect=("low",)), dict(at="G", aspect=("high",))], build=False,
                   variables={"v": {"type": "int", "range": [1, top]}})[2]
    named = ["at/F (분해: ['low'])", "at/G (분해: ['high'])"]
    assert text == TOGETHER + ", ".join((["at/G (k: ['G1'])", "at/H (분해: ['x'])"] if unsure else []) + named) + unsure


def test_decisions_are_sorted_out_at_a_value_that_has_a_variant():
    """제약 때문에 v 가 1 이면 변이가 없다. 거기서는 어느 결정도 까닭으로 드러나지 않으므로 변이가 있는 값에서 가린다. 값이 많아도 한 번에 가려진다."""
    text = told_by({"R": {"root": True, "aspects": {"m": {"parts": ["P", "H"]}}}, "H": {"aspects": {"x": BODY, "y": BODY}},
                    "P": {"aspects": {"own": BODY}, "specializations": {"k": {"alternatives": ["D"]}}}, "D": {"extends": "P", "aspects": {"b": BODY}}},
                   [dict(at="H", aspect=("x",)), dict(at="D", aspect=("b",)), dict(at="P", aspect=("own",))], build=False,
                   variables={"v": {"type": "int", "range": [1, 4000]}},
                   constraints=[{"name": x, "when": {"var": "v", "eq": 1}, "forbid": {"selected": {"at": "H", "aspect": x}}} for x in "xy"])[2]
    assert text == TOGETHER + "at/D (분해: ['b']), at/P (분해: ['own'])"


def test_a_document_without_variants_is_not_blamed_on_the_decisions():
    """선택 규칙이 어느 값에서도 아무것도 남기지 않거나 제약이 모두 지우면, 결정이 없어도 변이가 없다."""
    whose = "결정이 하나도 없어도 이 문서에는 변이가 없다. 문서를 먼저 고친다"
    v = {"v": {"type": "int", "range": [1, 3]}}
    here = [dict(at="P", specialization="k", alternative=("D",))]
    three = {"D": {"extends": "P"}, "E": {"extends": "P"}, "H": {"specializations": {"h": {"alternatives": ["H1", "H2"]}}},
             "H1": {"extends": "H"}, "H2": {"extends": "H"}, "R": {"root": True, "aspects": {"m": {"parts": ["H", "P"]}}}}
    never = {"P": {"specializations": {"k": {"alternatives": ["D", "E"]}}}}
    cons = [{"name": "c", "forbid": {"any": [{"selected": "P/k=D"}, {"selected": "P/k=E"}]}}]
    doc, ds, text = told_by({**three, **never}, here, build=False, variables=v, constraints=cons)
    assert text == f"결정을 따르는 어느 변이도 제약 c 을 지키지 못한다. {whose}"
    assert direct.why_none(doc, None) == direct.why_none(doc, DecisionSet()) == text
    with pytest.raises(Contradiction, match=whose):
        direct.build(doc, ds, infer=True)


CLASH = {"P": {"aspects": {"own": BODY}, "specializations": {"k": {"alternatives": ["D", "E"]}}}, "D": {"extends": "P", "aspects": {"b": BODY}}, "E": {"extends": "P"}}
RIVAL = [dict(at="P", specialization="k", alternative=("D",)), dict(at="D", aspect=("b",)), dict(at="P", aspect=("own",))]


def linked(n: int, more=()) -> dict:
    """specialization 을 가진 부분 n 개와, 이웃한 둘을 잇는 제약들. 고른 것을 정하지 않으면 항이 2의 n 제곱까지 는다."""
    ents = {f"M{i}": {"specializations": {"t": {"alternatives": [f"M{i}x", f"M{i}y"]}}} for i in range(n)}
    ents.update({f"M{i}{s}": {"extends": f"M{i}"} for i in range(n) for s in "xy"})
    return {"entities": {**ents, **CLASH, "Q": {"specializations": {"k": {"alternatives": ["A", "B"]}}}, "A": {"extends": "Q"}, "B": {"extends": "Q"},
                         "U": {"aspects": {"one": BODY, "two": BODY}},
                         "R": {"root": True, "aspects": {"m": {"parts": ["U", "Q", *[f"M{i}" for i in range(n)], "P"]}}}},
            "constraints": [{"name": f"c{i}", "when": {"selected": f"M{i}/t=M{i}x"}, "require": {"selected": f"M{i + 1}/t=M{i + 1}x"}} for i in range(n - 1)] + list(more)}


@pytest.mark.parametrize("free", [False, True])
@pytest.mark.parametrize("more, chosen, says", [
    ([], RIVAL, TOGETHER + "at/P (k: ['D']), at/D (분해: ['b']), at/P (분해: ['own'])"),
    # 제약 하나가 까닭이다. 그것만 둔 문서에서 센다
    ([{"name": "z", "forbid": {"selected": "P/k=D"}}], RIVAL[:1], "결정을 따르는 어느 변이도 제약 z 을 지키지 못한다. 다음 결정을 따르는 변이가 없다. at/P (k: ['D'])"),
    # 제약 둘이 함께 까닭이다
    ([{"name": f"z{x}", "forbid": {"all": [{"selected": "P/k=D"}, {"selected": f"Q/k={x}"}]}} for x in "AB"], RIVAL[:1],
     "다음 결정을 따르는 변이가 없다. at/P (k: ['D'])"),
])
def test_the_cause_is_found_without_counting_every_free_choice(more, chosen, says, free):
    """까닭이 아닌 결정을 빼 보면 고를 것이 는다. 서로 이어진 선택 30개를 모두 풀어 놓고 세면 끝나지 않는다. 정하지 않은 변수가 있어도 같다."""
    d = linked(30, more)
    if free:
        d["variables"] = {"v": {"type": "int", "range": [1, 2]}}
    rest = [dict(at=f"M{i}", specialization="t", alternative=(f"M{i}x",)) for i in range(30)]
    for cs in (chosen + rest, rest + chosen):
        doc, ds, text = told_by(d["entities"], cs, build=False, constraints=d["constraints"], variables=d.get("variables", {}))
        assert text.endswith(says)
        with pytest.raises(Contradiction, match=re.escape(says)):
            direct.build(doc, ds, infer=True)


@pytest.mark.parametrize("n, first, work, more, chosen, says", [
    # 고른 것이 이어진 부분이 많다. 까닭이 아닌 결정을 하나씩 빼기 전에 까닭인 것부터 가려야 한다
    (30, 145, 300000, [], RIVAL, TOGETHER + "at/P (k: ['D']), at/D (분해: ['b']), at/P (분해: ['own'])"),
    # 돌아볼 변수 값이 많고 한도가 작다. a, b 의 첫 값에는 결정이 없어도 변이가 없다. 변이가 있는 값 하나에서 먼저 가려야 한다
    (10, 121, 30000, [], RIVAL, TOGETHER + "at/P (k: ['D']), at/D (분해: ['b']), at/P (분해: ['own'])"),
    # 앞에 적은 결정을 남긴다. 그것은 제약 z 가 있어야 까닭이 된다. 다른 제약은 덜어 내고 센다
    (10, 121, 300000, [{"name": "z", "forbid": {"selected": "P/k=D"}}], [RIVAL[0], *[dict(at="U", aspect=(x,)) for x in ("one", "two")]],
     "다음 결정을 따르는 변이가 없다. at/P (k: ['D'])"),
])
def test_the_cause_is_found_even_if_the_constraints_are_not_told_apart(n, first, work, more, chosen, says, monkeypatch):
    """제약을 빼면 함수가 실패해 제약이 까닭인지 가리지 못한다. 그러면 제약이 모두 있는 문서에서 결정을 가린다. 그래도 한도 안에 끝난다."""
    monkeypatch.setattr(direct, "CAUSE_WORK", work)
    d = linked(n, more)
    rule = {"when": {"call": "f", "args": [{"var": "a"}, {"var": "b"}]}, "then": "V1", "else": "V2"}
    ents = {**d["entities"], "V": {"specializations": {"k": {"alternatives": ["V1", "V2"], "select": rule}}}, "V1": {"extends": "V"}, "V2": {"extends": "V"}}
    ents["R"] = {"root": True, "aspects": {"m": {"parts": [*ents["R"]["aspects"]["m"]["parts"], "V"]}}}
    cons = [*d["constraints"], *[{"name": f"from {v}", "require": {"var": v, "ge": first}} for v in "ab"], {"name": "less", "require": {"var": "a", "lt": {"var": "b"}}}]
    rest = [dict(at=f"M{i}", specialization="t", alternative=(f"M{i}x",)) for i in range(n)]
    for cs in (chosen + rest, chosen[:1] + rest + chosen[1:]):
        assert told_by(ents, cs, build=False, constraints=cons, variables=ints(a=150, b=150),
                       functions={"f": lambda a, b: 1 / max(b - a, 0) > 0})[2] == says + direct.MAYBE_CONSTRAINTS


def test_the_search_for_the_cause_stops_at_a_limit(monkeypatch):
    """한도가 작으면 모두 빼 보지 못하고, 그렇다고 적는다. 셈은 한도를 넘지 않는다."""
    d = linked(12)
    rest = [dict(at=f"M{i}", specialization="t", alternative=(f"M{i}x",)) for i in range(12)]
    spent, seek = [], direct._seek
    monkeypatch.setattr(direct, "CAUSE_WORK", 40)
    monkeypatch.setattr(direct, "_seek", lambda *a: spent.append(seek(*a)) or spent[-1])
    doc, ds, text = told_by(d["entities"], rest + RIVAL, build=False, constraints=d["constraints"])
    spent.clear()
    least = direct._least(doc, ds, None)
    once = spent[0][1]
    assert text.startswith(TOGETHER) and text.endswith("는 까닭이 아닐 수 있다. 셀 것이 많거나 셀 수 없어 빼 보지 못했다")
    assert sum(n for _, n in spent[1:]) <= 40 + direct.CAUSE_TIMES * once and any(found is None for found, _ in spent)
    assert least[0] == ds                                        # 확인하지 못한 것은 남긴다


TWO = {**CLASH, "R": {"root": True, "aspects": {"m": {"parts": ["P", "Q"]}}}, "Q": {"specializations": {"k": {"alternatives": ["A", "B"]}}},
       "A": {"extends": "Q"}, "B": {"extends": "Q"}}
BOTH = [{"name": f"z{x}", "forbid": {"all": [{"selected": "P/k=D"}, {"selected": f"Q/k={x}"}]}} for x in "AB"]
AT_D = {"selected": "P/k=D"}
WITHIN = "결정을 따르는 변이 가운데 제약 {} 을 함께 지키는 것이 없다"
ALONE = "결정을 따르는 어느 변이도 제약 {} 을 지키지 못한다"


def ints(**tops) -> dict:
    return {k: {"type": "int", "range": [1, n]} for k, n in tops.items()}


def constraint_told(constraints: list, variables: dict, functions=None):
    """P 에서 D 를 고르라는 결정을 따를 때, 변이를 모두 지우는 제약들의 글. 가리지 못했으면 None."""
    doc = load_ses_dict({"ses": "1.0", "name": "R", "entities": {"X": {}, **TWO}, "constraints": constraints, "variables": variables})
    return direct._constraints_that_leave_none(doc, DecisionSet(choose=(Choice(**RIVAL[0]),)), functions)[0]


@pytest.mark.parametrize("constraints, variables, says", [
    # 상관없는 제약이 앞에 많아도 까닭만 적는다. 문서의 순서로 적는다
    ([{"name": f"n{i}", "when": {"var": "v", "eq": 9}, "forbid": {"var": "v", "eq": 1}} for i in range(9)] + BOTH, ints(v=9), WITHIN.format("['zA', 'zB']")),
    (BOTH[::-1] + [{"name": f"n{i}", "forbid": {"all": [AT_D, {"var": "v", "eq": i}]}} for i in range(1, 9)], ints(v=9), WITHIN.format("['zB', 'zA']")),
    # 하나로 되면 하나만 적는다
    ([*BOTH, {"name": "one", "forbid": AT_D}], {}, ALONE.format("one")),
    # 변수만 보는 제약이 지운 변수 값도 본다. 그것이 까닭이 아니면 들지 않고, 까닭이면 든다
    ([{"name": "odd", "forbid": {"var": "v", "eq": 2}}, {"name": "one", "forbid": AT_D}], ints(v=3), ALONE.format("one")),
    ([{"name": "low", "require": {"var": "v", "le": 2}}, {"name": "odd", "forbid": {"var": "v", "eq": 2}},
      {"name": "some", "when": {"var": "v", "le": 2}, "forbid": AT_D}], ints(v=3), WITHIN.format("['low', 'some']")),
    # 변수만 보는 제약들이 함께 모든 값을 지운다. 지키는 값이 하나도 없는 데서 시작한다
    ([{"name": f"n{i}", "forbid": {"var": "v", "eq": i}} for i in (1, 1, 2)] + [
        {"name": x, "require": {"var": x, "lt": {"var": y}}} for x, y in ("ab", "bc", "ca")], ints(a=9, b=9, c=9, v=3), WITHIN.format("['a', 'b', 'c']")),
    # 변수만 보는 제약을 지키는 값(a 가 1, b 가 2)에서는 here 하나로 되므로 zA 는 까닭이 아니다
    ([BOTH[0], {"name": "here", "forbid": {"all": [AT_D, {"var": "a", "eq": 1}, {"var": "b", "eq": 2}]}}, {"name": "ab", "require": {"var": "a", "lt": {"var": "b"}}}],
     ints(a=2, b=2), WITHIN.format("['here', 'ab']")),
    # 까닭인 제약이 묻지 않는 변수는 값이 아무리 많아도 상관없다
    ([{"name": f"p{x}", "require": {"var": x, "eq": 5}} for x in "abc"] + BOTH, ints(a=1000, b=1000, c=1000), WITHIN.format("['zA', 'zB']")),
    # 많으면 앞의 몇 개와 수만 적는다
    ([{"name": f"n{i}", "forbid": {"all": [AT_D, {"var": "v", "eq": i}]}} for i in range(1, 15)], ints(v=14),
     WITHIN.format(str([f"n{i}" for i in range(1, 13)]) + " 등 14개")),
    # 변이가 남거나, 제약을 지키는 변수 값의 조합이 아주 많으면 적지 않는다
    (BOTH[:1], {}, None),
    ([*BOTH, {"name": "ab", "require": {"var": "a", "lt": {"var": "b"}}}], ints(a=1000, b=1000), None),
])
def test_only_the_constraints_that_leave_no_variant_are_named(constraints, variables, says):
    assert constraint_told(constraints, variables) == says


def test_a_constraint_that_was_not_checked_to_be_a_cause_is_said_so(monkeypatch):
    """한도에 닿으면 변수만 보는 제약을 모두 든다. 그것들이 까닭인지는 모른다고 적는다. 함수가 실패해 세지 못할 때도 그렇다."""
    unsure = ". 이 가운데 {} 는 까닭이 아닐 수 있다. 셀 것이 많거나 셀 수 없어 빼 보지 못했다"
    odd = [{"name": "odd", "forbid": {"var": "v", "eq": 2}}, {"name": "one", "forbid": AT_D}]
    seen = {"when": {"call": "f", "args": [{"var": "a"}]}, "forbid": AT_D}
    fails = [{"name": "guard", "forbid": {"var": "a", "eq": 7}}, {"name": "asks", **seen}]
    assert constraint_told(fails, ints(a=30000), {"f": lambda a: {7: None}.get(a, True)}) == WITHIN.format("['guard', 'asks']")
    assert constraint_told(fails, ints(a=30000), {"f": lambda a: 1 / (a - 7) != 0}) == WITHIN.format("['asks', 'guard']") + unsure.format("['guard']")
    # g 를 빼면 a 가 2 일 때 f 를 셈해야 한다. 그때 f 가 실패하므로 g 가 까닭인지는 알 수 없다
    a = {"var": "a", "eq": 2}, {"var": "a", "eq": 3}
    late = [{"name": "g", "forbid": a[0]}, {"name": "z", "when": {"not": {"any": list(a)}}, "forbid": AT_D}, {"name": "asks", **seen}]
    assert constraint_told(late, ints(a=30000), {"f": lambda a: 1 / (a - 2) == 1}) == WITHIN.format("['z', 'asks', 'g']") + unsure.format("['g']")
    # a 가 3 인 변이를 지우는 다른 제약이 있으면 f 를 묻지 않아도 되므로 모두 확인한다
    assert constraint_told([*late, {"name": "e", "forbid": a[1]}], ints(a=30000), {"f": lambda a: 1 / (a - 2) == 1}) == WITHIN.format("['g', 'z', 'e']")
    monkeypatch.setattr(direct, "CAUSE_WORK", 0)
    monkeypatch.setattr(direct, "CAUSE_TIMES", 0)
    assert constraint_told(odd, ints(v=3)) == WITHIN.format("['one', 'odd']") + unsure.format("['odd']")
    assert constraint_told([{"name": f"n{i}", "forbid": {"var": "v", "eq": i}} for i in (1, 2)], ints(v=2)) is None       # 제약이 없으면 변이가 있는지도 모른다


def spy_on_work(monkeypatch) -> list:
    """제약을 찾으며 만든 셈마다 (받은 한도, 셈)"""
    made, real = [], folded.Evaluator

    class Spy(real):
        def __init__(self, *a, work=None, **k):
            super().__init__(*a, work=work, **k)
            if work is not None:
                made.append((work, self))
    monkeypatch.setattr(folded, "Evaluator", Spy)
    return made


def test_the_search_for_the_constraints_stops_at_a_limit(monkeypatch):
    """변수만 보는 제약이 지운 변수 값마다 다른 제약이 까닭이어도 변수 값을 한 번만 돌아본다. 셈은 모두 더해 한도를 넘지 않는다."""
    n = 40
    cons = [{"name": f"n{i}", "forbid": {"all": [AT_D, {"var": "v", "eq": i}]}} for i in range(1, n + 1)]
    doc = load_ses_dict({"ses": "1.0", "name": "R", "entities": {"X": {}, **TWO}, "variables": ints(v=n), "constraints": [
        *cons, *({"name": f"e{i}", "forbid": {"var": "v", "eq": i}} for i in range(1, n + 1))]})
    ds = DecisionSet(choose=(Choice(**RIVAL[0]),))
    made = spy_on_work(monkeypatch)
    assert direct._least_constraints(doc, ds, None) == (list(range(n, 2 * n)), []) and len(made) <= n + 5       # 하나로 되는 것이 있는지 하나씩 본다
    free = direct._unconstrained(doc, ds, None)                  # 제약이 없을 때를 세는 양은 따로다
    monkeypatch.setattr(direct, "CAUSE_TIMES", 0)
    for work in (50, 500, 2000):
        monkeypatch.setattr(direct, "CAUSE_WORK", work)
        made.clear()
        keep, unsure = direct._least_constraints(doc, ds, None, free)
        assert sum(most - max(ev.work, 0) for most, ev in made if most <= work) <= work
        assert keep == list(range(n, 2 * n)) and 0 < len(unsure) < n


def told_with_work(monkeypatch, constraints: list, variables: dict, entities=TWO) -> tuple:
    """(적은 제약들, 확인하지 못한 제약들, 센 양, 만든 셈의 수). 첫 셈은 한도 없이 세어 보는 것이라 뺀다."""
    doc = load_ses_dict({"ses": "1.0", "name": "R", "entities": {"X": {}, **entities}, "constraints": constraints, "variables": variables})
    with monkeypatch.context() as patch:
        made = spy_on_work(patch)
        keep, unsure = direct._least_constraints(doc, DecisionSet(choose=(Choice(**RIVAL[0]),)), None)
        limited = [most - max(ev.work, 0) for most, ev in made if most < sys.maxsize]
    names = [c["name"] for c in constraints]
    return [names[i] for i in keep], [names[i] for i in unsure], sum(limited), len(limited)


def test_a_large_constraint_is_counted_by_its_size(monkeypatch):
    """허용하는 짝을 줄줄이 적은 제약은 한 번 셈하는 데도 오래 걸린다. 하나로 세면 한도가 시간을 막지 못한다."""
    def spent(rows: int) -> int:
        table = {"any": [{"all": [{"var": "a", "eq": i}, {"var": "b", "eq": i}]} for i in range(1, rows + 1)]}
        return told_with_work(monkeypatch, [{"name": "pairs", "require": table}, {"name": "apart", "require": {"var": "a", "lt": {"var": "b"}}}], ints(a=50, b=50))
    small, large = spent(1), spent(50)
    assert small[:2] == large[:2] == (["pairs", "apart"], []) and large[2] > 8 * small[2]
    # 선택을 묻는 제약과, 새로 뽑으려고 확인하는 제약도 그렇다
    wide = [{"name": f"w{x}", "forbid": {"all": [AT_D, {"selected": f"Q/k={x}"}, *[{"var": "a", "ne": 99}] * 100]}} for x in "AB"]
    assert told_with_work(monkeypatch, wide, ints(a=1))[2] > 100 > 2 * told_with_work(monkeypatch, BOTH, ints(a=1))[2]


def test_values_of_a_variable_that_a_broken_constraint_does_not_ask_about_are_skipped(monkeypatch):
    """v 가 2 이상이면 nI 가 막으므로 size 를 바꾸어 볼 까닭이 없다. 모두 바꾸어 보면 한도에 닿아 extra 를 빼 보지 못한다."""
    cons = [{"name": "extra", "forbid": {"all": [{"var": "v", "eq": 2}, {"var": "size", "eq": 1}]}},
            *({"name": f"s{op}", "when": {"var": "v", "eq": 1}, "require": {"var": "size", op: 7}} for op in ("le", "gt")),
            *({"name": f"n{i}", "forbid": {"var": "v", "eq": i}} for i in range(2, 61))]
    assert told_with_work(monkeypatch, cons, ints(v=60, size=1000))[:2] == (["sle", "sgt", *(f"n{i}" for i in range(2, 61))], [])


def test_values_that_keep_the_simple_constraints_are_looked_at_first(monkeypatch):
    """상관없는 제약이 지우는 값부터 보면 그것들을 뽑았다가 하나씩 빼야 한다."""
    simple = [{"name": f"n{i}", "forbid": {"var": "v", "eq": i}} for i in range(1, 40)]
    keep, unsure, _, times = told_with_work(monkeypatch, simple + [{"name": x, "require": {"var": x, "lt": {"var": y}}} for x, y in ("ab", "ba")], ints(v=40, a=3, b=3))
    assert (keep, unsure) == (["a", "b"], []) and times <= 6


def test_the_variants_are_not_counted_again_when_the_rules_say_the_same(monkeypatch):
    """규칙이 값이 많은 변수를 물어도 변이는 규칙이 맞는가에만 달려 있다. 변수 값마다 다시 세면 한도에 닿아 까닭이 아닌 제약을 적는다."""
    calls, comp = [], folded.Evaluator.comp
    monkeypatch.setattr(folded.Evaluator, "comp", lambda self, d, pos, *a: calls.append(pos) or comp(self, d, pos, *a))
    ruled = {**TWO, "Q": {"specializations": {"k": {"alternatives": ["A", "B"], "select": {"when": {"all": [{"var": "a", "ge": 3}, {"var": "b", "ge": 3}]}, "then": "A", "else": "B"}}}}}
    pins = [{"name": f"p{x}", "require": {"var": x, "le": 9}} for x in "ab"]
    said = told_with_work(monkeypatch, pins + BOTH, ints(a=100, b=100), ruled)
    assert said[:2] == (["zA", "zB"], []) and calls.count(("R",)) <= 40
    # 그래도 규칙이 맞는지는 변수 값마다 본다. 규칙이 많으면 그것도 센다
    said, pick = [], "B"
    for i in range(1, 31):
        pick = {"when": {"var": "a", "eq": 100 + i}, "then": "A", "else": pick}
        ruled["Q"] = {"specializations": {"k": {"alternatives": ["A", "B"], "select": pick}}}
        said.append(told_with_work(monkeypatch, BOTH, ints(a=50), ruled)[2])
    assert said[-1] - said[0] >= 50 * 29
    # 개수를 주는 변수의 값이 다르면 변이도 다르다
    many = {**TWO, "Q": {"multi_aspects": {"r": {"part": "X", "cardinality": {"var": "n"}}}, "specializations": TWO["Q"]["specializations"]}}
    assert told_with_work(monkeypatch, BOTH, ints(n=20), many)[:2] == (["zA", "zB"], [])


def test_rules_that_the_count_never_asks_are_left_alone(monkeypatch):
    """결정이 막은 대안 아래의 규칙과, 앞의 규칙이 늘 맞아 가지 않는 규칙이다. 많을 수 있고, 참인지 거짓인지 말할 수 없는 값을 낼 수도 있다."""
    class Odd:
        def __bool__(self):
            raise ValueError("참도 거짓도 아니다")

    first = {"when": {"var": "a", "ge": 1}, "then": "A", "else": {"when": {"call": "f", "args": [{"var": "a"}]}, "then": "B"}}
    ruled = {**TWO, "Q": {"specializations": {"k": {"alternatives": ["A", "B"], "select": first}}}}
    doc, ds, text = told_by(ruled, RIVAL[:1], build=False, constraints=BOTH, variables=ints(a=3), functions={"f": lambda a: Odd()})
    assert text == ALONE.format("zA") + ". 다음 결정을 따르는 변이가 없다. at/P (k: ['D'])"
    half = {"when": {"var": "a", "ge": 20}, "then": "A", "else": "B"}
    few = {**TWO, "Q": {"specializations": {"k": {"alternatives": ["A", "B"], "select": half}}}}
    many = {**few, "E": {"extends": "P", "aspects": {f"e{i}": {**BODY, "rule": {"var": "a", "eq": i}} for i in range(1, 41)}}}
    plain, more = (told_with_work(monkeypatch, BOTH, ints(a=40), ents) for ents in (few, many))
    assert plain[:2] == more[:2] == (["zA", "zB"], []) and more[2] < plain[2] + 40


def test_the_first_search_for_one_constraint_leaves_most_of_the_limit(monkeypatch):
    """하나로 되는 것 같은 제약이 많으면 그것들을 하나씩 보느라 한도를 다 쓰고, 정작 까닭이 아닌 제약을 빼 보지 못할 수 있다."""
    late = [{"name": f"s{i}", "forbid": {"all": [AT_D, {"not": {"all": [{"var": "a", "eq": 70 - i}, {"var": "b", "eq": 70}]}}]}} for i in range(30)]
    pins = [{"name": f"p{x}", "require": {"var": x, "eq": 1}} for x in "ab"]
    monkeypatch.setattr(direct, "CAUSE_WORK", 100000)
    assert constraint_told([*BOTH, *pins, *late], ints(a=70, b=70)) == WITHIN.format("['zA', 'zB']")


def test_constraints_that_could_not_be_examined_are_not_passed_over_in_silence():
    """제약을 빼면 함수가 실패하는 변수 값을 보게 되어, 거기에 변이가 있는지 모른다. 결정만 까닭인 것처럼 적지 않는다."""
    rule = {"when": {"call": "f", "args": [{"var": "a"}, {"var": "b"}]}, "then": "D", "else": "E"}
    ruled = {**TWO, "P": {"specializations": {"k": {"alternatives": ["D", "E"], "select": rule}}}}
    how = dict(build=False, variables=ints(a=150, b=150), functions={"f": lambda a, b: 1 / (b - 51) > 0 and b >= 100})
    cap = [{"name": "cap", "require": {"var": "b", "le": 50}}]
    decided = "다음 결정을 따르는 변이가 없다. at/P (k: ['D'])"
    assert told_by(ruled, RIVAL[:1], constraints=cap, **how)[2] == decided + direct.MAYBE_CONSTRAINTS
    # 제약이 없거나 까닭이 아닌 것을 알면 그런 말을 하지 않는다
    never = {**ruled, "P": {"specializations": {"k": {"alternatives": ["D", "E"], "select": {"when": {"var": "a", "ge": 200}, "then": "D", "else": "E"}}}}}
    assert told_by(never, RIVAL[:1], constraints=cap, **how)[2] == told_by(never, RIVAL[:1], **how)[2] == decided


def test_a_document_is_blamed_even_if_its_constraints_cannot_be_examined():
    """제약을 빼면 함수가 실패해 제약이 까닭인지 가리지 못한다. 그래도 문서에 변이가 없는 것은 안다."""
    rule = {"when": {"call": "f", "args": [{"var": "a"}, {"var": "b"}]}, "then": "D", "else": "E"}
    ruled = {**TWO, "P": {"specializations": {"k": {"alternatives": ["D", "E"], "select": rule}}}}
    how = dict(build=False, constraints=[{"name": x, "require": {"var": "a", "eq": i}} for i, x in ((1, "one"), (2, "two"))], functions={"f": lambda a, b: 1 / (a - 1) > 0})
    for chosen in ([], RIVAL[:1]):
        assert told_by(ruled, chosen, variables=ints(a=150, b=150), **how)[2] == direct.NOT_THE_DECISIONS + direct.MAYBE_CONSTRAINTS


def test_the_document_without_constraints_is_counted_once(monkeypatch):
    """개수를 주는 변수의 값마다 변이가 다르면 한 번 세는 데도 오래 걸린다. 제약이 까닭이 아닌 것을 알면 제약을 더 가리지 않고, 센 것을 다시 세지 않는다."""
    chain = "E"
    for i in range(1, 21):
        chain = {"when": {"var": "n", "eq": -i}, "then": "D", "else": chain}
    ents = {**TWO, "P": {"specializations": {"k": {"alternatives": ["D", "E"], "select": chain}}}, "Q": {"multi_aspects": {"r": {"part": "X", "cardinality": {"var": "n"}}}}}
    ents = {k: x for k, x in ents.items() if k not in "AB"}
    comp, calls = folded.Evaluator.comp, []
    monkeypatch.setattr(folded.Evaluator, "comp", lambda self, d, pos, *a: calls.append(pos) or comp(self, d, pos, *a))
    n = 300
    for cons in ([], [{"name": "pin", "require": {"var": "n", "eq": 1}}]):
        doc = load_ses_dict({"ses": "1.0", "name": "R", "entities": {"X": {}, **ents}, "constraints": cons, "variables": ints(n=n)})
        calls.clear()
        assert direct.why_none(doc, DecisionSet(choose=(Choice(**RIVAL[0]),))) == "다음 결정을 따르는 변이가 없다. at/P (k: ['D'])"
        assert calls.count(("R",)) <= 2 * n + 20                 # 한 번은 결정을 따르는 변이를, 한 번은 결정을 빼고 센다


def test_a_document_with_a_table_of_allowed_pairs_is_still_blamed():
    """허용하는 짝이 100개인 제약도 조합 2,500개쯤은 다 돌아본다. 결정이 없어도 변이가 없는 것을 안다."""
    table = {"any": [{"all": [{"var": "a", "eq": i}, {"var": "b", "eq": i}]} for i in range(1, 101)]}
    cons = [{"name": "pairs", "require": table}, {"name": "less", "require": {"var": "a", "lt": {"var": "b"}}}]
    assert told_by(TWO, RIVAL[:1], build=False, constraints=cons, variables=ints(a=50, b=50), values={"a": 1})[2] == (
        WITHIN.format("['pairs', 'less']") + ". " + direct.NOT_THE_DECISIONS)


def test_stored_variants_are_given_up_when_there_are_many(monkeypatch):
    """변이들을 담아 두는 데는 기억이 든다. 많으면 버리고 다시 센다. 답은 같다."""
    odd = {"any": [{"var": "a", "eq": i} for i in range(1, 40, 2)]}
    ruled = {**TWO, "Q": {"specializations": {"k": {"alternatives": ["A", "B"], "select": {"when": odd, "then": "A", "else": "B"}}}}}
    few = told_with_work(monkeypatch, BOTH, ints(a=40), ruled)
    monkeypatch.setattr(folded, "STORED", 0)
    again = told_with_work(monkeypatch, BOTH, ints(a=40), ruled)
    assert few[:2] == again[:2] == (["zA", "zB"], []) and again[2] > few[2]


def test_the_size_of_the_stored_variants_is_limited(monkeypatch):
    """제약이 묻는 선택이 많으면 항 하나가 크다. 항의 수만 세면 한도가 기억을 막지 못한다."""
    wide = {f"C{i}": {"aspects": {"b": {"parts": ["X"]}}} for i in range(50)}
    ents = {"R": {"root": True, "aspects": {"m": {"parts": ["N", *wide]}}}, "X": {}, **wide, "N": {"multi_aspects": {"r": {"part": "X", "cardinality": {"var": "n"}}}}}
    doc = load_ses_dict({"ses": "1.0", "name": "R", "entities": ents, "variables": ints(n=100),
                         "constraints": [{"name": "all", "require": {"all": [{"selected": f"{c}=b"} for c in wide]}}]})
    monkeypatch.setattr(folded, "STORED", 500)
    ev = folded.Evaluator(doc, None, work=sys.maxsize)

    def held(node: list) -> int:
        return 0 if not node else sum(len(seen) for seen in node[1]) if node[0] is None else sum(map(held, node[2].values()))
    assert [len(seen) for seen in ev.terms({"n": 1})] == [50]
    assert max(held(ev.tree) for n in range(2, 101) if ev.terms({"n": n})) <= 500 + 50


def test_nothing_more_is_tried_once_the_limit_is_reached(monkeypatch):
    """한도를 다 쓴 뒤에 제약마다 다시 시작하면 제약의 수의 제곱만큼 시간이 더 든다."""
    each = [{"name": f"n{i}", "forbid": {"all": [AT_D, {"any": [{"var": "v", "eq": i}, {"var": "v", "eq": i % 60 + 1}]}]}} for i in range(1, 61)]
    monkeypatch.setattr(direct, "CAUSE_WORK", 200)
    monkeypatch.setattr(direct, "CAUSE_TIMES", 0)
    keep, unsure, _, times = told_with_work(monkeypatch, each, ints(v=60))
    assert len(keep) > 30 and unsure and times <= 12
    # 하나로 되는지 볼 것이 많아도 그렇다. v 가 1 이면 cI 가 모두 변이를 지우지만 v 가 I 이면 아니다
    seem = [{"name": f"c{i}", "forbid": {"all": [AT_D, {"not": {"var": "v", "eq": i}}]}} for i in range(2, 61)]
    keep, unsure, _, times = told_with_work(monkeypatch, [*BOTH, {"name": "pin", "require": {"var": "v", "eq": 1}}, *seem], ints(v=60))
    assert keep[:2] == ["zA", "zB"] and times <= 20


@pytest.mark.parametrize("no", [{"forbid": AT_D}, {"require": {"var": "a", "lt": {"var": "b"}}}])
def test_one_constraint_that_is_enough_is_looked_for_first(monkeypatch, no):
    """제약이 많으면 하나씩 빼 보다가 한도에 닿는다. 하나로 되는 것은 그 전에 찾는다. 변수만 보는 제약도 그렇다."""
    n = 90
    nested = [{"name": f"n{i}", "when": {"var": "v", "le": i}, **no} for i in range(1, n + 1)]
    variables = ints(v=n, a=1, b=1)
    said = told_with_work(monkeypatch, nested, variables)
    assert said[:2] == ([f"n{n}"], []) and said[3] <= 4
    monkeypatch.setattr(direct, "CAUSE_WORK", 10 * said[2])
    monkeypatch.setattr(direct, "CAUSE_TIMES", 0)
    assert told_with_work(monkeypatch, nested, variables)[:2] == ([f"n{n}"], [])


def test_a_constraint_is_named_when_the_values_that_have_a_variant_come_late(monkeypatch):
    """규칙 때문에 앞의 변수 값에는 변이가 없으면, 한도에 닿을 때까지 변이를 하나도 만나지 못할 수 있다. 그때도 제약이 까닭인지는 알 수 있다."""
    late = {**TWO, "P": {"specializations": {"k": {"alternatives": ["D", "E"], "select": {"when": {"var": "v", "ge": 900}, "then": "D", "else": "E"}}}}}
    cap = [{"name": "cap", "require": {"var": "v", "le": 100}}, {"name": "other", "require": {"var": "v", "ge": 1}}]
    assert told_with_work(monkeypatch, cap, ints(v=1000), late)[:2] == (["cap"], [])
    # 제약이 없어도 변이가 없으면 제약은 까닭이 아니다
    never = {**late, "P": {"specializations": {"k": {"alternatives": ["D", "E"], "select": {"when": {"var": "v", "ge": 9000}, "then": "D", "else": "E"}}}}}
    assert told_with_work(monkeypatch, cap, ints(v=1000), never)[:2] == ([], [])
    monkeypatch.setattr(direct, "CAUSE_WORK", 50)
    monkeypatch.setattr(direct, "CAUSE_TIMES", 0)
    doc, ds, text = told_by(late, RIVAL[:1], build=False, constraints=cap, variables=ints(v=1000))
    assert text == "다음 결정을 따르는 변이가 없다. at/P (k: ['D'])" + direct.NOT_TRIED.format("at/P (k: ['D'])") + direct.MAYBE_CONSTRAINTS
    # 제약이 없으면 변이가 있다는 것만 알아도 제약이 까닭인 것은 안다. 제약이 하나이면 그것이 까닭이다
    free = [{"v": 900}], 0
    assert direct._least_constraints(doc, ds, None, free) == ([0, 1], [0, 1])
    assert direct._least_constraints(replace(doc, constraints=doc.constraints[:1]), ds, None, free) == ([0], [])


def test_choices_that_are_not_the_cause_are_not_multiplied_out():
    """변수만 보는 제약이 까닭이면, 서로 이어진 선택이 많아도 늘어놓지 않고 가린다. 앞에 적힌 상관없는 제약을 대신 적지 않는다."""
    d = linked(16)
    fine = [{"name": f"w{i}", "require": {"var": "w", "le": 2 + i}} for i in range(12)]
    clash = [{"name": "need", "require": {"var": "power", "ge": 30}}, {"name": "budget", "require": {"var": "power", "le": 20}}]
    how = dict(build=False, variables=ints(power=40, w=20))
    assert told_by(d["entities"], RIVAL[:1], constraints=fine + d["constraints"] + clash, **how)[2] == (
        WITHIN.format("['need', 'budget']") + ". " + direct.NOT_THE_DECISIONS)
    never = {"name": "never", "require": {"var": "power", "gt": 40}}
    assert told_by(d["entities"], RIVAL[:1], constraints=[*fine, *d["constraints"], never], **how)[2] == ALONE.format("never") + ". " + direct.NOT_THE_DECISIONS
    # 결정을 모두 빼면 셀 것이 아주 많은 문서이다. 까닭인 제약만 두면 셀 수 있어, 결정이 없어도 변이가 없다는 것을 안다
    d = linked(30, [{"name": f"no{x}", "forbid": {"selected": f"Q/k={x}"}} for x in "AB"])
    chosen = RIVAL[:1] + [dict(at=f"M{i}", specialization="t", alternative=(f"M{i}x",)) for i in range(30)]
    assert told_by(d["entities"], chosen, build=False, constraints=d["constraints"])[2] == WITHIN.format("['noA', 'noB']") + ". " + direct.NOT_THE_DECISIONS


def test_values_that_a_constraint_already_forbids_are_not_tried_one_by_one():
    """어긴 제약이 묻지 않는 변수와 아무도 묻지 않는 변수의 값은 바꾸어 보지 않는다. 그래서 값이 많아도 다 확인한다."""
    each = [{"name": f"n{i}", "forbid": {"var": "v", "eq": i}} for i in range(1, 301)]
    names = WITHIN.format(str([f"n{i}" for i in range(1, 13)]) + " 등 300개")
    assert constraint_told([*each, {"name": "size", "require": {"var": "size", "eq": 7}}], ints(v=300, size=1000)) == names
    last = [{"name": f"s{op}", "when": {"var": "v", "eq": 300}, "require": {"var": "size", op: 7}} for op in ("le", "gt")]
    assert constraint_told([*last, *each[:-1]], ints(v=300, size=1000)) == WITHIN.format(str(["sle", "sgt", *(f"n{i}" for i in range(1, 11))]) + " 등 301개")


def test_the_named_constraints_and_decisions_leave_no_variant_together():
    """제약과 결정을 따로 줄이면 서로 다른 까닭에서 하나씩 적을 수 있다. 그러면 둘을 다 고쳐도, 하나만 고쳐도 글이 말한 대로 되지 않는다."""
    q, p = {"name": "noA", "forbid": {"selected": "Q/k=A"}}, {"name": "noD", "forbid": AT_D}
    both = [RIVAL[0], dict(at="Q", specialization="k", alternative=("A",))]
    ents = dict(TWO)
    assert told_by(ents, both, build=False, constraints=[q, p])[2] == ALONE.format("noA") + ". 다음 결정을 따르는 변이가 없다. at/Q (k: ['A'])"
    # 결정이 없어도 변이가 없으면 제약도 결정 없이 가린다. noD 하나는 결정을 따를 때만 까닭이다
    no_e = {"name": "noE", "forbid": {"selected": "P/k=E"}}
    assert told_by(ents, both[:1], build=False, constraints=[p, no_e])[2] == WITHIN.format("['noD', 'noE']") + ". " + direct.NOT_THE_DECISIONS
    # 결정끼리 어긋났으면 제약은 까닭이 아니다. 제약에 걸린 결정을 제약 없이 적지 않는다
    ents["R"] = {"root": True, "aspects": {"m": {"parts": ["Q", "P"]}}}
    assert told_by(ents, RIVAL, build=False, constraints=[p])[2] == TOGETHER + "at/P (k: ['D']), at/D (분해: ['b']), at/P (분해: ['own'])"


@pytest.mark.parametrize("n, says", [(400, ([0, 1], [])), (1000, None)])
def test_constraints_are_named_when_few_values_have_a_variant(n, says):
    """규칙 때문에 변이가 있는 변수 값이 드물어도, 돌아볼 조합이 20만 이하이면 찾는다. 넘으면 제약이 없을 때 변이가 있는지 모르므로 적지 않는다."""
    last = {"all": [{"var": "y", "eq": n}, {"var": "z", "eq": n}]}
    doc = load_ses_dict({"ses": "1.0", "name": "R", "variables": ints(x=2, y=n, z=n), "entities": {
        "R": {"root": True, "specializations": {"s": {"alternatives": ["A", "B"], "select": {"when": last, "then": "A", "else": "B"}}}}, "A": {"extends": "R"}, "B": {"extends": "R"}},
        "constraints": [{"name": "c1", "require": {"var": "x", "eq": 1}}, {"name": "c2", "require": {"var": "x", "eq": 2}}, {"name": "other", "forbid": {"selected": "R/s=B"}}]})
    ds = DecisionSet(choose=(Choice(at="R", specialization="s", alternative=("A",)),))
    assert direct._least_constraints(doc, ds, None) == says
    # 결정이 없으면 변이가 있는 값이 흔하다. 그래서 문서의 탓이라는 것과 그 제약은 값이 많아도 안다
    assert direct.why_none(doc, ds) == WITHIN.format("['c1', 'c2']") + ". " + direct.NOT_THE_DECISIONS


def test_the_constraints_of_a_document_that_cannot_be_counted_are_not_named():
    endless = {**TWO, "Q": {"multi_aspects": {"r": {"part": "X", "cardinality": {"min": 1}}}}}
    doc = load_ses_dict({"ses": "1.0", "name": "R", "entities": {"X": {}, **{k: v for k, v in endless.items() if k not in "AB"}},
                         "constraints": [{"name": "one", "forbid": AT_D}]})
    ds = DecisionSet(choose=(Choice(**RIVAL[0]),))
    assert direct._constraints_that_leave_none(doc, ds, None)[0] is None and "" == direct.why_none(doc, DecisionSet(choose=(Choice(node=("R",), aspect=("m",)),)))


def test_a_variable_that_only_gives_a_count_is_looked_at():
    """개수를 주는 변수는 어느 식에도 나오지 않지만 그 값에 따라 변이가 있고 없다."""
    ents = {"X": {}, "R": {"root": True, "multi_aspects": {"r": {"part": "Q", "cardinality": {"var": "n"}}}}, "Q": TWO["Q"], "A": TWO["A"], "B": TWO["B"]}
    cons = [{"name": f"z{x}", "forbid": {"selected": f"Q/k={x}"}} for x in "AB"]
    made = {"ses": "1.0", "name": "R", "entities": ents, "constraints": cons}
    doc = load_ses_dict({**made, "variables": {"n": {"type": "int", "range": [0, 2]}, "idle": {"type": "int", "range": [1, 9]}}})
    assert direct._seek(doc, DecisionSet(), None, 1000)[0] == [{"n": 0, "idle": 1}] and direct._least_constraints(doc, None, None) is None
    ev = folded.Evaluator(doc, work=1000)
    assert ev.assignment_count() == 3 and folded.Evaluator(doc).assignment_count() == 27
    assert direct._seek(replace(doc, constraints=()), DecisionSet(choose=(Choice(at="Q", specialization="k", alternative=("A",)), Choice(at="R", multi_aspect="r", count=(2,)))), None, 1000)[0] == [{"n": 2, "idle": 1}]


@pytest.mark.parametrize("kind", KINDS)
@pytest.mark.parametrize("seed", range(60))
def test_the_named_constraints_are_the_cause_in_every_variant(kind, seed):
    """변이를 늘어놓고 변이마다 지키지 않는 제약을 뜻대로 읽은 것과 견준다. 든 것만으로 변이가 없고, 하나라도 빼면 있다."""
    doc, functions = document(kind, seed)
    rng = random.Random(seed + 5)
    asked = [f"{y}/{s.name}={x}" for y in folded.occurring(doc) for s in doc.entities[y].specializations.values() for x in s.alternatives]
    values = {k: folded.domain(doc, k) for k in doc.variables}

    def asks():
        if asked and (not values or rng.random() < 0.6):
            return {"selected": rng.choice(asked)}
        name = rng.choice(list(values))
        return {"var": name, "eq": rng.choice(values[name])}

    if not asked and not values:
        return
    free = folded.Semantics(replace(doc, constraints=()), functions)
    every = [(sigma, free.choices(kappa)) for sigma, kappa in itertools.islice(free.variants(), 1500)]
    if len(every) == 1500:
        return
    for _ in range(4):
        extra = [_constraint({"name": f"n{i}", "when": asks(), rng.choice(["require", "forbid"]): asks()}) for i in range(rng.randint(2, 9))]
        full = replace(doc, constraints=tuple(rng.sample([*doc.constraints, *extra], len(doc.constraints) + len(extra))))
        ds = DecisionSet(variables={k: tuple(rng.sample(v, rng.randint(1, len(v)))) for k, v in values.items() if rng.random() < 0.6})
        left = [{i for i, c in enumerate(full.constraints) if not free.satisfied(c, sigma, made)} for sigma, made in every
                if all(sigma[k] in v for k, v in ds.variables.items())]
        said = direct._least_constraints(full, ds, functions)
        if not all(left) or not left:                            # 변이가 남아 있거나, 제약이 없어도 변이가 없다
            assert said == (None if left else ([], []))
            continue
        keep, unsure = said
        assert not unsure
        assert keep and all(broken.intersection(keep) for broken in left)
        assert all(any(broken.intersection(keep) == {i} for broken in left) for i in keep)
        STATS["constraints"] += 1
        STATS["constraints_several"] += len(keep) > 1
        STATS["constraints_fewer"] += len(keep) < len(full.constraints)


def worked(entities: dict, chosen: list, **extra) -> tuple:
    """(셈의 양, 셈). 결정을 따르는 변이가 있는지를 한도를 두고 세어 본 것이다."""
    doc = load_ses_dict({"ses": "1.0", "name": "R", "entities": {"R": ONE, "X": {}, **entities}, **extra})
    ev = folded.Evaluator(doc, decisions=DecisionSet(choose=tuple(Choice(**c) for c in chosen)), work=10 ** 9)
    ev.witness()
    return 10 ** 9 - ev.work, ev


def test_everything_that_takes_time_is_counted():
    """곱한 항만이 아니다. 대안이 많은 specialization, 제약이 많은 문서, 개수의 범위가 큰 multi-aspect 도 시간이 든다."""
    v = {"v": {"type": "int", "range": [1, 50]}}
    never = [{"name": f"e{i}", "when": {"var": "v", "eq": 99}, "forbid": {"var": "v", "eq": 1}} for i in range(20)]
    asks = [{"name": f"l{i}", "forbid": {"selected": "P/k=D"}} for i in range(30)]
    assert worked(CLASH, RIVAL, variables=v)[0] < 50 <= worked(CLASH, RIVAL, variables=v, constraints=never[:1])[0]     # 아무도 묻지 않는 변수의 값은 돌아보지 않는다
    assert worked(CLASH, RIVAL, variables=v, constraints=never)[0] >= 50 * 20
    two = [{**c, "forbid": {"var": "w", "eq": 1}} for c in never]
    assert worked(CLASH, RIVAL, variables={**v, **ints(w=2)}, constraints=two)[0] >= 50 * 2 * 20                                           # 변수 둘을 보는 제약은 조합마다 확인한다
    assert worked(CLASH, RIVAL, variables=v, constraints=[{"name": "one", "require": {"var": "v", "eq": 1}}])[0] >= 50                    # 변수 하나만 보는 제약으로 값을 줄이는 일
    assert worked(CLASH, RIVAL[:1], variables=v, constraints=asks + never[:1])[0] >= 50 * 30
    wide = {**CLASH, "P": {"specializations": {"k": {"alternatives": ["D", "E", *(f"A{i}" for i in range(80))]}}}, **{f"A{i}": {"extends": "P"} for i in range(80)}}
    how = dict(variables=v, constraints=asks[:1] + never[:1])
    assert worked(wide, RIVAL[:1], **how)[0] >= worked(CLASH, RIVAL[:1], **how)[0] + 78


def test_a_search_for_one_variant_does_not_carry_large_numbers():
    """복제본이 많으면 변이의 수가 수천 자리의 수가 된다. 변이가 있는지만 물을 때는 그 수를 곱하지 않는다."""
    many = {"P": {"multi_aspects": {"r": {"part": "Q", "cardinality": {"min": 1, "max": 3000}}}}, "Q": {"specializations": {"k": {"alternatives": ["A", "B"]}}},
            "A": {"extends": "Q"}, "B": {"extends": "Q"}}
    ev = worked(many, [])[1]
    assert ev.witness() == [{}] and max(n for n, _ in ev.comp("R", ("R",), {}, {}).values()) < 10 ** 6
    assert folded.count(ev.doc)[0] == 2 ** 3001 - 2              # 한도 없이 세면 변이의 수다


def test_only_the_counts_that_a_decision_keeps_are_looked_at():
    """개수의 범위는 아주 클 수 있다. 결정이 있으면 늘어놓지 않는다."""
    class Big:
        def __contains__(self, n):
            return n >= 1

        def __iter__(self):
            raise AssertionError("범위를 늘어놓았다")

    doc, big = load_ses_dict({"ses": "1.0", "name": "R", "entities": {
        "R": ONE, "X": {}, "P": {"multi_aspects": {"r": {"part": "X", "cardinality": {"min": 1, "max": 9}}}}}}), Big()
    keep = folded.Restriction(doc, DecisionSet(choose=(Choice(at="P", multi_aspect="r", count=(2, 3, 9)), Choice(path=("R", "P"), multi_aspect="r", count=(3, 4, 9)))))
    assert sorted(keep.kept_counts(("R", "P"), "P", "r", big)) == [3, 9] and keep.kept_counts(("R", "P"), "P", "r", range(1, 5)) == [3]
    assert sorted(keep.kept_counts(("R", "Q"), "P", "r", big)) == [2, 3, 9] and keep.kept_counts(("R", "P"), "P", "s", big) is big


def test_the_document_is_examined_once(monkeypatch):
    """문서를 살피는 데는 규칙과 제약마다 변수 값을 돌아보는 시간이 든다. 결정을 하나씩 빼 볼 때마다 되풀이하지 않는다."""
    seen, validate = [], folded.validate
    monkeypatch.setattr(folded, "validate", lambda *a: seen.append(a) or validate(*a))
    d = linked(6)
    doc = load_ses_dict({"ses": "1.0", "name": "R", **d, "entities": {"X": {}, **d["entities"]}})
    seen.clear()
    assert len(direct._least(doc, DecisionSet(choose=tuple(Choice(**c) for c in RIVAL)), None)[0].choose) == 3 and len(seen) == 1


def test_a_choice_that_cannot_be_counted_is_not_said_to_be_too_much():
    """함수가 어떤 변수 값에서 실패하면 그 변수를 빼 보지 못한다. 셀 것이 많아서가 아니다."""
    def f(x):
        return {1: 1}[x]
    doc = load_ses_dict({"ses": "1.0", "name": "R", "variables": {"a": {"type": "int", "range": [1, 30000]}},
                         "entities": {"R": {"root": True, "aspects": {"m": {"parts": ["U", "F", "P"]}}}, "X": {}, **CLASH, "U": {"aspects": {"one": BODY, "two": BODY}},
                                      "F": {"aspects": {"x": {**BODY, "rule": {"call": "f", "args": [{"var": "a"}]}}, "y": BODY}}}})
    text = direct.why_none(doc, DecisionSet(variables={"a": (1,)}, choose=tuple(Choice(**c) for c in RIVAL)), {"f": f})
    assert text.endswith("변수 a = [1]. 이 가운데 변수 a 는 까닭이 아닐 수 있다. 셀 것이 많거나 셀 수 없어 빼 보지 못했다")


@pytest.mark.parametrize("chosen, says", [
    (RIVAL, ""),                                                 # F 는 변이가 없는 까닭이 아니다. 까닭은 가리지 못했다
    ([dict(at="F", aspect=("two",))], "R/F: 분해를 정할 수 없다. 후보 분해 ['F/two'] 의 규칙이 모두 거짓이다"),
    ([dict(path=("R", "F"), aspect=("two",))], "R/F: 분해를 정할 수 없다. 후보 분해 ['F/two'] 의 규칙이 모두 거짓이다"),
])
def test_a_stuck_place_is_the_cause_only_if_a_decision_asks_it_for_a_decomposition(chosen, says):
    """결정이 40개를 넘으면 까닭이 되는 결정을 가리지 않는다. 그때도 까닭이 아닌 자리를 까닭이라고 적지 않는다."""
    many = [f"C{i}" for i in range(41)]
    text = told_by({"R": {"root": True, "aspects": {"m": {"parts": ["F", "P", *many]}}}, "F": {"aspects": {"two": {**BODY, "rule": {"var": "v", "eq": 2}}}},
                    **CLASH, **{c: {"aspects": {"one": BODY, "two": BODY}} for c in many}},
                   chosen + [dict(at=c, aspect=("one",)) for c in many], build=False,
                   variables={"v": {"type": "int", "range": [1, 2]}}, values={"v": 1})[2]
    assert text == says


def test_a_huge_range_of_counts_is_not_listed():
    """개수의 범위가 커도 까닭을 적는다. 범위의 수를 모두 늘어놓지 않는다."""
    doc = load_ses_dict({"ses": "1.0", "name": "R", "entities": {
        "R": {"root": True, "aspects": {"m": {"parts": ["P"]}}}, "M": {},
        "P": {"multi_aspects": {"r": {"part": "M", "cardinality": {"min": 1, "max": 10 ** 12}}}}}})
    at, here = Choice(at="P", multi_aspect="r", count=(2,)), Choice(path=("R", "P"), multi_aspect="r", count=(3,))
    with pytest.raises(Contradiction) as e:
        direct.build(doc, DecisionSet(choose=(at, here)))
    assert "결정 path/R/P 는 multi-aspect r 의 개수로 [3] 를" in str(e.value) and len(str(e.value)) < 600
    built = direct.build(doc, DecisionSet(choose=(replace(at, count=(3, 2)), here)))
    assert any(n[-1] == "r[3]" for n in built.variant), built.variant


def crowded_document(rng) -> dict:
    """구성요소 하나에 분해를 가진 구성원이 여럿 드는 문서. 규칙, 변수가 정하는 개수, redefines 가 섞인다."""
    rule = {"var": "mode", "eq": "a"}
    names = iter("abcdefgh")
    ents = {"R": {"root": True, "aspects": {"m": {"parts": ["P"]}}}, "X": {}}

    def give(name: str, extends=None, inherited=()) -> list:
        body, mine = {"extends": extends} if extends else {}, []
        for _ in range(rng.choice([0, 1, 1, 2])):
            x = next(names)
            mine.append(x)
            ruled = {"rule": rule if rng.random() < 0.5 else {"not": rule}} if rng.random() < 0.5 else {}
            if rng.random() < 0.6:
                body.setdefault("aspects", {})[x] = {"parts": ["X"], **ruled}
            else:
                body.setdefault("multi_aspects", {})[x] = {
                    "part": "X", "cardinality": rng.choice([2, {"min": 1, "max": 2}, {"min": 1}, {"var": "n"}]), **ruled}
        if inherited and rng.random() < 0.3:
            body["redefines"] = rng.choice(["*", [rng.choice(list(inherited))]])
        ents[name] = body
        return mine

    own = give("P")
    ents["P"]["specializations"] = {"s": {"alternatives": ["S", "S2"]}, "t": {"alternatives": ["T", "T2"]}}
    low = give("S", "P", own)
    ents["S"]["specializations"] = {"u": {"alternatives": ["U", "U2"]}}
    give("U", "S", own + low)
    give("T", "P", own)
    ents |= {"S2": {"extends": "P"}, "T2": {"extends": "P"}, "U2": {"extends": "S"}}
    return {"ses": "1.0", "name": "R", "variables": {"mode": {"type": "enum", "values": ["a", "b"]}, "n": {"type": "int", "range": [1, 3]}},
            "entities": ents}


def stopped(doc, ds) -> str:
    """조립이 막힌 까닭의 글. 막히지 않았으면 빈 글이다. 결정이 모자란 것은 막힌 것이 아니다."""
    try:
        direct.build(doc, ds)
    except Contradiction as e:
        return str(e)
    except AlgebraError:
        pass
    return ""


def follow_the_advice(doc, ds, text: str) -> None:
    """글의 조언을 그대로 하면 그 자리에 남는 분해가 있다."""
    drop = tuple(c for c in ds.choose if not (c.at is not None and f"결정 {direct._place(c)} 는" in text))
    if direct.PER_PLACE in text:
        assert "남는 분해가 없다" not in stopped(doc, replace(ds, choose=drop)), text
        STATS["advice_path"] += 1
    found = re.search(r'써도 되면 (.+) 의 aspect 에 "~" 를 함께', text)
    if found:
        for name in found[1].split(" 나 "):
            (c,) = [c for c in ds.choose if direct._place(c) == name and c.kind == "aspect"]
            assert "남는 분해가 없다" not in stopped(doc, ds.decide(replace(c, aspect=(*c.aspect, "~")))), text
            STATS["advice_loose"] += 1


@pytest.mark.parametrize("seed", range(400))
def test_the_cause_is_what_is_in_the_way(seed, monkeypatch):
    """남는 분해가 없는 까닭을, 결정의 뜻을 따로 구현한 쪽(folded.Restriction, 정의 15)으로 확인한다.

    까닭으로 든 결정들만 있어도 남는 분해가 없고, 거기서 하나라도 빼면 남는 것이 있다. 규칙이나 문서의 개수를 까닭으로 들지
    않았으면 그것이 어떻든 그렇고, 들었으면 그것을 풀어 주었을 때 모든 결정을 따르는 분해가 있다."""
    rng = random.Random(seed)
    d = crowded_document(rng)
    open_ended = load_ses_dict(d)
    for body in d["entities"].values():                          # 정의 표 쪽은 개수에 위가 있어야 한다. 결정이 적는 개수는 3 까지다
        for ma in body.get("multi_aspects", {}).values():
            if isinstance(ma["cardinality"], dict) and "min" in ma["cardinality"]:
                ma["cardinality"].setdefault("max", 3)
    doc = load_ses_dict(d)
    told = []
    blame = direct._blame
    monkeypatch.setattr(direct, "_blame", lambda *a: told.append((a, blame(*a))) or told[-1][1])
    s, pos = folded.Semantics(doc), ("R", "P")
    owned = [(y, x) for y in ("P", "S", "T", "U") for x in folded.decompositions(doc.entities[y])]
    for _ in range(12):
        sigma = {"mode": rng.choice("ab"), "n": rng.randint(1, 3)}
        picks = [Choice(path=pos, specialization=g, alternative=(rng.choice([g.upper(), g.upper() + "2"]),)) for g in "stu"]
        chosen = {}
        for _ in range(rng.randint(1, 5)):
            y, x = rng.choice(owned) if owned else ("P", None)
            if x is None:
                break
            to = dict(at=y) if rng.random() < 0.65 else dict(path=pos)
            if hasattr(x, "cardinality") and rng.random() < 0.5:
                c = Choice(**to, multi_aspect=x.name, count=tuple(rng.sample([1, 2, 3], rng.choice([1, 1, 2]))))
            else:
                mine = [z.name for z in folded.decompositions(doc.entities[y])]
                c = Choice(**to, aspect=tuple(rng.sample(mine, rng.randint(1, len(mine)))) + (("~",) if rng.random() < 0.2 else ())
                           if rng.random() < 0.8 else ("~",))
            chosen[c.key] = c
        ds = DecisionSet(variables={k: (v,) for k, v in sigma.items()}, choose=tuple(picks) + tuple(chosen.values()))
        try:
            full = folded.Restriction(doc, ds)
        except AlgebraError:                                     # 가리키는 것이 없는 결정
            continue
        told.clear()
        text = stopped(open_ended, ds)
        if not told:
            continue
        (mu,) = [x for x in s.members("P", sigma) if all(full.alt_ok(pos, z.name, g, sub.name) for z in x.members() for g, sub in z.picks)]

        def left(decisions, free) -> bool:
            rest = folded.Restriction(doc, DecisionSet(choose=tuple(decisions)))
            cand = folded.candidates(doc, mu)
            firm = {z for z, _ in cand if rest.must_give(z)}
            return any((x.rule is None or "rules" in free or folded.value(x.rule, sigma)) and rest.give_ok(pos, y, x.name) and firm <= {y}
                       and (not hasattr(x, "cardinality") or
                            any(rest.count_ok(pos, y, x.name, n) for n in ([1, 2, 3] if "counts" in free else s.counts(x, sigma))))
                       for y, x in cand)

        ((args, (blamed, keep)),) = told
        mine = tuple(c for c in chosen.values() if rng.random() < 0.5)
        for (doc_side, kept), written in ((told[0][1], None), (blame(*args[:3], mine), mine)):
            kept = [c for c, _ in kept]
            other = {"rules", "counts"} - set(doc_side)
            assert not left(chosen.values(), ()) and not left(kept, other) and kept
            assert all(left([c for c in kept if c is not one], other) for one in kept)
            assert all(left(kept, other | {x}) for x in doc_side) and bool(doc_side) == left(chosen.values(), ("rules", "counts"))
            if written and set(kept) - set(written):             # 사람이 적은 결정만으로 막히면 도구가 채운 것을 까닭으로 들지 않는다
                assert left(written, other)
                STATS["causes_found"] += 1
        keep = [c for c, _ in keep]
        follow_the_advice(open_ended, ds, text)
        STATS["causes"] += 1
        STATS["causes_" + ("_".join(blamed) or ("conflict" if len(keep) > 1 else "alone"))] += 1
        STATS["causes_fewer"] += len(keep) < len(chosen)


def test_decisions_that_do_not_fit_the_document_are_refused_like_in_the_family():
    """정의 수준의 결정과 재정의가 문서에 맞지 않으면, 족 전체를 펼친 길과 같은 까닭으로 멈춘다."""
    doc = load_ses_dict(SHOP)
    L = unfold_layered(doc)
    base = shop(mode="a", n=1).decide(ALL_FAST).decide(STEEL)
    cases = [
        (base.decide(Choice(at="Nobody", aspect=("d",))), "결정이 가리키는 곳이 대상에 없다"),
        (base.decide(Choice(at="Cell", specialization="colour", alternative=("Red",))), "선택 지점이 대상에 없다"),
        (base.decide(Choice(at="Cell", specialization="kind", alternative=("Quick",))), "남기려는 선택지가 대상에 없다"),
        (base.decide(Choice(at="Line", multi_aspect="cells", count=(7,))), "남기려는 선택지가 대상에 없다"),
        (base.decide(Choice(at="Line", multi_aspect="rows", count=(1,))), "선택 지점이 대상에 없다"),
        (base.decide(Choice(at="Shop", aspect=("e",))), "남기려는 선택지가 대상에 없다"),
        (base.decide(Choice(at="Cell", aspect=("x",))), "선택 지점이 대상에 없다"),
        (base.decide(Choice(at="Cell")), "aspect, specialization, multi_aspect 가운데 정확히 하나"),
        (base.assign("n", 9), "남기려는 선택지가 대상에 없다"),
        (base.assign("speed", 1), "선택 지점이 대상에 없다"),
    ]
    for ds, why in cases:
        with pytest.raises(AlgebraError, match=why):
            direct.build(doc, ds)
        with pytest.raises(AlgebraError, match=why):
            patterns(L.ses, ds)
    for o, why in [(Override("t", 1, at="Nobody"), "가리키는 곳이 대상에 없다"),
                   (Override("u", 1, at="Cell"), "정의 Cell 에 속성 u 가 없다"),
                   (Override("t", "x", at="Cell"), "타입 int 에 맞지 않다"),
                   (Override("t", "x", path=("Shop", "Line", "c0")), "타입 int 에 맞지 않다"),
                   (Override("t", None, at="Cell"), "value 는 값 하나")]:
        with pytest.raises(AlgebraError, match=why):
            direct.build(doc, base.override(o))
        with pytest.raises(AlgebraError, match=why):
            with_overrides(L, base.override(o))


def test_decisions_under_a_removed_component_are_not_used_by_either_path():
    """없음이 된 구성요소 아래에서 결정이 규칙과 어긋나도 두 길 모두 그 결정을 쓰지 않는다.

    고치기 전에는 족 전체를 펼친 길이 남는 변이가 없다고 했다. 대수가 빠진 구성요소의 아래에서도 선택을
    요구했기 때문이다(18 문서 5.3절)."""
    d = {"ses": "1.0", "name": "R", "variables": {"v": {"type": "int", "range": [1, 2]}},
         "entities": {
             "R": {"root": True, "aspects": {"d": {"parts": ["Opt"]}}},
             "Opt": {"specializations": {"opt": {"alternatives": ["NoOpt", "WithOpt"]}},
                     "aspects": {"inner": {"parts": ["Leaf"]}}},
             "NoOpt": {"extends": "Opt", "stereotype": "void"}, "WithOpt": {"extends": "Opt"},
             "Leaf": {"specializations": {"k": {"alternatives": ["A", "B"], "select": {
                 "when": {"var": "v", "eq": 1}, "then": "A", "else": "B"}}}},
             "A": {"extends": "Leaf"}, "B": {"extends": "Leaf"}}}
    doc = load_ses_dict(d)
    L = unfold_layered(doc)
    none = Choice(at="Opt", specialization="opt", alternative=("NoOpt",))
    stray = Choice(at="Leaf", specialization="k", alternative=("B",))             # v = 1 에서 규칙은 A 를 고른다
    ds = DecisionSet(variables={"v": (1,)}, choose=(none, stray))
    b = direct.build(doc, ds)
    assert skeleton(b.layered.ses.tree, b.layered.void, b.variant).absent == ("Opt",) and b.unused == (stray.key,)
    assert sem(apply(L.ses, ds)) == [b.variant]
    assert ("R", "d", "Opt", GONE) in b.variant and not [n for n in b.variant if "inner" in n]
    live = DecisionSet(variables={"v": (1,)}, choose=(Choice(at="Opt", specialization="opt", alternative=("WithOpt",)),
                                                      stray))
    with pytest.raises(Contradiction):                                            # 살아 있는 곳에서는 두 길 모두 어긋남이다
        direct.build(doc, live)
    assert apply(L.ses, live) is None
    # 개수 변수와 결정이 빠진 곳에서 어긋나는 경우, 같은 곳에 결정 둘이 어긋나는 경우도 같다
    pool = {"ses": "1.0", "name": "R", "variables": {"n": {"type": "int", "range": [1, 3]}},
            "entities": {"R": {"root": True, "aspects": {"d": {"parts": ["X"]}}},
                         "X": {"specializations": {"has": {"alternatives": ["NoX", "WithX"]}},
                               "multi_aspects": {"m": {"part": "Y", "cardinality": {"var": "n"}}}},
                         "NoX": {"extends": "X", "stereotype": "void"}, "WithX": {"extends": "X"},
                         "Y": {"specializations": {"k": {"alternatives": ["A", "B"]}}},
                         "A": {"extends": "Y"}, "B": {"extends": "Y"}}}
    doc = load_ses_dict(pool)
    L = unfold_layered(doc)
    gone = Choice(at="X", specialization="has", alternative=("NoX",))
    for odd in (DecisionSet(variables={"n": (3,)}, choose=(gone, Choice(at="X", multi_aspect="m", count=(2,)))),
                DecisionSet(variables={"n": (1,)}, choose=(gone, Choice(at="Y", specialization="k", alternative=("A",)),
                                                           Choice(path=("R", "X", "Y_0"), specialization="k",
                                                                  alternative=("B",))))):
        b = direct.build(doc, odd)
        assert sem(apply(L.ses, odd)) == [b.variant] and len(b.unused) == len(odd.choose) - 1


def test_overrides_at_a_removed_component_are_reported_unused():
    """빠진 구성요소를 가리킨 속성 재정의는 쓰이지 않는다. 경로로 가리켜도, 그 구성요소에만 있는 정의로 가리켜도 그렇다.
    족을 비우지도 않는다."""
    d = {"ses": "1.0", "name": "R",
         "entities": {"R": {"root": True, "aspects": {"d": {"parts": ["Opt", "Keep"]}}},
                      "Opt": {"attributes": {"w": {"type": "int", "default": 1}},
                              "specializations": {"opt": {"alternatives": ["NoOpt", "WithOpt"]}}},
                      "NoOpt": {"extends": "Opt", "stereotype": "void"}, "WithOpt": {"extends": "Opt"},
                      "Keep": {"attributes": {"w": {"type": "int", "default": 1}}}}}
    doc = load_ses_dict(d)
    by_path, by_def, kept = Override("w", 5, path=("R", "Opt")), Override("w", 6, at="Opt"), Override("w", 7, at="Keep")
    gone = DecisionSet(choose=(Choice(at="Opt", specialization="opt", alternative=("NoOpt",)),), set=(by_path, by_def, kept))
    b = direct.build(doc, gone)
    assert b.unused == (by_path.key, by_def.key)
    assert interpret(b.layered, b.variant)["attr"]["children"] == {"Keep": {"def": "Keep", "params": {"w": 7}, "children": {}}}
    L = decide(unfold_layered(doc), gone)
    assert sem(L.ses) == [b.variant] and interpret(L, b.variant) == interpret(b.layered, b.variant)
    here = DecisionSet(choose=(Choice(at="Opt", specialization="opt", alternative=("WithOpt",)),), set=(by_path, by_def, kept))
    b = direct.build(doc, here)
    assert b.unused == () and interpret(b.layered, b.variant)["attr"]["children"]["Opt"]["params"] == {"w": 5}


def test_an_undecidable_component_is_named():
    """판 0.6. 물려받은 분해와 대안의 분해는 둘 다 후보다. 고르지 않았으면 결정이 모자란 것이고, 규칙이 모두
    거짓이면 정할 수 없는 것이다. redefines 가 바탕의 분해를 가리면 하나로 정해진다.
    (판 0.5에서는 우선순위로 가를 수 없으면 합칠 수 없다고 했다.)"""
    d = {"ses": "1.0", "name": "a",
         "entities": {"a": {"root": True, "aspects": {"aDEC": {"parts": ["b"]}},
                            "specializations": {"aSPEC": {"alternatives": ["d", "e"]}}},
                      "d": {"extends": "a"}, "e": {"extends": "a", "aspects": {"eDEC": {"parts": ["f"]}}},
                      "b": {}, "f": {}}}
    pick = DecisionSet(choose=(Choice(at="a", specialization="aSPEC", alternative=("e",)),))
    with pytest.raises(Undecided, match="분해") as e:
        direct.build(load_ses_dict(d), pick)
    assert e.value.options == ["aDEC", "eDEC"]
    ruled = json.loads(json.dumps(d))
    ruled["variables"] = {"v": {"type": "int", "range": [1, 1]}}
    for owner, name in (("a", "aDEC"), ("e", "eDEC")):
        ruled["entities"][owner]["aspects"][name]["rule"] = {"var": "v", "eq": 2}
    with pytest.raises(Contradiction, match="a: 분해를 정할 수 없다. 후보 분해 \\['a/aDEC', 'e/eDEC'\\] 의 규칙이 모두 거짓이다"):
        direct.build(load_ses_dict(ruled), pick)
    d["entities"]["e"]["redefines"] = "*"                                         # 바탕의 분해를 가린다
    b = direct.build(load_ses_dict(d), pick)
    assert skeleton(b.layered.ses.tree, b.layered.void, b.variant).parts.keys() == {"f"}
    assert ("a", HIDDEN) in b.variant


def test_an_unbounded_cardinality_is_built_once_the_count_is_decided():
    """개수에 상한이 없는 multi-aspect 는 족으로 펼칠 수 없다. 개수가 정해지면 직접 만들 수 있다."""
    d = {"ses": "1.0", "name": "Farm",
         "entities": {"Farm": {"root": True, "multi_aspects": {"m": {"part": "Unit", "cardinality": {"min": 2}}}},
                      "Unit": {"attributes": {"i": {"type": "int", "expr": {"replica": "index"}}}}}}
    doc = load_ses_dict(d)
    with pytest.raises(AlgebraError, match="상한이 필요하다"):
        unfold_layered(doc)
    with pytest.raises(Undecided, match="개수") as e:
        direct.build(doc)
    assert e.value.options == ["2 이상"]
    with pytest.raises(AlgebraError, match="남기려는 선택지가 대상에 없다"):
        direct.build(doc, DecisionSet(choose=(Choice(at="Farm", multi_aspect="m", count=(1,)),)))
    b = direct.build(doc, DecisionSet(choose=(Choice(at="Farm", multi_aspect="m", count=(40,)),)))
    units = interpret(b.layered, b.variant)["attr"]["children"]
    assert len(units) == 40 and [u["params"]["i"] for u in units.values()] == list(range(40))


def test_the_example_decision_files_build_the_same_model_directly():
    doc = load_ses(os.path.join(EXAMPLES, "processing_system.ses.yaml"))
    L = unfold_layered(doc)
    for name in ("processing_system.decisions.yaml", "processing_system.decisions.tuned.yaml"):
        ds = load_decisions(os.path.join(EXAMPLES, name))
        over = with_overrides(L, ds)
        R = apply(L.ses, ds)
        (V,) = sem(R)
        b = direct.build(doc, ds)
        assert facts(b.layered, b.variant) == facts(Layered(R, over.void, over.extensions), V)
        assert b.variant == V and b.unused == ()


# ---------------------------------------------------------------------------
# 4. 규모: 족으로 펼칠 수 없는 크기
# ---------------------------------------------------------------------------

def field(limit: int) -> dict:
    """복제본이 limit 개까지인 센서장. 노드마다 감지기와 무선기를 가지고 종류가 둘이다."""
    port = lambda d: {"type": "M", "direction": d}                                # noqa: E731
    return {"ses": "1.0", "name": "Field", "port_types": {"M": {}},
            "variables": {"nodes": {"type": "int", "range": [1, limit]}},
            "entities": {
                "Field": {"root": True, "aspects": {"d": {"parts": ["Sink", "Net"], "couplings": [
                    {"from": "Net.out", "to": "Sink.in"}]}}},
                "Sink": {"ports": {"in": port("in")}},
                "Net": {"ports": {"out": port("out")},
                        "multi_aspects": {"nodes": {"part": "Node", "cardinality": {"var": "nodes"}, "naming": "n{i}",
                                                    "couplings": {"pattern": "fan_out_fan_in",
                                                                  "fan_in": [{"from": "{part}.out", "to": "out"}]}}}},
                "Node": {"ports": {"out": port("out")},
                         "attributes": {"id": {"type": "int", "expr": {"replica": "index"}},
                                        "x": {"type": "int", "expr": {"call": "col", "args": [{"replica": "index"}]}}},
                         "specializations": {"kind": {"alternatives": ["Temp", "Humid"]}},
                         "aspects": {"parts": {"parts": ["Sensor", "Radio"], "couplings": [
                             {"from": "Sensor.out", "to": "Radio.in"}, {"from": "Radio.out", "to": "out"}]}}},
                "Temp": {"extends": "Node"}, "Humid": {"extends": "Node"},
                "Sensor": {"ports": {"out": port("out")}},
                "Radio": {"ports": {"in": port("in"), "out": port("out")}}}}


FIELD_FUNCTIONS = {"col": lambda i: i % 32}


def field_decisions(n: int) -> DecisionSet:
    ds = DecisionSet(variables={"nodes": (n,)}, choose=(Choice(at="Node", specialization="kind", alternative=("Temp",)),))
    for i in range(0, n, 10):                                                     # 열 번째마다 다른 종류
        ds = ds.decide(Choice(path=("Field", "Net", f"n{i}"), specialization="kind", alternative=("Temp", "Humid")))
    return ds


def test_small_fields_agree_with_the_family():
    doc = load_ses_dict(field(6))
    L = unfold_layered(doc, functions=FIELD_FUNCTIONS)
    for n in (1, 3, 6):
        ds = field_decisions(n)
        (V,) = sem(apply(L.ses, ds))
        b = direct.build(doc, ds, functions=FIELD_FUNCTIONS)
        assert facts(b.layered, b.variant) == facts(L, V) and b.variant == V


@pytest.mark.parametrize("n", [1000])
def test_a_field_of_a_thousand_nodes_is_built_planned_and_checked(n):
    """복제본 1,000개. 족으로 펼치면 개수 1부터 1,000까지의 전개가 모두 필요하다(복제본 500,500개)."""
    doc = load_ses_dict(field(n))
    started = time.perf_counter()
    b = direct.build(doc, field_decisions(n), functions=FIELD_FUNCTIONS)
    built = time.perf_counter() - started
    T = b.layered.ses.tree
    assert len(b.variant) == len(T.nodes) == 7 + 6 * n     # 노드마다 엔티티, specialization, 대안, 분해, 부분 둘. 그 밖에 일곱
    lib = {name: X.Module(name, ports, (), {"id": ("int",), "x": ("int",)} if name == "Node" else {})
           for name, ports in {"Sink": {"in": ("M", "in")}, "Sensor": {"out": ("M", "out")},
                               "Radio": {"in": ("M", "in"), "out": ("M", "out")}}.items()}
    binding = Binding("x", {k: X.Bind(k) for k in lib})
    L, ext = X.attach(b.layered, named("x"), binding, lib)
    started = time.perf_counter()
    assert X.executable(L, ext, b.variant)
    plan = X.plan(L, ext, b.variant)
    planned = time.perf_counter() - started
    assert len(X.frontier(plan)) == 1 + 2 * n
    assert len(plan["children"]["Net"]["eoc"]) == n
    values = interpret(b.layered, b.variant)["attr"]["children"]["Net"]["children"]
    assert [values[f"n{i}"]["params"] for i in (0, 31, 32, 999)] == [
        {"id": 0, "x": 0}, {"id": 31, "x": 31}, {"id": 32, "x": 0}, {"id": 999, "x": 7}]
    STATS["field_build_ms"] = int(built * 1000)
    STATS["field_plan_ms"] = int(planned * 1000)
    assert built < 30 and planned < 60, (built, planned)


def shared_document(rng) -> dict:
    """정의 하나가 여러 자리에 놓이고, 그 대안들이 물려받은 분해와 자기 분해를 함께 가지는 문서."""
    def decs(names) -> dict:
        return {x: {"parts": ["X"], **({"rule": {"var": "v", "eq": rng.randint(1, 2)}} if rng.random() < 0.25 else {})} for x in names}

    base = ["a", "a2"][:rng.randint(0, 2)]
    alternatives = ["D", "E", "G"][:rng.randint(1, 3)]
    ents = {"Line": {"root": True, "aspects": {"l": {"parts": [{"def": "P", "alias": f"p{i}"} for i in range(rng.randint(1, 3))]}}},
            "P": {"aspects": decs(base), "specializations": {"k": {"alternatives": alternatives}}}, "X": {}}
    for y in alternatives:
        own = rng.sample(["b", "c", "a"], rng.choice([0, 1, 1, 2]))
        ents[y] = {"extends": "P", "aspects": decs(own)}
        if set(own) & set(base) or (base and rng.random() < 0.15):
            ents[y]["redefines"] = sorted(set(own) & set(base)) or "*"
    d = {"ses": "1.0", "name": "Line", "variables": {"v": {"type": "int", "range": [1, 2]}}, "entities": ents}
    owners = [y for y in ents if y != "Line" and ents[y].get("aspects")]
    if owners and rng.random() < 0.4:
        y = rng.choice(owners)
        d["constraints"] = [{"name": "c", "forbid": {"selected": {"at": y, "aspect": rng.choice(list(ents[y]["aspects"]))}}}]
    return d


@pytest.mark.parametrize("seed", range(120))
def test_one_remaining_variant_is_built_whatever_each_place_gives(seed):
    """한 정의가 어떤 자리에서는 분해를 내고 다른 자리에서는 밀리는 문서. 하나 남은 변이는 늘 만들어진다.

    독립된 검토에서 나왔다. 채우는 쪽이 {at: P, aspect: a} 를 더해, P 가 밀린 자리의 변이까지 없앴다."""
    rng = random.Random(seed)
    doc = load_ses_dict(shared_document(rng))
    L = unfold_layered(doc)
    places = [["Line", p.part_name] for p in doc.root.aspects["l"].parts]
    owners = [y for y, e in doc.entities.items() if y != "Line" and e.aspects]
    for _ in range(12):
        ds = DecisionSet()
        if rng.random() < 0.6:
            ds = ds.assign("v", rng.randint(1, 2))
        for _ in range(rng.randint(1, 5)):
            r = rng.random()
            if r < 0.3:
                ds = ds.decide(Choice(path=tuple(rng.choice(places)), specialization="k", alternative=(rng.choice(list(doc.entities["P"].specializations["k"].alternatives)),)))
            elif owners:
                y = rng.choice(owners)
                x = rng.choice([*doc.entities[y].aspects, "~"])
                at = dict(at=y) if r < 0.6 or x == "~" else dict(path=tuple(rng.choice(places)))
                ds = ds.decide(Choice(**at, aspect=(x,)))
        try:
            direct._check(doc, ds)
            patterns(L.ses, ds)
        except AlgebraError:
            continue
        STATS["shared"] += 1
        before = STATS["infer_built"]
        inferred(doc, {}, L, ds)
        STATS["shared_built"] += STATS["infer_built"] - before
        more = direct.completed(doc, ds)
        if more is not None:                                     # 채운 결정 집합의 족은 바뀌지 않는다
            assert sem(apply(L.ses, more)) == sem(apply(L.ses, ds))


def test_the_added_decisions_say_what_each_member_gave():
    """바탕과 대안이 자리마다 다른 것을 낸다. 바탕의 결정에는 "분해를 내지 않는다"를 함께 남긴다."""
    x = {"parts": ["X"]}
    d = {"ses": "1.0", "name": "Line", "entities": {
        "Line": {"root": True, "aspects": {"l": {"parts": [{"def": "P", "alias": "first"}, {"def": "P", "alias": "second"}]}}},
        "P": {"aspects": {"a": x, "a2": x}, "specializations": {"kind": {"alternatives": ["Dual", "Plain"]}}},
        "Dual": {"extends": "P", "aspects": {"b": x}}, "Plain": {"extends": "P"}, "X": {}}}
    doc = load_ses_dict(d)
    first, second = ("Line", "first"), ("Line", "second")
    ds = (DecisionSet().decide(Choice(path=first, aspect=("a",))).decide(Choice(path=second, aspect=("b",)))
          .decide(Choice(path=first, specialization="kind", alternative=("Plain",))))
    assert Choice(at="P", aspect=("a", "~")) in direct.completed(doc, ds).choose
    assert {y[-1] for y in direct.build(doc, ds, infer=True).variant} & {"a", "a2", "b"} == {"a", "b"}
    # 사람이 "~" 없이 적은 결정은 느슨해지지 않는다. 같은 지점의 결정이 둘이어도 그렇다
    strict = ds.decide(Choice(at="Dual", aspect=("b",)))
    assert Choice(at="Dual", aspect=("b",)) in direct.completed(doc, strict).choose
    kinds = tuple(Choice(path=p, specialization="kind", alternative=(a,)) for p, a in ((first, "Plain"), (second, "Dual")))
    twice = DecisionSet(choose=kinds + (Choice(at="P", aspect=("a",)), Choice(at="P", aspect=("a", "~"))))
    assert [c.aspect for c in direct.completed(doc, twice).choose if c.at == "P" and c.aspect] == [("a",)]      # second 에서도 P 가 a 를 낸다


@pytest.mark.parametrize("own", [("a",), ("a", "a2")])
def test_a_decomposition_that_no_replica_gives_is_not_asked_replica_by_replica(own):
    """어느 변이에서도 분해를 내지 않는 구성원은 정의의 결정 하나로 적는다. 자리마다 물으면 걸음 수의 한도를 넘는다."""
    x = {"parts": ["X"]}
    d = {"ses": "1.0", "name": "R", "entities": {
        "R": {"root": True, "multi_aspects": {"m": {"part": "W", "naming": "w{i}", "cardinality": 300}}},
        "W": {"aspects": {a: x for a in own}, "specializations": {"k": {"alternatives": ["Dual"]}}},
        "Dual": {"extends": "W", "aspects": {"b": x}}, "X": {}},
        "constraints": [{"name": f"no {y}{a}", "forbid": {"selected": {"at": y, "aspect": a}}} for y, a in [("Dual", "b"), *(("W", a) for a in own[1:])]]}
    b = direct.build(load_ses_dict(d), infer=True)
    assert len(b.variant) == 1802


@pytest.mark.parametrize("seed", range(80))
def test_the_defaults_are_blamed_only_when_they_are_in_the_way(seed):
    """문서의 기본값을 쓰는 조립. 하나 남은 변이는 기본값과 상관없이 만든다. 변이가 남았는데 만들 수 없다고 하면 까닭이
    기본값임을 적는다. 독립된 검토에서 나왔다. 변이가 남았는데도 결정을 따르는 변이가 없다고 했다."""
    rng = random.Random(seed)
    d = shared_document(rng)
    kind = d["entities"]["P"]["specializations"]["k"]
    kind["default"] = rng.choice(kind["alternatives"])
    if rng.random() < 0.5:
        d["variables"]["v"]["default"] = rng.randint(1, 2)
    first = next(iter(d["entities"]["Line"]["aspects"]["l"]["parts"]))["alias"]
    if rng.random() < 0.6 and (owners := [y for y in ("P", *kind["alternatives"]) if d["entities"][y].get("aspects")]):
        y = rng.choice(owners)
        d.setdefault("constraints", []).append({"name": "here", rng.choice(["forbid", "require"]): {
            "selected": {"path": ["Line", first], "aspect": rng.choice(list(d["entities"][y]["aspects"]))}}})
    doc = load_ses_dict(d)
    L = unfold_layered(doc)
    owned = [(y, x) for y, e in doc.entities.items() if y != "Line" for x in e.aspects]
    for _ in range(8):
        ds = DecisionSet()
        for y, x in rng.sample(owned, min(len(owned), rng.randint(0, 2))):
            ds = ds.decide(Choice(path=("Line", rng.choice(doc.root.aspects["l"].parts).part_name), aspect=(x,)))
        try:
            pruned = apply(L.ses, ds)
        except AlgebraError:
            continue
        left = sem(pruned) if pruned is not None else []
        good = [V for V in left if mergeable(L, V)]
        STATS["defaults"] += 1
        try:
            V = direct.build(doc, ds, use_defaults=True, infer=True).variant
        except Undecided as e:
            STATS["defaults_asked"] += 1
            assert len(left) > 1 and all(sem(apply(L.ses, direct._with(ds, e, o))) for o in e.options)
        except Contradiction as e:
            STATS["defaults_clash"] += bool(good)
            written = {direct._place(c) for c in ds.choose}      # 찾아 채운 것을 사람이 적은 결정이라고 하지 않는다
            assert set(re.findall(r"결정 ((?:at|path)/\S+) 는", str(e))) <= written, str(e)
            STATS["defaults_clash_found"] += "남은 변이들에서 정해진 것" in str(e)
            assert str(e).startswith(direct.DEFAULTS_CLASH) == bool(good), (str(e), len(left), len(good))
        else:
            STATS["defaults_built"] += 1
            assert V in good


def test_a_default_is_not_used_where_one_variant_remains():
    """결정, 제약, 변수가 기본값과 다른 것을 정한 문서 셋. 결정을 따르는 변이가 하나이면 그것을 만든다."""
    x = {"parts": ["X"]}
    ents = {"R": {"root": True, "aspects": {"m": {"parts": ["W"]}}}, "X": {}, "Plain": {"extends": "W"},
            "W": {"aspects": {"r": x}, "specializations": {"k": {"alternatives": ["Dual", "Plain"], "default": "Plain"}}},
            "Dual": {"extends": "W", "aspects": {"b": x}}}
    own = DecisionSet().decide(Choice(path=("R", "W"), aspect=("b",)))

    def built(d, ds) -> frozenset:
        return direct.build(load_ses_dict({"ses": "1.0", "name": "R", **d}), ds, use_defaults=True, infer=True).variant
    assert ("R", "m", "W", "k", "Dual", "b") in built({"entities": ents}, own)
    ruled = json.loads(json.dumps(ents))
    ruled["Dual"]["aspects"]["b"]["rule"] = {"var": "v", "eq": 2}
    del ruled["W"]["specializations"]["k"]["default"]
    v = {"v": {"type": "int", "range": [1, 2], "default": 1}}
    assert ("R", "m", "W", "k", "Dual", "b") in built({"entities": ruled, "variables": v}, own)
    no = [{"name": "no", "forbid": {"selected": {"at": "W", "specialization": "k", "alternative": "Plain"}}}]
    assert ("R", "m", "W", "k", "Dual", "b") in built({"entities": ents, "constraints": no}, own)
    two = json.loads(json.dumps(ents))                           # 한 자리는 기본값을 따르고 다른 자리는 따르지 않는다
    two["R"]["aspects"]["m"]["parts"] = [{"def": "W", "alias": "w1"}, {"def": "W", "alias": "w2"}]
    two["Dual"]["redefines"] = "*"
    V = built({"entities": two}, DecisionSet().decide(Choice(path=("R", "w1"), aspect=("b",))).decide(Choice(path=("R", "w2"), aspect=("r",))))
    assert ("R", "m", "w1", "k", "Dual", "b") in V and ("R", "m", "w2", "k", "Plain") in V


def test_a_variant_that_cannot_be_built_is_still_a_variant():
    """M 의 분해는 n 이 2 나 3 일 때만 있다. n 이 1 이면 정할 수 없는 변이다. 채우는 쪽이 그 변이를 없애 n 을 정해 버리지 않는다."""
    x = {"parts": ["X"]}
    doc = load_ses_dict({"ses": "1.0", "name": "R", "variables": {"n": {"type": "int", "range": [1, 3], "default": 1}}, "entities": {
        "R": {"root": True, "aspects": {"m": {"parts": ["M", "Q"]}}}, "X": {}, "Q": {"specializations": {"k": {"alternatives": ["Q1", "Q2"]}}},
        "Q1": {"extends": "Q"}, "Q2": {"extends": "Q"},
        "M": {"aspects": {"two": {**x, "rule": {"var": "n", "eq": 2}}, "three": {**x, "rule": {"var": "n", "eq": 3}}}}}})
    with pytest.raises(Undecided) as e:
        direct.build(doc, DecisionSet().assign("n", 1, 2), infer=True)
    assert (e.value.group, e.value.options) == ("n", [1, 2])
    # n 이 1 인 변이 둘은 어느 것도 만들 수 없다. 기본값의 탓이 아니다
    with pytest.raises(Contradiction) as e:
        direct.build(doc, DecisionSet().assign("n", 1), use_defaults=True, infer=True)
    assert str(e.value).startswith("R/M: 분해를 정할 수 없다")
    with pytest.raises(Contradiction) as e:                      # n 이 2 이면 만들 수 있다. 기본값의 탓이다
        direct.build(doc, use_defaults=True, infer=True)
    assert str(e.value).startswith(direct.DEFAULTS_CLASH) and "R/M: 분해를 정할 수 없다" in str(e.value)


@pytest.mark.parametrize("rules, where, asked", [
    ([{"name": "p1 gives a", "require": {"selected": {"path": ["Line", "p1"], "aspect": "a"}}}], "Line/p1", ("p2", ["b1", "b2"])),
    ([{"name": "E b2", "forbid": {"selected": {"at": "E", "aspect": "b2"}}},
      {"name": "p1 b1", "forbid": {"selected": {"path": ["Line", "p1"], "aspect": "b1"}}}], "제약 p1 b1", ("p1", ["a", "a2"]))])
def test_the_message_names_the_defaults(rules, where, asked):
    """기본값 E 를 고르면 p1 에 남는 분해가 없다. 결정을 따르는 변이가 없다고 하지 않는다. 결정은 하나도 없다."""
    x = {"parts": ["X"]}
    doc = load_ses_dict({"ses": "1.0", "name": "Line", "constraints": rules, "entities": {
        "Line": {"root": True, "aspects": {"l": {"parts": [{"def": "P", "alias": "p1"}, {"def": "P", "alias": "p2"}]}}},
        "P": {"specializations": {"k": {"alternatives": ["D", "E"], "default": "E"}}}, "X": {},
        "D": {"extends": "P", "aspects": {"a": x, "a2": x}}, "E": {"extends": "P", "aspects": {"b1": x, "b2": x}}}})
    with pytest.raises(Contradiction) as e:
        direct.build(doc, use_defaults=True, infer=True)
    assert str(e.value).startswith(direct.DEFAULTS_CLASH) and where in str(e.value)
    with pytest.raises(Undecided):
        direct.build(doc, infer=True)
    other = DecisionSet().decide(Choice(path=("Line", "p1"), specialization="k", alternative=("D",)))
    with pytest.raises(Undecided) as e:                          # 글이 시키는 대로 하면 이어진다
        direct.build(doc, other, use_defaults=True, infer=True)
    assert (e.value.where[-1], e.value.options) == asked


def test_the_defaults_are_not_blamed_when_nothing_can_be_built():
    """M 의 분해는 n 이 2 일 때만 있다. n 을 1 로 정하면 변이는 남아도 만들 수 있는 것이 없다. 까닭은 그 결정이다.

    독립된 검토에서 나왔다. 남는 선택지가 없는 자리에서는 이것을 보지 않고 기본값의 탓이라고 했다."""
    x = {"parts": ["X"]}
    doc = load_ses_dict({"ses": "1.0", "name": "Line", "variables": {"n": {"type": "int", "range": [1, 2]}}, "entities": {
        "Line": {"root": True, "aspects": {"l": {"parts": [{"def": "P", "alias": "p1"}, {"def": "P", "alias": "p2"}, "M"]}}},
        "P": {"specializations": {"k": {"alternatives": ["D", "E"], "default": "E"}}}, "X": {}, "M": {"aspects": {"big": {**x, "rule": {"var": "n", "eq": 2}}}},
        "D": {"extends": "P", "aspects": {"a": x, "a2": x}}, "E": {"extends": "P", "aspects": {"b1": x, "b2": x}}},
        "constraints": [{"name": "p1 gives a", "require": {"selected": {"path": ["Line", "p1"], "aspect": "a"}}}]})
    for n, blamed in ((1, False), (2, True)):
        with pytest.raises(Contradiction) as e:
            direct.build(doc, DecisionSet().assign("n", n), use_defaults=True, infer=True)
        assert ("기본값" in str(e.value)) == blamed and str(e.value).startswith(direct.DEFAULTS_CLASH) == blamed


def test_the_defaults_are_only_suspected_when_the_family_cannot_be_counted():
    """개수에 위가 없으면 만들 수 있는 변이가 남았는지 모른다. 결정끼리 어긋난 것이면 기본값을 말하지 않는다."""
    x = {"parts": ["X"]}
    doc = load_ses_dict({"ses": "1.0", "name": "R", "entities": {
        "R": {"root": True, "multi_aspects": {"m": {"part": "W", "naming": "w{i}", "cardinality": {"min": 1}}}}, "X": {},
        "W": {"aspects": {"r": x}, "specializations": {"k": {"alternatives": ["Dual", "Plain"], "default": "Plain"}}},
        "Dual": {"extends": "W", "aspects": {"b": x}, "redefines": "*"}, "Plain": {"extends": "W"}}})
    three = DecisionSet().decide(Choice(at="R", multi_aspect="m", count=(3,)))
    own, dual = Choice(path=("R", "w1"), aspect=("b",)), Choice(path=("R", "w1"), specialization="k", alternative=("Dual",))
    with pytest.raises(Contradiction) as e:
        direct.build(doc, three.decide(own), use_defaults=True, infer=True)
    assert str(e.value).endswith(direct.MAYBE_DEFAULTS)
    assert direct.build(doc, three.decide(own).decide(dual), use_defaults=True, infer=True)
    clash = three.decide(dual).decide(Choice(at="W", specialization="k", alternative=("Plain",)))
    with pytest.raises(Contradiction) as e:
        direct.build(doc, clash, use_defaults=True, infer=True)
    assert "기본값" not in str(e.value)


def test_the_places_that_are_filled_in_are_limited():
    """대안이 둘인 자리는 100곳까지 찾아 준다. 넘으면 묻고, 대안을 적으면 만들어진다. 21 문서의 한도가 이것이다."""
    x = {"parts": ["X"]}

    def pool(n):
        return load_ses_dict({"ses": "1.0", "name": "R", "entities": {
            "R": {"root": True, "multi_aspects": {"m": {"part": "W", "naming": "w{i}", "cardinality": n}}}, "X": {},
            "W": {"aspects": {"r": x}, "specializations": {"k": {"alternatives": ["Dual", "Plain"]}}},
            "Dual": {"extends": "W", "aspects": {"b": x}, "redefines": "*"}, "Plain": {"extends": "W"}}})

    def chosen(n) -> DecisionSet:
        return DecisionSet(choose=tuple(Choice(path=("R", f"w{i}"), aspect=("br"[i % 2],)) for i in range(n)))
    assert direct.INFER_STEPS == 200 and direct.build(pool(100), chosen(100), infer=True)
    with pytest.raises(Undecided) as e:
        direct.build(pool(101), chosen(101), infer=True)
    assert e.value.where == ("R", "w100") and e.value.options == ["Dual", "Plain"]
    more = chosen(101).decide(Choice(path=("R", "w100"), specialization="k", alternative=("Dual",)))
    assert direct.build(pool(101), more, infer=True)


def test_filling_in_does_not_grow_with_the_cube_of_the_alternatives():
    """대안이 많은 정의와 대안이 겹겹이 이어진 정의. 독립된 검토에서 18초와 15초가 걸렸다. 지금은 1초가 되지 않는다."""
    x = {"parts": ["X"]}
    line = {"root": True, "aspects": {"l": {"parts": [{"def": "P", "alias": "p1"}, {"def": "P", "alias": "p2"}]}}}
    wide = {"Line": line, "X": {}, "P": {"aspects": {"b": x}, "specializations": {"k": {"alternatives": [f"A{i}" for i in range(800)]}}},
            **{f"A{i}": {"extends": "P", "aspects": {f"a{i}": x}} for i in range(800)}}
    comb = {"Line": line, "X": {}, "P": {"aspects": {"b": x}, "specializations": {"s1": {"alternatives": ["C1", "D1"]}}}}
    for i in range(1, 201):
        base = f"C{i - 1}" if i > 1 else "P"
        comb[f"D{i}"] = {"extends": base, "aspects": {f"a{i}": x}}
        comb[f"C{i}"] = {"extends": base, **({"specializations": {f"s{i + 1}": {"alternatives": [f"C{i + 1}", f"D{i + 1}"]}}} if i < 200 else {})}
    start = time.time()
    for ents, choose in ((wide, [Choice(path=("Line", "p1"), specialization="k", alternative=("A0",)),
                                 Choice(path=("Line", "p2"), specialization="k", alternative=("A1", "A2"))]),
                         (comb, [Choice(path=("Line", p), aspect=("b",)) for p in ("p1", "p2")])):
        with pytest.raises(Undecided):
            direct.build(load_ses_dict({"ses": "1.0", "name": "Line", "entities": ents}), DecisionSet(choose=tuple(choose)), infer=True)
    assert time.time() - start < 10


def test_direct_samples_are_not_vacuous():
    if STATS["witness_built"] + STATS["witness_unmergeable"] < 1000 or STATS["plans"] < 300:
        pytest.skip("앞의 시험과 함께 실행할 때만 센다")
    # 판 0.6: 합칠 수 없는 변이는 후보의 규칙이 모두 거짓일 때만 생긴다(판 0.5 표본 60 이상, 지금 6). 그 경우는
    # test_an_undecidable_component_is_named 가 따로 붙든다
    assert STATS["witness_built"] >= 800 and STATS["witness_unmergeable"] >= 3, STATS
    assert STATS["witness_with_gone"] >= 25 and STATS["witness_with_pushed"] >= 30, STATS
    assert STATS["random_with_gone"] >= 15, STATS
    assert STATS["plans_executable"] >= 100, STATS
    assert STATS["random_built"] >= 500 and STATS["random_contradiction"] >= 500, STATS
    assert STATS["random_undecided"] >= 500 and STATS["random_unused"] >= 100, STATS
    assert STATS["infer_built"] >= 40 and STATS["infer_contradiction"] >= 5, STATS
    assert STATS["infer_still_undecided"] == 0 and STATS["infer_asked"] >= 100, STATS
    assert STATS["infer_asked_aspect"] >= 100, STATS
    assert STATS["shared"] >= 700 and STATS["shared_built"] >= 100, STATS
    assert STATS["defaults"] >= 400 and STATS["defaults_built"] >= 100 and STATS["defaults_asked"] >= 100, STATS
    assert STATS["defaults_clash"] >= 10 and STATS["defaults_clash_found"] >= 1, STATS
    assert STATS["causes"] >= 400 and STATS["causes_fewer"] >= 100 and STATS["causes_found"] >= 50, STATS
    assert STATS["advice_path"] >= 20 and STATS["advice_loose"] >= 50, STATS
    assert STATS["constraints"] >= 200 and STATS["constraints_several"] >= 100 and STATS["constraints_fewer"] >= 200, STATS
    assert STATS["least"] >= 20 and STATS["least_fewer"] >= 10 and STATS["least_with_constraints"] >= 20, STATS
    assert min(STATS["causes_" + k] for k in ("conflict", "alone", "rules", "counts", "rules_counts")) >= 5, STATS


FLAGGED = {"ses": "1.0", "name": "Sys",
           "variables": {"flag": {"type": "int", "range": [0, 1]}},
           "entities": {
               "Sys": {"root": True, "aspects": {
                   "with": {"parts": ["A", "Opt"], "rule": {"var": "flag", "eq": 1}},
                   "without": {"parts": ["A", "Opt"], "rule": {"var": "flag", "eq": 0}}}},
               "A": {},
               "Opt": {"specializations": {"presence": {
                   "alternatives": ["Absent", "Present"],
                   "select": {"when": {"var": "flag", "eq": 0}, "then": "Absent", "else": "Present"}}}},
               "Absent": {"extends": "Opt", "stereotype": "void"},
               "Present": {"extends": "Opt"}}}


def test_what_the_rules_already_fix_need_not_be_written_again():
    """대안만 고르면 선택 규칙이 변수 값을 정한다. 남은 변이는 하나다. infer 가 그것을 만든다.

    처음 온 연구자의 역할을 맡은 검증에서 나왔다. 선택지 표는 "남은 변이 1개"라고 하는데 조립은
    "변수가 정해지지 않았다"고 했다."""
    doc = load_ses_dict(FLAGGED)
    absent = DecisionSet().decide(Choice(at="Opt", specialization="presence", alternative=("Absent",)))
    with pytest.raises(Undecided, match="변수 flag"):
        direct.build(doc, absent)                                # 적힌 것만 보는 길은 그대로다
    more = direct.completed(doc, absent)
    assert more.variables == {"flag": (0,)}
    assert Choice(at="Sys", aspect=("without",)).key in {c.key for c in more.choose}
    b = direct.build(doc, absent, infer=True)
    assert b.sigma == {"flag": 0} and b.unused == ()
    assert b.variant == direct.build(doc, absent.assign("flag", 0)).variant      # 사람이 다 적은 것과 같다
    assert direct.completed(doc, DecisionSet()) is None          # 변이가 둘 남으면 채우지 않는다
    with pytest.raises(Undecided, match="변수 flag"):
        direct.build(doc, DecisionSet(), infer=True)
    clash = absent.assign("flag", 1)                             # 서로 어긋나는 결정. 남은 변이가 없다
    assert direct.completed(doc, clash) is None
    with pytest.raises(Contradiction):
        direct.build(doc, clash, infer=True)
