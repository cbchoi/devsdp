"""접힌 형태 위의 의미 (ses_core/folded.py, docs/ses-platform/theory.md).

세 가지를 무작위 문서에서 본다.
1. 표현 (정리 5): 정의 표 위에서 직접 정한 변이와, 펼친 나무의 선택 대수가 내는 변이가 하나씩 대응한다.
2. 계산 (정리 3): 변이를 열거하지 않고 정의 표 위에서 센 수가, 열거해서 센 수와 같다.
3. 고전 절차: 적격 변이의 구조가 문헌의 절차를 따라 적은 것(classic.py)과 같다.
"""

import collections
import json
import os
import random
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(__file__))

from bounded_check import asked_places, has_selected, open_in, rows_problem, seen_in, swaps_in  # noqa: E402
from test_parity import decorated, redefined, with_paths  # noqa: E402

from ses_core import classic, load_ses_dict  # noqa: E402
from ses_core import folded as F  # noqa: E402
from ses_core.algebra import AlgebraError, sem  # noqa: E402
from ses_core.decisions import family  # noqa: E402
from ses_core.extension import Layered, violations  # noqa: E402
from ses_core.skeleton import component_path, skeleton  # noqa: E402
from ses_core.unfold import unfold_annotated  # noqa: E402

STATS: collections.Counter = collections.Counter()


def sample(seed: int) -> tuple:
    """(문서, 적재한 문서, 함수들). 우선순위와 규칙, 선택 제약, 경로로 가리킨 제약이 섞인다."""
    kind = seed % 3
    if kind == 0:
        d, doc, functions = redefined(seed)
    else:
        d, doc, functions = decorated(seed)
        if kind == 2:
            d = with_paths(random.Random(seed), d, doc, functions)
            doc = load_ses_dict(d)
    return d, doc, functions


def unfolded(doc, functions) -> tuple:
    """(펼친 나무의 변이들, 그 가운데 핵 적격인 것들)."""
    S, ann = unfold_annotated(doc, functions)
    core = Layered(S, ann.void)
    variants = sem(S)
    return set(variants), {V for V in variants if not violations(core, V)}, len(variants)


def skeleton_shape(T, c):
    """뼈대(skeleton.py)를 Semantics.shape 와 같은 꼴로. 빠진 부분은 이름만 남는다."""
    chosen = (T.label(c.aspect[:-1]), family(c.aspect[-1])) if c.aspect is not None else None
    names = [q[-1] for q in T.children(c.aspect)] if c.aspect is not None else []
    assert sorted(names) == sorted(list(c.parts) + list(c.absent))
    return tuple(sorted(c.labels)), chosen, \
        tuple((name, skeleton_shape(T, c.parts[name]) if name in c.parts else None) for name in names)


def below(mu, z: str, y: str) -> bool:
    """구성원 나무 mu 에서 z 가 y 의 아래(자신은 빼고)에 있는가. 정의 이름의 경로로 따로 계산한다."""
    def paths(nu, up):
        yield nu.name, up
        for _, sub in nu.picks:
            yield from paths(sub, up + (nu.name,))
    return any(name == z and y in up for name, up in paths(mu, ()))

@pytest.mark.parametrize("seed", range(600))
def test_variants_are_the_variants_of_the_unfolded_tree(seed):
    """정리 5. 접힌 형태의 변이와 펼친 나무의 변이가 하나씩 대응하고, 핵 적격인 것끼리 대응한다."""
    d, doc, functions = sample(seed)
    s = F.Semantics(doc, functions)
    mine = [(s.nodes(sigma, kappa), s.well_formed(kappa)) for sigma, kappa in s.variants()]
    theirs, theirs_wf, n = unfolded(doc, functions)
    assert len({V for V, _ in mine}) == len(mine)            # 서로 다른 변이는 서로 다른 노드 집합이다
    assert {V for V, ok in mine if ok} == theirs_wf
    assert {V for V, _ in mine} == theirs
    S, ann = unfold_annotated(doc, functions)                # 따름정리 5.1: 뼈대가 정의 표 위의 구조와 같다
    for sigma, kappa in s.variants():
        sk = skeleton(S.tree, ann.void, s.nodes(sigma, kappa))
        assert (sk is None) == (kappa.state == F.GONE)
        if sk is not None:
            assert skeleton_shape(S.tree, sk) == s.shape(kappa)
            assert {q for q, c in kappa.walk((s.root,)) if c.state == F.STUCK} == \
                {component_path(S.tree, c.path) for c in walk_skeleton(sk) if c.stuck}
    STATS["variants"] += len(mine)
    STATS["ill"] += sum(not ok for _, ok in mine)
    STATS["docs_with_ill"] += any(not ok for _, ok in mine)
    STATS["docs_empty"] += not mine
    hidden = False
    for sigma in s.assignments():                            # 정의 2와 3: 후보는 가려지지 않은 쌍, Dec 는 규칙이 참인 후보다
        for name in doc.entities:
            for mu in s.members(name, sigma):
                if s.removed(mu) or not s.owners(mu):
                    continue
                names = mu.names()
                pairs = [(y, x) for y in names for x in F.decompositions(doc.entities[y])]
                # (y, x)는 y 아래의 구성원 z 가 x 의 이름을 가리면 가려진다. 구성원 나무에서 y 아래는 이름 목록의 뒤다
                hid = {(y, x.name) for i, y in enumerate(names) for x in F.decompositions(doc.entities[y])
                       for z in names[i + 1:] if below(mu, z, y) and F.hides(F.redefined(doc.entities[z]), x.name)}
                cand = [(y, x) for y, x in pairs if (y, x.name) not in hid]
                assert [(y, x.name) for y, x in s.candidates(mu)] == [(y, x.name) for y, x in cand]
                dec, amb = s.outcomes(mu, sigma)
                assert [(y, x.name) for y, x in dec] == [(y, x.name) for y, x in cand
                                                         if x.rule is None or F.value(x.rule, sigma, functions)]
                assert amb == (bool(cand) and not dec)
                hidden = hidden or bool(hid)
                STATS["clusters"] += 1
                STATS["clusters_amb"] += amb
    STATS["docs_with_hidden"] += hidden


@pytest.mark.parametrize("seed", range(600))
def test_counting_on_the_definitions_equals_enumeration(seed):
    """정리 3. 정의 표 위에서 센 변이 수와 적격 변이 수가 열거한 것과 같다. 변수 값마다 본다."""
    d, doc, functions = sample(seed)
    s = F.Semantics(doc, functions)
    listed: dict = {}
    for sigma, kappa in s.variants():
        key = tuple(sorted(sigma.items()))
        total, wf = listed.get(key, (0, 0))
        listed[key] = (total + 1, wf + s.well_formed(kappa))
    counted = {tuple(sorted(sigma.items())): (total, wf)
               for sigma, total, wf in F.Evaluator(doc, functions).per_assignment() if total}
    assert counted == listed
    assert F.count(doc, functions) == (sum(t for t, _ in listed.values()), sum(w for _, w in listed.values()))
    STATS["counted"] += sum(t for t, _ in listed.values())
    STATS["docs_with_selected"] += any(F.selected_atoms(x) for c in doc.constraints for x in (c.when, c.require, c.forbid))
    STATS["docs_with_paths"] += any(a.path is not None for c in doc.constraints
                                    for x in (c.when, c.require, c.forbid) for a in F.selected_atoms(x))


@pytest.mark.parametrize("seed", range(400))
def test_family_analysis_sees_what_enumeration_sees(seed):
    """정의 표 위의 분석이 낸 것(변이 수, 살아 있는 선택지, 분해를 정할 수 없는 곳, 변이가 있는 변수 값)이
    변이를 모두 열거해서 본 것과 같다."""
    d, doc, functions = sample(seed)
    s = F.Semantics(doc, functions)
    listed = [(sigma, kappa, s.well_formed(kappa)) for sigma, kappa in s.variants()]
    n, wf = len(listed), sum(ok for _, _, ok in listed)
    some, good, values = seen_in(doc, s, listed)
    fam = F.analyze(doc, functions)
    assert (fam.variants, fam.wellformed) == (n, wf)
    assert fam.live == some and fam.live_wf == good and fam.values == values
    assert set(fam.examples) == {e for e in some if e == F.ROOT_GONE or e[0] == "stuck"}
    dead = fam.dead(doc)
    assert all((c[:4] in some) == c[4] for c in dead if c[0] != "variable")
    STATS["dead"] += len(dead)
    STATS["dead_but_in_some_variant"] += sum(c[4] for c in dead)
    STATS["docs_with_dead"] += bool(dead)
    STATS["stuck_places"] += sum(e[0] == "stuck" for e in fam.examples)
    STATS["root_gone_docs"] += F.ROOT_GONE in fam.examples


def compare_open(doc, functions=None) -> list:
    """구성원 사이의 열린 선택을, 뜻을 글자 그대로 열거한 것과 견주고 적격인 쪽의 줄들을 낸다.

    선택을 묻는 제약이 없으면 그 분해만 다른 두 변이가 있는 쌍들과도 같다. 적어 둔 변수 값에서 정말로 두 분해가 다 쓰인다.
    """
    s = F.Semantics(doc, functions)
    listed = [(sigma, kappa) for sigma, kappa in s.variants()]
    good = [(sigma, kappa) for sigma, kappa in listed if s.well_formed(kappa)]
    fam = F.analyze(doc, functions)
    for pairs, variants in ((fam.open_pairs, listed), (fam.open_pairs_wf, good)):
        want = open_in(doc, s, variants)
        swaps = swaps_in(doc, s, variants)
        assert set(pairs) == want
        assert swaps <= want and (swaps == want or has_selected(doc))
        for pair, sigma in pairs.items():
            assert pair in open_in(doc, s, [v for v in variants if v[0] == sigma])
        STATS["open_wider_than_swaps"] += swaps != want
        # 쌍들을 모은 줄들이 쌍과 그 변수 값을 빠뜨리지도 더하지도 않는다
        assert not rows_problem(doc, s, F.open_choices(doc, pairs, fam.named), pairs, asked_places(doc), variants)
    rows = F.open_choices(doc, fam.open_pairs_wf, fam.named)
    for c in rows:
        assert c.inherited == all(is_base(doc, y, c.member) for y, _ in c.others)
        assert is_base(doc, c.component, c.member) or c.component == c.member
        STATS["open_inherited" if c.inherited else "open_siblings"] += 1
        STATS["open_named_place"] += any(p is not None for p in c.places)
        STATS["open_excluded"] += bool(c.excluded)
    STATS["docs_with_open"] += bool(rows)
    STATS["open_only_ill"] += len(set(fam.open_pairs) - set(fam.open_pairs_wf))
    return rows


@pytest.mark.parametrize("seed", range(400))
def test_open_choices_between_members_are_what_enumeration_sees(seed):
    _, doc, functions = sample(seed)
    compare_open(doc, functions)


def leaf(*names) -> dict:
    """부분 하나짜리 aspect 들."""
    return {name: {"parts": ["P"]} for name in names}


def at_value(v: int, *names) -> dict:
    """변수 n 이 v 일 때만 쓰는 aspect 들."""
    return {name: {"parts": ["P"], "rule": {"var": "n", "eq": v}} for name in names}


def line_of(*parts) -> dict:
    """Pool 을 여러 자리에 놓은 문서. Pool 의 대안 Dual 이 물려받은 rep 옆에 자기 분해 dual 을 가진다."""
    return {"ses": "1.0", "name": "Line", "variables": {"n": {"type": "int", "range": [1, 2]}}, "entities": {
        "Line": {"root": True, "aspects": {"flow": {"parts": [{"def": "Pool", "alias": p} for p in parts]}}},
        "Pool": {"aspects": leaf("rep"), "specializations": {"kind": {"alternatives": ["Dual"]}}},
        "Dual": {"extends": "Pool", "aspects": leaf("dual")}, "P": {}}}


def no_dual(at: str, **when) -> dict:
    return {"name": f"no_{at}", "forbid": {"selected": {"path": ["Line", at], "aspect": "dual"}}, **when}


def test_open_choices_split_into_lines_that_are_true_as_they_stand():
    """무작위 표본에 드문 모양들. 두 구성원의 분해를 하나씩 어떻게 잡아도 적어 둔 변수 값과 자리에서 함께 남는다."""
    def rows(d: dict) -> list:
        return [(c.component, c.member, c.own, c.others, c.places, c.excluded, c.example) for c in compare_open(load_ses_dict(d))]

    # 형제. 이름의 차례가 아니라 문서에 적힌 차례로 앞의 것이 member 다
    siblings = {"ses": "1.0", "name": "R", "entities": {
        "R": {"root": True, "specializations": {"s": {"alternatives": ["Z"]}, "t": {"alternatives": ["B", "C"]}}},
        "Z": {"extends": "R", "aspects": leaf("z2", "z")}, "B": {"extends": "R", "aspects": leaf("b")}, "C": {"extends": "R"}, "P": {}}}
    assert rows(siblings) == [("R", "Z", ("z2", "z"), (("B", "b"),), (None,), (), {})]
    # 변수 값마다 다른 둘이 남는다. x 와 r2, y 와 r1 은 함께 남지 않으므로 한 줄에 적지 않는다
    ruled = {"ses": "1.0", "name": "R", "variables": {"n": {"type": "int", "range": [1, 2]}}, "entities": {
        "R": {"root": True, "aspects": {**at_value(2, "r2"), **at_value(1, "r1")}, "specializations": {"s": {"alternatives": ["A"]}}},
        "A": {"extends": "R", "aspects": {**at_value(2, "y"), **at_value(1, "x")}}, "P": {}}}
    assert rows(ruled) == [("R", "A", ("x",), (("R", "r1"),), (None,), (), {"n": 1}), ("R", "A", ("y",), (("R", "r2"),), (None,), (), {"n": 2})]
    # 같은 변수 값에서도 짝마다 남는 자리가 다르면 나눈다. 규칙이 없는 z 는 두 값 모두에서 남지만 첫 값의 줄에 든다
    ruled["entities"]["A"]["aspects"] = {**at_value(2, "y"), **leaf("z")}
    assert rows(ruled) == [("R", "A", ("z",), (("R", "r1"),), (None,), (), {"n": 1}), ("R", "A", ("y", "z"), (("R", "r2"),), (None,), (), {"n": 2})]
    # 변수가 없어도 짝이 다르면 나눈다. 아래의 대안이 저마다 다른 것을 가려 a1 과 r2, a2 와 r1 은 함께 후보가 되지 못한다
    hiding = {"ses": "1.0", "name": "R", "entities": {
        "R": {"root": True, "aspects": leaf("r1", "r2"), "specializations": {"s": {"alternatives": ["A"]}}},
        "A": {"extends": "R", "aspects": leaf("a1", "a2"), "specializations": {"t": {"alternatives": ["B", "C"]}}},
        "B": {"extends": "A", "redefines": ["a2", "r2"]}, "C": {"extends": "A", "redefines": ["a1", "r1"]}, "P": {}}}
    assert rows(hiding) == [("R", "A", (f"a{i}",), (("R", f"r{i}"),), (None,), (), {}) for i in (1, 2)]
    # 이름으로 불린 자리. 닫힌 자리는 뺀 자리로 적고, 변수 값의 예가 다른 자리는 다른 줄에 적는다. Line 은 Pool 이 놓이는 자리가 아니다
    d = line_of("c", "b", "a", "z")
    d["constraints"] = [no_dual("b"), no_dual("c", when={"var": "n", "eq": 1}), no_dual("a", when={"var": "n", "eq": 9})]
    row = ("Pool", "Dual", ("dual",), (("Pool", "rep"),))
    a, b, c = (("Line", x) for x in "abc")
    assert rows(d) == [(*row, (None, a), (b, c), {"n": 1}), (*row, (c,), (), {"n": 2})]
    texts = [c.where() for c in compare_open(load_ses_dict(d))]
    assert texts == [" (Line/b, Line/c 를 뺀 자리)", " (자리 Line/c)"]
    # 이름으로 불리지 않은 자리까지 모두 말하면 자리를 적지 않는다. 불린 자리만 말하면 앞의 다섯을 글에 적고 자료에는 모두 둔다
    d["constraints"] = [no_dual("a", when={"var": "n", "eq": 9})]
    assert [c.where() for c in compare_open(load_ses_dict(d))] == [""]
    many = line_of(*"gfedcba")
    many["constraints"] = [no_dual(x, when={"var": "n", "eq": 9}) for x in "fedcbag"]
    [only] = compare_open(load_ses_dict(many))
    assert only.places == tuple(("Line", x) for x in "abcdefg") and only.where() == " (자리 Line/a, Line/b, Line/c, Line/d, Line/e 외 2곳)"
    assert STATS["open_siblings"] and STATS["open_excluded"]


def test_an_open_choice_can_be_tied_to_another_choice():
    """선택을 묻는 제약이 있으면 두 분해를 고른 변이가 다른 선택에서도 다를 수 있다. 그래도 하나를 골라야 하는 것은 같다."""
    d = line_of("p")
    d["entities"]["Line"]["aspects"]["flow"]["parts"].append("K")
    d["entities"].update(K={"specializations": {"k": {"alternatives": ["X", "Y"]}}}, X={"extends": "K"}, Y={"extends": "K"})
    d["constraints"] = [{"name": x, "when": {"selected": y}, "require": {"selected": f"K/k={z}"}}
                        for x, y, z in (("one", {"at": "Dual", "aspect": "dual"}, "X"), ("two", {"at": "Pool", "aspect": "rep"}, "Y"))]
    doc = load_ses_dict(d)
    [row] = compare_open(doc)
    assert (row.own, row.others, row.places) == (("dual",), (("Pool", "rep"),), (None,))
    s = F.Semantics(doc)
    listed = list(s.variants())
    assert len(listed) == 4 and open_in(doc, s, listed) and not swaps_in(doc, s, listed)      # 변수 값마다 둘


def is_base(doc, y: str, z: str) -> bool:
    """y 가 z 의 바탕 사슬에 있는가."""
    while doc.entities[z].extends is not None:
        z = doc.entities[z].extends
        if z == y:
            return True
    return False


def spoiled(seed: int) -> tuple:
    """무작위 문서에 뜻을 정할 수 없는 것을 하나 넣는다. (문서, 함수들, 넣었는가)"""
    d, _, functions = decorated(seed)
    d = json.loads(json.dumps(d))
    root = d["name"]
    kind = seed % 5
    extra = None
    if kind == 0:                                            # 어떤 선택에도 없는 자리
        extra = {"name": "z", "forbid": {"selected": {"path": [root, "nowhere"], "aspect": "a0"}}}
    elif kind == 1:                                          # 있는 자리이지만 그 구성요소에 없는 선택 지점
        extra = {"name": "z", "forbid": {"selected": {"path": [root], "specialization": "zz", "alternative": "E9"}}}
    elif kind == 2:                                          # 뿌리에서 닿지 않는 정의
        d["entities"]["Lonely"] = {"specializations": {"u": {"alternatives": ["LonelyA"]}}}
        d["entities"]["LonelyA"] = {"extends": "Lonely"}
        extra = {"name": "z", "forbid": {"selected": "Lonely/u=LonelyA"}}
    elif kind == 3:                                          # 앞의 항이 참이라 평가가 닿지 않는, 견줄 수 없는 조건
        d.setdefault("variables", {}).setdefault("vz", {"type": "int", "range": [1, 2]})
        extra = {"name": "z", "require": {"any": [{"all": []}, {"var": "vz", "lt": "x"}]}}
    if extra is not None:
        d["constraints"] = list(d.get("constraints") or []) + [extra]
    return d, functions, extra is not None


@pytest.mark.parametrize("seed", range(150))
def test_documents_without_a_meaning_are_refused_by_both(seed):
    """가리키는 곳이 없는 selected 와 값이 없는 조건을 가진 문서는 정의 표 위의 의미도 펼침도 거부한다.
    한쪽만 답하는 문서가 없어야 두 길의 수가 어긋나지 않는다."""
    d, functions, bad = spoiled(seed)
    doc = load_ses_dict(d)
    outcomes = []
    for build in (lambda: F.Semantics(doc, functions), lambda: unfold_annotated(doc, functions)):
        try:
            build()
            outcomes.append("ok")
        except AlgebraError:
            outcomes.append("refused")
    assert outcomes == (["refused", "refused"] if bad else ["ok", "ok"])
    STATS["refused"] += bad


def walk_skeleton(c):
    yield c
    for k in c.parts.values():
        yield from walk_skeleton(k)


def stripped(d: dict) -> dict:
    """포트와 결합을 뗀 문서. 고전 절차는 포트를 합칠 수 없는 구조를 내놓지 않으므로 구조만 견준다."""
    d = json.loads(json.dumps(d))
    d.pop("port_types", None)
    for body in d["entities"].values():
        body.pop("ports", None)
        for a in list((body.get("aspects") or {}).values()) + list((body.get("multi_aspects") or {}).values()):
            a.pop("couplings", None)
    return d


def classic_shape(n: dict):
    return tuple(n["labels"]), tuple((name, classic_shape(c)) for name, c in n["children"].items())


@pytest.mark.parametrize("seed", range(300))
def test_well_formed_variants_are_the_models_of_the_classic_procedure(seed):
    """적격 변이의 (변수 값, 구조)가 고전 절차가 내는 것과 같다. 여러 변이가 같은 구조를 낼 수 있다."""
    d, _, functions = redefined(seed) if seed % 2 == 0 else decorated(seed)    # 고전 절차는 경로로 가리킨 제약을 읽지 않는다
    doc = load_ses_dict(stripped(d))
    s = F.Semantics(doc, functions)
    mine = collections.Counter((tuple(sorted(sigma.items())), F.live_shape(s.shape(kappa)))
                               for sigma, kappa in s.variants() if s.well_formed(kappa))
    theirs = collections.Counter((tuple(sorted(sigma.items())), classic_shape(n))
                                 for sigma, n in classic.enumerate_classic(doc, functions))
    assert mine == theirs
    STATS["models"] += sum(mine.values())


# ---------------------------------------------------------------------------
# 손으로 만든 예
# ---------------------------------------------------------------------------

def merged(base: dict, alt: dict, variables=None) -> dict:
    """뿌리 R 과 그 대안 E 가 저마다 분해를 가진다. 대안 D 는 분해가 없다. 분해의 부분은 이름이 같은 잎이다."""
    def aspects(spec: dict) -> dict:
        return {name: dict({"parts": [name.upper()]}, **body) for name, body in spec.items()}
    leaves = {name.upper(): {} for name in list(base) + list(alt)}
    d = {"ses": "1.0", "name": "R",
         "entities": dict({"R": {"root": True, "aspects": aspects(base),
                                 "specializations": {"s": {"alternatives": ["D", "E"]}}},
                           "D": {"extends": "R"}, "E": {"extends": "R", "aspects": aspects(alt)}}, **leaves)}
    if variables:
        d["variables"] = variables
    return d


def states(d: dict) -> list:
    """병합체 {R, E} 가 가질 수 있는 상태들: 고른 분해의 이름이거나 stuck."""
    s = F.Semantics(load_ses_dict(d))
    return sorted(k.dec if k.state == F.SPLIT else k.state
                  for _, k in s.variants() if "E" in k.member.names())


def with_redefines(d: dict, red) -> dict:
    d["entities"]["E"]["redefines"] = red
    return d


def test_the_decomposition_of_a_cluster_is_any_candidate_whose_rule_holds():
    """정의 2와 3 (판 0.6). 가려지지 않은 분해가 모두 후보이고, 규칙이 없거나 참인 후보가 그 병합체의 분해가 될 수 있다.
    판 0.5에서는 우선순위가 홀로 가장 앞선 것 하나였고 가를 수 없으면 stuck 이었다."""
    assert states(merged({"a": {}}, {"b": {}})) == ["a", "b"]
    assert states(with_redefines(merged({"a": {}}, {"b": {}}), "*")) == ["b"]           # 읽기 A
    assert states(merged({"a": {}, "c": {}}, {"b": {}})) == ["a", "b", "c"]
    assert states(with_redefines(merged({"a": {}, "c": {}}, {"b": {}}), ["a"])) == ["b", "c"]
    never = {"rule": {"not": {"all": []}}}
    assert states(merged({"a": never}, {"b": {}})) == ["b"]                              # 규칙은 거른다
    assert states(merged({"a": never}, {"b": never})) == ["stuck"]                       # 후보가 모두 걸러졌다


def test_hidden_decompositions_are_not_candidates_even_if_their_rule_holds():
    """redefines 는 규칙보다 먼저다. 가려진 분해는 규칙이 참이어도 후보가 아니고, 후보가 남지 않으면 원자다."""
    always = {"rule": {"all": []}}
    d = with_redefines(merged({"a": always, "c": always}, {}), "*")
    assert states(d) == ["atom"]
    s = F.Semantics(load_ses_dict(d))
    mu = next(mu for mu in s.members("R", {}) if "E" in mu.names())
    assert s.candidates(mu) == [] and s.outcomes(mu, {}) == ([], False)
    assert {name for _, name in s.hidden(mu)} == {"a", "c"}
    assert F.count(load_ses_dict(d)) == (3, 3)                                           # D 에서 a 와 c 둘. E 는 원자
    theirs, theirs_wf, n = unfolded(load_ses_dict(d), None)
    assert (n, len(theirs_wf)) == (3, 3)


def test_rules_that_hold_together_leave_two_variants():
    """두 규칙이 함께 참이면 둘 다 고를 수 있다. 모두 거짓이면 그 변수 값은 사라지지 않고 부적격 변이로 남는다."""
    v = {"v": {"type": "int", "range": [1, 4]}}
    d = merged({"a": {"rule": {"var": "v", "le": 2}}, "c": {"rule": {"var": "v", "in": [2, 3]}}}, {}, v)
    d["entities"]["R"].pop("specializations")
    for name in ("D", "E"):
        d["entities"].pop(name)
    s = F.Semantics(load_ses_dict(d))
    got: dict = {}
    for sigma, k in s.variants():
        got.setdefault(sigma["v"], set()).add(k.dec if k.state == F.SPLIT else k.state)
    assert got == {1: {"a"}, 2: {"a", "c"}, 3: {"c"}, 4: {"stuck"}}


def test_a_removed_root_is_an_ill_formed_variant():
    """뿌리가 없음 대안을 고른 것은 변이이되 핵 적격이 아니다 (K0). 세 길이 같은 답을 낸다."""
    d = {"ses": "1.0", "name": "R",
         "entities": {"R": {"root": True, "specializations": {"s": {"alternatives": ["A", "Gone"]}},
                            "aspects": {"d": {"parts": ["P"]}}},
                      "A": {"extends": "R"}, "Gone": {"extends": "R", "stereotype": "void"}, "P": {}}}
    doc = load_ses_dict(d)
    s = F.Semantics(doc)
    assert sorted((k.state, s.well_formed(k)) for _, k in s.variants()) == [("gone", False), ("split", True)]
    assert F.count(doc) == (2, 1)
    fam = F.analyze(doc)
    gone = ("spec", "R", "s", "Gone")
    assert F.ROOT_GONE in fam.examples and gone in fam.live and gone not in fam.live_wf
    assert ("spec", "R", "s", "A") in fam.live_wf
    theirs, theirs_wf, n = unfolded(doc, None)
    assert (n, len(theirs_wf)) == (2, 1)
    assert {s.nodes(sigma, k) for sigma, k in s.variants() if s.well_formed(k)} == theirs_wf


def refusals(d: dict) -> list:
    """정의 표 위의 의미와 펼침이 그 문서를 받는가. 거부하면 그 글의 앞머리."""
    doc = load_ses_dict(d)
    out = []
    for build in (lambda: F.Semantics(doc), lambda: unfold_annotated(doc)):
        try:
            build()
            out.append("ok")
        except AlgebraError as e:
            out.append(str(e).split(":")[0])
    return out


def test_a_selected_must_point_at_a_definition_that_is_placed_somewhere():
    """정의 수준의 selected 가 가리키는 정의는 어떤 선택에든 놓일 수 있어야 한다 (W7).

    개수가 늘 0 인 multi-aspect 의 부분은 쓰이기는 하나 어디에도 놓이지 않는다. 전에는 정의 표 위의 의미가
    그런 문서에 답을 내고 펼침은 거부했다. 변수의 값이 그 정의의 이름과 같은 글이면 펼침이 값의 노드를
    그 정의가 놓인 곳으로 읽어 거부하지 않던 것도 같이 본다.
    """
    def doc(card, variables=None):
        d = {"ses": "1.0", "name": "R",
             "entities": {"R": {"root": True, "multi_aspects": {"m": {"part": "P", "cardinality": card}}},
                          "P": {"specializations": {"k": {"alternatives": ["A", "B"]}}},
                          "A": {"extends": "P"}, "B": {"extends": "P"}},
             "constraints": [{"name": "c", "forbid": {"selected": "P/k=A"}}]}
        if variables:
            d["variables"] = variables
        return d
    nowhere = "selected 가 가리키는 곳이 없다"
    assert refusals(doc(0)) == [nowhere, nowhere]
    assert refusals(doc({"min": 0, "max": 0})) == [nowhere, nowhere]
    assert refusals(doc(0, {"v": {"type": "enum", "values": ["P", "Q"]}})) == [nowhere, nowhere]
    assert refusals(doc({"min": 0, "max": 1})) == ["ok", "ok"]
    assert refusals(doc({"var": "n"}, {"n": {"type": "int", "values": [0]}})) == [nowhere, nowhere]
    assert refusals(doc({"var": "n"}, {"n": {"type": "int", "values": [0, 2]}})) == ["ok", "ok"]
    ok = load_ses_dict(doc({"min": 0, "max": 1}))
    assert F.count(ok) == (2, 2) and unfolded(ok, None)[2] == 2          # 개수 0, 그리고 개수 1 에서 B
    assert "P" in F.reachable(load_ses_dict(doc(0))) and "P" not in F.occurring(load_ses_dict(doc(0)))


def test_definitions_that_are_never_placed_do_not_matter_and_open_counts_are_refused_at_once():
    """놓이지 않는 정의의 조건은 보지 않는다. 위가 열린 개수는 그 분해가 쓰이지 않아도 거부한다. 펼침과 같다.

    전에는 정의 표 위의 계산이 닿는 정의 전부의 조건을 미리 보아, 놓이지 않는 정의의 조건 때문에 거부했다.
    위가 열린 개수는 그 분해에 닿을 때만 거부해서, 선택 규칙이 그 대안을 고르지 않으면 답을 냈다.
    """
    never = {"ses": "1.0", "name": "R", "variables": {"v": {"type": "int", "range": [1, 2]}},
             "entities": {"R": {"root": True, "specializations": {"s": {"alternatives": ["D", "E"]}},
                                "multi_aspects": {"m": {"part": "Q", "cardinality": 0}}},
                          "D": {"extends": "R"}, "E": {"extends": "R"},
                          "Q": {"aspects": {"a": {"parts": ["L"], "rule": {"call": "f", "args": [{"var": "v"}], "eq": 1}}}},
                          "L": {}}}
    assert refusals(never) == ["ok", "ok"]
    doc = load_ses_dict(never)
    assert F.count(doc) == (4, 4) and unfolded(doc, None)[2] == 4
    placed = json.loads(json.dumps(never))
    placed["entities"]["R"]["multi_aspects"]["m"]["cardinality"] = 1          # 이제 Q 가 놓인다
    assert refusals(placed) == ["등록되지 않은 함수 f", "등록되지 않은 함수 f"]
    open_count = {"ses": "1.0", "name": "R",
                  "entities": {"R": {"root": True, "specializations": {"s": {
                      "alternatives": ["D", "E"], "select": {"when": {"all": []}, "then": "D"}}}},
                      "D": {"extends": "R"},
                      "E": {"extends": "R", "multi_aspects": {"m": {"part": "L", "cardinality": {"min": 1}}}},
                      "L": {}}}
    assert refusals(open_count) == ["multi-aspect m 의 개수에 상한이 필요하다"] * 2


def test_the_structure_keeps_the_names_of_removed_parts():
    """정의 8. 구조는 빠진 부분의 이름을 남긴다. 결합이 그것을 보기 때문이다.

    개수 1 과, 개수 2 에서 둘째 복제본이 빠진 것은 살아 있는 부분이 같다. 그러나 "마지막 복제본"이 다르므로
    결합이 다르고, 구조도 달라야 한다. 문헌의 절차와 견줄 때 쓰는 꼴(live_shape)에서는 둘이 같다.
    """
    d = {"ses": "1.0", "name": "R",
         "entities": {"R": {"root": True, "multi_aspects": {"m": {"part": "P", "cardinality": {"min": 1, "max": 2}}}},
                      "P": {"specializations": {"k": {"alternatives": ["On", "Off"]}}},
                      "On": {"extends": "P"}, "Off": {"extends": "P", "stereotype": "void"}}}
    doc = load_ses_dict(d)
    s = F.Semantics(doc)
    shapes = {}
    for _, kappa in s.variants():
        states_of = tuple(c.state for _, c in kappa.parts)
        shapes[states_of] = s.shape(kappa)
    one, two = shapes[("atom",)], shapes[("atom", "gone")]
    assert one == (("R",), ("R", "m"), (("P_0", (("On", "P"), None, ())),))
    assert two == (("R",), ("R", "m"), (("P_0", (("On", "P"), None, ())), ("P_1", None)))
    assert one != two and F.live_shape(one) == F.live_shape(two)
    assert len(set(shapes.values())) == 6 and len({F.live_shape(x) for x in shapes.values()}) == 4
    S, ann = unfold_annotated(doc)                           # 뼈대도 같은 것을 적는다
    for sigma, kappa in s.variants():
        assert skeleton_shape(S.tree, skeleton(S.tree, ann.void, s.nodes(sigma, kappa))) == s.shape(kappa)


def pool(top: int, kinds: int, depth: int = 1) -> dict:
    """복제본이 1개에서 top 개인 풀. 복제본마다 kinds 가지 가운데 하나다. depth 겹으로 쌓는다."""
    ents = {"Leaf": {"specializations": {"k": {"alternatives": [f"K{i}" for i in range(kinds)]}}}}
    ents.update({f"K{i}": {"extends": "Leaf"} for i in range(kinds)})
    below = "Leaf"
    for level in range(depth):
        name = "R" if level == depth - 1 else f"P{level}"
        ents[name] = {"multi_aspects": {"m": {"part": below, "cardinality": {"min": 1, "max": top}}}}
        below = name
    ents["R"]["root"] = True
    return {"ses": "1.0", "name": "R", "entities": ents}


def test_counting_does_not_depend_on_the_number_of_variants():
    """정리 3. 복제본이 천 개까지인 풀의 변이 수를 열거 없이 센다. 답은 닫힌 식과 같다."""
    assert F.count(load_ses_dict(pool(6, 2))) == (sum(2 ** n for n in range(1, 7)),) * 2
    big = F.count(load_ses_dict(pool(1000, 3)))
    assert big[0] == big[1] == sum(3 ** n for n in range(1, 1001)) and len(str(big[0])) == 478
    inner = sum(2 ** n for n in range(1, 31))                                            # 두 겹
    assert F.count(load_ses_dict(pool(30, 2, depth=2)))[0] == sum(inner ** n for n in range(1, 31))


def test_the_calculation_does_not_enumerate_clusters_demands_paths_or_replicas():
    """정리 4. 독립된 검토가 짚은 네 모양이다. 고치기 전에는 크기가 하나 늘 때마다 시간이 두 배가 되었다."""
    import time

    def timed(d: dict, limit: float = 5.0) -> tuple:
        doc = load_ses_dict(d)
        started = time.time()
        out = F.count(doc)
        assert time.time() - started < limit
        return out

    # 1. specialization 이 k 개인 병합체. 병합체 선택이 2의 k 제곱 개다. 판 0.5의 시험은 대안이 마름모로 겹치는
    # 모양이었는데, 판 0.6의 W6'(대안은 한 specialization 에만 적고 그 바탕을 extends 한다)이 그런 문서를 거부한다
    k = 40
    ents = {"R": {"root": True, "specializations": {f"s{i}": {"alternatives": [f"A{i}", f"B{i}"]} for i in range(k)}}}
    for i in range(k):
        ents[f"A{i}"], ents[f"B{i}"] = {"extends": "R"}, {"extends": "R"}
    assert timed({"ses": "1.0", "name": "R", "entities": ents}) == (2 ** k, 2 ** k)
    # 대안마다 분해가 있으면 후보의 집합이 2의 k 제곱 가지라 열쇠의 수 g 가 지수적이다(정리 4의 (a)). 작은 k 에서 수만 본다
    k = 10
    for i in range(k):
        ents[f"B{i}"]["aspects"] = {f"b{i}": {"parts": ["L"]}}
    ents["L"] = {}
    ents["R"]["specializations"] = {f"s{i}": {"alternatives": [f"A{i}", f"B{i}"]} for i in range(k)}
    small = {n: e for n, e in ents.items() if n in ("R", "L") or int(n[1:]) < k}
    # 고른 B 가 m 개인 병합체가 C(k, m) 가지이고 저마다 상태가 m 개다(m = 0 이면 원자 하나)
    assert timed({"ses": "1.0", "name": "R", "entities": small}) == (1 + k * 2 ** (k - 1),) * 2

    # 2. 주인이 k 명이고 저마다 분해가 둘인 병합체. 판 0.5에서는 요구의 조합이 2의 k 제곱 가지였다.
    # 판 0.6에서는 후보가 2k 개이고, 모두 바로 위를 가리면(redefines '*') 맨 아래의 둘만 남는다
    k = 30
    ents = {"L": {}}
    for i in range(k):
        name = "R" if i == 0 else f"A{i}"
        ents[name] = {"aspects": {f"hi{i}": {"parts": ["L"]}, f"lo{i}": {"parts": ["L"]}}}
        if i == 0:
            ents[name]["root"] = True
        else:
            ents[name]["extends"] = "R" if i == 1 else f"A{i - 1}"
        if i < k - 1:
            ents[name]["specializations"] = {f"s{i}": {"alternatives": [f"A{i + 1}"]}}      # W8: 층마다 이름이 다르다
    assert timed({"ses": "1.0", "name": "R", "entities": ents}) == (2 * k, 2 * k)
    for i in range(1, k):
        ents[f"A{i}"]["redefines"] = "*"
    assert timed({"ses": "1.0", "name": "R", "entities": ents}) == (2, 2)

    # 3. 깊이 D 의 사슬. 층마다 분해가 둘이고 맨 아래를 경로로 가리키는 제약이 하나 있다
    depth = 40
    ents = {f"E{depth}": {"specializations": {"k": {"alternatives": ["K0", "K1"]}}},
            "K0": {"extends": f"E{depth}"}, "K1": {"extends": f"E{depth}"}}
    for i in range(depth):
        ents[f"E{i}"] = {"aspects": {"a": {"parts": [{"def": f"E{i + 1}", "alias": "p"}]},
                                     "b": {"parts": [{"def": f"E{i + 1}", "alias": "p"}]}}}
    ents["E0"]["root"] = True
    d = {"ses": "1.0", "name": "E0", "entities": ents,
         "constraints": [{"name": "c", "require": {"selected": {"path": ["E0"] + ["p"] * depth, "specialization": "k",
                                                               "alternative": "K0"}}}]}
    assert timed(d) == (2 ** depth, 2 ** depth)

    # 4. 복제본 백만 개, 그리고 개수가 1에서 4,000까지인 범위
    assert timed(pool(1, 1) | {"entities": dict(pool(1, 1)["entities"], R={"root": True, "multi_aspects": {
        "m": {"part": "Leaf", "cardinality": 10 ** 6}}})}) == (1, 1)
    assert timed(pool(4000, 1)) == (4000, 4000)


def test_a_constraint_on_one_replica_is_counted_at_that_replica_only():
    """경로로 가리킨 제약은 그 자리의 복제본만 따로 세고, 나머지 복제본은 한 번 센 값을 거듭제곱한다."""
    d = pool(40, 3)
    d["constraints"] = [{"name": "first", "require": {"selected": {"path": ["R", "Leaf_0"], "specialization": "k",
                                                                    "alternative": "K0"}}},
                        {"name": "any", "forbid": {"selected": "Leaf/k=K2"}}]
    # 첫 복제본은 K0, 나머지는 K2 가 아닌 둘 가운데 하나
    assert F.count(load_ses_dict(d))[0] == sum(2 ** (n - 1) for n in range(1, 41))


def test_folded_samples_are_not_vacuous():
    if not STATS:
        pytest.skip("앞의 시험과 함께 실행할 때만 센다")
    # 판 0.6: 물려받은 분해가 모두 후보라서 정하지 못하는 자리는 규칙이 모두 거짓일 때만 생긴다. 판 0.5의 표본은
    # 우선순위 없이 다투는 분해로 그 자리를 많이 만들었다(ill 150 이상, 지금 87). 하한을 관측값 아래로 낮춘다
    assert STATS["variants"] >= 3000 and STATS["ill"] >= 60 and STATS["docs_with_ill"] >= 18, STATS
    assert STATS["counted"] >= 3000 and STATS["docs_with_selected"] >= 200 and STATS["docs_with_paths"] >= 60, STATS
    assert STATS["models"] >= 1500 and STATS["docs_with_hidden"] >= 5 and STATS["clusters"] >= 2000, STATS
    assert STATS["docs_with_dead"] >= 100 and STATS["dead_but_in_some_variant"] >= 20 and STATS["stuck_places"] >= 15, STATS
    assert STATS["open_inherited"] >= 60 and STATS["docs_with_open"] >= 45 and STATS["open_named_place"] >= 5, STATS
