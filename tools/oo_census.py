"""객체지향 읽기의 귀결을 센다 (docs/ses-platform/23_object_oriented_ses.md 의 수가 여기서 나온다).

23 문서는 정해야 할 것 1, 4, 5 에 대한 답을 제안한다. 제안은 아직 뜻이 아니다. ses_core 는 바뀌지 않았다.
이 스크립트는 제안한 규칙을 ses_core 밖에서 계산해 지금의 뜻(theory.md)과 견준다. 계산은 지금의 코드를
다시 쓴다. 정의 3 은 folded.Semantics.outcomes 그대로이고, 넘기는 주인의 목록만 다르다.

견주는 읽기
  지금       theory.md 의 정의 2 에서 4.  folded.Semantics
  읽기 A     제안. 분해를 가진 구성원 가운데 그 아래에 분해를 가진 구성원이 없는 것(끝 주인)만 겨룬다.
             정의 3 은 그 주인들에게 그대로 쓴다.
  읽기 B     견줄 읽기. 병합체의 모든 분해가 한 주인의 것처럼 후보다. 참인 규칙이 없으면 어느 것이든 고르고,
             있으면 규칙이 참인 것들 가운데 홀로 앞선 것이다.
  읽기 G     규칙의 뜻을 바꾼 것. 읽기 A 에 더해, 규칙이 거짓인 분해는 그 주인이 고를 수 없다. 참인 규칙이 없는
             주인은 규칙이 없는 분해 가운데서 고르고, 고를 것이 없으면 그 병합체의 분해를 정하지 못한다.
  읽기 G2    읽기 G 의 견줄 갈래. 낼 분해가 없는 끝 주인은 빼고 나머지가 겨룬다. 모두 낼 것이 없을 때만 정하지
             못한다.
  읽기 C     견줄 읽기. 읽기 B 와 같되, 같은 이름의 분해는 더 구체적인 구성원의 것이 덜 구체적인 것을 덮는다.
  읽기 CF    견줄 읽기. 읽기 C 의 후보에서 규칙은 거르기만 한다. 규칙이 거짓인 분해는 빠지고, 참인 규칙은 다른
             분해를 밀어내지 않으며, 남은 것이 모두 후보다. 남은 것이 없으면 정하지 못한다. 수는 쓰이지 않는다.
  뒤집음     견줄 읽기. 지금의 정의 3 을 그대로 두고 수의 방향만 뒤집는다(큰 수가 앞선다). 결정 1 의 셋째 답이다.
  읽기 L     견줄 읽기. ROADMAP 의 정해야 할 것 1 에 적혀 있던 권고(문헌 도구에 맞춘다)다. 주인이 둘 이상인
             병합체에서는 규칙이 거짓이 아닌 모든 분해가 수로 겨루고 홀로 앞선 것이 그 병합체의 분해다. 없으면
             정하지 못한다. 주인이 하나이면 지금과 같다. 수의 방향은 지금의 것(작은 수가 앞선다)으로 둔다.
  W6'        d 가 b 를 extends 하는 것은 d 가 b 의 specialization 하나의 대안인 것과 같다.
  고정된 선택  W6' 아래에서, 부분으로 직접 놓인 대안은 그 바탕을 놓고 그 대안을 고른 것이다.
  W9         직접 놓인 대안까지의 사슬에서, 선택 규칙은 어느 변수 값에서도 그 사슬과 다른 대안을 내지 않는다.
  W8         있을 수 있는 병합체 안에서 specialization 과 분해의 이름이 서로 다르다.
  결정 4     자리를 가리킨 분해의 결정 (자리, W)는 "그 구성요소의 분해의 이름이 W 에 있다"이다. 분해를 정할 수
             없는 상태는 W 에 "~" 가 있을 때만 남는다. 빠졌거나 분해 주인이 없는 구성요소에는 묻지 않는다.
  표시 노드  펼친 나무의 "~" 를 까닭에 따라 가려졌다(^), 밀렸다(~), 정하지 못했다(?)로 나누어, 제안한 결정이
             배제할 노드의 집합으로 적히는가를 본다.

쓰는 법
  python tools/oo_census.py                      작은 문서들, 문헌 예제, 저장소의 문서. 몇 초
  python tools/oo_census.py --bounded            tests/bounded_docs.py 의 73,693개도. 4 코어에서 몇 분
  python tools/oo_census.py --bounded F1 F9      일부 묶음
  python tools/oo_census.py --bounded --step 23  묶음마다 23번째 문서만
  python tools/oo_census.py --markers            표시 노드의 측정도. 23번째마다의 3,209개. 1분 안쪽
  python tools/oo_census.py --markers 1          표시 노드의 측정을 73,693개 전부에
  python tools/oo_census.py --json 파일          결과를 JSON 으로도 적는다

문서는 고정된 순서로 나오므로 결과는 일꾼의 수와 무관하다. 수는 tests/test_oo_census.py 가 붙든다.
"""

from __future__ import annotations

import argparse
import collections
import copy
import glob
import json
import multiprocessing
import os
import sys
import time
from itertools import combinations, product

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for _p in (ROOT, os.path.join(ROOT, "tests")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from ses_core import LoadError, ext_attr, load_ses, load_ses_dict  # noqa: E402
from ses_core import decisions as dec  # noqa: E402
from ses_core import folded as F  # noqa: E402
from ses_core import model as m  # noqa: E402
from ses_core import unfold as U  # noqa: E402
from ses_core.algebra import AlgebraError  # noqa: E402

TILDE = F.NO_DECOMPOSITION


# ---------------------------------------------------------------------------
# 읽기들
# ---------------------------------------------------------------------------

def frontier(doc: m.SesDocument, mu: F.Member) -> list:
    """끝 주인들. 분해를 가진 구성원 가운데, 구성원 나무에서 그 아래에 분해를 가진 구성원이 없는 것."""
    below = [y for _, sub in mu.picks for y in frontier(doc, sub)]
    if below:
        return below
    return [mu.name] if F.decompositions(doc.entities[mu.name]) else []


def chained(doc: m.SesDocument, mu: F.Member) -> bool:
    """분해 주인 가운데 구성원 나무에서 위아래로 놓인 둘이 있는가. frontier 와 따로 계산한다."""
    def walk(x: F.Member, above: bool) -> bool:
        mine = bool(F.decompositions(doc.entities[x.name]))
        if mine and above:
            return True
        return any(walk(sub, above or mine) for _, sub in x.picks)
    return walk(mu, False)


class Bare(F.Semantics):
    """뜻을 구할 수 있는 문서인가를 다시 보지 않는 Semantics. 병합체만 볼 때 쓴다(큰 문서)."""

    def __init__(self, doc: m.SesDocument, functions=None) -> None:     # noqa: D401
        self.doc, self.functions = doc, functions
        self.root = doc.root.name
        self.names = list(doc.variables)


class ReadingA(F.Semantics):
    """제안: 끝 주인만 겨룬다. 정의 3 은 그대로다."""

    def owners(self, mu: F.Member) -> list:
        return frontier(self.doc, mu)


def guarded(S: F.Semantics, owners: list, sigma: dict, drop_empty: bool = False) -> tuple:
    """읽기 G 의 (Dec, Amb). 주인들은 끝 주인이다.

    낼 수 있는 분해가 없는 주인이 하나라도 있으면 정하지 못한다. drop_empty 이면 견줄 갈래(G2)다. 그런 주인은 빼고
    나머지가 겨루며, 모두 낼 것이 없을 때만 정하지 못한다.
    """
    doc = S.doc
    demands, giving = [], []
    for y in owners:
        fams = F.decompositions(doc.entities[y])
        forced = [x for x in fams if x.rule is not None and F.value(x.rule, sigma, S.functions)]
        free = [[x] for x in fams if x.rule is None]
        if not forced and not free:
            if drop_empty:
                continue
            return [], True                               # 이 주인이 낼 수 있는 분해가 없다
        demands.append([forced] if forced else free)
        giving.append(y)
    if not giving:
        return [], True
    owners = giving
    dec, ambiguous = [], False
    for combo in product(*demands):
        pool = [(y, x) for y, group in zip(owners, combo) for x in group]
        first = [(y, x) for y, x in pool if all(F.above(x.priority, w.priority) for _, w in pool if w is not x)]
        if not first:
            ambiguous = True
        elif first[0] not in dec:
            dec.append(first[0])
    return dec, ambiguous


class ReadingG(F.Semantics):
    """읽기 A 에 더해, 규칙이 거짓인 분해는 고를 수 없다."""

    def owners(self, mu: F.Member) -> list:
        return frontier(self.doc, mu)

    def outcomes(self, owners: list, sigma: dict) -> tuple:
        return guarded(self, owners, sigma)


class ReadingG2(ReadingG):
    """읽기 G 의 견줄 갈래. 낼 것이 없는 끝 주인은 빼고 나머지가 겨룬다."""

    def outcomes(self, owners: list, sigma: dict) -> tuple:
        return guarded(self, owners, sigma, drop_empty=True)


class ReadingB(F.Semantics):
    """견줄 읽기: 병합체의 모든 분해가 후보다."""

    def outcomes(self, owners: list, sigma: dict) -> tuple:
        return pooled(self, owners, sigma)


class ReadingC(F.Semantics):
    """견줄 읽기: 모든 분해가 후보이고, 같은 이름의 분해는 더 구체적인 구성원의 것이 덮는다."""

    def outcomes(self, owners: list, sigma: dict) -> tuple:
        return pooled(self, owners, sigma, effective(self.doc, owners))


class ReadingL(F.Semantics):
    """견줄 읽기: 주인이 둘 이상이면 규칙이 거짓이 아닌 모든 분해가 수로 겨룬다."""

    def outcomes(self, owners: list, sigma: dict) -> tuple:
        return contest(self, owners, sigma)


class ReadingCF(F.Semantics):
    """견줄 읽기: 읽기 C 의 후보에서 규칙은 거르기만 한다."""

    def outcomes(self, owners: list, sigma: dict) -> tuple:
        return filtered(self, owners, sigma)


class ReadingFlip(F.Semantics):
    """견줄 읽기: 지금의 정의 3 을 두고 수의 방향만 뒤집는다."""

    def outcomes(self, owners: list, sigma: dict) -> tuple:
        return reversed_outcomes(self, owners, sigma)


def flipped(p, q) -> bool:
    """우선순위 p 가 q 보다 앞서는가를 큰 수가 앞서는 방향으로 읽은 것. 없는 것은 그대로 가장 뒤다."""
    return p is not None and (q is None or p > q)


def reversed_outcomes(S: F.Semantics, owners: list, sigma: dict) -> tuple:
    """folded.Semantics.outcomes 와 같고 수를 견주는 방향만 다르다. 요구(demands)는 지금의 것이다."""
    dec, ambiguous = [], False
    for combo in product(*(F.Semantics.demands(S, y, sigma) for y in owners)):
        pool = [(y, x) for y, group in zip(owners, combo) for x in group]
        first = [(y, x) for y, x in pool if all(flipped(x.priority, w.priority) for _, w in pool if w is not x)]
        if not first:
            ambiguous = True
        elif first[0] not in dec:
            dec.append(first[0])
    return dec, ambiguous


def filtered(S: F.Semantics, owners: list, sigma: dict) -> tuple:
    """읽기 CF 의 (Dec, Amb). 읽기 C 의 후보 가운데 규칙이 거짓이 아닌 것이 모두 후보다."""
    pool = [(y, x) for y, x in effective(S.doc, owners) if x.rule is None or F.value(x.rule, sigma, S.functions)]
    return pool, not pool


def effective(doc: m.SesDocument, owners: list) -> list:
    """읽기 C 의 후보. 한 병합체의 구성원 y 와 z 에 대해, z 가 y 아래에 있다는 것은 z 가 y 에서 대안으로 닿는다는
    것과 같다 (W1 과 W3)."""
    out = []
    for y in owners:
        hidden = {x.name for z in owners if z != y and z in F.reach(doc, y) for x in F.decompositions(doc.entities[z])}
        out += [(y, x) for x in F.decompositions(doc.entities[y]) if x.name not in hidden]
    return out


def contest(S: F.Semantics, owners: list, sigma: dict) -> tuple:
    if len(owners) < 2:
        return F.Semantics.outcomes(S, owners, sigma)
    pool = [(y, x) for y in owners for x in F.decompositions(S.doc.entities[y])
            if x.rule is None or F.value(x.rule, sigma, S.functions)]
    first = [(y, x) for y, x in pool if all(F.above(x.priority, w.priority) for _, w in pool if w is not x)]
    return first, not first


def pooled(S: F.Semantics, owners: list, sigma: dict, pool: list = None, before=F.above) -> tuple:
    if pool is None:
        pool = [(y, x) for y in owners for x in F.decompositions(S.doc.entities[y])]
    forced = [(y, x) for y, x in pool if x.rule is not None and F.value(x.rule, sigma, S.functions)]
    if not forced:
        return pool, False
    first = [(y, x) for y, x in forced if all(before(x.priority, w.priority) for _, w in forced if w is not x)]
    return first, not first


def signature(dec_amb: tuple) -> tuple:
    decs, amb = dec_amb
    return frozenset((y, x.name) for y, x in decs), bool(amb)


def change(old: tuple, new: tuple) -> str:
    """병합체 하나의 결과가 어떻게 바뀌는가."""
    if old == new:
        return "same"
    if old[1] and not new[1]:
        return "amb_removed"            # 정하지 못함에서 정해짐
    if not old[1] and new[1]:
        return "amb_added"              # 정해짐에서 정하지 못함
    return "dec_changed"                # 다른 분해로


def scoped(doc: m.SesDocument, d: str):
    """d 가 놓인 자리의 병합체가 보는 변수(분해의 규칙과 선택 규칙의 변수)의 값들. 다른 변수는 넣지 않는다."""
    names: list = []
    for y in F.reach(doc, d):
        e = doc.entities[y]
        for x in F.decompositions(e):
            names += F.variables_of(x.rule) if x.rule is not None else []
        for sp in e.specializations.values():
            rule = sp.select
            while rule is not None:
                names += F.variables_of(rule.when)
                rule = rule.otherwise if isinstance(rule.otherwise, m.SelectRule) else None
    names = list(dict.fromkeys(names))
    for values in product(*(F.domain(doc, n) for n in names)):
        yield dict(zip(names, values))


def bodies(doc: m.SesDocument, functions=None):
    """(놓인 정의, 변수 값, 병합체 선택)들. 변수 값은 그 병합체가 보는 변수에 대한 것만이다."""
    S = Bare(doc, functions)
    for d in F.placed_bases(doc):
        for sigma in scoped(doc, d):
            for mu in S.members(d, sigma):
                yield S, d, sigma, mu


# ---------------------------------------------------------------------------
# 문서의 조건: W6', W8, 직접 놓인 대안
# ---------------------------------------------------------------------------

def listed(doc: m.SesDocument) -> dict:
    """대안에서, 그것을 대안으로 적은 (정의, specialization)들로."""
    out: dict = {}
    for name, e in doc.entities.items():
        for sp in e.specializations.values():
            for a in sp.alternatives:
                out.setdefault(a, []).append((name, sp.name))
    return out


def w6_prime(doc: m.SesDocument) -> list:
    """W6' 을 어긴 것들: (종류, 정의). 종류는 open (extends 는 있으나 어느 specialization 의 대안도 아니다),
    shared (둘 이상의 specialization 의 대안이다), chain (대안으로 적은 정의가 extends 가 가리키는 정의가 아니다)."""
    where = listed(doc)
    out = []
    for name, e in doc.entities.items():
        owners = where.get(name, [])
        if e.extends is None and not owners:
            continue
        if not owners:
            out.append(("open", name))
        elif len(owners) > 1:
            out.append(("shared", name))
        elif e.extends != owners[0][0]:
            out.append(("chain", name))
    return out


def direct(doc: m.SesDocument) -> list:
    """부분으로 직접 놓인 파생 정의들: (분해를 가진 정의, 분해, 부분의 정의). 놓일 수 있는 정의의 분해만 본다."""
    out = []
    for name in F.occurring(doc):
        e = doc.entities[name]
        parts = [(a.name, p.def_name) for a in e.aspects.values() for p in a.parts]
        parts += [(x.name, x.part.def_name) for x in e.multi_aspects.values()]
        out += [(name, a, d) for a, d in parts if doc.entities[d].extends is not None]
    return out


def derived_root(doc: m.SesDocument) -> bool:
    """뿌리가 파생 정의인가. 부분으로 적히지 않았어도 그 정의가 그대로 한 구성요소가 된다."""
    return doc.root.extends is not None


def w8(doc: m.SesDocument, functions=None, unrelated_only: bool = False) -> list:
    """W8 을 어긴 것들: (놓인 정의, 병합체의 구성원들, 겹친 이름들).

    unrelated_only 이면 분해의 이름은 서로 위아래가 아닌 구성원끼리만 견준다. 위아래로 놓인 두 구성원의 같은 이름의
    분해는 더 구체적인 것이 덮는 것으로 읽는 경우다. specialization 의 이름은 어느 쪽에서나 모두 달라야 한다.
    """
    out, seen = [], set()
    for _, d, _, mu in bodies(doc, functions):
        names: list = []
        for y in mu.names():
            names += list(doc.entities[y].specializations)
        if not unrelated_only:
            for y in mu.names():
                names += [x.name for x in F.decompositions(doc.entities[y])]
        twice = {n for n in names if names.count(n) > 1}
        if unrelated_only:
            members = mu.names()
            for i, y in enumerate(members):
                for z in members[i + 1:]:
                    if z in F.reach(doc, y) or y in F.reach(doc, z):
                        continue
                    twice |= ({x.name for x in F.decompositions(doc.entities[y])}
                              & {x.name for x in F.decompositions(doc.entities[z])})
            mine = [n for y in members for n in list(doc.entities[y].specializations)]
            for y in members:                          # 분해의 이름이 다른 구성원의 specialization 의 이름과 같아도 안 된다
                twice |= {x.name for x in F.decompositions(doc.entities[y])} & set(mine)
        twice = sorted(twice)
        key = (d, tuple(mu.names()))
        if twice and key not in seen:
            seen.add(key)
            out.append((d, tuple(mu.names()), tuple(twice)))
    return out


# ---------------------------------------------------------------------------
# 고정된 선택 (정해야 할 것 5 의 제안)
# ---------------------------------------------------------------------------

def chain(doc: m.SesDocument, d: str) -> tuple:
    """W6' 아래에서 d 가 뜻하는 것: 맨 위의 바탕과, 거기서 d 까지 고른 (정의, specialization, 대안)들."""
    picks = []
    while doc.entities[d].extends is not None:
        b = doc.entities[d].extends
        s = next(sp.name for sp in doc.entities[b].specializations.values() if d in sp.alternatives)
        picks.append((b, s, d))
        d = b
    return d, tuple(reversed(picks))


def follows(mu: F.Member, picks: tuple) -> bool:
    for _, s, a in picks:
        mu = dict(mu.picks)[s]
        if mu.name != a:
            return False
    return True


class FixedSelection(F.Semantics):
    """부분으로 놓인 정의 d 의 병합체 선택은, d 의 맨 위 바탕의 병합체 선택 가운데 d 까지의 선택을 따르는 것이다.

    선택 규칙은 그대로 본다. 규칙이 고정된 선택과 다른 대안을 내는 변수 값에서는 병합체 선택이 없다.
    뿌리가 파생 정의일 때도 같다. members 가 뿌리에도 쓰이므로 뿌리는 맨 위 바탕을 놓고 뿌리까지를 고른 것이다.
    """

    def free(self, d: str, sigma: dict) -> list:
        ent = self.doc.entities[d]
        options = [[(sp.name, sub) for alt in self.alternatives(sp, sigma) for sub in self.free(alt, sigma)]
                   for sp in ent.specializations.values()]
        return [F.Member(d, tuple(combo)) for combo in product(*options)]

    def members(self, d: str, sigma: dict) -> list:
        top, picks = chain(self.doc, d)
        return [mu for mu in self.free(top, sigma) if follows(mu, picks)]


def cyclic_when_fixed(doc: m.SesDocument) -> bool:
    """고정된 선택의 읽기에서 쓰임 관계에 순환이 있는가. 부분의 정의를 쓰면 그 바탕들도 쓴다."""
    def uses(d: str) -> list:
        e = doc.entities[d]
        out = [a for sp in e.specializations.values() for a in sp.alternatives]
        parts = [p.def_name for a in e.aspects.values() for p in a.parts]
        parts += [x.part.def_name for x in e.multi_aspects.values()]
        for p in parts:
            out.append(p)
            while doc.entities[p].extends is not None:
                p = doc.entities[p].extends
                out.append(p)
        return out
    state: dict = {}

    def visit(d: str) -> bool:
        if state.get(d) == 1:
            return True
        if state.get(d) == 2:
            return False
        state[d] = 1
        if any(visit(x) for x in uses(d)):
            return True
        state[d] = 2
        return False
    top = doc.root.name
    while doc.entities[top].extends is not None:           # 뿌리가 파생 정의이면 그 바탕들도 쓰인다
        top = doc.entities[top].extends
    return visit(top) or visit(doc.root.name)


def w9(doc: m.SesDocument, functions=None) -> list:
    """W9 를 어긴 것들: 직접 놓인 파생 정의 가운데, 선택 규칙이 그 사슬과 다른 대안을 내는 변수 값이 있는 것.

    (분해를 가진 정의, 분해, 부분의 정의, 병합체 선택이 없는 변수 값의 수)를 낸다. 변수 값은 그 바탕의 병합체가
    보는 변수에 대한 것만이다. W6' 을 지키는 문서에만 쓴다. 뿌리가 파생 정의이면 뿌리도 본다(앞의 둘은 None 이다).
    """
    S = FixedSelection(doc, functions)
    out = []
    for owner, x, d in direct(doc) + ([(None, None, doc.root.name)] if derived_root(doc) else []):
        empty = sum(not S.members(d, sigma) for sigma in scoped(doc, chain(doc, d)[0]))
        if empty:
            out.append((owner, x, d, empty))
    return out


# ---------------------------------------------------------------------------
# 결정 4: 자리를 가리킨 분해의 결정
# ---------------------------------------------------------------------------

def obeys_proposed(comp, keep) -> bool:
    """제안한 읽기. comp 는 그 자리의 구성요소 선택이고, 그 자리가 변이에 없으면 None 이다."""
    if comp is None or comp.state in (F.GONE, F.ATOM):
        return True
    if comp.state == F.SPLIT:
        return comp.dec in keep
    return TILDE in keep


def obeys_all_proposed(rest: F.Restriction, doc: m.SesDocument, root: str, sigma: dict, kappa: F.Comp) -> bool:
    """읽기 A 와 함께 쓸 때의 결정의 뜻 (제안). Restriction.obeys 와 다른 곳은 둘이다.

    - 정의를 가리킨 분해의 결정은 끝 주인에게만 묻는다. 가려진 주인은 분해를 낼 수 없으므로 묻지 않는다.
    - 자리를 가리킨 분해의 결정은 그 구성요소에 묻는다 (obeys_proposed).
    """
    if not rest.value_ok(sigma):
        return False
    for pos, c in kappa.walk((root,)):
        for mem in c.member.members():
            if not all(rest.alt_ok(pos, mem.name, s, sub.name) for s, sub in mem.picks):
                return False
        if c.state == F.GONE:
            continue
        if not all(obeys_proposed(c, keep) for keep in rest.give_on.get(pos, ())):
            return False
        for z in frontier(doc, c.member):
            names = {x.name for x in F.decompositions(doc.entities[z])}
            must = any(TILDE not in keep and names & keep for keep in rest.give_at.get(z, ()))
            if must and not (c.state == F.SPLIT and c.owner == z):
                return False
        if c.state == F.SPLIT:
            if not all(c.dec in keep for keep in rest.give_at.get(c.owner, ())):
                return False
            if c.count is not None and not rest.count_ok(pos, c.owner, c.dec, c.count):
                return False
    return True


# ---------------------------------------------------------------------------
# 표시 노드를 까닭에 따라 나눈다
# ---------------------------------------------------------------------------

HIDDEN, LOST, STUCK_MARK = "^", "~", "?"


def tagged(S: F.Semantics, sigma: dict, kappa: F.Comp, hide: bool) -> dict:
    """변이가 고르는 노드에서 꼬리표로. folded.Semantics.nodes 와 같은 노드이되 "~" 를 까닭에 따라 셋으로 나눈다.

    가려졌다(^): hide 이고 그 구성원이 끝 주인이 아니다. 밀렸다(~): 그 구성요소의 분해를 다른 주인이 냈다.
    정하지 못했다(?): 그 구성요소가 stuck 이다. 꼬리표는 분해의 노드와 표시 노드에만 있고
    (자리, 구성원, 종류, 분해의 이름)이다. 종류는 aspect, gone, hidden, lost, stuck 이다.
    """
    doc, out = S.doc, {}
    for name, v in sigma.items():
        out[(S.root, "$" + name)] = None
        out[(S.root, "$" + name, str(v))] = None

    def member(mu: F.Member, at: tuple, c: F.Comp, pos: tuple, ends) -> None:
        out[at] = None
        if F.decompositions(doc.entities[mu.name]):
            if c.state == F.GONE:
                out[at + ("-",)] = (pos, mu.name, "gone", None)
            elif c.state == F.SPLIT and c.owner == mu.name:
                a = at + (c.dec if c.count is None else f"{c.dec}[{c.count}]",)
                out[a] = (pos, mu.name, "aspect", c.dec)
                for part, sub in c.parts:
                    comp(sub, a + (part,), pos + (part,))
            elif hide and mu.name not in ends:
                out[at + (HIDDEN,)] = (pos, mu.name, "hidden", None)
            elif c.state == F.SPLIT:
                out[at + (LOST,)] = (pos, mu.name, "lost", None)
            else:
                out[at + (STUCK_MARK,)] = (pos, mu.name, "stuck", None)
        for s, sub in mu.picks:
            out[at + (s,)] = None
            member(sub, at + (s, sub.name), c, pos, ends)

    def comp(c: F.Comp, at: tuple, pos: tuple) -> None:
        member(c.member, at, c, pos, set(frontier(doc, c.member)) if hide else None)

    comp(kappa, (S.root,), (S.root,))
    return out


def one_marker(tags: dict) -> frozenset:
    """지금의 표시로 되돌린 노드 집합. 가려졌다와 정하지 못했다를 "~" 로 적는다."""
    return frozenset(n[:-1] + (TILDE,) if t is not None and t[2] in ("hidden", "stuck") else n
                     for n, t in tags.items())


def separable(node_sets: list, keep: list) -> bool:
    """지울 변이마다, 남길 변이 어디에도 없는 노드가 있는가. 그래야 배제할 노드의 집합으로 그 결정을 적을 수 있다."""
    kept: set = set()
    for nodes, ok in zip(node_sets, keep):
        if ok:
            kept |= set(nodes)
    return not any((not ok) and set(nodes) <= kept for nodes, ok in zip(node_sets, keep))


def excludes(tag, choice: dict, names: set) -> bool:
    """나눈 표시에서, 결정이 그 노드를 배제하는가. choice 는 {"path", "aspect"} 이거나 {"at", "aspect"} 다.

    자리의 결정(제안한 읽기): 그 자리의 분해 노드 가운데 이름이 W 에 없는 것, 그리고 "~" 가 W 에 없으면 그 자리의 "?".
    정의의 결정(읽기 A 의 조항): 그 정의의 분해 노드 가운데 이름이 W 에 없는 것, 그리고 "~" 가 W 에 없고 그 정의가
    W 의 이름의 분해를 가지면 그 정의의 "~" 와 "?". 가려졌다(^)와 빠졌다(-)는 어느 결정도 배제하지 않는다.
    """
    if tag is None:
        return False
    pos, member, kind, name = tag
    keep = set(choice["aspect"])
    if "path" in choice:
        if pos != tuple(choice["path"]):
            return False
        return (kind == "aspect" and name not in keep) or (kind == "stuck" and TILDE not in keep)
    if member != choice["at"]:
        return False
    return (kind == "aspect" and name not in keep) or (
        kind in ("lost", "stuck") and TILDE not in keep and bool(names & keep))


def marker_split(d: dict, choice: dict, reading_a: bool) -> dict:
    """결정 하나가 배제할 노드의 집합으로 적히는가를 지금의 표시와 나눈 표시에서 본다.

    자리의 결정은 제안한 읽기(obeys_proposed)로, 정의의 결정은 읽기 A 와 함께 쓰는 조항(obeys_all_proposed)으로 읽는다.
    """
    doc = load_ses_dict(d)
    S = ReadingA(doc) if reading_a else F.Semantics(doc)
    vs = list(S.variants())
    tags = [tagged(S, sigma, kappa, reading_a) for sigma, kappa in vs]
    if "path" in choice:
        pos, want = tuple(choice["path"]), frozenset(choice["aspect"])
        keep = [obeys_proposed(dict(k.walk((S.root,))).get(pos), want) for _, k in vs]
        names: set = set()
    else:
        rest = F.Restriction(doc, dec.DecisionSet(choose=(dec.Choice.from_dict(
            {"at": choice["at"], "aspect": list(choice["aspect"])}),)))
        keep = [obeys_all_proposed(rest, doc, S.root, s, k) for s, k in vs]
        names = {x.name for x in F.decompositions(doc.entities[choice["at"]])}
    avoid = [not any(excludes(t, choice, names) for t in tg.values()) for tg in tags]
    return {"variants": len(vs), "kept": sum(keep),
            "one_marker": separable([one_marker(t) for t in tags], keep),
            "split_markers": separable([frozenset(t) for t in tags], keep),
            "exact": avoid == keep}


def wants(names: list):
    """names 로 만든 비지 않은 집합 전부. 저마다 그대로 한 번, "분해를 내지 않는다"를 더해 한 번 낸다."""
    for r in range(1, len(names) + 1):
        for keep in combinations(names, r):
            yield frozenset(keep)
            yield frozenset(keep) | {TILDE}


def marker_census(d: dict, limit: int = 6) -> collections.Counter:
    """표시 노드에 걸린 두 가지를 작은 문서 하나에서 센다 (23 문서의 4.3절과 5.1절).

    나무. 읽기마다 변이가 고르는 노드가 지금의 펼친 나무(theory.md 의 정의 9) 안에 있는가. 읽기 G 에서는 주인이
    하나뿐이고 그 분해가 모두 규칙을 가진 병합체가 정하지 못할 수 있는데, 정의 9 는 그런 주인에게 표시 노드를
    두지 않는다.

    결정. 분해의 결정 하나가 배제할 노드의 집합으로 적히는가를 지금의 표시와 나눈 표시에서 본다. 지금의 뜻의
    변이와 읽기 A 의 변이에서 따로 본다. 자리의 결정은 제안한 읽기(obeys_proposed)로 읽는다. 정의의 결정은
    지금의 뜻의 변이에서는 지금의 조항(Restriction.obeys)으로, 읽기 A 의 변이에서는 읽기 A 와 함께 쓰는 조항
    (obeys_all_proposed)으로 읽는다. 남길 것 W 는 그 자리에 올 수 있는 구성원들의(정의의 결정에서는 그 정의의)
    분해 이름으로 만든 비지 않은 집합 전부이고, "분해를 내지 않는다"를 더한 것(_tilde)을 따로 센다. 지금의 도구가
    그 W 를 받는가는 보지 않는다. 이름이 limit 개보다 많은 곳은 건너뛴다.

    열쇠마다 셋을 센다. _one_marker_fails 는 지금의 표시에서, _split_fails 는 나눈 표시에서 배제할 노드의 집합으로
    적히지 않는 결정의 수다. _not_exact 는 excludes 가 고른 노드를 피하는 변이가 결정을 따르는 변이와 다른 결정의 수다.
    """
    st: collections.Counter = collections.Counter(mk_documents=1)
    doc = load_ses_dict(d)
    tree = set(U.unfold(doc).tree.kinds)
    for label, S in (("now", F.Semantics(doc)), ("a", ReadingA(doc)), ("g", ReadingG(doc))):
        vs = list(S.variants())
        st[f"mk_{label}_variants"] += len(vs)
        outside = 0
        for sigma, kappa in vs:
            extra = S.nodes(sigma, kappa) - tree
            if not extra:
                continue
            outside += 1
            st[f"mk_{label}_outside_other_than_marker"] += any(n[-1] != TILDE for n in extra)
            st[f"mk_{label}_outside_no_single_owner_stuck"] += not any(
                c.state == F.STUCK and len(F.Semantics.owners(S, c.member)) == 1 for _, c in kappa.walk((S.root,)))
        st[f"mk_{label}_outside_tree"] += outside
        st[f"mk_{label}_docs_outside_tree"] += outside > 0
        if label == "g":
            continue
        hide = label == "a"
        tags = [tagged(S, sigma, kappa, hide) for sigma, kappa in vs]
        split, single = [frozenset(t) for t in tags], [one_marker(t) for t in tags]
        comps = [dict(kappa.walk((S.root,))) for _, kappa in vs]

        def tally(key: str, choice: dict, names: set, keep: list) -> None:
            st[key] += 1
            st[key + "_one_marker_fails"] += not separable(single, keep)
            st[key + "_split_fails"] += not separable(split, keep)
            st[key + "_not_exact"] += keep != [not any(excludes(t, choice, names) for t in tg.values())
                                               for tg in tags]

        for pos in sorted({p for c in comps for p in c}):
            names = sorted({x.name for y in F.possible_members(doc, pos) for x in F.decompositions(doc.entities[y])})
            if not names or len(names) > limit:
                continue
            at = [c.get(pos) for c in comps]
            for want in wants(names):
                tally(f"mk_{label}_place" + ("_tilde" if TILDE in want else ""), {"path": pos, "aspect": want},
                      set(), [obeys_proposed(c, want) for c in at])
        owners = sorted({y for c in comps for cc in c.values() for y in cc.member.names()
                         if F.decompositions(doc.entities[y])})
        for y in owners:
            names = sorted(x.name for x in F.decompositions(doc.entities[y]))
            if len(names) > limit:
                continue
            rest = F.Restriction(doc, dec.DecisionSet(choose=(dec.Choice(at=y, aspect=(names[0],)),)))
            for want in wants(names):
                rest.give_at = {y: [want]}
                keep = [obeys_all_proposed(rest, doc, S.root, s, k) if hide else rest.obeys(S.root, s, k)
                        for s, k in vs]
                tally(f"mk_{label}_def" + ("_tilde" if TILDE in want else ""), {"at": y, "aspect": want},
                      set(names), keep)
    return st


def place_key(comp) -> tuple:
    return None if comp is None else (tuple(comp.member.names()), comp.state, comp.owner, comp.dec)


def by_place(S: F.Semantics, variants: list, pos: tuple) -> dict:
    """그 자리의 구성요소가 같은 변이끼리 묶는다: 열쇠에서 (수, 대표 변이)로."""
    groups: dict = {}
    for sigma, kappa in variants:
        comp = dict(kappa.walk((S.root,))).get(pos)
        k = place_key(comp)
        n, rep = groups.get(k, (0, (sigma, kappa, comp)))
        groups[k] = (n + 1, rep)
    return groups


def candidates(doc: m.SesDocument, pos: tuple) -> tuple:
    """그 자리에 놓일 수 있는 구성원들의 분해의 이름들과, 지금의 도구가 "~" 를 받는가."""
    names = sorted({x.name for y in F.possible_members(doc, pos) for x in F.decompositions(doc.entities[y])})
    if not names:
        return [], False
    try:
        F.Restriction(doc, dec.DecisionSet(choose=(dec.Choice(path=pos, aspect=(TILDE,)),)))
        tilde = True
    except AlgebraError:
        tilde = False
    return names, tilde


def decision4(doc: m.SesDocument, S: F.Semantics, variants: list, variants_a: list, limit: int = 6) -> tuple:
    """자리마다, 지금의 도구가 받는 남길 것 W 마다 지금의 읽기와 제안한 읽기가 남기는 변이를 견준다.

    (통계, 줄들)을 낸다. 줄은 (자리, W, 지금 남는 수, 제안에서 남는 수, 읽기 A 와 함께일 때 남는 수)다.
    """
    stats: collections.Counter = collections.Counter()
    rows = []
    places = sorted({pos for _, kappa in variants for pos, _ in kappa.walk((S.root,))})
    for pos in places:
        names, tilde = candidates(doc, pos)
        if not names:
            continue
        options = names + ([TILDE] if tilde else [])
        if len(options) > limit:
            stats["d4_places_skipped"] += 1
            continue
        stats["d4_places"] += 1
        rest = F.Restriction(doc, dec.DecisionSet(choose=(dec.Choice(path=pos, aspect=(names[0],)),)))
        groups, groups_a = by_place(S, variants, pos), by_place(S, variants_a, pos)
        kept_now: dict = {}
        kept_new: dict = {}
        for r in range(1, len(options) + 1):
            for keep in combinations(options, r):
                want = frozenset(keep)
                rest.give_on = {pos: [want]}
                now = frozenset(k for k, (_, (sigma, kappa, _)) in groups.items() if rest.obeys(S.root, sigma, kappa))
                new = frozenset(k for k, (_, (_, _, comp)) in groups.items() if obeys_proposed(comp, want))
                kept_now[want], kept_new[want] = now, new
                n_now = sum(groups[k][0] for k in now)
                n_new = sum(groups[k][0] for k in new)
                n_a = sum(n for n, (_, _, comp) in groups_a.values() if obeys_proposed(comp, want))
                rows.append((pos, keep, n_now, n_new, n_a))
                stats["d4_decisions"] += 1
                stats["d4_same" if now == new else "d4_more" if now < new else "d4_fewer" if new < now
                      else "d4_incomparable"] += 1
                stats["d4_with_a_differs"] += n_a != n_now
        for want in kept_now:                                   # 남길 것을 하나 늘렸을 때
            for extra in options:
                if extra in want:
                    continue
                more = want | {extra}
                stats["d4_pairs"] += 1
                stats["d4_now_shrinks"] += not kept_now[want] <= kept_now[more]
                stats["d4_new_shrinks"] += not kept_new[want] <= kept_new[more]
    return stats, rows


# ---------------------------------------------------------------------------
# 문서 하나
# ---------------------------------------------------------------------------

def counts(S: F.Semantics) -> tuple:
    """(변이의 수, 핵 적격인 변이의 수, 변이들)."""
    vs = list(S.variants())
    return len(vs), sum(S.well_formed(k) for _, k in vs), vs


def examine_bodies(doc: m.SesDocument, functions=None) -> collections.Counter:
    """병합체마다 읽기 A 와 B 가 지금과 어떻게 다른가. 변이를 열거하지 않는다."""
    st: collections.Counter = collections.Counter()
    for S, _, sigma, mu in bodies(doc, functions):
        if S.removed(mu):
            continue
        owners = S.owners(mu)
        if not owners:
            continue
        st["bodies"] += 1
        st["bodies_two_owners"] += len(owners) >= 2
        chain_ = chained(doc, mu)
        st["bodies_chained"] += chain_
        front = frontier(doc, mu)
        if (front == owners) == chain_:
            st["property_ga_iff_fails"] += 1              # 끝 주인이 주인 전부인 것은 위아래로 놓인 주인이 없는 것과 같다
        raw_now, raw_a = S.outcomes(owners, sigma), S.outcomes(front, sigma)
        now, a = signature(raw_now), signature(raw_a)
        for key, raw in (("now", raw_now), ("a", raw_a)):  # 규칙이 거짓인 분해가 실제로 그 병합체의 분해가 될 수 있다
            st[f"bodies_false_rule_in_dec_{key}"] += any(
                x.rule is not None and not F.value(x.rule, sigma, functions) for _, x in raw[0])
        b = signature(pooled(S, owners, sigma))
        c = signature(pooled(S, owners, sigma, effective(doc, owners)))
        lit = signature(contest(S, owners, sigma))
        st["a_" + change(now, a)] += 1
        st["b_" + change(now, b)] += 1
        st["c_" + change(now, c)] += 1
        st["l_" + change(now, lit)] += 1
        st["c_differs_from_b"] += b != c
        g = signature(guarded(S, front, sigma))
        st["g_" + change(a, g)] += 1                       # 읽기 A 에 견준 것
        g2 = signature(guarded(S, front, sigma, drop_empty=True))
        st["g2_" + change(a, g2)] += 1                     # 견줄 갈래: 낼 것이 없는 끝 주인은 뺀다
        st["g_differs_from_g2"] += g != g2
        cf = signature(filtered(S, owners, sigma))
        flip = signature(reversed_outcomes(S, owners, sigma))
        st["cf_" + change(now, cf)] += 1
        st["flip_" + change(now, flip)] += 1
        st["cf_differs_from_c"] += cf != c
        # 읽기 CF 에서 끝 주인의 분해가 후보에서 빠지는 것은 자기 규칙이 거짓일 때뿐이다. 반례를 센다
        st["cf_end_owner_not_candidate"] += any(
            (y, x.name) not in cf[0] for y in front for x in F.decompositions(doc.entities[y])
            if x.rule is None or F.value(x.rule, sigma, functions))
        # 수의 방향이 읽기 A 와 읽기 C 에서 하는 일
        st["a_flip_differs_from_a"] += signature(reversed_outcomes(S, front, sigma)) != a
        st["c_flip_differs_from_c"] += signature(pooled(S, owners, sigma, effective(doc, owners), flipped)) != c
        if chain_:                                         # 가장 구체적인 주인들의 분해가 하나도 될 수 없는 병합체
            for key, sig in (("now", now), ("b", b), ("c", c), ("l", lit), ("cf", cf), ("flip", flip)):
                st[key + "_base_only"] += bool(sig[0]) and not any(y in front for y, _ in sig[0])
        st["a_stuck_only_now"] += bool(now[1] and not now[0] and not a[1])   # 지금은 정해지는 조합이 하나도 없던 것
        if len(front) >= 2:                                # 서로 위아래가 아닌 주인들이 겨룬다
            st["bodies_frontier_two"] += 1
            st["a_frontier_two_amb" if a[1] else "a_frontier_two_decided"] += 1
        quiet = [y for y in owners if not any(x.rule is not None and F.value(x.rule, sigma, functions)
                                              for x in F.decompositions(doc.entities[y]))]
        ruled = [y for y in quiet if any(x.rule is not None for x in F.decompositions(doc.entities[y]))]
        st["bodies_false_rule_choosable"] += bool(ruled)   # 규칙이 거짓인 분해를 어느 주인이 요구로 낼 수 있다 (정의 3)
        st["bodies_false_rule_choosable_end_owner"] += any(y in front for y in ruled)
        st["bodies_only_false_rules"] += any(
            all(x.rule is not None for x in F.decompositions(doc.entities[y])) for y in ruled)
        if change(now, a) == "amb_added":
            st["a_amb_added_unrelated" if len(front) >= 2 else "a_amb_added_one_owner"] += 1
        if not chain_ and now != a:
            st["property_ga_counterexamples"] += 1
        st["b_amb_without_true_rule"] += bool(
            b[1] and not any(x.rule is not None and F.value(x.rule, sigma, functions)
                             for y in owners for x in F.decompositions(doc.entities[y])))
    return st


def order_mismatches(doc: m.SesDocument, functions=None) -> int:
    """구성원 나무에서 바로 위의 구성원이 extends 가 가리키는 정의가 아닌 (병합체, 구성원)의 수 (성질 나)."""
    bad = 0

    def walk(x: F.Member) -> int:
        n = 0
        for _, sub in x.picks:
            n += doc.entities[sub.name].extends != x.name
            n += walk(sub)
        return n

    for _, _, _, mu in bodies(doc, functions):
        bad += walk(mu)
    return bad


class FixedA(FixedSelection, ReadingA):
    """고정된 선택과 읽기 A 를 함께."""


def placed_directly(d: dict):
    """뿌리가 X 인 작은 문서에서 두 문서를 만든다. 뿌리 Top 이 X 를 부분으로 가진 것과, 같은 이름의 자리에
    X 의 대안(또는 대안의 대안)을 직접 놓은 것들. (바탕을 놓은 문서, [(직접 놓은 문서, 그 선택의 결정들)])을 낸다.
    제약이 있는 문서와 뿌리가 X 가 아닌 문서는 None 이다."""
    if d.get("name") != "X" or d.get("constraints") or "Top" in d["entities"]:
        return None
    ents = copy.deepcopy(d["entities"])
    ents["X"].pop("root", None)

    def wrapped(part) -> dict:
        out = {k: v for k, v in d.items() if k != "entities"}
        out["name"] = "Top"
        out["entities"] = dict(copy.deepcopy(ents), Top={"root": True, "aspects": {"top": {"parts": [part]}}})
        return out

    cases = []

    def below(owner: str, picks: list) -> None:
        for s, sp in (ents[owner].get("specializations") or {}).items():
            for a in sp["alternatives"]:
                if ents[a].get("stereotype") == "void":
                    continue                                   # W2: 없음 대안은 부분이 아니다
                mine = picks + [{"path": ["Top", "X"], "specialization": s, "alternative": a}]
                cases.append((wrapped({"def": a, "alias": "X"}), mine))
                below(a, mine)

    below("X", [])
    return wrapped("X"), cases


def property_da(d: dict) -> collections.Counter:
    """성질 (다). 직접 놓인 대안의 변이는, 바탕을 놓고 그 선택의 결정을 건 변이와 같은가. 지금의 정의 3 과 읽기 A 에서."""
    st: collections.Counter = collections.Counter()
    made = placed_directly(d)
    if made is None:
        return st
    based, cases = made
    try:
        base_doc = load_ses_dict(based)
    except LoadError:
        return st
    if w6_prime(base_doc):
        return st
    if w8(base_doc, unrelated_only=True):
        key = "da_w8_violated"                 # 조건 W8 을 어겼다
    elif w8(base_doc):
        key = "da_w8_stacked"                  # 위아래로 놓인 구성원이 같은 이름의 분해를 가졌을 뿐이다. W8 은 지킨다
    else:
        key = "da"
    for fixed, picks in cases:
        try:
            fixed_doc = load_ses_dict(fixed)
        except LoadError:
            st["da_refused_by_loader"] += 1
            continue
        if cyclic_when_fixed(fixed_doc):
            st["da_cyclic"] += 1
            continue
        rest = F.Restriction(base_doc, dec.DecisionSet(choose=tuple(dec.Choice.from_dict(c) for c in picks)))
        ok = True
        for plain, fixed_cls in ((F.Semantics, FixedSelection), (ReadingA, FixedA)):
            S = plain(base_doc)
            right = {(tuple(sorted(sigma.items())), k) for sigma, k in S.variants() if rest.obeys(S.root, sigma, k)}
            left = {(tuple(sorted(sigma.items())), k) for sigma, k in fixed_cls(fixed_doc).variants()}
            ok = ok and left == right
        st[key + "_checked"] += 1
        st[key + "_fails"] += not ok
        placed = picks[-1]["alternative"]                  # 고정된 선택이 선택 규칙과 어긋나는 변수 값이 있는가
        fixed_sem = FixedSelection(fixed_doc)
        st["da_rule_contradicts"] += any(not fixed_sem.members(placed, dict(sigma))
                                         for sigma in scoped(fixed_doc, chain(fixed_doc, placed)[0]))
    return st


def examine(d: dict, with_decisions: bool = True) -> collections.Counter:
    """작은 문서 하나의 통계. 변이를 열거한다."""
    st: collections.Counter = collections.Counter(documents=1)
    try:
        doc = load_ses_dict(d)
    except LoadError:
        st["load_errors"] += 1
        return st
    st.update(examine_bodies(doc))
    for k in ("a", "b", "c", "l", "g", "cf", "flip"):
        changed = st[f"{k}_amb_removed"] + st[f"{k}_amb_added"] + st[f"{k}_dec_changed"]
        st[f"docs_{k}_changed"] += changed > 0
    st["docs_a_amb_added"] += st["a_amb_added"] > 0
    bad6 = w6_prime(doc)
    st["docs_w6"] += bool(bad6)
    for kind in {k for k, _ in bad6}:
        st[f"docs_w6_{kind}"] += 1
    st["docs_w8"] += bool(w8(doc))
    st["docs_w8_unrelated"] += bool(w8(doc, unrelated_only=True))
    mism = order_mismatches(doc)
    st["na_mismatches_w6_holds" if not bad6 else "na_mismatches_w6_violated"] += mism
    st.update(property_da(d))
    placed = direct(doc)
    st["docs_direct"] += bool(placed)
    st["docs_root_extends"] += derived_root(doc)
    now = F.Semantics(doc)
    n_now, wf_now, vs_now = counts(now)
    n_a, wf_a, vs_a = counts(ReadingA(doc))
    n_b, wf_b, _ = counts(ReadingB(doc))
    n_c, wf_c, _ = counts(ReadingC(doc))
    n_l, wf_l, _ = counts(ReadingL(doc))
    n_g, wf_g, _ = counts(ReadingG(doc))
    st.update(variants_g=n_g, wf_g=wf_g)
    st["docs_ill_g"] += n_g != wf_g
    n_cf, wf_cf, _ = counts(ReadingCF(doc))
    n_fl, wf_fl, _ = counts(ReadingFlip(doc))
    st.update(variants_cf=n_cf, wf_cf=wf_cf, variants_flip=n_fl, wf_flip=wf_fl)
    st["docs_ill_cf"] += n_cf != wf_cf
    st["docs_ill_flip"] += n_fl != wf_fl
    st["docs_counts_flip_differ"] += (n_now, wf_now) != (n_fl, wf_fl)
    st.update(variants_now=n_now, wf_now=wf_now, variants_a=n_a, wf_a=wf_a, variants_b=n_b, wf_b=wf_b,
              variants_c=n_c, wf_c=wf_c, variants_l=n_l, wf_l=wf_l)
    st["docs_ill_c"] += n_c != wf_c
    st["docs_ill_l"] += n_l != wf_l
    st["docs_counts_a_differ"] += (n_now, wf_now) != (n_a, wf_a)
    st["docs_counts_b_differ"] += (n_now, wf_now) != (n_b, wf_b)
    st["docs_ill_now"] += n_now != wf_now
    st["docs_ill_a"] += n_a != wf_a
    st["docs_ill_b"] += n_b != wf_b
    ruled = any(x.rule is not None for e in doc.entities.values() for x in F.decompositions(e))
    st["docs_b_fewer_wf_than_a_no_rules"] += (not ruled) and wf_b < wf_a
    if placed and not bad6:
        if cyclic_when_fixed(doc):
            st["docs_fixed_cyclic"] += 1
        else:
            n_f, wf_f, _ = counts(FixedSelection(doc))
            st["docs_fixed"] += 1
            st["docs_fixed_differs"] += (n_f, wf_f) != (n_now, wf_now)
    if with_decisions:
        d4, _ = decision4(doc, now, vs_now, vs_a)
        st.update(d4)
        st["docs_d4_differs"] += d4["d4_more"] + d4["d4_fewer"] + d4["d4_incomparable"] > 0
        st["docs_d4_now_shrinks"] += d4["d4_now_shrinks"] > 0
    return st


# ---------------------------------------------------------------------------
# 작은 문서들 (23 문서의 표에 나오는 것)
# ---------------------------------------------------------------------------

def _doc(root: str, ents: dict, variables: dict = None, port_types: dict = None) -> dict:
    d: dict = {"ses": "1.0", "name": root, "version": "0.1.0"}
    if variables:
        d["variables"] = variables
    if port_types:
        d["port_types"] = port_types
    d["entities"] = ents
    return d


def _two_owners(pa, pb, name: str = "b") -> dict:
    """바탕 R 이 필수 출력 포트 out 과 aspect a 를, 대안 E 가 필수 출력 포트 ack 와 aspect b 를 가진다.
    name 을 주면 대안의 aspect 의 이름이 그것이다."""
    def numbered(body: dict, p) -> dict:
        return dict(body, priority=p) if p is not None else body
    return _doc("R", {
        "R": {"root": True, "ports": {"out": {"type": "T", "direction": "out", "required": True}},
              "aspects": {"a": numbered({"parts": ["P"], "couplings": [{"from": "P.o", "to": "out"}]}, pa)},
              "specializations": {"s": {"alternatives": ["D", "E"]}}},
        "D": {"extends": "R"},
        "E": {"extends": "R", "ports": {"ack": {"type": "T", "direction": "out", "required": True}},
              "aspects": {name: numbered({"parts": ["Q"], "couplings": [{"from": "Q.o", "to": "out"},
                                                                        {"from": "Q.k", "to": "ack"}]}, pb)}},
        "P": {"ports": {"o": {"type": "T", "direction": "out"}}},
        "Q": {"ports": {"o": {"type": "T", "direction": "out"}, "k": {"type": "T", "direction": "out"}}},
    }, port_types={"T": {"fields": {"x": "int"}}})


def _unrelated(px) -> dict:
    """X 의 두 specialization 의 대안 A 와 C 가 저마다 aspect 를 가진다. 바탕 X 의 aspect 의 수는 px 다."""
    ax: dict = {"parts": ["P"]}
    if px is not None:
        ax["priority"] = px
    return _doc("X", {
        "X": {"root": True, "aspects": {"ax": ax},
              "specializations": {"s": {"alternatives": ["A", "A0"]}, "t": {"alternatives": ["C", "C0"]}}},
        "A": {"extends": "X", "aspects": {"da": {"parts": ["Q"], "priority": 2}}},
        "C": {"extends": "X", "aspects": {"dc": {"parts": ["Q2"], "priority": 2}}},
        "A0": {"extends": "X"}, "C0": {"extends": "X"}, "P": {}, "Q": {}, "Q2": {},
    })


_SECTION_2_4 = {
    "R": {"root": True, "aspects": {"a": {"parts": ["P"], "priority": 5}},
          "specializations": {"s": {"alternatives": ["D", "E"]}}},
    "D": {"extends": "R"},
    "E": {"extends": "R", "aspects": {"b": {"parts": ["Q"], "priority": 5}, "c": {"parts": ["Q"], "priority": 9}}},
    "P": {}, "Q": {},
}


def _twice() -> dict:
    """2.4절의 문서의 R 을 뿌리 Top 의 두 자리 r1, r2 에 놓는다."""
    ents = {"Top": {"root": True, "aspects": {"top": {"parts": [{"def": "R", "alias": "r1"},
                                                                 {"def": "R", "alias": "r2"}]}}}}
    for name, body in _SECTION_2_4.items():
        ents[name] = {k: v for k, v in body.items() if k != "root"}
    return ents


def _placed(part) -> dict:
    """Base 가 specialization kind 와 mode, aspect inner, 속성 x 와 y 를 가진다. Root 의 부분은 part 다."""
    return _doc("Root", {
        "Root": {"root": True, "aspects": {"top": {"parts": [part]}}},
        "Base": {"attributes": {"x": {"type": "int", "default": 0}, "y": {"type": "int", "default": 7}},
                 "aspects": {"inner": {"parts": ["P"]}},
                 "specializations": {"kind": {"alternatives": ["Derived", "Other"]},
                                     "mode": {"alternatives": ["M1", "M2"]}}},
        "Derived": {"extends": "Base", "attributes": {"x": {"type": "int", "default": 1}}},
        "Other": {"extends": "Base"}, "M1": {"extends": "Base"}, "M2": {"extends": "Base"}, "P": {},
    })


def _same_place(part) -> dict:
    """뿌리 Top 의 두 분해 a1 과 a2 가 같은 이름 x 의 부분을 가진다. a1 의 것은 part 이고 a2 의 것은 Base 다."""
    return _doc("Top", {
        "Base": {"aspects": {"inner": {"parts": ["P"]}},
                 "specializations": {"kind": {"alternatives": ["Derived", "Other"]}}},
        "Derived": {"extends": "Base"}, "Other": {"extends": "Base"}, "P": {},
        "Top": {"root": True, "aspects": {"a1": {"parts": [part]}, "a2": {"parts": [{"def": "Base", "alias": "x"}]}}},
    })


WITNESSES = {
    # 정해야 할 것 1
    "D1-1": _doc("R", _SECTION_2_4),
    "D1-2": _two_owners(1, 2),
    "D1-2 수를 바꿈": _two_owners(2, 1),
    "D1-2 수 없음": _two_owners(None, None),
    "D1-6": _two_owners(None, None, "a"),               # 대안의 aspect 가 바탕의 것과 이름이 같다
    "D1-3": _unrelated(1),
    "D1-3 바탕의 수 없음": _unrelated(None),
    "D1-4": _doc("R", {
        "R": {"root": True, "aspects": {"a": {"parts": ["P"]}},
              "specializations": {"s": {"alternatives": ["D", "E"]}}},
        "D": {"extends": "R"},
        "E": {"extends": "R", "aspects": {"b": {"parts": ["Q"], "rule": {"var": "v", "eq": 1}}}},
        "P": {}, "Q": {},
    }, variables={"v": {"type": "int", "range": [1, 2]}}),
    # 가려진 바탕이 끝 주인의 참인 규칙 둘 사이를 가르던 경우
    "D1-5": _doc("R", {
        "R": {"root": True, "aspects": {"a": {"parts": ["P"], "priority": 1}},
              "specializations": {"s": {"alternatives": ["D", "E"]}}},
        "D": {"extends": "R"},
        "E": {"extends": "R", "aspects": {"b": {"parts": ["Q"], "priority": 2, "rule": {"var": "v", "eq": 1}},
                                          "c": {"parts": ["Q"], "priority": 2, "rule": {"var": "v", "eq": 1}}}},
        "P": {}, "Q": {},
    }, variables={"v": {"type": "int", "range": [1, 2]}}),
    # 무관한 두 끝 주인 가운데 하나가 낼 분해가 없는 변수 값이 있다 (읽기 G 와 그 견줄 갈래 G2 가 갈린다)
    "D1-7": _doc("X", {
        "X": {"root": True,
              "specializations": {"s": {"alternatives": ["A", "A0"]}, "t": {"alternatives": ["C", "C0"]}}},
        "A": {"extends": "X", "aspects": {"da": {"parts": ["Q"], "priority": 1, "rule": {"var": "v", "eq": 1}}}},
        "C": {"extends": "X", "aspects": {"dc": {"parts": ["Q2"], "priority": 2}}},
        "A0": {"extends": "X"}, "C0": {"extends": "X"}, "Q": {}, "Q2": {},
    }, variables={"v": {"type": "int", "range": [1, 2]}}),
    # 바탕의 규칙 둘이 변수 값을 빠짐없이 덮고 대안의 분해에는 규칙이 없다. 규칙의 뜻을 그대로 두고 모든 구성원의
    # 분해를 한데 모아 읽으면(읽기 C) 대안의 분해는 어느 변수 값에서도 쓰이지 않는다
    "D1-8": _doc("R", {
        "R": {"root": True, "aspects": {"a": {"parts": ["P"], "rule": {"var": "v", "eq": 1}},
                                        "a2": {"parts": ["P"], "rule": {"var": "v", "eq": 2}}},
              "specializations": {"s": {"alternatives": ["D", "E"]}}},
        "D": {"extends": "R"},
        "E": {"extends": "R", "aspects": {"b": {"parts": ["Q"]}}},
        "P": {}, "Q": {},
    }, variables={"v": {"type": "int", "range": [1, 2]}}),
    # 정해야 할 것 4
    "D4-2": _doc("Top", _twice()),
    # 자리의 결정이 지금의 표시 노드로는 배제할 노드의 집합으로 적히지 않는다. eq 와 mid 가 비긴다
    "D4-3": _doc("X", {
        "X": {"root": True, "aspects": {"hi": {"parts": ["P"], "priority": 1}, "eq": {"parts": ["P"], "priority": 3},
                                        "lo": {"parts": ["P"], "priority": 5}},
              "specializations": {"s": {"alternatives": ["Y", "Y0"]}}},
        "Y": {"extends": "X", "aspects": {"mid": {"parts": ["P"], "priority": 3}}},
        "Y0": {"extends": "X"}, "P": {},
    }),
    # 읽기 A 에서 정의의 결정이 지금의 표시 노드로는 적히지 않는다. 가려진 Y 와 밀린 Y 가 같은 "~" 를 고른다
    "D4-4": _doc("X", {
        "X": {"root": True,
              "specializations": {"s": {"alternatives": ["Y", "Y0"]}, "t": {"alternatives": ["C", "C0"]}}},
        "Y": {"extends": "X", "aspects": {"ya": {"parts": ["P"], "priority": 2}},
              "specializations": {"u": {"alternatives": ["Z", "Z0"]}}},
        "Z": {"extends": "Y", "aspects": {"za": {"parts": ["P"], "priority": 3}}},
        "Z0": {"extends": "Y"}, "Y0": {"extends": "X"},
        "C": {"extends": "X", "aspects": {"dc": {"parts": ["P"], "priority": 1}}},
        "C0": {"extends": "X"}, "P": {},
    }),
    # 정해야 할 것 5
    "D5-1": _placed("Derived"),
    "D5-1 바탕을 놓음": _placed({"def": "Base", "alias": "Derived"}),
    "D5-2": _doc("Root", {
        "Root": {"root": True, "aspects": {"top": {"parts": ["Base"]}}},
        "Base": {"attributes": {"x": {"type": "int", "default": 0}},
                 "specializations": {"s": {"alternatives": ["C", "C0"]}}},
        "B": {"extends": "Base", "attributes": {"x": {"type": "int", "default": 1}, "z": {"type": "int", "default": 9}},
              "aspects": {"inner": {"parts": ["P"]}}},
        "C": {"extends": "B"}, "C0": {"extends": "Base"}, "P": {},
    }),
    "D5-3": _doc("Base", {
        "Base": {"root": True, "attributes": {"x": {"type": "int", "default": 0}},
                 "specializations": {"s": {"alternatives": ["A"]}, "t": {"alternatives": ["B"]}}},
        "A": {"extends": "Base", "attributes": {"x": {"type": "int", "default": 1}}},
        "B": {"extends": "A", "attributes": {"x": {"type": "int", "default": 2}}},
    }),
    # 자기 대안을 부분으로 가진 분해
    "D5-4": _doc("Top", {
        "Top": {"root": True, "aspects": {"top": {"parts": ["X"]}}},
        "X": {"aspects": {"xa": {"parts": ["B"]}}, "specializations": {"s": {"alternatives": ["A", "B"]}}},
        "A": {"extends": "X"}, "B": {"extends": "X"},
    }),
    # 뿌리가 파생 정의다. 부분으로 적히지 않았어도 직접 놓인 것이다
    "D5-5": _doc("Derived", {
        "Base": {"specializations": {"kind": {"alternatives": ["Derived", "Other"]},
                                     "mode": {"alternatives": ["M1", "M2"]}}},
        "Derived": {"root": True, "extends": "Base"},
        "Other": {"extends": "Base"}, "M1": {"extends": "Base"}, "M2": {"extends": "Base"},
    }),
    # 성질 (다)의 반례. 부모의 두 분해가 같은 이름의 부분에 서로 다른 정의를 놓았다
    "D5-6": _same_place({"def": "Derived", "alias": "x"}),
    "D5-6 바탕을 놓음": _same_place({"def": "Base", "alias": "x"}),
}

# 문헌 도구의 예제 가운데 구조만 이 형식으로 다시 적은 것. 이름과 수는 그 예제의 것이고 파일은 가져오지 않았다.
# 그 도구에서는 큰 수가 앞선다. "수를 뒤집음"은 그 방향을 이 형식의 방향(작은 수가 앞선다)으로 옮긴 것이다.
_VAR = {"type": "int", "range": [1, 2]}


def _example_12(p_base: int, p_alt: int) -> dict:
    return _doc("a", {
        "a": {"root": True, "aspects": {"aDEC": {"parts": ["b", "c"], "priority": p_base}},
              "specializations": {"aSPEC": {"alternatives": ["d", "e"],
                                            "select": {"when": {"var": "VAR", "eq": 1}, "then": "d", "else": "e"}}}},
        "b": {}, "c": {}, "d": {"extends": "a"},
        "e": {"extends": "a", "aspects": {"eDEC": {"parts": ["f", "g"], "priority": p_alt}}},
        "f": {}, "g": {},
    }, variables={"VAR": _VAR})


LITERATURE = {
    "예제 7": _doc("a", {
        "a": {"root": True, "specializations": {
            "aSPEC1": {"alternatives": ["b", "c"],
                       "select": {"when": {"var": "VAR1", "eq": 1}, "then": "b", "else": "c"}},
            "aSPEC2": {"alternatives": ["d", "e"],
                       "select": {"when": {"var": "VAR2", "eq": 1}, "then": "d", "else": "e"}}}},
        "b": {"extends": "a", "attributes": {"mb": {"type": "str", "default": "MB/B"}}},
        "c": {"extends": "a", "attributes": {"mb": {"type": "str", "default": "MB/C"}}},
        "d": {"extends": "a", "attributes": {"mb": {"type": "str", "default": "MB/D"}}},
        "e": {"extends": "a", "attributes": {"mb": {"type": "str", "default": "MB/E"}}},
    }, variables={"VAR1": _VAR, "VAR2": _VAR}),
    "예제 10": _doc("a", {
        "a": {"root": True, "specializations": {"aSPEC": {
            "alternatives": ["b", "c", "NONE"],
            "select": {"when": {"var": "VAR1", "eq": 1}, "then": "b",
                       "else": {"when": {"var": "VAR1", "eq": 2}, "then": "c", "else": "NONE"}}}}},
        "b": {"extends": "a", "attributes": {"mb": {"type": "str", "default": "MB/B"}}},
        "c": {"extends": "a", "specializations": {"cSPEC": {
            "alternatives": ["d", "e"], "select": {"when": {"var": "VAR2", "eq": 1}, "then": "d", "else": "e"}}}},
        "d": {"extends": "c", "attributes": {"mb": {"type": "str", "default": "MB/D"}}},
        "e": {"extends": "c", "attributes": {"mb": {"type": "str", "default": "MB/E"}}},
        "NONE": {"extends": "a", "stereotype": "void"},
    }, variables={"VAR1": {"type": "int", "range": [1, 3]}, "VAR2": _VAR}),
    "예제 12 적힌 수": _example_12(1, 2),
    "예제 12 수를 뒤집음": _example_12(2, 1),
}


def attribute_clashes(doc: m.SesDocument, mu: F.Member) -> tuple:
    """병합체의 속성을 지금의 규칙(ext_attr.combine)으로 합친다: (타입이 어긋난 이름들, 값이 어긋난 이름들)."""
    items: list = []

    def walk(x: F.Member, path: tuple) -> None:
        decls = {a.name: ext_attr.AttrDecl(str(a.type), a.default) for a in doc.entities[x.name].attributes.values()}
        items.append((path, decls))
        for s, sub in x.picks:
            walk(sub, path + (s, sub.name))

    walk(mu, (mu.name,))
    _, types, values = ext_attr.combine(items)
    return sorted(types), sorted(values)


def outcome_text(sig: tuple) -> str:
    decs, amb = sig
    names = [x for _, x in decs]
    out = sorted(x if names.count(x) == 1 else f"{y}.{x}" for y, x in decs) + (["정하지 못함"] if amb else [])
    return ", ".join(out) if out else "없음"


def describe(d: dict) -> dict:
    """작은 문서 하나: 읽기마다 (변이, 핵 적격)과, 주인이 둘 이상인 병합체마다 읽기별 결과."""
    try:
        doc = load_ses_dict(d)
    except LoadError as e:
        return {"load_error": str(e)}
    out: dict = {"w6": [f"{k} {n}" for k, n in w6_prime(doc)],
                 "w8": [list(x) for x in w8(doc)],
                 "direct": [list(x) for x in direct(doc)]}
    out["w8_unrelated"] = [list(x) for x in w8(doc, unrelated_only=True)]
    out["root_extends"] = derived_root(doc)
    for key, cls in (("now", F.Semantics), ("a", ReadingA), ("b", ReadingB), ("c", ReadingC), ("l", ReadingL),
                     ("g", ReadingG), ("g2_counts", ReadingG2), ("cf", ReadingCF), ("flip", ReadingFlip)):
        n, wf, _ = counts(cls(doc))
        out[key] = [n, wf]
    rows = []
    for S, base, sigma, mu in bodies(doc):
        if S.removed(mu):
            continue
        owners = S.owners(mu)
        clash = attribute_clashes(doc, mu)
        if len(owners) < 2 and not any(clash):
            continue
        rows.append({"base": base, "sigma": dict(sigma), "members": mu.names(), "owners": owners,
                     "frontier": frontier(doc, mu),
                     "now": outcome_text(signature(S.outcomes(owners, sigma))) if owners else "",
                     "a": outcome_text(signature(S.outcomes(frontier(doc, mu), sigma))) if owners else "",
                     "b": outcome_text(signature(pooled(S, owners, sigma))) if owners else "",
                     "c": outcome_text(signature(pooled(S, owners, sigma, effective(doc, owners)))) if owners else "",
                     "l": outcome_text(signature(contest(S, owners, sigma))) if owners else "",
                     "g": outcome_text(signature(guarded(S, frontier(doc, mu), sigma))) if owners else "",
                     "g2": outcome_text(signature(guarded(S, frontier(doc, mu), sigma, drop_empty=True)))
                     if owners else "",
                     "cf_body": outcome_text(signature(filtered(S, owners, sigma))) if owners else "",
                     "flip_body": outcome_text(signature(reversed_outcomes(S, owners, sigma))) if owners else "",
                     "type_clash": clash[0], "value_clash": clash[1]})
    out["bodies"] = rows
    if (out["direct"] or out["root_extends"]) and not out["w6"]:
        if cyclic_when_fixed(doc):
            out["fixed"] = "순환"
        else:
            n, wf, _ = counts(FixedSelection(doc))
            out["fixed"] = [n, wf]
    return out


def decision_table(d: dict, pos: tuple) -> list:
    """한 자리의 분해의 결정마다 [W, 지금, 제안, 제안과 읽기 A]. 지금의 도구가 받지 않는 W 는 지금의 칸이 None 이다."""
    doc = load_ses_dict(d)
    now, a = F.Semantics(doc), ReadingA(doc)
    vs_now, vs_a = list(now.variants()), list(a.variants())
    names, tilde = candidates(doc, pos)
    options = names + [TILDE]
    rest = F.Restriction(doc, dec.DecisionSet(choose=(dec.Choice(path=pos, aspect=(names[0],)),)))
    out = []
    for r in range(1, len(options) + 1):
        for keep in combinations(options, r):
            want = frozenset(keep)
            rest.give_on = {pos: [want]}
            accepted = tilde or TILDE not in want
            n_now = sum(rest.obeys(now.root, s, k) for s, k in vs_now) if accepted else None
            n_new = sum(obeys_proposed(dict(k.walk((now.root,))).get(pos), want) for _, k in vs_now)
            n_a = sum(obeys_proposed(dict(k.walk((a.root,))).get(pos), want) for _, k in vs_a)
            out.append([list(keep), n_now, n_new, n_a])
    return out


def restricted(d: dict, choices: list) -> list:
    """지금의 도구로, 결정들을 따르는 [변이의 수, 핵 적격인 변이의 수]."""
    doc = load_ses_dict(d)
    S = F.Semantics(doc)
    rest = F.Restriction(doc, dec.DecisionSet(choose=tuple(dec.Choice.from_dict(c) for c in choices)))
    vs = [(s, k) for s, k in S.variants() if rest.obeys(S.root, s, k)]
    return [len(vs), sum(S.well_formed(k) for _, k in vs)]


def decided(d: dict, choices: list) -> list:
    """결정들을 따르는 [변이, 핵 적격]을 세 가지로: 지금, 읽기 A 에 지금의 결정의 뜻, 읽기 A 에 제안한 결정의 뜻."""
    doc = load_ses_dict(d)
    rest = F.Restriction(doc, dec.DecisionSet(choose=tuple(dec.Choice.from_dict(c) for c in choices)))
    out = []
    for cls, obeys in ((F.Semantics, None), (ReadingA, None), (ReadingA, obeys_all_proposed)):
        S = cls(doc)
        if obeys is None:
            vs = [(s, k) for s, k in S.variants() if rest.obeys(S.root, s, k)]
        else:
            vs = [(s, k) for s, k in S.variants() if obeys(rest, doc, S.root, s, k)]
        out.append([len(vs), sum(S.well_formed(k) for _, k in vs)])
    return out


# 표시 노드를 나누어 보는 결정들: (작은 문서, 결정, 읽기 A 인가, 글)
MARKER_ROWS = [
    ("D4-3", {"path": ["X"], "aspect": ["hi", "mid"]}, False, "자리 (X)의 분해는 hi 또는 mid, 지금의 정의 3"),
    ("D4-3", {"path": ["X"], "aspect": ["hi", "mid"]}, True, "자리 (X)의 분해는 hi 또는 mid, 읽기 A"),
    ("D4-4", {"at": "Y", "aspect": ["ya"]}, True, "정의 Y 의 분해는 ya, 읽기 A"),
]
SAME_PLACE = {"path": ["Top", "x"], "specialization": "kind", "alternative": "Derived"}

DECISION_ROWS = {
    "D1-1": [
        [{"at": "R", "aspect": "a"}],
        [{"at": "R", "aspect": ["a", "~"]}],
        [{"at": "E", "aspect": "b"}],
        [{"at": "E", "aspect": ["b", "c"]}],
        [{"at": "E", "aspect": ["b", "~"]}],
        [{"path": ["R"], "aspect": ["a", "b"]}],
    ],
    "D4-2": [
        [{"at": "R", "aspect": "a"}],
        [{"path": ["Top", "r1"], "aspect": "a"}],
        [{"path": ["Top", "r1"], "aspect": ["a", "b"]}],
        [{"at": "R", "specialization": "s", "alternative": "D"},
         {"path": ["Top", "r1"], "specialization": "s", "alternative": "E"}],
        [{"at": "R", "aspect": "a"}, {"path": ["Top", "r1"], "aspect": "~"}],
        [{"at": "E", "aspect": "c"}, {"path": ["Top", "r1"], "aspect": "a"}],
    ],
}


def witnesses() -> dict:
    out = {name: describe(d) for name, d in WITNESSES.items()}
    out["D1-1"]["decision4"] = decision_table(WITNESSES["D1-1"], ("R",))
    out["D4-2"]["decision4"] = decision_table(WITNESSES["D4-2"], ("Top", "r1"))
    for name, rows in DECISION_ROWS.items():
        out[name]["decisions"] = [[choices] + decided(WITNESSES[name], choices) for choices in rows]
    # 고정된 선택은 바탕을 놓고 그 선택의 결정을 건 것과 같은가 (성질 다)
    fixed = FixedSelection(load_ses_dict(WITNESSES["D5-1"]))
    left = sorted(tuple(c.member.names()) for _, k in fixed.variants() for p, c in k.walk((fixed.root,))
                  if p == ("Root", "Derived"))
    based = load_ses_dict(WITNESSES["D5-1 바탕을 놓음"])
    S = F.Semantics(based)
    choice = dec.Choice(path=("Root", "Derived"), specialization="kind", alternative=("Derived",))
    rest = F.Restriction(based, dec.DecisionSet(choose=(choice,)))
    right = sorted(tuple(c.member.names()) for s, k in S.variants() if rest.obeys(S.root, s, k)
                   for p, c in k.walk((S.root,)) if p == ("Root", "Derived"))
    out["D5-1"]["fixed_bodies"] = [list(x) for x in left]
    out["D5-1"]["decided_bodies"] = [list(x) for x in right]
    out["D5-1 바탕을 놓음"]["kind_other_everywhere"] = restricted(
        WITNESSES["D5-1 바탕을 놓음"],
        [{"at": "Base", "specialization": "kind", "alternative": "Other"},
         {"path": ["Root", "Derived"], "specialization": "kind", "alternative": "Derived"}])
    for name, choice, reading_a, _ in MARKER_ROWS:
        out[name].setdefault("markers", {})["a" if reading_a else "now"] = marker_split(
            WITNESSES[name], choice, reading_a)
    # 성질 (다)의 반례. 고정된 선택은 부분에 붙고 결정은 자리에 붙는다
    out["D5-6 바탕을 놓음"]["decided"] = restricted(WITNESSES["D5-6 바탕을 놓음"], [SAME_PLACE])
    return out


def literature() -> dict:
    return {name: describe(d) for name, d in LITERATURE.items()}


# ---------------------------------------------------------------------------
# 저장소의 문서와 결정 집합
# ---------------------------------------------------------------------------

SES_FILES = [
    "docs/ses-platform/domains/curriculum_intro_programming.ses.yaml",
    "docs/ses-platform/domains/paper_pruning_algebra.ses.yaml",
    "docs/ses-platform/domains/rfp_lms.ses.yaml",
    "docs/ses-platform/examples/processing_system.pruning.ses.yaml",
    "docs/ses-platform/examples/processing_system.ses.yaml",
    "docs/ses-platform/examples/sensor_node.ses.yaml",
    "packs/feedback_control/feedback_control.ses.yaml",
    "packs/wsn/wsn.ses.yaml",
    "ses_core/templates/full/mylab.ses.yaml",
]
DECISION_GLOBS = [
    "docs/ses-platform/examples/*.decisions*.yaml",
    "packs/*/cases/*.decisions.yaml",
    "ses_core/templates/full/cases/*.decisions.yaml",
]


def repository() -> dict:
    """저장소의 SES 문서마다 병합체 단위의 통계. 변이를 열거하지 않는다."""
    out: dict = {"documents": {}, "decision_sets": {}}
    for rel in SES_FILES:
        doc = load_ses(os.path.join(ROOT, rel))
        st = examine_bodies(doc)
        where = listed(doc)
        clashes = 0
        shared_setters = 0
        for S, _, _, mu in bodies(doc):
            types, values = attribute_clashes(doc, mu)
            clashes += bool(types or values)
            setters: dict = {}
            for y in mu.names():
                for a in doc.entities[y].attributes.values():
                    if a.default is not None or a.expr is not None or a.each is not None:
                        setters.setdefault(a.name, []).append(y)
            shared_setters += any(len(v) > 1 for v in setters.values())
        inherited: dict = {}
        for a, owners in where.items():
            b, names = owners[0][0], set()
            while b is not None:
                names |= set(doc.entities[b].attributes) | set(doc.entities[b].ports)
                b = doc.entities[b].extends
            inherited[a] = names
        out["documents"][rel] = {
            "alternatives_with_attributes": sum(bool(doc.entities[a].attributes) for a in where),
            "alternatives_with_ports": sum(bool(doc.entities[a].ports) for a in where),
            "alternatives_redeclaring": sum(
                bool((set(doc.entities[a].attributes) | set(doc.entities[a].ports)) & inherited[a]) for a in where),
            "alternatives_with_decompositions": sum(bool(F.decompositions(doc.entities[a])) for a in where),
            "bases_with_decompositions": len({o[0] for os_ in where.values() for o in os_
                                              if F.decompositions(doc.entities[o[0]])}),
            "definitions": len(doc.entities),
            "extends": sum(e.extends is not None for e in doc.entities.values()),
            "alternatives": len(where),
            "specializations": sum(len(e.specializations) for e in doc.entities.values()),
            "specializations_with_rule": sum(sp.select is not None for e in doc.entities.values()
                                             for sp in e.specializations.values()),
            "alternatives_under_rule": sum(len(sp.alternatives) for e in doc.entities.values()
                                           for sp in e.specializations.values() if sp.select is not None),
            "w6": [f"{k} {n}" for k, n in w6_prime(doc)],
            "w8": len(w8(doc)),
            "direct": len(direct(doc)),
            "root_extends": int(derived_root(doc)),
            "bodies": st["bodies"],
            "bodies_two_owners": st["bodies_two_owners"],
            "a_changed": st["a_amb_removed"] + st["a_amb_added"] + st["a_dec_changed"],
            "b_changed": st["b_amb_removed"] + st["b_amb_added"] + st["b_dec_changed"],
            "c_changed": st["c_amb_removed"] + st["c_amb_added"] + st["c_dec_changed"],
            "l_changed": st["l_amb_removed"] + st["l_amb_added"] + st["l_dec_changed"],
            "g_changed": st["g_amb_removed"] + st["g_amb_added"] + st["g_dec_changed"],
            "cf_changed": st["cf_amb_removed"] + st["cf_amb_added"] + st["cf_dec_changed"],
            "flip_changed": st["flip_amb_removed"] + st["flip_amb_added"] + st["flip_dec_changed"],
            "bodies_false_rule_choosable": st["bodies_false_rule_choosable"],
            "priorities": sum(x.priority is not None for e in doc.entities.values() for x in F.decompositions(e)),
            "rules": sum(x.rule is not None for e in doc.entities.values() for x in F.decompositions(e)),
            "abstract": sum(e.stereotype == m.Stereotype.ABSTRACT for e in doc.entities.values()),
            "bodies_with_attribute_clash": clashes,
            "bodies_with_attribute_set_twice": shared_setters,
        }
    files = sorted(f for g in DECISION_GLOBS for f in glob.glob(os.path.join(ROOT, g)))
    for path in files:
        ds = dec.load_decisions(path)
        out["decision_sets"][os.path.relpath(path, ROOT)] = {
            "choose": len(ds.choose),
            "decomposition": sum(c.kind == "aspect" for c in ds.choose),
            "placed": sum(c.path is not None for c in ds.choose),
            "placed_decomposition": sum(c.kind == "aspect" and c.path is not None for c in ds.choose),
            "set": len(ds.set),
            "set_placed": sum(o.path is not None for o in ds.set),
        }
    return out


RELINKED = ("docs/ses-platform/examples/processing_system.ses.yaml", "Buffer", "FifoBuffer")


def fixed_against_rule() -> dict:
    """저장소의 예 하나에서 고정된 선택이 선택 규칙과 어긋나는 것을 본다. 파일은 고치지 않는다.

    처리 시스템의 부분 Buffer 를 그 대안 FifoBuffer 로 바꿔 놓는다(tests/test_diagnose.py 의 한 시험이 만드는
    문서다). Buffer 의 선택 규칙은 변수 policy 가 priority 이면 다른 대안을 낸다.
    """
    from ses_core import local, safeyaml
    rel, base, alt = RELINKED
    d = safeyaml.load(os.path.join(ROOT, rel))
    for e in d["entities"].values():
        for a in (e.get("aspects") or {}).values():
            a["parts"] = [{"def": alt, "alias": base} if p == base else p for p in a.get("parts") or []]
    doc = load_ses_dict(d)
    return {"direct": [list(x) for x in direct(doc)], "w6": w6_prime(doc), "w9": [list(x) for x in w9(doc)],
            "now": list(counts(F.Semantics(doc))[:2]), "fixed": list(counts(FixedSelection(doc))[:2]),
            "local": dict(collections.Counter(f.code for f in local.check(doc)[0]))}


# ---------------------------------------------------------------------------
# 작은 문서 전체
# ---------------------------------------------------------------------------

def work(job: tuple) -> tuple:
    import bounded_docs
    family, start, stop, stride, step = job
    stats: collections.Counter = collections.Counter()
    notable: dict = {}
    for i, d in enumerate(bounded_docs.FAMILIES[family]()):
        if i < start or i >= stop or (i - start) % stride or i % step:
            continue
        st = examine(copy.deepcopy(d))
        for k in ("docs_a_amb_added", "a_amb_added_one_owner", "a_amb_added_unrelated", "docs_w6", "docs_w8",
                  "docs_fixed_cyclic", "docs_fixed_differs", "docs_d4_now_shrinks", "property_ga_counterexamples",
                  "d4_new_shrinks", "d4_fewer", "d4_incomparable", "b_amb_without_true_rule",
                  "docs_b_fewer_wf_than_a_no_rules", "da_fails", "da_w8_violated_fails", "da_w8_stacked_fails",
                  "da_cyclic", "bodies_frontier_two", "bodies_false_rule_choosable", "c_differs_from_b",
                  "na_mismatches_w6_holds"):
            if st[k] and (k not in notable or i < notable[k]):
                notable[k] = i                               # 묶음마다 처음 나온 문서의 번호
        stats.update(st)
    return family, stats, notable


def bounded(families=None, jobs: int = 0, step: int = 1) -> dict:
    import bounded_docs
    families = list(families or bounded_docs.FAMILIES)
    jobs = jobs or os.cpu_count() or 1
    sizes = {f: sum(1 for _ in bounded_docs.FAMILIES[f]()) for f in families}
    todo = [(f, k, sizes[f], jobs * 4, step) for f in families for k in range(jobs * 4)]
    per: dict = {f: collections.Counter() for f in families}
    first: dict = {f: {} for f in families}
    if jobs == 1:
        results = map(work, todo)
    else:
        pool = multiprocessing.Pool(jobs)
        results = pool.imap_unordered(work, todo)
    for family, stats, notable in results:
        per[family].update(stats)
        for k, i in notable.items():
            first[family][k] = min(i, first[family].get(k, i))
    if jobs != 1:
        pool.close()
        pool.join()
    total: collections.Counter = collections.Counter()
    for f in families:
        total.update(per[f])
    return {"families": {f: dict(sorted(per[f].items())) for f in families}, "total": dict(sorted(total.items())),
            "first": first, "step": step}


def marker_work(job: tuple) -> tuple:
    import bounded_docs
    family, start, stop, stride, step = job
    stats: collections.Counter = collections.Counter()
    for i, d in enumerate(bounded_docs.FAMILIES[family]()):
        if i < start or i >= stop or (i - start) % stride or i % step:
            continue
        stats.update(marker_census(copy.deepcopy(d)))
    return family, stats


def markers(families=None, jobs: int = 0, step: int = 23) -> dict:
    """표시 노드의 측정을 작은 문서의 표본에 돌린다. step 이 1 이면 전부다."""
    import bounded_docs
    families = list(families or bounded_docs.FAMILIES)
    jobs = jobs or os.cpu_count() or 1
    sizes = {f: sum(1 for _ in bounded_docs.FAMILIES[f]()) for f in families}
    todo = [(f, k, sizes[f], jobs * 4, step) for f in families for k in range(jobs * 4)]
    per: dict = {f: collections.Counter() for f in families}
    if jobs == 1:
        results = map(marker_work, todo)
    else:
        pool = multiprocessing.Pool(jobs)
        results = pool.imap_unordered(marker_work, todo)
    for family, stats in results:
        per[family].update(stats)
    if jobs != 1:
        pool.close()
        pool.join()
    total: collections.Counter = collections.Counter()
    for f in families:
        total.update(per[f])
    return {"families": {f: dict(sorted(per[f].items())) for f in families}, "total": dict(sorted(total.items())),
            "step": step}


# ---------------------------------------------------------------------------
# 적기
# ---------------------------------------------------------------------------

def _pair(x) -> str:
    return "없음" if x is None else f"({x[0]}, {x[1]})" if isinstance(x, list) else str(x)


def report(result: dict) -> None:
    print("작은 문서들: 읽기마다 (변이, 핵 적격)")
    for name, w in result["witnesses"].items():
        if "load_error" in w:
            print(f"  {name}: 적재기가 거부한다. {w['load_error']}")
            continue
        extra = ""
        if w["w6"]:
            extra += "  W6' 을 어김: " + ", ".join(w["w6"])
        if w["w8"]:
            extra += f"  W8 을 어김: {len(w['w8'])} (무관한 구성원만 보면 {len(w['w8_unrelated'])})"
        if "fixed" in w:
            extra += f"  고정된 선택: {_pair(w['fixed'])}"
        if w["g2_counts"] != w["g"]:
            extra += f"  G2 {_pair(w['g2_counts'])}"
        print(f"  {name}: 지금 {_pair(w['now'])}  A {_pair(w['a'])}  B {_pair(w['b'])}  C {_pair(w['c'])}  "
              f"L {_pair(w['l'])}  G {_pair(w['g'])}  CF {_pair(w['cf'])}  뒤집음 {_pair(w['flip'])}{extra}")
        for b in w["bodies"]:
            sig = f" {b['sigma']}" if b["sigma"] else ""
            line = f"      {'+'.join(b['members'])}{sig}:"
            if b["owners"]:
                line += (f" 지금 [{b['now']}]  A [{b['a']}]  B [{b['b']}]  C [{b['c']}]  L [{b['l']}]"
                         f"  G [{b['g']}]  CF [{b['cf_body']}]  뒤집음 [{b['flip_body']}]")
                if b["g2"] != b["g"]:
                    line += f"  G2 [{b['g2']}]"
            if b["value_clash"] or b["type_clash"]:
                line += f"  속성 충돌 {b['type_clash'] + b['value_clash']}"
            print(line)
    for name in ("D1-1", "D4-2"):
        print(f"결정 4, {name}: 남길 것 | 지금 | 제안 | 제안과 읽기 A")
        for keep, n_now, n_new, n_a in result["witnesses"][name]["decision4"]:
            print(f"  {{{', '.join(keep)}}} | {'받지 않음' if n_now is None else n_now} | {n_new} | {n_a}")
    for name in DECISION_ROWS:
        print(f"결정들, {name}: 결정 | 지금 | 읽기 A 에 지금의 결정의 뜻 | 읽기 A 에 제안한 결정의 뜻")
        for choices, now, a_old, a_new in result["witnesses"][name]["decisions"]:
            text = "; ".join(json.dumps(c, ensure_ascii=False) for c in choices)
            print(f"  {text} | {_pair(now)} | {_pair(a_old)} | {_pair(a_new)}")
    w = result["witnesses"]
    print(f"성질 (다), D5-1: 고정된 선택의 병합체 {w['D5-1']['fixed_bodies']}, "
          f"바탕을 놓고 결정한 것의 병합체 {w['D5-1']['decided_bodies']}")
    print(f"D5-1 바탕을 놓음, 정의를 가리킨 kind=Other 와 자리를 가리킨 kind=Derived 를 함께: "
          f"{_pair(w['D5-1 바탕을 놓음']['kind_other_everywhere'])}")
    print(f"성질 (다)의 반례, D5-6: 고정된 선택 {_pair(w['D5-6']['fixed'])}, "
          f"바탕을 놓고 자리 (Top, x)에 kind=Derived 를 건 것 {_pair(w['D5-6 바탕을 놓음']['decided'])}")
    for name, _, reading_a, what in MARKER_ROWS:
        x = w[name]["markers"]["a" if reading_a else "now"]
        print(f"표시 노드, {name}, {what}: 변이 {x['variants']} 남는 것 {x['kept']}  "
              f"지금의 표시로 가를 수 있는가 {x['one_marker']}  나눈 표시로 {x['split_markers']}  "
              f"배제할 노드의 집합이 정확한가 {x['exact']}")
    print("문헌 예제를 구조만 다시 적은 것")
    for name, x in result["literature"].items():
        print(f"  {name}: 지금 {_pair(x['now'])}  A {_pair(x['a'])}  B {_pair(x['b'])}  C {_pair(x['c'])}  "
              f"L {_pair(x['l'])}  G {_pair(x['g'])}  CF {_pair(x['cf'])}  뒤집음 {_pair(x['flip'])}")
        for b in x["bodies"]:
            line = f"      {'+'.join(b['members'])} {b['sigma']}:"
            if b["owners"]:
                line += (f" 지금 [{b['now']}]  A [{b['a']}]  B [{b['b']}]  C [{b['c']}]  L [{b['l']}]"
                         f"  G [{b['g']}]  CF [{b['cf_body']}]  뒤집음 [{b['flip_body']}]")
            if b["value_clash"] or b["type_clash"]:
                line += f"  속성 충돌 {b['type_clash'] + b['value_clash']}"
            print(line)
    print("저장소의 SES 문서")
    for rel, x in result["repository"]["documents"].items():
        print(f"  {rel}: 정의 {x['definitions']} extends {x['extends']} 대안 {x['alternatives']} "
              f"W6' {len(x['w6'])} W8 {x['w8']} 직접 놓인 파생 정의 {x['direct']} "
              f"뿌리가 파생 정의 {x['root_extends']} 병합체 {x['bodies']} "
              f"주인 둘 이상 {x['bodies_two_owners']} A 에서 바뀜 {x['a_changed']} B 에서 바뀜 {x['b_changed']} "
              f"C 에서 바뀜 {x['c_changed']} L 에서 바뀜 {x['l_changed']} G 에서 바뀜 {x['g_changed']} "
              f"CF 에서 바뀜 {x['cf_changed']} 방향을 뒤집으면 바뀜 {x['flip_changed']} "
              f"거짓인 규칙의 분해를 고를 수 있는 병합체 {x['bodies_false_rule_choosable']} "
              f"우선순위 {x['priorities']} 규칙 {x['rules']} abstract {x['abstract']} "
              f"속성 충돌 {x['bodies_with_attribute_clash']} 속성을 둘 이상이 줌 {x['bodies_with_attribute_set_twice']} "
              f"대안 가운데 속성을 더함 {x['alternatives_with_attributes']} 포트를 더함 {x['alternatives_with_ports']} "
              f"바탕의 것을 다시 적음 {x['alternatives_redeclaring']} 분해를 가짐 {x['alternatives_with_decompositions']} "
              f"분해를 가진 바탕 {x['bases_with_decompositions']}")
    docs = result["repository"]["documents"].values()
    print(f"저장소의 문서 전체: specialization {sum(x['specializations'] for x in docs)}, "
          f"선택 규칙을 가진 것 {sum(x['specializations_with_rule'] for x in docs)}, "
          f"그 대안 {sum(x['alternatives_under_rule'] for x in docs)}")
    r = result["fixed_against_rule"]
    print(f"처리 시스템에서 Buffer 자리에 FifoBuffer 를 직접 놓음: 지금 {_pair(r['now'])}  고정된 선택 {_pair(r['fixed'])}  "
          f"W9 를 어김 {r['w9']}  지금의 국소 검사 {r['local']}")
    ds = result["repository"]["decision_sets"]
    print(f"저장소의 결정 집합 {len(ds)}개: 결정 {sum(x['choose'] for x in ds.values())}, "
          f"분해의 결정 {sum(x['decomposition'] for x in ds.values())}, "
          f"자리를 가리킨 결정 {sum(x['placed'] for x in ds.values())}, "
          f"자리를 가리킨 분해의 결정 {sum(x['placed_decomposition'] for x in ds.values())}, "
          f"값의 재정의 {sum(x['set'] for x in ds.values())} (자리를 가리킨 것 {sum(x['set_placed'] for x in ds.values())})")
    if "bounded" in result:
        b = result["bounded"]
        keys = ["documents", "bodies", "bodies_two_owners", "bodies_chained", "a_amb_removed", "a_stuck_only_now",
                "a_dec_changed", "a_amb_added", "a_amb_added_unrelated", "a_amb_added_one_owner", "docs_a_amb_added",
                "b_amb_removed", "b_dec_changed", "b_amb_added", "c_amb_removed", "c_dec_changed", "c_amb_added",
                "c_differs_from_b", "l_amb_removed", "l_dec_changed", "l_amb_added", "docs_a_changed",
                "docs_b_changed", "docs_c_changed", "docs_l_changed", "docs_ill_c", "docs_ill_l",
                "docs_w8_unrelated",
                "docs_counts_a_differ", "docs_counts_b_differ", "docs_ill_now", "docs_ill_a", "docs_ill_b",
                "docs_w6", "docs_w8", "docs_direct", "docs_root_extends", "docs_fixed", "docs_fixed_differs",
                "docs_fixed_cyclic",
                "d4_decisions", "d4_same", "d4_more", "d4_fewer", "d4_incomparable", "d4_with_a_differs",
                "docs_d4_differs", "d4_pairs", "d4_now_shrinks", "docs_d4_now_shrinks", "d4_new_shrinks",
                "property_ga_counterexamples", "property_ga_iff_fails", "na_mismatches_w6_holds",
                "na_mismatches_w6_violated", "da_checked", "da_fails", "da_w8_stacked_checked",
                "da_w8_stacked_fails", "da_w8_violated_checked", "da_w8_violated_fails", "da_cyclic",
                "da_rule_contradicts",
                "bodies_frontier_two", "a_frontier_two_decided", "a_frontier_two_amb",
                "bodies_false_rule_choosable", "bodies_only_false_rules", "bodies_false_rule_choosable_end_owner",
                "bodies_false_rule_in_dec_now", "bodies_false_rule_in_dec_a",
                "now_base_only", "b_base_only", "c_base_only", "l_base_only",
                "g_amb_removed", "g_dec_changed", "g_amb_added", "docs_g_changed", "docs_ill_g",
                "g2_amb_removed", "g2_dec_changed", "g2_amb_added", "g_differs_from_g2",
                "cf_amb_removed", "cf_dec_changed", "cf_amb_added", "cf_differs_from_c", "cf_base_only",
                "cf_end_owner_not_candidate", "docs_cf_changed", "docs_ill_cf", "variants_cf", "wf_cf",
                "flip_amb_removed", "flip_dec_changed", "flip_amb_added", "flip_base_only", "docs_flip_changed",
                "docs_ill_flip", "docs_counts_flip_differ", "variants_flip", "wf_flip",
                "a_flip_differs_from_a", "c_flip_differs_from_c",
                "da_refused_by_loader", "b_amb_without_true_rule",
                "docs_b_fewer_wf_than_a_no_rules", "load_errors", "d4_places_skipped"]
        print(f"작은 문서 전체 (step {b['step']})")
        print("  " + " | ".join(["묶음"] + keys))
        for f, st in list(b["families"].items()) + [("합계", b["total"])]:
            print("  " + " | ".join([f] + [str(st.get(k, 0)) for k in keys]))
        print("  묶음마다 처음 나온 문서의 번호:", json.dumps(b["first"], ensure_ascii=False))
    if "markers" in result:
        t = result["markers"]["total"]
        print(f"표시 노드 (step {result['markers']['step']}, 문서 {t.get('mk_documents', 0)}개)")
        print("  읽기 | 변이 | 지금의 펼친 나무에 없는 노드를 고르는 변이 | 그런 변이를 가진 문서")
        for label, name in (("now", "지금"), ("a", "A"), ("g", "G")):
            print(f"  {name} | {t.get(f'mk_{label}_variants', 0)} | {t.get(f'mk_{label}_outside_tree', 0)} | "
                  f"{t.get(f'mk_{label}_docs_outside_tree', 0)}")
        print("  변이 | 결정 | 수 | 지금의 표시에서 적히지 않음 | 나눈 표시에서 적히지 않음 | 고른 노드가 어긋남")
        for label, name in (("now", "지금"), ("a", "A")):
            for kind, what in (("place", "자리"), ("place_tilde", "자리, 분해를 내지 않는다를 남김"),
                               ("def", "정의"), ("def_tilde", "정의, 분해를 내지 않는다를 남김")):
                k = f"mk_{label}_{kind}"
                print(f"  {name} | {what} | {t.get(k, 0)} | {t.get(k + '_one_marker_fails', 0)} | "
                      f"{t.get(k + '_split_fails', 0)} | {t.get(k + '_not_exact', 0)}")


def main() -> int:
    ap = argparse.ArgumentParser(description="객체지향 읽기의 귀결을 센다")
    ap.add_argument("--bounded", nargs="*", default=None, metavar="묶음")
    ap.add_argument("--jobs", type=int, default=0)
    ap.add_argument("--step", type=int, default=1)
    ap.add_argument("--markers", nargs="?", type=int, const=23, default=None, metavar="걸음")
    ap.add_argument("--json", default=None)
    args = ap.parse_args()
    started = time.time()
    result = {"witnesses": witnesses(), "literature": literature(), "repository": repository(),
              "fixed_against_rule": fixed_against_rule()}
    if args.bounded is not None:
        result["bounded"] = bounded(args.bounded or None, args.jobs, args.step)
    if args.markers is not None:
        result["markers"] = markers(None, args.jobs, args.markers)
    report(result)
    if args.json:
        with open(args.json, "w", encoding="utf-8") as f:
            json.dump(result, f, ensure_ascii=False, indent=1, sort_keys=True)
    print(f"({time.time() - started:.0f}초)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
