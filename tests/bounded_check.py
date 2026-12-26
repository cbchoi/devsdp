"""문서 하나에 대한 검사들 (docs/ses-platform/theory.md). 작은 문서의 전수 검사(bounded_docs.py)가 쓴다.

check_document(d) 는 파이썬 사전으로 준 문서 하나에서 다음을 본다.

  (1) 정리 5.  nu 가 Var(D) (folded.Semantics.variants) 에서 (T(D), Psi(D)) 의 변이(unfold.unfold_annotated 와
      algebra.sem) 로 가는 전단사다. 노드 집합으로 견준다. 핵 적격인 것끼리 대응한다(skeleton.core_violations).
      정리가 노드 집합 위에서 말하는 핵 적격(뿌리의 병합체에 없음 대안이 없고, 어느 구성 노드에서도 보조정리 4
      (b) 의 넷째 경우가 아니다)도 같다.
  (2) 정리 3.  folded.Evaluator 가 센 (변이, 핵 적격인 변이)의 수가 변수 값마다 열거한 수와 같고,
      folded.count 가 그 합과 같다.
  (3) 고전 절차.  WVar(D) 위의 (sigma, 구조)의 모음이 classic.enumerate_classic 이 낸 것과 같다. 구조는
      고른 분해의 이름과 빠진 부분을 잊은 것으로 견준다(folded.live_shape). 문서에 경로 수준의 selected 가
      없을 때만 한다(고전 절차는 그것을 읽지 않는다). 포트와 결합은 tests/test_folded.py 처럼 떼어 낸다.
      (3b) 정의 수준의 선택들을 구조에 더해 다시 견준다. 고전 절차가 구조를 만들며 적어 둔 선택과 견준다.
  (4) 따름정리 5.1.  skeleton(T, void, V) 가 살아 있는 자리마다 kappa 와 같다(구성원 노드, 표지, 고른 분해의
      노드, 살아 있는 부분, 빠진 부분, 정할 수 없음의 표시). core_violations 는 뿌리가 빠졌을 때 정확히 K0 을,
      정할 수 없는 자리마다 정확히 K1 을 낸다.
  (5) 정리 1 (c) 와 정리 2.  뿌리에서 닿는 정의의 병합체마다, 변수 값마다, folded.Semantics.outcomes 가 낸
      Dec 와 Amb 가 정리 2 의 글(구성원 경로로 읽은 가림)에서 따로 계산한 것과 같다. 후보가 있는 살아 있는
      병합체는 Dec 가 비지 않았거나 Amb 이고, 둘은 함께 성립하지 않는다.
  (6) 정의 9 와 10.  unfold.py 가 만든 나무와 변이가, 글에서 옮겨 적은 T(D) 와 (T(D), Psi(D)) 의 변이
      (bounded_literal.py) 와 같다.
  (7) 정리 6.  folded.analyze 가 변이를 열거하지 않고 낸 것(변이 수, 변이가 있는 변수 값, 어떤 변이와 어떤 핵 적격 변이에서
      일어난 일들, 부적격의 원인)이 열거한 변이에서 본 것과 같다. 일에는 고른 선택지와 정할 수 없는 구성요소가 든다.
      구성원 사이의 열린 선택(13 문서 6.8절)도 견준다. 뜻을 그대로 열거한 것, 열거하는 진단, analyze 의 셋이 같고,
      사람이 볼 줄로 모은 것이 쌍들과 같은 것을 말한다.

(통계, 실패들)을 낸다. 실패는 (검사, 글)의 목록이고 모두 성립하면 비어 있다.
독립된 검토에서 만든 것을 저장소로 옮겼다.
"""

from __future__ import annotations

import collections
import json
import os
import sys
from itertools import product

HERE = os.path.dirname(os.path.abspath(__file__))
for _p in (HERE, os.path.dirname(HERE)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from ses_core import LoadError, classic, edit, load_ses_dict  # noqa: E402
from ses_core import folded as F  # noqa: E402
from ses_core import model as m  # noqa: E402
from ses_core.algebra import ASP, ENT, SPEC, AlgebraError, sem  # noqa: E402
from ses_core.decisions import split_count  # noqa: E402
from ses_core.diagnose import analyze, open_pairs  # noqa: E402
from ses_core.skeleton import GONE as MARK_GONE  # noqa: E402
from ses_core.skeleton import UNDECIDED as MARK_UNDECIDED  # noqa: E402
from ses_core.skeleton import MARKERS, component_of, component_path, core_violations, skeleton  # noqa: E402
from ses_core.unfold import unfold_annotated, variable_domains  # noqa: E402

import bounded_literal  # noqa: E402


REJECTIONS = ("W6'", "5-R", "W8", "redefines")


def stripped(d: dict) -> dict:
    """포트와 결합을 떼어 낸 문서 (tests/test_folded.py 와 같다)."""
    d = json.loads(json.dumps(d))
    d.pop("port_types", None)
    for body in d["entities"].values():
        body.pop("ports", None)
        for a in list((body.get("aspects") or {}).values()) + list((body.get("multi_aspects") or {}).values()):
            a.pop("couplings", None)
    return d


def classic_shape(n: dict):
    return tuple(n["labels"]), tuple((name, classic_shape(c)) for name, c in n["children"].items())


def classic_with_picks(doc, functions=None):
    """classic.enumerate_classic 과 같되, 절차가 적어 둔 선택을 함께 낸다: (sigma, 구조, 선택들)."""
    names = list(doc.variables)
    late = [c for c in doc.constraints if any(F.selected_atoms(x) for x in (c.when, c.require, c.forbid))]
    early = [c for c in doc.constraints if c not in late]

    def satisfied(c, sigma, picks=None) -> bool:
        if not classic._eval(c.when, sigma, functions, picks, doc):
            return True
        return (c.require is None or classic._eval(c.require, sigma, functions, picks, doc)) \
            and (c.forbid is None or not classic._eval(c.forbid, sigma, functions, picks, doc))

    for values in product(*(F.domain(doc, n) for n in names)):
        sigma = dict(zip(names, values))
        if not all(satisfied(c, sigma) for c in early):
            continue
        for structure, picks in classic._build(doc, doc.root.name, sigma, {}, functions):
            if structure is not None and all(satisfied(c, sigma, picks) for c in late):
                yield sigma, structure, picks


def has_path_selected(doc) -> bool:
    return any(a.path is not None for c in doc.constraints
               for x in (c.when, c.require, c.forbid) for a in F.selected_atoms(x))


def has_selected(doc) -> bool:
    return any(F.selected_atoms(x) for c in doc.constraints for x in (c.when, c.require, c.forbid))


# ---------------------------------------------------------------------------
# 정리 5 의 마지막 문장을 노드 집합에서 바로 읽는다 (skeleton.py 를 쓰지 않는다)
# ---------------------------------------------------------------------------

def wf_by_theorem5(doc, T, V: frozenset) -> bool:
    """뿌리의 병합체에 없음 대안이 없고, 어느 구성 노드에서도 보조정리 4 (b) 의 넷째 경우가 아니다.
    넷째 경우: 빠지지 않았고, 분해를 가진 구성원 가운데 '?' 를 고른 것이 있다."""
    ents = doc.entities

    def member_nodes(e):
        out, stack = [], [e]
        while stack:
            y = stack.pop()
            out.append(y)
            for s in T.specs(y):
                if len(s) == 2 and s[-1].startswith("$"):
                    continue
                stack += [c for c in T.children(s) if c in V]
        return out

    def is_void(y):
        return ents[T.label(y)].stereotype == m.Stereotype.VOID

    def has_dec(y):
        e = ents[T.label(y)]
        return bool(e.aspects or e.multi_aspects)

    for e in V:
        if T.kind(e) != ENT or not (len(e) == 1 or T.kind(e[:-1]) == ASP):
            continue
        ms = member_nodes(e)
        removed = any(is_void(y) for y in ms)
        if len(e) == 1 and removed:
            return False
        owners = [y for y in ms if has_dec(y)]
        if not removed and any(y + (MARK_UNDECIDED,) in V for y in owners):
            return False
    return True


# ---------------------------------------------------------------------------
# 따름정리 5.1: 뼈대와 kappa
# ---------------------------------------------------------------------------

def place_members(mu: F.Member, at: tuple) -> list:
    out = [at]
    for s, sub in mu.picks:
        out += place_members(sub, at + (s, sub.name))
    return out


def owner_node(mu: F.Member, at: tuple, name: str):
    if mu.name == name:
        return at
    for s, sub in mu.picks:
        got = owner_node(sub, at + (s, sub.name), name)
        if got is not None:
            return got
    return None


def compare_skeleton(T, sk, kappa: F.Comp, pos: tuple, problems: list, stuck_at: list) -> None:
    """sk 는 구성요소 경로 pos 에 놓인, 살아 있는 구성요소 kappa 의 뼈대 노드다."""
    here = "/".join(pos)
    if component_path(T, sk.path) != pos:
        problems.append(f"{here}: 뼈대의 경로 {sk.path} 의 구성요소 경로가 {component_path(T, sk.path)} 다")
    want_members = place_members(kappa.member, sk.path)
    if sorted(sk.members) != sorted(want_members) or sk.members[0] != sk.path:
        problems.append(f"{here}: 구성원 노드 {sk.members} != {want_members}")
    if sorted(sk.labels) != sorted(kappa.member.names()):
        problems.append(f"{here}: 표지 {sk.labels} != {kappa.member.names()}")
    if kappa.state == F.SPLIT:
        y = owner_node(kappa.member, sk.path, kappa.owner)
        a = y + (kappa.dec if kappa.count is None else f"{kappa.dec}[{kappa.count}]",)
        if sk.aspects != (a,):
            problems.append(f"{here}: 고른 분해 {sk.aspects} != {(a,)}")
        live = [n for n, c in kappa.parts if c.state != F.GONE]
        gone = [n for n, c in kappa.parts if c.state == F.GONE]
        if list(sk.parts) != live:
            problems.append(f"{here}: 살아 있는 부분 {list(sk.parts)} != {live}")
        if list(sk.absent) != gone:
            problems.append(f"{here}: 빠진 부분 {list(sk.absent)} != {gone}")
        if sk.stuck:
            problems.append(f"{here}: 뼈대는 정할 수 없다고 하는데 kappa 는 split 이다")
        for n, c in kappa.parts:
            if c.state != F.GONE and n in sk.parts:
                compare_skeleton(T, sk.parts[n], c, pos + (n,), problems, stuck_at)
        return
    if sk.aspects or sk.parts or sk.absent:
        problems.append(f"{here}: kappa 는 {kappa.state} 인데 뼈대에 분해나 부분이 있다 {sk.aspects} {list(sk.parts)} {sk.absent}")
    if sk.stuck != (kappa.state == F.STUCK):
        problems.append(f"{here}: 뼈대의 표시는 {sk.stuck} 인데 kappa 는 {kappa.state}")
    if kappa.state == F.STUCK:
        stuck_at.append(sk.path)


# ---------------------------------------------------------------------------
# 정리 2: 구성원 경로로 읽은 가림
# ---------------------------------------------------------------------------

def closed_forms(doc, mu: F.Member, sigma: dict, functions=None) -> tuple:
    """(Dec 를 (구성원, 분해의 이름)의 집합으로, Amb). 구성원을 자리에 놓은 경로로 위아래를 읽는다."""
    places = []

    def put(nu: F.Member, at: tuple) -> None:
        places.append((nu.name, at))
        for sp, sub in nu.picks:
            put(sub, at + (sp, sub.name))

    put(mu, ())
    cand = []
    for y, py in places:
        for x in F.decompositions(doc.entities[y]):
            red = [doc.entities[z].redefines for z, pz in places if len(pz) > len(py) and pz[:len(py)] == py]
            if not any(r == "*" or (r is not None and x.name in r) for r in red):
                cand.append((y, x))
    dec = {(y, x.name) for y, x in cand if x.rule is None or F.value(x.rule, sigma, functions)}
    return dec, bool(cand) and not dec, bool(cand)


def check_clusters(doc, s, functions, stats, fail) -> None:
    reach, stack = [], [s.root]
    while stack:
        n = stack.pop()
        if n in reach:
            continue
        reach.append(n)
        e = doc.entities[n]
        stack += [a for sp in e.specializations.values() for a in sp.alternatives]
        stack += [p.def_name for a in e.aspects.values() for p in a.parts]
        stack += [ma.part.def_name for ma in e.multi_aspects.values()]
    for sigma in s.assignments():
        for name in reach:
            for mu in s.members(name, sigma):
                if s.removed(mu) or not s.owners(mu):
                    continue
                dec, amb = s.outcomes(mu, sigma)
                got = {(y, x.name) for y, x in dec}
                want, want_amb, some = closed_forms(doc, mu, sigma, functions)
                stats["clusters"] += 1
                stats["clusters_hidden"] += len(s.hidden(mu)) > 0
                stats["clusters_amb"] += amb
                where = f"sigma {sigma} 병합체 {mu.names()}"
                if some and not dec and not amb:
                    fail("T1c", f"{where}: 후보가 있는데 Dec 도 Amb 도 아니다")
                if dec and amb:
                    fail("T2-exclusive", f"{where}: Dec 와 Amb 가 함께 성립한다")
                if got != want:
                    fail("T2", f"{where}: Dec {sorted(got)} 글의 계산 {sorted(want)}")
                if amb != want_amb:
                    fail("T2-amb", f"{where}: Amb {amb} 글의 계산 {want_amb}")


def seen_in(doc, s, variants) -> tuple:
    """변이들 (sigma, kappa, 핵 적격인가) 을 돌아보고 folded.analyze 가 낼 것을 모은다.
    (어떤 변이에서 일어난 일들, 어떤 핵 적격 변이에서 일어난 일들, 변수마다 (변이가 있는 값들, 핵 적격 변이가 있는 값들))"""
    some, good = set(), set()
    values = {name: (set(), set()) for name in doc.variables}
    for sigma, kappa, ok in variants:
        places = [c for _, c in kappa.walk((s.root,))]
        having = {id(c): {y for y, _ in s.candidates(c.member)} for c in places if c.state != F.GONE}
        events = {(k, y, g, c) for _, k, y, g, c in s.choices(kappa)}
        events |= {("stuck", c.member.name, tuple(sorted(having[id(c)]))) for c in places if c.state == F.STUCK}
        events |= {("pushed", z, x.name) for c in places if c.state == F.SPLIT for z, x in s.candidates(c.member) if z != c.owner}
        events |= {("hidden", *z) for c in places if c.state != F.GONE for z in s.hidden(c.member)}
        if kappa.state == F.GONE:
            events.add(F.ROOT_GONE)
        some |= events
        for name, v in sigma.items():
            values[name][0].add(v)
            if ok:
                values[name][1].add(v)
        if ok:
            good |= events
    return some, good, values


def asked_places(doc, paths=()) -> set:
    """제약이 자리로 부른 곳과 paths, 그리고 그 위의 자리들."""
    out = {tuple(p) for p in paths}
    for c in doc.constraints:
        for e in (c.when, c.require, c.forbid):
            out |= {tuple(a.path) for a in F.selected_atoms(e) if a.path is not None}
    for p in list(out):
        out |= {p[:i] for i in range(1, len(p))}
    return out


def open_in(doc, s, variants, paths=()) -> set:
    """구성원 사이의 열린 선택의 뜻(folded.py)을 변이 (sigma, kappa) 들에서 글자 그대로 읽은 것: (자리나 None, 분해, 분해)들."""
    named = asked_places(doc, paths)
    gave = collections.defaultdict(set)                      # (변수 값, 자리, 낸 분해)에서 그때 함께 Dec 에 있던 분해들로
    for sigma, kappa in variants:
        for pos, c in kappa.walk((s.root,)):
            if c.state == F.SPLIT:
                key = tuple(sorted(sigma.items())), pos if pos in named else None
                gave[key, (c.owner, c.dec)] |= {(z, w.name) for z, w in s.outcomes(c.member, sigma)[0] if z != c.owner}
    return {(key[1], *sorted((a, b))) for (key, a), others in gave.items() for b in others if a in gave.get((key, b), ())}


def swaps_in(doc, s, variants, paths=()) -> set:
    """더 좁은 뜻: 어떤 구성요소의 분해(와 그 아래)만 다르고 나머지는 모두 같은 두 변이가 있는, 서로 다른 구성원의 분해 쌍들.

    선택을 묻는 제약이 없는 문서에서는 open_in 과 같아야 하고, 있으면 그 안에 들어야 한다.
    """
    named = asked_places(doc, paths)

    def holes(c, pos):
        """(자리, 그 자리의 분해를 비운 선택, 비운 구성요소)들."""
        if c.state == F.SPLIT:
            yield pos, (c.member, "hole"), c
            for i, (name, sub) in enumerate(c.parts):
                for at, rest, hit in holes(sub, pos + (name,)):
                    yield at, (c.member, c.owner, c.dec, c.count, c.parts[:i], name, rest, c.parts[i + 1:]), hit

    same = collections.defaultdict(set)
    for sigma, kappa in variants:
        for pos, rest, c in holes(kappa, (s.root,)):
            same[tuple(sorted(sigma.items())), pos, rest].add((c.owner, c.dec))
    return {(pos if pos in named else None, a, b) for (_, pos, _), found in same.items() for a in found for b in found
            if a < b and a[0] != b[0]}


def rows_problem(doc, s, rows, pairs: dict, named, variants) -> str:
    """사람이 볼 줄(folded.open_choices)이 쌍들과 꼭 같은 것을 말하는가. 다르면 무엇이 다른지를, 같으면 빈 글을 낸다.

    줄을 다시 쌍으로 풀면 쌍도, 쌍마다의 변수 값도, 자리도 주어진 것과 같아야 한다. 뺀 자리로는 그 정의가 놓이는 변이가
    있으나 줄이 말하지 않는, 따로 본 자리가 모두 들어야 한다.
    """
    told: dict = {}
    for c in rows:
        for p in c.places:
            for x in c.own:
                for other in c.others:
                    key = p, *sorted(((c.member, x), other))
                    if key in told:
                        return f"두 번 말한 쌍 {key}"
                    told[key] = c.example
        stands = {pos for _, kappa in variants for pos, k in kappa.walk((s.root,)) if k.member.name == c.component}
        if (c.excluded and None not in c.places) or not set(c.excluded) <= set(named) - set(c.places):
            return f"뺀 자리 {c.excluded}, 말한 자리 {c.places}"
        if None in c.places and not stands & set(named) - set(c.places) <= set(c.excluded):
            return f"뺀 자리에 {sorted(stands & set(named) - set(c.places) - set(c.excluded))} 가 없다"
    return "" if told == pairs else f"줄이 말하는 쌍 {told}, 주어진 쌍 {pairs}"


# ---------------------------------------------------------------------------
# 검사들
# ---------------------------------------------------------------------------

def dead_problem(doc, T, good: list, found: list) -> str:
    """알린 죽은 선택지들 found 가 뜻과 다르면 그 까닭. 펼친 나무 T 와 적격인 변이들 good 만 보고 판정한다.

    found 는 진단 DEAD 의 data 들이다. 보는 것은 다섯이다.
      (1) 알린 것은 적격인 변이에 없고, 그 정의는 적격인 변이에 나타난다. 분해가 아니면 같은 지점의 다른 것이 쓰인다.
      (2) 선택지 하나라도 적격인 변이에 있는 지점에서는 없는 것을 모두 알렸다.
      (3) 적격인 변이에 없는 선택지마다, 뿌리에서 거기로 가는 길에서 처음으로 없는 것을 알렸다. 아니면 그것은 분해이고,
          그 구성요소가 빠지지 않게 고르는 길마다 알린 대안이 든다(그것이 까닭이다).
      (4) 늘 빠져서 알린 분해는 (3)처럼 풀이되지 않는다.
      (5) 하나도 쓰이지 않는 분해들에 적은 까닭이 적격인 변이들에서 그 분해마다 일어난 것과 같다.
    """
    present = frozenset().union(*good)

    def options(a) -> set:
        """노드 a 를 고르는 것이 뜻하는 선택지들."""
        up = a[:-1]
        if a in T.kinds and T.kind(a) == ASP:
            if a[-1] in MARKERS:
                return set()
            name, n = split_count(a[-1])
            return {(T.label(up), "aspect", "", name)} | ({(T.label(up), "count", name, n)} if n is not None else set())
        if len(a) > 2 and T.kind(up) == SPEC and not (len(up) == 2 and up[-1].startswith("$")):
            return {(T.label(a[:-2]), "alternative", up[-1], a[-1])}
        return {(up[-1][1:], "variable", "", a[-1])} if len(up) == 2 and T.kind(up) == SPEC else set()

    def merged(y) -> list:
        """구성원 노드 y 와 그 아래의 대안을 고르는 길마다, 골라진 구성원 노드들."""
        return [[y] + [z for part in picks for z in part]
                for picks in product(*([z for c in T.children(s) for z in merged(c)] for s in T.specs(y)
                                       if not s[-1].startswith("$")))]                 # 뿌리에 달린 변수는 대안이 아니다

    def void(y) -> bool:
        return doc.entities[T.label(y)].stereotype == m.Stereotype.VOID

    def explained(y) -> bool:
        """구성원 노드 y 가 든 구성요소가 늘 빠지는 까닭이 알린 대안들인가."""
        q = component_of(T, y)
        kept = [c for c in merged(q) if y in c and not any(map(void, c))]
        return bool(kept) and all(any(options(z) & told for z in c) for c in kept)

    reasons = {(x["owner"], x["kind"], x["group"], str(x["option"]) if x["kind"] == "variable" else x["option"]): x["reason"] for x in found}
    told = set(reasons)
    alive = set().union(*(options(a) for a in present if len(a) > 1))
    if told & alive:
        return f"적격인 변이에 있는 것을 알렸다: {sorted(told & alive, key=str)[:3]}"
    seen = {T.label(y) for y in present if T.kind(y) == ENT}
    absent = [o for o in told if o[1] != "variable" and o[0] not in seen]
    if absent:
        return f"적격인 변이에 나타나지 않는 정의의 것을 알렸다: {absent[:3]}"
    every = set().union(*(options(a) for a in T.kinds if len(a) > 1))
    points = {x[:3] for x in alive}                          # 선택지 하나라도 적격인 변이에 있는 지점들
    silent = {x for x in every - alive - told if x[:3] in points}
    idle = {x for x in told if x[1] != "aspect" and x[:3] not in points}
    if idle:
        return f"선택지가 하나도 쓰이지 않는 지점의 것을 되풀이해 알렸다: {sorted(idle, key=str)[:3]}"
    if silent:
        return f"선택지 하나가 쓰이는 지점에서 쓰이지 않는 것을 알리지 않았다: {sorted(silent, key=str)[:3]}"
    for a in T.kinds:
        first = next((a[:i] for i in range(2, len(a) + 1) if options(a[:i]) - alive), None)      # 길에서 처음으로 없는 것
        if first and not options(first) & told and not (T.kind(first) == ASP and explained(first[:-1])):
            return f"죽은 선택지 {'/'.join(a)} 로 가는 길에 알린 것이 없다"
    for one in told:
        owner, kind, _, option = one
        why = set()
        if kind == "aspect" and one[:3] not in points:
            for V in good:                                   # 아래에서 고른 구성원이 가렸거나, 다른 구성원의 분해가 쓰였다
                for a in V:
                    if len(a) > 1 and T.kind(a) == ASP and T.label(a[:-1]) == owner and a[-1] != MARK_GONE:
                        below = [doc.entities[T.label(z)].redefines for z in V if T.kind(z) == ENT and len(z) > len(a) - 1
                                 and z[:len(a) - 1] == a[:-1] and not (len(z) == 3 and z[1].startswith("$"))    # 변수의 값 노드는 정의가 아니다
                                 and component_of(T, z) == component_of(T, a[:-1])]
                        why.add("hidden" if any(r == "*" or option in (r or ()) for r in below) else "pushed")
            if not why:
                why = {"removed"}
                if all(explained(y) for y in T.kinds if T.kind(y) == ENT and T.label(y) == owner):
                    return f"늘 빠지는 까닭을 이미 알린 {owner} 의 분해를 되풀이해 알렸다"
        if reasons[one] != sorted(why):
            return f"{one} 의 까닭을 {reasons[one]} 라고 했으나 {sorted(why)} 이다"
    return ""


def check_document(d: dict, functions=None) -> tuple:
    stats: collections.Counter = collections.Counter()
    fails: list = []

    def fail(check: str, msg: str) -> None:
        fails.append((check, msg))

    try:
        doc = load_ses_dict(d)
    except LoadError as e:
        # 판 0.6의 조건(W6', 5-R, W8, redefines 의 가리킴)이 거부하는 문서는 묶음에 일부러 남겨 두었다. 그 밖의 거부는 실패다
        tags = [t for t in REJECTIONS if f"({t})" in str(e)]
        if tags:
            stats["rejected_by_rule"] += 1
            stats["rejected_by_several"] += len(tags) > 1
            for t in tags:
                stats[f"rejected_{t}"] += 1
            return stats, []
        stats["rejected_by_loader"] += 1
        return stats, [("load", str(e).splitlines()[-1].strip())]
    stats["documents"] += 1
    s = F.Semantics(doc, functions)
    listed = list(s.variants())
    wf_flags = [s.well_formed(kappa) for _, kappa in listed]
    stats["variants"] += len(listed)
    stats["wf_variants"] += sum(wf_flags)
    stats["ill_variants"] += len(listed) - sum(wf_flags)
    stats["docs_with_ill"] += any(not ok for ok in wf_flags)
    stats["docs_empty"] += not listed
    states = collections.Counter(c.state for _, kappa in listed for _, c in kappa.walk((s.root,)))
    stats["stuck_components"] += states[F.STUCK]
    stats["gone_components"] += states[F.GONE]
    stats["docs_with_stuck"] += bool(states[F.STUCK])
    stats["docs_with_gone"] += bool(states[F.GONE])
    stats["docs_with_selected"] += has_selected(doc)
    paths = has_path_selected(doc)
    stats["docs_with_path_selected"] += paths
    stats["assignments"] += sum(1 for _ in s.assignments())
    stats["docs_with_redefines"] += any(e.redefines is not None for e in doc.entities.values())

    # (1) 정리 5 --------------------------------------------------------------
    try:
        S, ann = unfold_annotated(doc, functions)
    except AlgebraError as e:
        stats["unfold_raised"] += 1
        fail("unfold", f"unfold_annotated 가 AlgebraError 를 냈다: {e}")
        S = None
    if S is not None:
        T = S.tree
        theirs = sem(S)
        mine = [s.nodes(sigma, kappa) for sigma, kappa in listed]
        stats["tree_nodes"] += len(T.nodes)
        stats["unfolded_variants"] += len(theirs)
        if len(set(mine)) != len(mine):
            fail("T5-injective", f"변이 {len(mine)}개가 노드 집합 {len(set(mine))}개를 낸다")
        if len(set(theirs)) != len(theirs):
            fail("T5-tree", "펼친 나무가 같은 변이를 두 번 낸다")
        not_in_tree = [V for V in mine if not V <= T.nodes]
        if not_in_tree:
            fail("T5-nodes", f"nu 가 T(D) 에 없는 노드를 낸다: {sorted(not_in_tree[0] - T.nodes)}")
        if set(mine) != set(theirs):
            only_mine, only_theirs = set(mine) - set(theirs), set(theirs) - set(mine)
            fail("T5-bijection", f"정의 표 {len(mine)} 펼친 나무 {len(theirs)}. 정의 표에만 {len(only_mine)}, "
                                 f"펼친 나무에만 {len(only_theirs)}. 예: "
                                 f"{sorted(next(iter(only_mine or only_theirs)))}")
        wf_mine = {V for V, ok in zip(mine, wf_flags) if ok}
        wf_theirs = {V for V in theirs if not core_violations(T, ann.void, V)}
        if wf_mine != wf_theirs:
            fail("T5-wellformed", f"핵 적격: 정의 표 {len(wf_mine)} 펼친 나무 {len(wf_theirs)}")
        wf_read = {V for V in theirs if wf_by_theorem5(doc, T, V)}
        if wf_read != wf_theirs:
            fail("T5-wellformed-statement", f"정리의 글로 읽은 것 {len(wf_read)} core_violations {len(wf_theirs)}")

        # (6) 글에서 읽은 정의 9 와 10 ------------------------------------------
        lit = bounded_literal.Literal(doc, functions)
        if dict(T.kinds) != lit.kinds:
            extra = sorted(set(T.kinds) - set(lit.kinds))
            missing = sorted(set(lit.kinds) - set(T.kinds))
            fail("D9-tree", f"unfold 에 정의 9 에 없는 {extra[:4]} 가 있고 {missing[:4]} 가 없다")
        elif any(T.label(u) != lab for u, lab in lit.labels.items()):
            fail("D9-labels", "표지가 다르다")
        literal = lit.variants()
        stats["literal_tree_variants"] += len(literal)
        if set(literal) != set(theirs) or len(literal) != len(theirs):
            a, b = set(literal) - set(theirs), set(theirs) - set(literal)
            fail("D10-psi", f"글의 Psi(D) 는 변이 {len(literal)}개, unfold 는 {len(theirs)}개. "
                            f"예: {sorted(next(iter(a or b)))}")

        # (4) 따름정리 5.1 ----------------------------------------------------
        for (sigma, kappa), V, ok in zip(listed, mine, wf_flags):
            if not V <= T.nodes:
                continue
            sk = skeleton(T, ann.void, V)
            cv = core_violations(T, ann.void, V)
            if (not cv) != ok:
                fail("C51-core_violations", f"sigma {sigma}: core_violations {cv} 인데 well_formed 는 {ok}")
            if kappa.state == F.GONE:
                if sk is not None or [c for c, _, _ in cv] != ["K0"]:
                    fail("C51-root-gone", f"sigma {sigma}: 뿌리가 빠졌는데 뼈대 {sk}, 위반 {cv}")
                continue
            if sk is None:
                fail("C51-root-gone", f"sigma {sigma}: 뼈대가 없는데 뿌리는 {kappa.state}")
                continue
            problems, stuck_at = [], []
            compare_skeleton(T, sk, kappa, (s.root,), problems, stuck_at)
            if problems:
                fail("C51-skeleton", f"sigma {sigma}: " + "; ".join(problems[:3]))
            if sorted((c, p) for c, p, _ in cv) != sorted(("K1", p) for p in stuck_at):
                fail("C51-K1", f"sigma {sigma}: 위반 {cv} 인데 정할 수 없는 자리는 {stuck_at}")

    # (2) 정리 3 --------------------------------------------------------------
    by_sigma: dict = {}
    for (sigma, kappa), ok in zip(listed, wf_flags):
        key = tuple(sorted(sigma.items()))
        total, wf = by_sigma.get(key, (0, 0))
        by_sigma[key] = (total + 1, wf + ok)
    try:
        counted = {tuple(sorted(sigma.items())): (total, wf)
                   for sigma, total, wf in F.Evaluator(doc, functions).per_assignment() if total}
        if counted != by_sigma:
            diff = sorted(k for k in set(counted) | set(by_sigma) if counted.get(k) != by_sigma.get(k))
            fail("T3-per-assignment", f"sigma {dict(diff[0])}: Evaluator {counted.get(diff[0])} "
                                      f"열거 {by_sigma.get(diff[0])}")
        totals = (sum(t for t, _ in by_sigma.values()), sum(w for _, w in by_sigma.values()))
        got = F.count(doc, functions)
        if got != totals:
            fail("T3-count", f"count {got} 열거 {totals}")
    except Exception as e:                                   # noqa: BLE001
        fail("T3-raised", f"{type(e).__name__}: {e}")

    # (7) 정리 6 --------------------------------------------------------------
    try:
        fam = F.analyze(doc, functions)
        some, good, values = seen_in(doc, s, [(sigma, kappa, ok) for (sigma, kappa), ok in zip(listed, wf_flags)])
        stats["events"] += len(some)
        stats["events_not_wf"] += len(some - good)
        if (fam.variants, fam.wellformed) != (len(listed), sum(wf_flags)):
            fail("T6-count", f"analyze {(fam.variants, fam.wellformed)} 열거 {(len(listed), sum(wf_flags))}")
        if fam.live != some or fam.live_wf != good:
            fail("T6-live", f"일어난 일이 다르다. 예: {sorted((fam.live ^ some) | (fam.live_wf ^ good), key=str)[:3]}")
        if fam.values != values:
            fail("T6-values", f"변수 값 {fam.values} 열거 {values}")
        if set(fam.examples) != {e for e in some if e == F.ROOT_GONE or e[0] == "stuck"}:
            fail("T6-examples", f"부적격의 원인 {sorted(fam.examples, key=str)}")
        for tag, pairs, seen in (("모든 변이", fam.open_pairs, listed),
                                 ("적격 변이", fam.open_pairs_wf, [v for v, ok in zip(listed, wf_flags) if ok])):
            want, swaps = open_in(doc, s, seen), swaps_in(doc, s, seen)
            if set(pairs) != want:
                fail("T6-open", f"{tag}: 열린 선택 {sorted(set(pairs) ^ want, key=str)[:3]}")
            if not swaps <= want or (swaps != want and not has_selected(doc)):
                fail("T6-open-swap", f"{tag}: 분해만 다른 변이로 본 것 {sorted(swaps ^ want, key=str)[:3]}")
            wrong = rows_problem(doc, s, F.open_choices(doc, pairs, fam.named), pairs, asked_places(doc), seen)
            if wrong:
                fail("T6-open-rows", f"{tag}: {wrong}")
        if S is not None:                                    # 열거하는 진단. 쌍도 변수 값의 예도 같다
            found = open_pairs(doc, S.tree, sem(S), variable_domains(doc))
            if found != fam.open_pairs:
                fail("T6-open-diagnose", f"열거하는 진단 {found} analyze {fam.open_pairs}")
            # 죽은 선택지(13 문서 6.6절). 열거하는 진단과 정의 표 위의 진단이 같고, 나무에서 뜻대로 본 것과 맞는다
            edited = edit.from_dict(stripped(d))
            told, core = ([x.data for x in analyze(edited, max_variants=n, functions=functions).of("DEAD")] for n in (5000, 0))
            if sorted(told, key=str) != sorted(core, key=str):
                fail("T6-dead-same", f"열거하는 진단 {told} 정의 표 위의 진단 {core}")
            good_sets = [V for V, ok in zip(mine, wf_flags) if ok]
            wrong = dead_problem(doc, S.tree, good_sets, told) if good_sets else "알렸다" if told else ""
            if wrong:
                fail("T6-dead", wrong)
            stats["docs_with_dead"] += bool(told)
            stats["dead_options"] += len(told)
            alone = {y for y, e in doc.entities.items() if len(F.decompositions(e)) == 1}
            stats["dead_alone"] += sum(t["kind"] == "aspect" and t["owner"] in alone for t in told)
            stats["dead_reasons"] += sum(bool(t["reason"]) for t in told)
            stats["dead_two_reasons"] += sum(len(t["reason"]) == 2 for t in told)
            stats["dead_apart"] += len({t["owner"] for t in told for u in told if t["owner"] == u["owner"] and t["reason"] and u["reason"]
                                        and t["reason"] != u["reason"]})
        stats["docs_with_open"] += bool(fam.open_pairs_wf)
        stats["open_pairs"] += len(fam.open_pairs_wf)
    except Exception as e:                                   # noqa: BLE001
        fail("T6-raised", f"{type(e).__name__}: {e}")

    # (3) 고전 절차 -----------------------------------------------------------
    if not paths:
        try:
            plain = load_ses_dict(stripped(d))
            sp = F.Semantics(plain, functions)
            mine_models = collections.Counter((tuple(sorted(sigma.items())), F.live_shape(sp.shape(kappa)))
                                              for sigma, kappa in sp.variants() if sp.well_formed(kappa))
            theirs_models = collections.Counter((tuple(sorted(sigma.items())), classic_shape(n))
                                                for sigma, n in classic.enumerate_classic(plain, functions))
            stats["classic_docs"] += 1
            stats["classic_models"] += sum(mine_models.values())
            if mine_models != theirs_models:
                only = (mine_models - theirs_models) + (theirs_models - mine_models)
                fail("classic", f"WVar 의 모델 {sum(mine_models.values())}개, 고전 절차 "
                                f"{sum(theirs_models.values())}개. 예: {next(iter(only))}")
            # (3b) 고전 절차의 구조에는 고른 분해가 없다. 선택도 견준다: (sigma, 구조, 정의 수준의 선택들)을
            # 고전 절차가 구조를 만들며 적어 둔 선택과 견준다.
            mine_made = collections.Counter(
                (tuple(sorted(sigma.items())), F.live_shape(sp.shape(kappa)),
                 frozenset((k, y, g, c) for _, k, y, g, c in sp.choices(kappa)))
                for sigma, kappa in sp.variants() if sp.well_formed(kappa))
            theirs_made = collections.Counter(
                (tuple(sorted(sigma.items())), classic_shape(n), frozenset(picks))
                for sigma, n, picks in classic_with_picks(plain, functions))
            if mine_made != theirs_made:
                only = (mine_made - theirs_made) + (theirs_made - mine_made)
                fail("classic-choices", f"정의 표와 고전 절차가 한 선택이 다르다. 예: {next(iter(only))}")
        except Exception as e:                               # noqa: BLE001
            fail("classic-raised", f"{type(e).__name__}: {e}")

    # (5) 정리 1 (c), 정리 2 (b) 에서 (e) -------------------------------------
    check_clusters(doc, s, functions, stats, fail)

    stats["failed_documents"] += bool(fails)
    return stats, fails


if __name__ == "__main__":
    for path in sys.argv[1:]:
        with open(path, encoding="utf-8") as f:
            stats, fails = check_document(json.load(f))
        print(path, dict(stats))
        for check, msg in fails:
            print("  실패", check, msg)
