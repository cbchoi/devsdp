"""접힌 형태 위의 의미 (docs/ses-platform/theory.md 2절과 3절).

정준 문서의 뜻을 정의 표 위에서 직접 정한다. 나무로 펼치지 않는다. 표시 노드도 없다.

- 변수 값 sigma 는 변수마다 값 하나다.
- 병합체 선택 Member: 정의 하나에서 시작해 specialization 마다 대안을 하나씩 골라 합친 것 (정의 2).
- 병합체의 분해 (정의 3): 구성원들의 분해 가운데 가려지지 않은 것이 후보다. 구성원 z 의 redefines 는 z 위의
  구성원들의 분해를 이름으로(또는 전부를) 가린다. 후보 가운데 규칙이 없거나 규칙이 참인 것이 Dec 이고 그
  가운데 하나를 고른다. 후보가 있는데 Dec 가 비면 분해를 정할 수 없다(Amb). 우선순위는 없다.
- 구성요소 선택 Comp (정의 4): 병합체와, 그 병합체가 빠졌는지(gone), 분해가 없는지(atom), 분해 하나를
  골랐는지(split)와 그 부분들의 구성요소 선택, 또는 분해를 정할 수 없는지(stuck).
- 변이: 제약을 만족하는 (sigma, 뿌리의 구성요소 선택) (정의 6).
- 핵 적격: 뿌리가 빠지지 않았고 어디에도 stuck 이 없다.

이 모듈은 둘을 담는다.
- Semantics: 정의를 그대로 옮긴 열거. 지수 시간이다. 정리의 대조와 작은 문서에 쓴다.
- evaluate: 변이를 열거하지 않고 정의 표 위에서 값을 구하는 계산 (정리 3). 변이 수와 적격 변이 수를
  큰 문서에서도 낸다.

unfold.py 의 펼침은 이 의미의 한 표현이다. 변이마다 펼친 나무의 노드 집합이 하나씩 대응한다
(nodes, 정리 5). 그 대응은 tests/test_folded.py 가 무작위 문서에서 확인한다.
"""

from __future__ import annotations

import operator
from dataclasses import dataclass, field
from itertools import product
from typing import Iterator, Optional

from . import model as m
from .algebra import AlgebraError
from .loader import selected_target

GONE, ATOM, STUCK, SPLIT = "gone", "atom", "stuck", "split"
NO_DECOMPOSITION = "~"          # 결정이 남길 선택지로 적는 "분해를 내지 않는다". 펼친 나무의 표시 "밀림"(skeleton.PUSHED)과 같은 글이다

_OPS = {"eq": operator.eq, "ne": operator.ne, "lt": operator.lt, "le": operator.le,
        "gt": operator.gt, "ge": operator.ge, "in": lambda v, c: v in c}


# ---------------------------------------------------------------------------
# 정의 2, 4. 선택 나무
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class Member:
    """병합체 선택. 정의 하나와, 그 정의의 specialization 마다 고른 대안의 병합체 선택."""
    name: str
    picks: tuple = ()                 # ((specialization 이름, Member), ...). 정의에 적힌 순서

    def members(self) -> Iterator["Member"]:
        yield self
        for _, sub in self.picks:
            yield from sub.members()

    def names(self) -> list:
        return [x.name for x in self.members()]


@dataclass(frozen=True)
class Comp:
    """구성요소 선택."""
    member: Member
    state: str                        # GONE, ATOM, STUCK, SPLIT
    owner: Optional[str] = None       # 분해를 낸 구성원의 정의
    dec: Optional[str] = None         # 고른 분해의 이름 (aspect 나 multi-aspect)
    count: Optional[int] = None       # multi-aspect 이면 복제본의 수
    parts: tuple = ()                 # ((부분 이름, Comp), ...). 분해에 적힌 순서

    def walk(self, pos: tuple) -> Iterator[tuple]:
        """(구성요소 경로, 구성요소 선택)들. pos 는 이 구성요소의 경로다."""
        yield pos, self
        for name, c in self.parts:
            yield from c.walk(pos + (name,))


# ---------------------------------------------------------------------------
# 식
# ---------------------------------------------------------------------------

def covers(e: m.EntityDef, name: str) -> bool:
    """정의 e 의 redefines 가 이름 name 의 분해를 가리는가."""
    return e.redefines == "*" or (e.redefines is not None and name in e.redefines)


def hides(red: frozenset, name: str) -> bool:
    """redefines 들을 모은 것(이름들과 "*")이 이름 name 의 분해를 가리는가."""
    return "*" in red or name in red


def redefined(e: m.EntityDef) -> frozenset:
    return frozenset() if e.redefines is None else frozenset(["*"] if e.redefines == "*" else e.redefines)


def value(e: m.Expr, sigma: dict, functions=None):
    """변수만 보는 식의 값."""
    if isinstance(e, m.Const):
        return e.value
    if isinstance(e, m.Var):
        return sigma[e.name]
    if isinstance(e, m.Compare):
        left, right = value(e.left, sigma, functions), value(e.right, sigma, functions)
        try:
            return bool(_OPS[e.op](left, right))
        except TypeError:
            raise AlgebraError(f"견줄 수 없는 값이다: {left!r} {e.op} {right!r}")
    if isinstance(e, m.And):
        return all(value(x, sigma, functions) for x in e.items)
    if isinstance(e, m.Or):
        return any(value(x, sigma, functions) for x in e.items)
    if isinstance(e, m.Not):
        return not value(e.item, sigma, functions)
    if isinstance(e, m.Call):
        fn = (functions or {}).get(e.fn)
        if fn is None:
            raise AlgebraError(f"등록되지 않은 함수 {e.fn}")
        args = [value(a, sigma, functions) for a in e.args]
        try:
            return fn(*args)
        except Exception as err:                 # noqa: BLE001
            raise AlgebraError(f"함수 {e.fn} 가 인자 {args} 에서 실패했다: {err}")
    raise AlgebraError(f"변수만 보는 식이 아니다: {e!r}")


def selected_atoms(e) -> list:
    """식에 나오는 selected 들."""
    if e is None:
        return []
    if isinstance(e, m.Selected):
        return [e]
    out: list = []
    for x in getattr(e, "items", ()) or ():
        out += selected_atoms(x)
    for attr in ("left", "right", "item"):
        if hasattr(e, attr):
            out += selected_atoms(getattr(e, attr))
    return out


def domain(doc: m.SesDocument, name: str) -> list:
    var = doc.variables[name]
    if isinstance(var.domain, m.EnumSet):
        return list(var.domain.values)
    if isinstance(var.domain, m.Range) and var.type == m.ScalarType.INT:
        return list(range(int(var.domain.min), int(var.domain.max) + 1))
    if var.type == m.ScalarType.BOOL:
        return [True, False]
    raise AlgebraError(f"변수 {name} 에 유한 범위가 필요하다")


def decompositions(e: m.EntityDef) -> list:
    """정의에 적힌 분해들. aspect 가 먼저, multi-aspect 가 뒤다."""
    return list(e.aspects.values()) + list(e.multi_aspects.values())


def hidden(doc: m.SesDocument, mu: Member) -> set:
    """가려진 (구성원, 분해의 이름)들. 구성원 나무에서 y 아래의 구성원 z 의 redefines 가 y 의 분해를 가린다."""
    out: set = set()

    def walk(nu: Member) -> frozenset:
        red: frozenset = frozenset()
        for _, sub in nu.picks:
            red |= walk(sub)
        out.update((nu.name, x.name) for x in decompositions(doc.entities[nu.name]) if hides(red, x.name))
        return red | redefined(doc.entities[nu.name])

    walk(mu)
    return out


def candidates(doc: m.SesDocument, mu: Member) -> list:
    """Cand(mu): 가려지지 않은 (구성원, 분해)들. 구성원의 순서, 한 구성원 안에서는 적힌 순서다."""
    gone = hidden(doc, mu)
    return [(y, x) for y in mu.names() for x in decompositions(doc.entities[y]) if (y, x.name) not in gone]


def replica_name(ma: m.MultiAspect, i: int, n: int) -> str:
    return ma.naming.format(i=i, n=n, part=ma.part.part_name)


def replica_index(ma: m.MultiAspect, name: str, n: int) -> Optional[int]:
    """name 이 개수 n 일 때의 복제본 이름이면 그 번호, 아니면 None.

    이름의 틀에 번호가 한 번 나오면 복제본의 이름을 늘어놓지 않고 이름에서 번호를 읽는다. 개수가 클 때
    자리 하나를 찾으려고 이름을 모두 만들지 않기 위해서다.
    """
    if ma.naming.count("{i}") != 1:
        return next((i for i in range(n) if replica_name(ma, i, n) == name), None)
    head, tail = (part.format(n=n, part=ma.part.part_name) for part in ma.naming.split("{i}"))
    if len(name) <= len(head) + len(tail) or not name.startswith(head) or not name.endswith(tail):
        return None
    digits = name[len(head):len(name) - len(tail)]
    if not (digits.isascii() and digits.isdigit()) or str(int(digits)) != digits or int(digits) >= n:
        return None
    return int(digits)


# ---------------------------------------------------------------------------
# 정의를 그대로 옮긴 의미
# ---------------------------------------------------------------------------

MAX_ROWS = 20000                 # 조건 하나를 미리 평가해 보는 변수 값 조합의 수. 넘으면 미리 보지 않는다
STORED = 100000                  # 변수 값이 달라도 다시 쓰려고 담아 두는 항, 항이 본 selected, 물은 규칙의 수(Evaluator.terms). 넘으면 버리고 새로 담는다


def reach(doc: m.SesDocument, d: str) -> list:
    """d 와, d 의 specialization 들의 대안에서 다시 닿는 정의들. d 가 놓인 자리의 병합체에 들 수 있는 정의들이다."""
    out, stack = {}, [d]
    while stack:
        y = stack.pop()
        if y in out:
            continue
        out[y] = None
        stack += [alt for sp in doc.entities[y].specializations.values() for alt in sp.alternatives]
    return list(out)


def all_counts(doc: m.SesDocument, ma: m.MultiAspect) -> list:
    """어떤 변수 값에서든 그 multi-aspect 가 가질 수 있는 개수들."""
    card = ma.cardinality
    if isinstance(card, m.Fixed):
        return [card.n]
    if isinstance(card, m.VarCard):
        return domain(doc, card.var)
    return [] if card.max is None else list(range(card.min, card.max + 1))


def occurring(doc: m.SesDocument) -> list:
    """어떤 선택에든 놓일 수 있는 정의들. 펼친 나무 T(D)에 엔티티 노드로 나타나는 정의와 같다.

    뿌리에서 대안, aspect 의 부분, 그리고 개수가 0 보다 클 수 있는 multi-aspect 의 부분을 따라 닿는 정의다.
    개수가 늘 0 인 multi-aspect 의 부분은 쓰이기는 하나 어디에도 놓이지 않는다.
    """
    seen, stack = set(), [doc.root.name]
    while stack:
        name = stack.pop()
        if name in seen:
            continue
        seen.add(name)
        e = doc.entities[name]
        stack += [alt for sp in e.specializations.values() for alt in sp.alternatives]
        stack += [p.def_name for a in e.aspects.values() for p in a.parts]
        stack += [ma.part.def_name for ma in e.multi_aspects.values() if any(n > 0 for n in all_counts(doc, ma))]
    return [name for name in doc.entities if name in seen]


def possible_members(doc: m.SesDocument, path: tuple) -> list:
    """구성요소 경로 path 에 놓일 수 있는 구성원의 정의들. 그 자리가 어떤 선택에도 없으면 빈 목록이다."""
    return list(dict.fromkeys(y for c in possible_bases(doc, path) for y in reach(doc, c)))


def possible_bases(doc: m.SesDocument, path: tuple) -> list:
    """구성요소 경로 path 에 놓일 수 있는 구성요소의 바탕 정의들. 부분으로 적힌 정의다. 대안은 들지 않는다."""
    if not path or path[0] != doc.root.name:
        return []
    comps = [doc.root.name]
    for name in path[1:]:
        nxt: list = []
        for c in comps:
            for y in reach(doc, c):
                e = doc.entities[y]
                nxt += [p.def_name for a in e.aspects.values() for p in a.parts if p.part_name == name]
                for ma in e.multi_aspects.values():
                    counts = all_counts(doc, ma)
                    tops = counts if "{n}" in ma.naming else counts and [max(counts)]
                    if any(replica_index(ma, name, n) is not None for n in tops):
                        nxt.append(ma.part.def_name)
        comps = list(dict.fromkeys(nxt))
    return comps


def placed_bases(doc: m.SesDocument) -> list:
    """어떤 자리에든 구성요소의 바탕으로 놓일 수 있는 정의들. 뿌리와, 놓일 수 있는 정의의 분해가 부분으로 적은 정의다."""
    out = [doc.root.name]
    for name in occurring(doc):
        e = doc.entities[name]
        out += [p.def_name for a in e.aspects.values() for p in a.parts]
        out += [ma.part.def_name for ma in e.multi_aspects.values() if any(n > 0 for n in all_counts(doc, ma))]
    return list(dict.fromkeys(out))


def can_abstain(doc: m.SesDocument, base: str, y: str) -> bool:
    """바탕이 base 인 구성요소에 든 구성원 y 가 분해를 내지 않을 수 있는 자리인가.

    펼친 나무에서 그 구성원의 노드에 "밀림"이나 "정하지 못함"의 표시가 놓일 수 있는 조건이다(theory.md 정의 9).
    y 와 함께 그 병합체에 들 수 있는, 분해를 가진 다른 구성원이 있거나, y 가 규칙을 가진 분해를 가졌다.
    함께 들 수 있는 구성원은 base 에서 y 까지의 대안의 길 위에 있는 것, y 아래에 있는 것, 그리고 그 길 위의
    구성원에서 길이 지나지 않는 다른 specialization 으로 닿는 것이다. 길마다 나무를 펼치지 않고 정의 위에서 본다.
    """
    ents = doc.entities
    if any(x.rule is not None for x in decompositions(ents[y])):
        return True
    if any(decompositions(ents[z]) for z in reach(doc, y) if z != y):
        return True
    order = reach(doc, base)
    up: dict = {}                                        # 대안에서 그것을 대안으로 둔 정의들로
    for u in order:
        for sp in ents[u].specializations.values():
            for a in sp.alternatives:
                up.setdefault(a, []).append(u)

    def above(start) -> set:
        """start 의 정의들과, 거기로 가는 대안의 길이 있는 정의들."""
        seen, stack = set(), list(start)
        while stack:
            u = stack.pop()
            if u not in seen:
                seen.add(u)
                stack += up.get(u, ())
        return seen

    onto = above([y])
    owning = above(u for u in order if decompositions(ents[u]))
    for u in onto - {y}:                                 # base 에서 y 로 가는 길 위의 구성원들
        if decompositions(ents[u]):
            return True
        for sp in ents[u].specializations.values():      # 길이 지나는 specialization 과 그 옆의 것들
            if any(a in onto for a in sp.alternatives) and any(
                    b in owning for t in ents[u].specializations.values() if t is not sp for b in t.alternatives):
                return True
    return False


def placed(doc: m.SesDocument, live) -> tuple:
    """변이들에서 일어난 일들(Family.live 의 꼴)로부터 (바탕으로 놓인 정의들, 구성원으로 든 정의들). 빠진 구성요소의 것도 든다."""
    bases = {doc.root.name}
    for e in live:
        if e[0] == "aspect" and e[3] in doc.entities[e[1]].aspects:
            bases |= {p.def_name for p in doc.entities[e[1]].aspects[e[3]].parts}
        elif e[0] == "count" and e[3] > 0:
            bases.add(doc.entities[e[1]].multi_aspects[e[2]].part.def_name)
    return bases, bases | {e[3] for e in live if e[0] == "spec"}


def stays(doc: m.SesDocument, d: str, y: Optional[str] = None, alive=None) -> bool:
    """정의 d 아래의 대안을 잘 고르면 구성요소가 빠지지 않는가. y 를 주면 y 도 구성원이 되게 골라야 한다.

    alive 를 주면 그 안의 대안 ("spec", 정의, specialization, 대안)만 고를 수 있다. 대안의 사슬이 길 수 있으므로 되부르지 않는다.
    """
    below, seen = [d], {d}                                       # 위의 것이 아래의 것보다 앞에 놓인다. 대안의 바탕은 하나뿐이다(W6')
    for z in below:
        for sp in doc.entities[z].specializations.values():
            below += [a for a in sp.alternatives if not (a in seen or seen.add(a))]
    kept: dict = {}                                              # 정의에서 (빠지지 않게 고를 수 있는가, 그러면서 y 도 들 수 있는가)로
    for z in reversed(below):
        e = doc.entities[z]
        ways = [[kept[a] for a in sp.alternatives if alive is None or ("spec", z, sp.name, a) in alive] for sp in e.specializations.values()]
        whole = e.stereotype != m.Stereotype.VOID and all(any(k for k, _ in way) for way in ways)
        kept[z] = whole, whole and (z == y or any(w for way in ways for _, w in way))
    return kept[d][y is not None]


def bases_of(doc: m.SesDocument) -> dict:
    """정의마다, 그것을 구성원으로 가질 수 있는 구성요소의 바탕들."""
    out: dict = {}
    for b in placed_bases(doc):
        for y in reach(doc, b):
            out.setdefault(y, []).append(b)
    return out


def conditions(e) -> list:
    """식에서 변수만 보는 조건들. 그리고, 또는, 아니다, selected 를 벗긴 나머지다."""
    if e is None or isinstance(e, m.Selected):
        return []
    if isinstance(e, (m.And, m.Or)):
        return [c for x in e.items for c in conditions(x)]
    if isinstance(e, m.Not):
        return conditions(e.item)
    return [e]


def weight(*exprs) -> int:
    """식들을 한 번 셈하는 데 드는 양. 조건 넷에 드는 시간이 항의 쌍 하나를 곱하는 시간쯤이다."""
    return 1 + sum(len(conditions(x)) + len(selected_atoms(x)) for x in exprs) // 4


def size(c: m.Constraint) -> int:
    return weight(c.when, c.require, c.forbid)


def variables_of(e) -> list:
    if isinstance(e, m.Var):
        return [e.name]
    out: list = []
    for x in list(getattr(e, "items", ()) or ()) + list(getattr(e, "args", ()) or ()):
        out += variables_of(x)
    for attr in ("left", "right", "item"):
        if hasattr(e, attr):
            out += variables_of(getattr(e, attr))
    return list(dict.fromkeys(out))


def expressions(doc: m.SesDocument) -> list:
    """제약과, 어디엔가 놓일 수 있는 정의의 규칙들의 식."""
    out = [x for c in doc.constraints for x in (c.when, c.require, c.forbid)]
    for name in occurring(doc):                              # 놓이지 않는 정의는 뜻에 관여하지 않는다. 펼침도 그것을 보지 않는다
        e = doc.entities[name]
        out += [x.rule for x in decompositions(e)]
        for sp in e.specializations.values():
            rule = sp.select
            while rule is not None:
                out.append(rule.when)
                rule = rule.otherwise if isinstance(rule.otherwise, m.SelectRule) else None
    return out


def count_variables(doc: m.SesDocument) -> list:
    """개수를 주는 변수들."""
    return sorted({ma.cardinality.var for e in doc.entities.values() for ma in e.multi_aspects.values() if isinstance(ma.cardinality, m.VarCard)})


def asked_variables(doc: m.SesDocument) -> set:
    """제약과 규칙이 묻거나 개수를 주는 변수들. 변이가 있는지는 다른 변수의 값에 달려 있지 않다."""
    return {v for e in expressions(doc) for v in variables_of(e)}.union(count_variables(doc))


def validate(doc: m.SesDocument, functions=None) -> None:
    """뜻을 정할 수 있는 문서인가. 아니면 AlgebraError 를 낸다. 적재기가 보지 못하는 두 가지다.

    - 조건은 변수의 모든 값에서 값이 있어야 한다. 견줄 수 없는 값을 견주거나, 등록하지 않은 함수를 부르거나,
      함수가 실패하면 안 된다. 그리고나 또는으로 묶여 있어 평가가 닿지 않는 조건도 본다.
    - 제약의 selected 는 어떤 선택에든 있을 수 있는 곳을 가리켜야 한다. 가리키는 곳이 없는 것은 잘못 적은 것이다.
      정의 수준이면 그 정의가 어디엔가 놓일 수 있어야 하고(occurring), 경로 수준이면 그 자리가 있을 수 있고
      거기 놓일 수 있는 구성원 가운데 그 선택 지점을 가진 것이 있어야 한다.
    펼침(unfold.py)도 같은 문서를 거부한다.
    """
    for name in occurring(doc):
        for ma in doc.entities[name].multi_aspects.values():
            if isinstance(ma.cardinality, m.RangeCard) and ma.cardinality.max is None:
                raise AlgebraError(f"multi-aspect {ma.name} 의 개수에 상한이 필요하다")
    for cond in (c for e in expressions(doc) for c in conditions(e)):
        names = variables_of(cond)
        domains = [domain(doc, n) for n in names]
        rows = 1
        for d in domains:
            rows *= len(d)
        if rows <= MAX_ROWS:
            for row in product(*domains):
                value(cond, dict(zip(names, row)), functions)
    placed = set(occurring(doc))
    for c in doc.constraints:
        for x in (c.when, c.require, c.forbid):
            for a in selected_atoms(x):
                if a.path is None:
                    d = a.node.partition("/")[0]
                    if d not in placed:
                        raise AlgebraError(f"selected 가 가리키는 곳이 없다: {a.node}")
                    continue
                hosts = possible_members(doc, tuple(a.path))
                if not hosts:
                    raise AlgebraError(f"selected 가 가리키는 곳이 없다: {'/'.join(a.path)}")
                if all(selected_target(doc, a, y, a.node)[0] is None for y in hosts):
                    raise AlgebraError(f"selected 가 가리키는 선택지가 구성요소 {'/'.join(a.path)} 에 없다: "
                                       f"{a.node or '분해'}={a.choice}")


# ---------------------------------------------------------------------------
# 정의 15. 결정
# ---------------------------------------------------------------------------

class Restriction:
    """결정 집합을 정의 표 위의 제한으로 옮긴 것 (theory.md 7절의 정의 15).

    결정 하나는 가리키는 곳, 선택 지점, 남길 선택지로 이루어진다. 가리키는 곳은 정의 하나(그 정의가 구성원으로
    놓인 모든 자리)이거나 자리 하나(그 자리의 구성원 전부)다. 변이가 결정을 따른다는 것은 다음과 같다.

    - 대안의 결정: 가리킨 구성원이 그 specialization 에서 고른 대안이 남길 것 가운데 있다. 빠진 구성요소에서도 본다.
    - 개수의 결정: 가리킨 구성원이 그 multi-aspect 를 분해로 냈으면 그 개수가 남길 것 가운데 있다.
    - 분해의 결정. 남길 것은 분해의 이름들과 "분해를 내지 않는다"(NO_DECOMPOSITION)다.
      자리를 가리킨 것은 그 자리의 구성요소에 대한 말이다. 빠졌거나 분해가 없으면 따른다. 분해 x 로 나뉘었으면
      x 의 이름이 남길 것에 들 때, 분해를 정하지 못했으면 "분해를 내지 않는다"가 남길 것에 들 때 따른다.
      정의 y 를 가리킨 것은 y 가 빠지지 않은 병합체의 구성원이고 y 의 분해가 모두 가려지지는 않은 자리마다 본다.
      y 가 분해를 내면 그 이름이 남길 것에 들어야 한다. 내지 않으면(밀렸거나 정하지 못했으면) 남길 것에
      "분해를 내지 않는다"가 있거나, 남길 이름의 분해를 y 가 하나도 가지지 않았어야 한다.
    - 변수의 결정: 변수의 값이 남길 것 가운데 있다. 값은 글로 적은 것으로 견준다.

    펼친 나무에서 그 결정이 배제하는 노드를 고르지 않는 변이와 같다(decisions.excluded, theory.md 정리 9).
    펼친 나무의 노드 하나를 가리키는 결정(node)은 여기서 다루지 않는다. 그것은 그 표현에 딸린 주소다.
    결정이 문서에 맞지 않으면(가리키는 곳, 선택 지점, 남길 선택지가 없으면) AlgebraError 를 낸다.
    """

    def __init__(self, doc: m.SesDocument, decisions) -> None:
        self.doc = doc
        self.values: dict = {}        # 변수 이름에서, 남길 값을 글로 적은 집합들로
        self.spec_at: dict = {}       # (정의, specialization)에서 남길 대안의 집합들로
        self.count_at: dict = {}      # (정의, multi-aspect)에서 남길 개수의 집합들로
        self.give_at: dict = {}       # 정의에서 남길 분해의 이름의 집합들로
        self.spec_on: dict = {}       # 자리에서 (specialization, 남길 대안의 집합)들로
        self.count_on: dict = {}      # 자리에서 (multi-aspect, 남길 개수의 집합)들로
        self.give_on: dict = {}       # 자리에서 남길 분해의 이름의 집합들로
        self.bases_of = None          # bases_of(doc). 처음 쓸 때 만든다
        placed = set(occurring(doc))
        for name, values in decisions.variables.items():
            try:
                if not values:
                    raise AlgebraError("specialization 에는 남길 alternative 가 있어야 한다")   # 펼친 쪽과 같은 글
                if name not in doc.variables:
                    raise AlgebraError("결정이 가리키는 선택 지점이 대상에 없다")
                want = {str(v) for v in values}
                missing = want - {str(v) for v in domain(doc, name)}
                if missing:
                    raise AlgebraError(f"남기려는 선택지가 대상에 없다: {sorted(missing)}")
            except AlgebraError as e:
                raise AlgebraError(f"variable/{name}: {e}") from None
            self.values.setdefault(name, []).append(frozenset(want))
        for c in decisions.choose:
            try:
                self._add(c, placed)
            except AlgebraError as e:
                raise AlgebraError(f"{'/'.join(map(str, c.key))}: {e}") from None
        self.positions = set(self.spec_on) | set(self.count_on) | set(self.give_on)

    def _add(self, c, placed: set) -> None:
        bad = c.problems()
        if bad:
            raise AlgebraError("; ".join(bad))
        if c.node is not None:
            raise AlgebraError("펼친 나무의 노드를 가리킨 결정(node)은 정의 표 위에서 계산하지 않는다")
        hosts = ([c.at] if c.at in placed else []) if c.at is not None else possible_members(self.doc, tuple(c.path))
        if not hosts:
            raise AlgebraError("결정이 가리키는 곳이 대상에 없다")
        ents = self.doc.entities
        pos = None if c.at is not None else tuple(c.path)
        if c.specialization is not None:
            want, name = frozenset(c.alternative), c.specialization
            having = [ents[y].specializations[name] for y in hosts if name in ents[y].specializations]
            found = {a for sp in having for a in sp.alternatives}
            table, key, entry = (self.spec_at, (c.at, name), want) if pos is None else (self.spec_on, pos, (name, want))
        elif c.multi_aspect is not None:
            want, name = frozenset(c.count), c.multi_aspect
            having = [ents[y].multi_aspects[name] for y in hosts if name in ents[y].multi_aspects]
            found = {n for ma in having for n in all_counts(self.doc, ma)}
            table, key, entry = (self.count_at, (c.at, name), want) if pos is None else (self.count_on, pos, (name, want))
        else:
            want = frozenset(c.aspect)
            having = [y for y in hosts if decompositions(ents[y])]
            found = {x.name for y in having for x in decompositions(ents[y])}
            if NO_DECOMPOSITION in want:                     # 가리킨 구성원 가운데 분해를 내지 않을 수 있는 것이 있어야 맞는다
                if self.bases_of is None:
                    self.bases_of = bases_of(self.doc)
                bases = None if pos is None else possible_bases(self.doc, pos)
                if any(can_abstain(self.doc, b, y) for y in having for b in self.bases_of.get(y, ()) if bases is None or b in bases):
                    found.add(NO_DECOMPOSITION)
            table, key, entry = (self.give_at, c.at, want) if pos is None else (self.give_on, pos, want)
        if not having:
            raise AlgebraError("결정이 가리키는 선택 지점이 대상에 없다")
        if want - found:
            raise AlgebraError(f"남기려는 선택지가 대상에 없다: {sorted(map(str, want - found))}")
        table.setdefault(key, []).append(entry)

    # 선택 하나가 결정을 따르는가 -------------------------------------------

    def value_ok(self, sigma: dict) -> bool:
        """변수 값이 변수의 결정을 따르는가."""
        return all(str(sigma[name]) in keep for name, keeps in self.values.items() for keep in keeps)

    def alt_ok(self, pos: tuple, d: str, s: str, a: str) -> bool:
        """자리 pos 의 구성원 d 가 specialization s 에서 대안 a 를 골라도 되는가."""
        return all(a in keep for keep in self.spec_at.get((d, s), ())) and \
            all(a in keep for name, keep in self.spec_on.get(pos, ()) if name == s)

    def count_ok(self, pos: tuple, y: str, x: str, n: int) -> bool:
        """자리 pos 의 구성원 y 가 multi-aspect x 를 개수 n 으로 내도 되는가."""
        return all(n in keep for keep in self.count_at.get((y, x), ())) and \
            all(n in keep for name, keep in self.count_on.get(pos, ()) if name == x)

    def kept_counts(self, pos: tuple, y: str, x: str, counts):
        """counts 가운데 count_ok 인 것. 결정이 있으면 결정이 남긴 것만 본다. 범위는 아주 클 수 있다."""
        keeps = [*self.count_at.get((y, x), ()), *(keep for name, keep in self.count_on.get(pos, ()) if name == x)]
        return [n for n in frozenset.intersection(*keeps) if n in counts] if keeps else counts

    def give_ok(self, pos: tuple, y: str, x: str) -> bool:
        """자리 pos 의 구성원 y 가 분해 x 를 그 병합체의 분해로 내도 되는가."""
        return all(x in keep for keep in self.give_at.get(y, ())) and all(x in keep for keep in self.give_on.get(pos, ()))

    def must_give(self, z: str) -> bool:
        """빠지지 않은 병합체에서 분해가 모두 가려지지는 않은 구성원 z 가 분해를 내야 하는가.

        z 를 가리킨 정의의 결정 가운데, 남길 것에 "분해를 내지 않는다"가 없고 z 가 남길 이름의 분해를 가진 것이 있을 때다.
        """
        names = {x.name for x in decompositions(self.doc.entities[z])}
        return any(NO_DECOMPOSITION not in keep and names & keep for keep in self.give_at.get(z, ()))

    def stuck_ok(self, pos: tuple) -> bool:
        """자리 pos 의 구성요소가 분해를 정하지 못해도 되는가. 그 자리를 가리킨 분해의 결정이 모두 "분해를 내지 않는다"를 남긴다."""
        return all(NO_DECOMPOSITION in keep for keep in self.give_on.get(pos, ()))

    def obeys(self, root: str, sigma: dict, kappa: Comp) -> bool:
        """변이 (sigma, kappa) 가 결정을 따르는가. 정의 15 를 구성요소 선택 위에서 그대로 읽은 것이다."""
        if not self.value_ok(sigma):
            return False
        for pos, c in kappa.walk((root,)):
            for mem in c.member.members():
                if not all(self.alt_ok(pos, mem.name, s, sub.name) for s, sub in mem.picks):
                    return False
            if c.state == GONE:
                continue
            if c.state == STUCK and not self.stuck_ok(pos):
                return False
            owners = {y for y, _ in candidates(self.doc, c.member)}
            if any(self.must_give(z) and not (c.state == SPLIT and c.owner == z) for z in owners):
                return False
            if c.state == SPLIT:
                if not self.give_ok(pos, c.owner, c.dec):
                    return False
                if c.count is not None and not self.count_ok(pos, c.owner, c.dec, c.count):
                    return False
        return True


class Semantics:
    """정준 문서의 뜻. 정의 2에서 7을 그대로 옮겼다. checked 는 이 문서를 이미 validate 로 보았다는 뜻이다."""

    def __init__(self, doc: m.SesDocument, functions=None, checked: bool = False) -> None:
        if not checked:
            validate(doc, functions)
        self.doc, self.functions = doc, functions
        self.root = doc.root.name
        self.names = list(doc.variables)
        self.asked: Optional[dict] = None         # 셈이 물은 규칙과 개수를 물은 순서대로 적는 곳(Evaluator.terms)

    def truth(self, rule: m.Expr, sigma: dict) -> bool:
        """규칙이 맞는가."""
        out = bool(value(rule, sigma, self.functions))
        if self.asked is not None:
            self.asked[id(rule)] = rule, out
        return out

    # 변수 --------------------------------------------------------------

    def assignments(self) -> Iterator[dict]:
        for values in product(*(domain(self.doc, n) for n in self.names)):
            yield dict(zip(self.names, values))

    # 정의 2. 병합체 선택 -------------------------------------------------

    def alternatives(self, sp: m.Specialization, sigma: dict) -> list:
        """선택 규칙이 정하는 대안. 규칙이 정하지 않으면 모든 대안이다."""
        rule = sp.select
        while rule is not None:
            if self.truth(rule.when, sigma):
                return [rule.then]
            if isinstance(rule.otherwise, m.SelectRule):
                rule = rule.otherwise
            elif rule.otherwise is None:
                break
            else:
                return [rule.otherwise]
        return list(sp.alternatives)

    def members(self, d: str, sigma: dict) -> list:
        ent = self.doc.entities[d]
        options = [[(sp.name, sub) for alt in self.alternatives(sp, sigma) for sub in self.members(alt, sigma)]
                   for sp in ent.specializations.values()]
        return [Member(d, tuple(combo)) for combo in product(*options)]

    def removed(self, mu: Member) -> bool:
        return any(self.doc.entities[y].stereotype == m.Stereotype.VOID for y in mu.names())

    def owners(self, mu: Member) -> list:
        return [y for y in mu.names() if decompositions(self.doc.entities[y])]

    # 정의 3. 병합체의 분해 -----------------------------------------------

    def hidden(self, mu: Member) -> set:
        return hidden(self.doc, mu)

    def candidates(self, mu: Member) -> list:
        return candidates(self.doc, mu)

    def outcomes(self, mu: Member, sigma: dict) -> tuple:
        """(Dec, Amb). Dec 는 후보 가운데 규칙이 없거나 규칙이 참인 것들이다. Amb 는 후보가 있는데 Dec 가 빈 것이다."""
        cand = self.candidates(mu)
        dec = [(y, x) for y, x in cand if x.rule is None or self.truth(x.rule, sigma)]
        return dec, bool(cand) and not dec

    def counts(self, ma: m.MultiAspect, sigma: dict):
        card = ma.cardinality
        if isinstance(card, m.Fixed):
            return [card.n]
        if isinstance(card, m.VarCard):
            if self.asked is not None:
                self.asked[card.var] = card.var, sigma[card.var]
            return [sigma[card.var]]
        if card.max is None:
            raise AlgebraError(f"multi-aspect {ma.name} 의 개수에 상한이 필요하다")
        return range(card.min, card.max + 1)

    # 정의 4. 구성요소 선택 -----------------------------------------------

    def selections(self, d: str, sigma: dict, memo: Optional[dict] = None) -> list:
        memo = {} if memo is None else memo
        if d in memo:
            return memo[d]
        out: list = []
        for mu in self.members(d, sigma):
            if self.removed(mu):
                out.append(Comp(mu, GONE))
                continue
            if not self.candidates(mu):
                out.append(Comp(mu, ATOM))                     # 분해를 가진 구성원이 없거나 모두 가려졌다
                continue
            dec, ambiguous = self.outcomes(mu, sigma)
            if ambiguous:
                out.append(Comp(mu, STUCK))                    # 후보는 있는데 규칙이 모두 거짓이다
            for y, x in dec:
                if isinstance(x, m.Aspect):
                    names = [p.part_name for p in x.parts]
                    for combo in product(*(self.selections(p.def_name, sigma, memo) for p in x.parts)):
                        out.append(Comp(mu, SPLIT, y, x.name, None, tuple(zip(names, combo))))
                    continue
                for n in self.counts(x, sigma):
                    names = [replica_name(x, i, n) for i in range(n)]
                    # 개수가 0 이면 부분의 정의를 보지 않는다. 놓이지 않는 정의는 뜻에 관여하지 않는다
                    below = self.selections(x.part.def_name, sigma, memo) if n else []
                    for combo in product(below, repeat=n):
                        out.append(Comp(mu, SPLIT, y, x.name, n, tuple(zip(names, combo))))
        memo[d] = out
        return out

    # 정의 5. 한 선택들 ---------------------------------------------------

    def choices(self, kappa: Comp) -> set:
        """(구성요소 경로, 종류, 정의, 묶음, 선택지)들. 종류는 spec, aspect, count 다.

        대안을 고른 것은 빠진 구성요소에서도 한 선택이다. 분해와 개수는 분해를 고른 구성요소에만 있다.
        """
        out = set()
        for pos, c in kappa.walk((self.root,)):
            for mem in c.member.members():
                for s, sub in mem.picks:
                    out.add((pos, "spec", mem.name, s, sub.name))
            if c.state == SPLIT:
                out.add((pos, "aspect", c.owner, "", c.dec))
                if c.count is not None:
                    out.add((pos, "count", c.owner, c.dec, c.count))
        return out

    # 정의 6, 7. 제약과 변이 -----------------------------------------------

    def holds(self, e: Optional[m.Expr], sigma: dict, made: set) -> bool:
        """제약의 식. made 는 choices 가 낸 것이다."""
        if e is None:
            return True
        if isinstance(e, m.And):
            return all(self.holds(x, sigma, made) for x in e.items)
        if isinstance(e, m.Or):
            return any(self.holds(x, sigma, made) for x in e.items)
        if isinstance(e, m.Not):
            return not self.holds(e.item, sigma, made)
        if isinstance(e, m.Selected):
            if e.path is None:
                d, _, group = e.node.partition("/")
                kind, choice = selected_target(self.doc, e, d, group)
                return any(k == kind and y == d and g == group and c == choice for _, k, y, g, c in made)
            want = tuple(e.path)
            for pos, k, y, g, c in made:
                if pos != want:
                    continue
                kind, choice = selected_target(self.doc, e, y, e.node)
                if kind is not None and k == kind and (g, c) == ((e.node, choice) if kind != "aspect" else ("", choice)):
                    return True
            return False
        return bool(value(e, sigma, self.functions))

    def satisfied(self, c: m.Constraint, sigma: dict, made: set) -> bool:
        if not self.holds(c.when, sigma, made):
            return True
        return (c.require is None or self.holds(c.require, sigma, made)) \
            and (c.forbid is None or not self.holds(c.forbid, sigma, made))

    def variants(self) -> Iterator[tuple]:
        """Var(D): 제약을 만족하는 (변수 값, 뿌리의 구성요소 선택)."""
        late = [c for c in self.doc.constraints
                if any(selected_atoms(x) for x in (c.when, c.require, c.forbid))]
        early = [c for c in self.doc.constraints if c not in late]
        for sigma in self.assignments():
            if not all(self.satisfied(c, sigma, set()) for c in early):
                continue
            for kappa in self.selections(self.root, sigma):
                if not late or all(self.satisfied(c, sigma, self.choices(kappa)) for c in late):
                    yield sigma, kappa

    def well_formed(self, kappa: Comp) -> bool:
        """핵 적격: 뿌리가 빠지지 않았고 분해를 정할 수 없는 구성요소가 없다."""
        return kappa.state != GONE and all(c.state != STUCK for _, c in kappa.walk((self.root,)))

    # 정리 5. 펼친 나무에서의 표현 -------------------------------------------

    def nodes(self, sigma: dict, kappa: Comp) -> frozenset:
        """그 변이가 펼친 나무에서 고르는 노드들.

        병합체의 구성원 가운데 분해를 가진 것은 저마다 하나를 고른다(theory.md 정의 11). 빠진 구성요소의 구성원은
        "빠짐"(-)을, 분해를 낸 구성원은 그 분해를 고른다. 나머지 가운데 분해가 모두 가려진 구성원은 "가려짐"(^)을,
        다른 구성원이 분해를 냈으면 "밀림"(~)을, 분해를 정하지 못했으면 "정하지 못함"(?)을 고른다.
        """
        out = set()
        for name, v in sigma.items():
            out |= {(self.root, "$" + name), (self.root, "$" + name, str(v))}

        def member(mu: Member, at: tuple, c: Comp, cand: set) -> None:
            out.add(at)
            ent = self.doc.entities[mu.name]
            if decompositions(ent):
                if c.state == GONE:
                    out.add(at + ("-",))
                elif mu.name not in cand:
                    out.add(at + ("^",))
                elif c.state == SPLIT and c.owner == mu.name:
                    a = at + (c.dec if c.count is None else f"{c.dec}[{c.count}]",)
                    out.add(a)
                    for part, sub in c.parts:
                        comp(sub, a + (part,))
                else:
                    out.add(at + ("~" if c.state == SPLIT else "?",))
            for s, sub in mu.picks:
                out.add(at + (s,))
                member(sub, at + (s, sub.name), c, cand)

        def comp(c: Comp, at: tuple) -> None:
            member(c.member, at, c, {y for y, _ in self.candidates(c.member)})

        comp(kappa, (self.root,))
        return frozenset(out)

    # 정의 8. 실현 구조 ---------------------------------------------------

    def shape(self, kappa: Comp):
        """핵 적격인 변이의 구조 (정의 8): (합쳐진 정의들, 고른 분해, 부분들).

        고른 분해는 (그것을 낸 구성원, 분해의 이름)이고, 분해가 없는 구성요소에서는 None 이다.
        부분들은 적힌 순서의 (이름, 그 부분의 구조)다. 빠진 부분은 이름만 남고 구조의 자리에 None 이 온다.
        빠진 부분의 이름을 남기는 까닭은 결합이 그것을 보기 때문이다. 개수 2 에서 둘째 복제본이 빠진 것과
        개수 1 은 살아 있는 부분이 같아도 결합이 다르다. multi-aspect 의 개수는 부분의 수다.
        """
        if kappa.state == GONE:
            return None
        kids = tuple((name, self.shape(c)) for name, c in kappa.parts)
        chosen = (kappa.owner, kappa.dec) if kappa.state == SPLIT else None
        return tuple(sorted(kappa.member.names())), chosen, kids


def live_shape(shape):
    """구조에서 고른 분해의 이름과 빠진 부분을 잊은 것: (합쳐진 정의들, 살아 있는 부분들).

    문헌의 절차가 내는 구조에는 그 둘이 없다. 그것과 견줄 때 쓴다.
    """
    names, _, kids = shape
    return names, tuple((name, live_shape(k)) for name, k in kids if k is not None)


# ---------------------------------------------------------------------------
# 정리 3. 열거하지 않는 계산
#
# 값은 "본 것들의 집합에서 (개수, 일어난 일들)로 가는 사전"이다. 본 것은 제약이 묻는 선택(selected)과,
# 부적격을 뜻하는 표지 ILL 이다. 개수는 본 것이 정확히 그 집합인 구성요소 선택의 수이고, 일어난 일들은
# 그 선택들 가운데 하나에서라도 일어난 일(대안, 분해, 개수의 선택과 부적격의 원인)의 집합이다.
# 두 값의 곱은 본 것의 합집합끼리 개수를 곱하고 일을 합친 것이고, 합은 개수를 더하고 일을 합친 것이다.
# 개수가 0 인 항은 두지 않는다. 이것은 교환 반환을 이루고(theory.md 4절), 변이의 집합에 대한 합이
# 이 반환에서 정의 표 위의 식으로 계산된다. 일을 따라가지 않을 때는 일의 자리에 None 을 둔다.
# ---------------------------------------------------------------------------

ILL = ("ill",)
ROOT_GONE = ("root-gone",)
ONE = {frozenset(): (1, None)}                 # 일을 따라가지 않는 계산의 1
ONE_LIVE = {frozenset(): (1, frozenset())}     # 일을 따라가는 계산의 1


def c_add(a: tuple, b: tuple) -> tuple:
    return a[0] + b[0], (None if a[1] is None else a[1] | b[1])


def c_mul(a: tuple, b: tuple) -> tuple:
    return a[0] * b[0], (None if a[1] is None else a[1] | b[1])


def p_add(a: dict, b: dict) -> dict:
    out = dict(a)
    for k, v in b.items():
        out[k] = c_add(out[k], v) if k in out else v
    return out


def p_mul(a: dict, b: dict) -> dict:
    if a is ONE or a is ONE_LIVE:
        return b
    if b is ONE or b is ONE_LIVE:
        return a
    out: dict = {}
    for ka, va in a.items():
        for kb, vb in b.items():
            k = ka | kb
            v = c_mul(va, vb)
            out[k] = c_add(out[k], v) if k in out else v
    return out


def p_pow(a: dict, n: int, one: dict, mul=p_mul) -> dict:
    out, base = one, a
    while n:
        if n & 1:
            out = mul(out, base)
        n >>= 1
        if n:
            base = mul(base, base)
    return out


def p_seen(a: dict, atoms=(), events=()) -> dict:
    """모든 항이 atoms 를 보았고 그 선택들에서 events 가 일어났다고 적는다."""
    atoms, events = frozenset(atoms), frozenset(events)
    if not atoms and not events:
        return a
    out: dict = {}
    for k, (n, live) in a.items():
        v = (n, None if live is None else live | events)
        out[k | atoms] = c_add(out[k | atoms], v) if (k | atoms) in out else v
    return out


def prefixes(paths) -> set:
    """경로들과 그 앞부분들."""
    return {q[:i] for q in paths for i in range(1, len(q) + 1)}


def named_places(doc: m.SesDocument, paths=()) -> set:
    """문서의 제약이 이름으로 부른 자리와 paths, 그리고 그 위의 자리들. 이 자리들은 같은 정의가 놓인 다른 자리와
    따로 본다. Evaluator 의 focus 와 같은 집합이다(paths 는 결정이 가리킨 자리들)."""
    asked = {tuple(a.path) for c in doc.constraints for x in (c.when, c.require, c.forbid) for a in selected_atoms(x)
             if a.path is not None}
    return prefixes(asked | {tuple(p) for p in paths})


class Evaluator:
    """정의 표 위에서 변이에 대한 합을 구한다. 변이를 열거하지 않는다.

    live 가 참이면 변이들에서 일어난 일(어떤 선택지가 쓰였는가, 어디서 분해를 정할 수 없는가)도 함께 모은다.
    work 는 변이가 있는지만 물을 때(witness, direct._Search) 준다. 셈의 양이 work 를 넘으면 TooMuchWork 를 낸다. 제약이 묻는 선택이 많으면
    변수 값의 조합이 하나여도 항이 아주 많을 수 있다. 그때 항의 개수는 변이의 수가 아니다. 0 이 아닌지만 맞다. 아무도 묻지 않는
    변수의 값도 하나만 남긴다.
    """

    def __init__(self, doc: m.SesDocument, functions=None, live: bool = False, decisions=None, work: Optional[int] = None,
                 checked: bool = False) -> None:
        self.work = work                          # 남은 한도
        self.mul = p_mul if work is None else self._mul
        self.sem = Semantics(doc, functions, checked)
        self.doc = doc
        self.rest = Restriction(doc, decisions) if decisions is not None else None   # 결정을 따르는 변이만 센다
        self.one = ONE_LIVE if live else ONE
        self.live = live
        self.late, self.early = [], []            # 선택을 묻는 제약과 변수만 보는 제약
        for c in doc.constraints:
            (self.late if any(selected_atoms(x) for x in (c.when, c.require, c.forbid)) else self.early).append(c)
        atoms = [a for c in self.late for x in (c.when, c.require, c.forbid) for a in selected_atoms(x)]
        self.by_def: dict = {}                    # (종류, 정의, 묶음, 선택지)에서 그것을 묻는 selected 들로
        self.by_path: dict = {}                   # 구성요소 경로에서 그 자리를 묻는 selected 들로
        for a in atoms:
            if a.path is None:
                d, _, group = a.node.partition("/")
                kind, choice = selected_target(doc, a, d, group)
                self.by_def.setdefault((kind, d, group if kind != "aspect" else "", choice), set()).add(a)
            else:
                self.by_path.setdefault(tuple(a.path), set()).add(a)
        # 그 자리에서만 달리 셈해야 하는 자리들: 그 자리를 묻는 selected 가 있거나 그 자리를 가리킨 결정이 있다
        self.sites = set(self.by_path) | (self.rest.positions if self.rest else set())
        # 변수마다 볼 값들. 결정이 남긴 값과, 그 변수 하나만 보는 제약을 통과하는 값만 남긴다. 변수 값의 조합을
        # 늘어놓기 전에 줄이기 위해서다. 변수 둘 이상을 보는 제약은 조합마다 본다
        self.space: dict = {}
        for name in doc.variables:
            values = domain(doc, name)
            for keep in self.rest.values.get(name, ()) if self.rest else ():
                values = [v for v in values if str(v) in keep]
            for c in self.early:
                if all(variables_of(x) in ([], [name]) for x in (c.when, c.require, c.forbid) if x is not None):
                    if work is not None:
                        self.work -= len(values) * size(c)
                    values = [v for v in values if self.sem.satisfied(c, {name: v}, set())]
            self.space[name] = values
        if work is not None and self.assignment_count() > 1:
            asked = asked_variables(doc)
            self.space = {name: values if name in asked else values[:1] for name, values in self.space.items()}
        self.focus = prefixes(self.sites)         # 따로 계산해야 하는 자리들
        self.tree, self.stored = [], 0            # 앞서 센 것들(terms)과 거기 든 것의 수
        self.contested = False                    # 서로 다른 구성원의 분해가 함께 Dec 에 든 구성요소를 만났는가. live 일 때만 본다
        self.below: dict = {}                     # 따로 계산해야 하는 자리에서, 그 바로 아래의 그런 자리의 이름들로
        for q in self.focus:
            if len(q) > 1:
                self.below.setdefault(q[:-1], set()).add(q[-1])

    def spend(self, n: int) -> None:
        self.work -= n
        if self.work < 0:
            raise TooMuchWork()

    def _mul(self, a: dict, b: dict) -> dict:
        """곱한 뒤 개수를 1 로 줄인다. 복제본이 많으면 개수가 수만 자리의 수가 된다."""
        self.spend(len(a) * len(b))
        return {k: (1, live) for k, (_, live) in p_mul(a, b).items()}

    # 한 선택이 보게 하는 것 ------------------------------------------------

    def seen(self, pos: tuple, kind: str, d: str, group: str, choice) -> frozenset:
        out = set(self.by_def.get((kind, d, group, choice), ()))
        for a in self.by_path.get(pos, ()):
            k, c = selected_target(self.doc, a, d, a.node)
            if k is not None and k == kind and (group, choice) == ((a.node, c) if k != "aspect" else ("", c)):
                out.add(a)
        return frozenset(out)

    def mark(self, p: dict, pos: tuple, kind: str, d: str, group: str, choice) -> dict:
        """그 선택을 한 항들에, 제약이 묻는 것과 일어난 일을 적는다."""
        return p_seen(p, self.seen(pos, kind, d, group, choice), [(kind, d, group, choice)] if self.live else ())

    def ill(self, event: tuple) -> dict:
        return {frozenset([ILL]): (1, frozenset([event]) if self.live else None)}

    # 병합체: (빠졌는가, 후보, 아래의 redefines)에서 값으로 --------------------------

    def cluster(self, d: str, pos: tuple, sigma: dict, memo: dict) -> dict:
        # 대안의 선택이 보게 하는 것과 금해지는 것은 그 자리를 가리키는 selected 나 결정이 있을 때만 자리에 달려 있다
        key = ("cluster", d, pos if pos in self.sites else None)
        if key not in memo:
            memo[key] = self._cluster(d, pos, sigma, memo)
        return memo[key]

    def _cluster(self, d: str, pos: tuple, sigma: dict, memo: dict) -> dict:
        ent = self.doc.entities[d]
        acc = {(ent.stereotype == m.Stereotype.VOID, frozenset(), frozenset(), frozenset()): self.one}
        for sp in ent.specializations.values():
            options: dict = {}
            for alt in self.sem.alternatives(sp, sigma):
                if self.work is not None:
                    self.spend(1)
                if self.rest and not self.rest.alt_ok(pos, d, sp.name, alt):
                    continue                             # 결정이 금한 대안: 무게 0
                for s, p in self.cluster(alt, pos, sigma, memo).items():
                    q = self.mark(p, pos, "spec", d, sp.name, alt)
                    options[s] = p_add(options[s], q) if s in options else q
            nxt: dict = {}
            for (g1, o1, r1, h1), p1 in acc.items():
                for (g2, o2, r2, h2), p2 in options.items():
                    key = (g1 or g2, o1 | o2, r1 | r2, h1 | h2)
                    q = self.mul(p1, p2)
                    nxt[key] = p_add(nxt[key], q) if key in nxt else q
            acc = nxt
        # d 자신의 분해 가운데 아래의 구성원이 가리지 않은 것이 후보에 든다. 위로는 d 의 redefines 를 더해 넘긴다.
        # 분석할 때는(live) 가려진 분해도 적어 둔다. 늘 가려지는 분해를 죽은 선택지로 알리는 데 쓴다
        mine, red = decompositions(ent), redefined(ent)
        out: dict = {}
        for (g, o, r, h), p in acc.items():
            shown = {(d, x.name) for x in mine if not hides(r, x.name)}
            hid = h | {(d, x.name) for x in mine if hides(r, x.name)} if self.live else h
            key = (g, o | shown, r | red, hid)
            out[key] = p_add(out[key], p) if key in out else p
        return out

    # 구성요소 ----------------------------------------------------------------

    def comp(self, d: str, pos: tuple, sigma: dict, memo: dict) -> dict:
        # 이 자리 아래를 따로 묻는 제약이 없으면 정의마다 한 번만 센다. 있으면 자리마다 한 번 센다
        key = (d, pos) if pos in self.focus else d
        if key not in memo:
            memo[key] = self._comp(d, pos, sigma, memo)
        return memo[key]

    def decided(self, cand: frozenset, sigma: dict, memo: dict) -> tuple:
        """후보 (구성원, 분해의 이름)들에서 (Dec, Amb). 정의 3 그대로다."""
        key = ("dec", cand)
        if key not in memo:
            ents = self.doc.entities
            pairs = sorted(cand)
            fams = [(y, next(x for x in decompositions(ents[y]) if x.name == n)) for y, n in pairs]
            dec = [(y, x) for y, x in fams if x.rule is None or self.sem.truth(x.rule, sigma)]
            memo[key] = dec, bool(fams) and not dec
        return memo[key]

    def _comp(self, d: str, pos: tuple, sigma: dict, memo: dict) -> dict:
        total: dict = {}
        merged: dict = {}                            # 아래의 redefines 는 구성요소에서는 쓰이지 않는다. 묶음을 합친다
        for (gone, cand, _, hid), p in self.cluster(d, pos, sigma, memo).items():
            key = (gone, frozenset() if gone else cand)
            if hid and not gone:
                p = p_seen(p, (), [("hidden", *z) for z in hid])
            merged[key] = p_add(merged[key], p) if key in merged else p
        for (gone, cand), p in merged.items():
            owners = sorted({y for y, _ in cand})    # 후보를 가진 구성원들
            if gone:
                body = self.ill(ROOT_GONE) if len(pos) == 1 else self.one     # 뿌리가 빠지면 부적격이다
            elif not cand:
                body = self.one                      # 분해를 가진 구성원이 없거나 모두 가려졌다
            else:
                dec, ambiguous = self.decided(cand, sigma, memo)
                limit = self.rest
                bound = [z for z in owners if limit.must_give(z)] if limit else []   # 정의의 결정이 분해를 내라고 한 구성원들
                # 분해를 정하지 못한다. 분해를 내야 하는 구성원이 있거나 자리의 결정이 금하면 무게 0 이다
                stuck_ok = ambiguous and not bound and (limit is None or limit.stuck_ok(pos))
                body = self.ill(("stuck", d, tuple(owners))) if stuck_ok else {}
                # 서로 다른 구성원의 분해가 함께 Dec 에 들었으면 그 Dec 다. 열린 선택(open_pairs)을 찾는 데 쓴다
                rivals = frozenset((y, x.name) for y, x in dec) if self.live and len({y for y, _ in dec}) > 1 else None
                self.contested = self.contested or rivals is not None
                place = pos if pos in self.focus else None
                for y, x in dec:
                    if limit and (any(z != y for z in bound) or not limit.give_ok(pos, y, x.name)):
                        continue                         # 결정이 금한 분해: 무게 0
                    pushed = [("pushed", *z) for z in cand if z[0] != y] if self.live else ()   # 분해를 내지 않은 구성원의 후보들
                    if rivals is not None:                   # 쌍마다 적으면 일의 수가 분해의 수의 제곱이 된다. Dec 를 통째로 적는다
                        pushed = [*pushed, ("beside", place, (y, x.name), rivals)]
                    if isinstance(x, m.Aspect):
                        inner = self.one
                        for part in x.parts:
                            inner = self.mul(inner, self.comp(part.def_name, pos + (part.part_name,), sigma, memo))
                        body = p_add(body, p_seen(self.mark(inner, pos, "aspect", y, "", x.name), (), pushed))
                        continue
                    # 복제본들은 서로 같다. 따로 세야 하는 자리의 복제본만 하나씩 세고 나머지는 거듭제곱한다.
                    # 그런 자리가 없으면 복제본의 이름을 만들지도 않는다. 개수가 이어지면 앞의 거듭제곱을 이어 쓴다
                    watched = self.below.get(pos, ())
                    one = None                               # 복제본 하나의 값. 개수가 0 뿐이면 구하지 않는다
                    power, at = self.one, 0
                    counts = self.sem.counts(x, sigma)
                    for n in sorted(limit.kept_counts(pos, y, x.name, counts) if limit else counts):    # 결정이 금한 개수: 무게 0
                        if watched:
                            # 따로 세야 하는 이름 가운데 이 개수에서 복제본인 것. 복제본의 이름을 늘어놓지 않는다
                            special = [nm for nm in sorted(watched) if replica_index(x, nm, n) is not None]
                            inner = self.one
                            for nm in special:
                                inner = self.mul(inner, self.comp(x.part.def_name, pos + (nm,), sigma, memo))
                            if len(special) < n:
                                rest = self.comp(x.part.def_name, pos + ("",), sigma, memo)
                                inner = self.mul(inner, p_pow(rest, n - len(special), self.one, self.mul))
                        else:
                            if n > at:
                                if one is None:
                                    one = self.comp(x.part.def_name, pos + ("",), sigma, memo)
                                power, at = self.mul(power, p_pow(one, n - at, self.one, self.mul)), n
                            inner = power
                        inner = self.mark(inner, pos, "count", y, x.name, n)
                        body = p_add(body, p_seen(self.mark(inner, pos, "aspect", y, "", x.name), (), pushed))
            q = self.mul(p, body)
            total = p_add(total, q) if total else q
        return total

    # 뿌리 --------------------------------------------------------------------

    def roots(self):
        """제약(변수만 보는 것)을 통과한 변수 값마다, 제약을 만족하는 항들: (변수 값, [(본 것, 개수, 일들)]).

        변수의 결정은 space 를 만들 때 이미 걸렀다.
        """
        sem = self.sem
        for sigma in self.assignments():
            if not all(sem.satisfied(c, sigma, set()) for c in self.early):
                continue
            yield sigma, [(seen, n, live) for seen, (n, live) in self.comp(sem.root, (sem.root,), sigma, {}).items()
                          if all(self._satisfied(c, sigma, seen) for c in self.late)]

    def terms(self, sigma: dict) -> dict:
        """뿌리의 항들. 규칙과 개수의 답이 모두 같았던 변수 값이 앞에 있었으면 그때 센 것을 낸다. work 를 준 셈에서 쓴다.

        셈이 다음에 무엇을 묻는가는 앞의 답들에만 달려 있다. 그래서 물은 것과 답을 나무로 적어 두고 따라간다. 셈이 묻지 않을 규칙은
        여기서도 셈하지 않는다. 그런 규칙은 많을 수 있고, 그 변수 값에서 실패할 수도 있다. 마디는 [물은 것, 드는 양, {답: 마디}]이거나
        [None, 항들]이고, 아직 가 보지 않은 것은 비어 있다.
        """
        node, known = self.tree, 0
        while node and node[0] is not None:
            what, cost, after = node
            self.spend(cost)
            node = after.setdefault(sigma[what] if isinstance(what, str) else self.sem.truth(what, sigma), [])
            known += 1
        if node:
            return node[1]
        self.sem.asked = asked = {}
        try:
            terms = self.comp(self.sem.root, (self.sem.root,), sigma, {})
        finally:
            self.sem.asked = None
        if self.stored > STORED:
            self.tree, self.stored = [], 0
            node, known = self.tree, 0
        for what, answer in list(asked.values())[known:]:
            cost = 1 if isinstance(what, str) else weight(what)
            self.spend(cost)
            node += [what, cost, {answer: []}]
            node = node[2][answer]
        node += [None, terms]
        self.stored += sum(1 + len(seen) for seen in terms) + len(asked) - known
        return terms

    def witness(self) -> list:
        """제약을 만족하는 변이가 있는 첫 변수 값의 조합 하나를 담은 목록. 그런 조합이 없으면 빈 목록이다. work 를 준 셈에서 쓴다."""
        early, late = sum(map(size, self.early)), sum(map(size, self.late))
        for sigma in self.assignments():
            self.spend(1 + early)
            if all(self.sem.satisfied(c, sigma, set()) for c in self.early):
                for seen in self.terms(sigma):
                    self.spend(1 + late)
                    if all(self._satisfied(c, sigma, seen) for c in self.late):
                        return [sigma]
        return []

    def assignments(self) -> Iterator[dict]:
        """돌아볼 변수 값들. 결정과, 변수 하나만 보는 제약으로 줄인 값들의 조합이다."""
        names = list(self.space)
        for values in product(*(self.space[n] for n in names)):
            yield dict(zip(names, values))

    def assignment_count(self) -> int:
        """돌아볼 변수 값의 조합의 수."""
        total = 1
        for values in self.space.values():
            total *= len(values)
        return total

    def per_assignment(self):
        """(변수 값, 변이 수, 적격 변이 수)들. 제약을 어기는 변이는 세지 않는다."""
        for sigma, terms in self.roots():
            yield sigma, sum(n for _, n, _ in terms), sum(n for seen, n, _ in terms if ILL not in seen)

    def _satisfied(self, c: m.Constraint, sigma: dict, seen: frozenset) -> bool:
        def holds(e) -> bool:
            if e is None:
                return True
            if isinstance(e, m.And):
                return all(holds(x) for x in e.items)
            if isinstance(e, m.Or):
                return any(holds(x) for x in e.items)
            if isinstance(e, m.Not):
                return not holds(e.item)
            if isinstance(e, m.Selected):
                return e in seen
            return bool(value(e, sigma, self.sem.functions))

        if not holds(c.when):
            return True
        return (c.require is None or holds(c.require)) and (c.forbid is None or not holds(c.forbid))

    def count(self) -> tuple:
        """(변이 수, 적격 변이 수)."""
        total = wf = 0
        for _, n, w in self.per_assignment():
            total += n
            wf += w
        return total, wf


def count(doc: m.SesDocument, functions=None, decisions=None) -> tuple:
    """(변이 수, 핵 적격 변이 수). 변이를 열거하지 않는다. 결정 집합을 주면 그것을 따르는 변이만 센다."""
    return Evaluator(doc, functions, decisions=decisions).count()


# ---------------------------------------------------------------------------
# 족 수준의 분석 (핵). 변이를 열거하지 않는다
# ---------------------------------------------------------------------------

def reachable(doc: m.SesDocument) -> list:
    """뿌리에서 쓰임 관계로 닿는 정의들. 문서에 적힌 순서."""
    seen, stack = set(), [doc.root.name]
    while stack:
        name = stack.pop()
        if name in seen:
            continue
        seen.add(name)
        e = doc.entities[name]
        stack += [p.def_name for a in e.aspects.values() for p in a.parts]
        stack += [ma.part.def_name for ma in e.multi_aspects.values()]
        stack += [alt for sp in e.specializations.values() for alt in sp.alternatives]
    return [name for name in doc.entities if name in seen]


def points(doc: m.SesDocument) -> list:
    """문서가 적은 선택 지점들: (종류, 정의 또는 변수, 묶음, 선택지들). 뿌리에서 닿는 정의의 것만.

    종류는 variable, spec, aspect, count 다. 선택지가 하나뿐인 것도 든다.
    """
    out = [("variable", name, "", tuple(domain(doc, name))) for name in doc.variables]
    for name in reachable(doc):
        e = doc.entities[name]
        for sp in e.specializations.values():
            out.append(("spec", name, sp.name, tuple(sp.alternatives)))
        if decompositions(e):
            out.append(("aspect", name, "", tuple(x.name for x in decompositions(e))))
        for ma in e.multi_aspects.values():
            card = ma.cardinality
            counts = [card.n] if isinstance(card, m.Fixed) else domain(doc, card.var) if isinstance(card, m.VarCard) \
                else [] if card.max is None else list(range(card.min, card.max + 1))
            out.append(("count", name, ma.name, tuple(counts)))
    return out


def declared(doc: m.SesDocument) -> list:
    """문서가 적은 선택지들: (종류, 정의, 묶음, 선택지). 변수의 값은 들지 않는다."""
    return [(kind, owner, group, option) for kind, owner, group, options in points(doc) if kind != "variable"
            for option in options]


class TooMuchWork(Exception):
    """한도를 준 셈이 그 한도를 넘었다 (Evaluator 의 work)."""


class TooManyAssignments(Exception):
    """돌아볼 변수 값의 조합이 한도보다 많다. 그 수를 담는다."""

    def __init__(self, count: int) -> None:
        super().__init__(count)
        self.count = count


@dataclass
class Family:
    """문서의 족에 대해 정의 표 위에서 구한 것."""
    assignments: int                  # 변수만 보는 제약을 통과한 변수 값의 수
    variants: int                     # 변이의 수
    wellformed: int                   # 핵 적격인 변이의 수
    live: frozenset                   # 어떤 변이에서 일어난 일들
    live_wf: frozenset                # 어떤 핵 적격 변이에서 일어난 일들
    values: dict                      # 변수 이름에서 (변이가 있는 값들, 핵 적격 변이가 있는 값들)로
    examples: dict                    # 부적격의 원인(ROOT_GONE 또는 ("stuck", 정의, 주인들))에서 그것이 일어난 변수 값 하나로
    open_pairs: dict = field(default_factory=dict)       # 서로 다른 구성원의 분해 둘이 함께 남은 곳. mutual 의 꼴
    open_pairs_wf: dict = field(default_factory=dict)    # 핵 적격인 변이만 보았을 때의 그것
    named: frozenset = frozenset()                       # 그때 따로 본 자리들(named_places)

    def dead(self, doc: m.SesDocument) -> list:
        """핵 적격인 변이에 나타나지 않는 선택지: (종류, 정의, 묶음, 선택지, 어떤 변이에는 나타나는가)."""
        out = [c + (c in self.live,) for c in declared(doc) if c not in self.live_wf]
        for name in doc.variables:
            some, good = self.values.get(name, (set(), set()))
            out += [("variable", name, "", v, v in some) for v in domain(doc, name) if v not in good]
        return out


def analyze(doc: m.SesDocument, functions=None, decisions=None, max_assignments: Optional[int] = None) -> Family:
    """변이 수, 핵 적격 변이 수, 살아 있는 선택지, 분해를 정할 수 없는 곳. 변이를 열거하지 않는다.

    결정 집합을 주면 그것을 따르는 변이들에 대해 같은 것을 낸다. max_assignments 를 주면, 돌아볼 변수 값의
    조합이 그보다 많을 때 TooManyAssignments 를 낸다. 조합은 결정과 변수 하나만 보는 제약으로 줄인 뒤에 센다.
    """
    ev = Evaluator(doc, functions, live=True, decisions=decisions)
    if max_assignments is not None and ev.assignment_count() > max_assignments:
        raise TooManyAssignments(ev.assignment_count())
    assignments = variants = wellformed = 0
    live, live_wf = set(), set()
    values = {name: (set(), set()) for name in doc.variables}
    examples: dict = {}
    pairs: dict = {}
    pairs_wf: dict = {}
    for sigma, terms in ev.roots():
        assignments += 1
        beside, beside_wf = set(), set()
        for seen, n, events in terms:
            if ev.contested:                         # 열린 선택을 찾는 데 쓰는 것은 일어난 일에 넣지 않는다
                apart = {e for e in events if e[0] == "beside"}
                events = events - apart
                beside |= apart
                if ILL not in seen:
                    beside_wf |= apart
            variants += n
            live |= events
            for name, v in sigma.items():
                values[name][0].add(v)
            if ILL in seen:
                for e in events:
                    if e == ROOT_GONE or e[0] == "stuck":
                        examples.setdefault(e, dict(sigma))
            else:
                wellformed += n
                live_wf |= events
                for name, v in sigma.items():
                    values[name][1].add(v)
        mutual(beside, sigma, pairs)
        mutual(beside_wf, sigma, pairs_wf)
    return Family(assignments, variants, wellformed, frozenset(live), frozenset(live_wf), values, examples, pairs, pairs_wf,
                  frozenset(ev.focus))


# ---------------------------------------------------------------------------
# 구성원 사이의 열린 선택
#
# 병합체의 후보에 서로 다른 구성원의 분해가 함께 들고 둘 다 고를 수 있으면 하나를 골라야 한다. 바탕의 분해를 물려받은
# 대안이 자기 분해도 가질 때가 그렇다. 선택 지점 표(choice_rows)는 정의 하나의 분해만 늘어놓으므로 이것을 보이지 못한다.
#
# 뜻. 변수 값 sigma 와 자리에 대해, 구성원 y 의 분해 a 와 다른 구성원 z 의 분해 b 사이의 선택이 열려 있다는 것은
#   (1) a 와 b 가 함께 후보인 구성요소가 a 로 나뉜 변이가 있고
#   (2) a 와 b 가 함께 후보인 구성요소가 b 로 나뉜 변이도 있다
# 는 뜻이다. 골라진 분해의 규칙은 그 변수 값에서 참이므로 둘은 함께 Dec 에 있다. 자리는 이름으로 불린 자리
# (named_places)이면 그 자리 하나이고, 아니면 같은 정의가 놓인 나머지 자리 전부다. 선택을 묻는 제약(selected)이 없으면
# (1)의 구성요소에서 b 를 고른 변이도 있으므로, 다른 것을 그대로 두고 그 선택만 남는다. 그런 제약이 있으면 (1)과 (2)의
# 변이가 다른 선택에서도 다를 수 있다.
# ---------------------------------------------------------------------------

def mutual(beside: set, sigma: dict, into: dict) -> None:
    """한 변수 값에서 일어난 ("beside", 자리, 낸 것, 그때의 Dec)들에서, 양쪽이 다 일어난 쌍을 into 에 적는다.

    Dec 는 (구성원, 분해)들의 집합이다. 후보들의 집합을 주어도 같다. 규칙이 거짓인 후보는 낸 것이 되지 못하기 때문이다.
    열쇠는 (자리 또는 None, (구성원, 분해), (구성원, 분해))이고 앞의 것이 글자의 순서로 앞선다. 값은 그 일이 있는
    첫 변수 값이다.
    """
    near: dict = {}                                  # (자리, 낸 것)에서 그때 함께 Dec 에 있던 것들로
    for _, place, a, dec in beside:
        near.setdefault((place, a), set()).update(dec)
    for (place, a), others in near.items():
        for b in others:
            if a[0] != b[0] and a < b and a in near.get((place, b), ()):
                into.setdefault((place, a, b), dict(sigma))


@dataclass(frozen=True)
class OpenChoice:
    """함께 남아 하나를 골라야 하는, 구성원 둘의 분해. own 의 하나와 others 의 하나를 어떻게 잡아도 example 의 변수
    값에서, places 의 것마다 열려 있다. None 은 이름으로 불리지 않은 자리들을 한데 본 것이지 그 자리 하나하나가 아니다."""
    component: str                    # 놓인 정의. 두 구성원이 이 정의의 구성요소에서 합쳐진다
    member: str                       # 물려받은 쪽의 정의. 형제이면 문서에 먼저 적힌 쪽
    own: tuple                        # 그 정의가 적은 분해들
    others: tuple                     # ((다른 구성원, 분해), ...)
    inherited: bool                   # 다른 구성원이 모두 member 의 바탕인가. 아니면 서로 다른 specialization 의 대안들이다
    places: tuple                     # 이름으로 불린 자리들. None 은 그 밖의 자리를 한데 본 것이다
    excluded: tuple                   # places 에 None 이 있을 때, component 가 놓일 수 있으나 이 줄이 말하지 않는 자리들
    example: dict                     # 그 일이 있는 변수 값 하나

    def where(self) -> str:
        """어느 자리인지를 적은 글. 이름으로 불리지 않은 자리들을 말하고 빠뜨린 자리가 없으면 빈 글이다."""
        def few(paths) -> str:
            return ", ".join("/".join(p) for p in paths[:5]) + (f" 외 {len(paths) - 5}곳" if len(paths) > 5 else "")

        if None not in self.places:
            return f" (자리 {few(self.places)})"
        return f" ({few(self.excluded)} 를 뺀 자리)" if self.excluded else ""


def open_choices(doc: m.SesDocument, pairs: dict, named) -> list:
    """쌍들(Family.open_pairs)을 사람이 볼 줄로 모은다. named 는 그 쌍들을 구할 때 따로 본 자리들(named_places)이다.

    물려받은 것은 파생 정의마다, 형제는 두 정의마다 모은다. 적어 둔 변수 값이 다르거나, own 과 others 의 짝 가운데
    열려 있지 않은 것이 있으면 줄을 나눈다. 그래서 줄이 말하는 쌍은 주어진 쌍과 꼭 같다.
    """
    ents = doc.entities
    order = {name: i for i, name in enumerate(ents)}
    rank = {(name, x.name): (order[name], i) for name, e in ents.items() for i, x in enumerate(decompositions(e))}

    def bases(name: str) -> list:
        out = []
        while ents[name].extends:
            name = ents[name].extends
            out.append(name)
        return out

    turn: dict = {}                                  # 변수 값에서 그 차례로. 쌍들은 변수 값의 차례로 들어 있다
    groups: dict = {}                                # (정의, 형제이면 다른 정의, 자리, 변수 값의 차례)에서 (자기 것에서 다른 것들로)로
    for (place, a, b), sigma in pairs.items():
        if a[0] in bases(b[0]):
            a, b = b, a
        kin = b[0] in bases(a[0])
        if not kin and order[b[0]] < order[a[0]]:
            a, b = b, a
        n = turn.setdefault(tuple(sigma.items()), len(turn))
        groups.setdefault((a[0], None if kin else b[0], place, n), {}).setdefault(a, set()).add(b)
    rows: dict = {}                                  # 줄에서 그것이 선 자리들로
    for (member, other, place, n), near in groups.items():
        alike: dict = {}                             # 함께 남은 것들이 같은 자기 분해끼리 묶는다
        for a in sorted(near, key=rank.get):
            alike.setdefault(tuple(sorted(near[a], key=rank.get)), []).append(a)
        for others, own in alike.items():
            rows.setdefault((member, other, n, tuple(own), others), []).append(place)

    def by_text(row: tuple) -> tuple:
        member, other, n, own, others = row
        return order[member], order.get(other, -1), n, [rank[a] for a in own], [rank[b] for b in others]

    examples = [dict(sigma) for sigma in turn]
    stands: dict = {}                                # 놓인 정의에서, 따로 본 자리 가운데 그것이 놓일 수 있는 자리들로
    out = []
    for row in sorted(rows, key=by_text):
        member, other, n, own, others = row
        places = tuple(sorted(rows[row], key=lambda p: (p is not None, p or ())))
        component = ([member] + bases(member))[-1]
        if component not in stands:
            stands[component] = [p for p in sorted(named) if component in possible_bases(doc, p)]
        excluded = tuple(p for p in stands[component] if p not in places) if None in places else ()
        out.append(OpenChoice(component, member, tuple(x for _, x in own), others, other is None, places, excluded, examples[n]))
    return out


def choice_rows(doc: m.SesDocument, family: Family) -> list:
    """선택 지점 표: (정의 또는 변수, 종류, 묶음, ((선택지, 남았는가), ...))들. 선택지가 둘 이상인 지점만 든다.

    종류는 variable, alternative, aspect, count 다. 남았다는 것은 족의 어떤 변이가 어떤 자리에서 그 선택지를
    골랐다는 뜻이다(theory.md 따름정리 9.2). 어디에도 놓이지 않는 정의의 선택 지점은 표에 없다.
    줄의 순서는 변수가 먼저이고, 그다음은 뿌리에서 내려가며 정의를 처음 만나는 순서다. 한 정의에서는
    분해, 개수, 대안의 순서다. 펼친 나무에서 만든 표(decisions.choice_table)와 같은 순서다.
    """
    rows = [(name, "variable", "", tuple((v, v in family.values[name][0]) for v in domain(doc, name)))
            for name in doc.variables]
    seen: set = set()

    def visit(name: str) -> None:
        if name in seen:
            return
        seen.add(name)
        e = doc.entities[name]
        fams = decompositions(e)
        if fams:
            rows.append((name, "aspect", "", tuple((x.name, ("aspect", name, "", x.name) in family.live) for x in fams)))
        for ma in e.multi_aspects.values():
            rows.append((name, "count", ma.name,
                         tuple((n, ("count", name, ma.name, n) in family.live) for n in all_counts(doc, ma))))
        for sp in e.specializations.values():
            rows.append((name, "alternative", sp.name,
                         tuple((a, ("spec", name, sp.name, a) in family.live) for a in sp.alternatives)))
            for a in sp.alternatives:
                visit(a)
        for x in e.aspects.values():
            for part in x.parts:
                visit(part.def_name)
        for ma in e.multi_aspects.values():
            if any(n > 0 for n in all_counts(doc, ma)):
                visit(ma.part.def_name)

    visit(doc.root.name)
    return [r for r in rows if len(r[3]) > 1]
