"""결정이 끝난 변이 하나를 위에서 아래로 만든다 (docs/ses-platform/18_classic_parity.md 5절).

족 전체를 다루는 길(unfold, 변이 열거)은 모든 개수와 모든 선택지를 펼친다. 복제본이 천 개인 모델
하나를 만들려고 1부터 1,000까지의 개수를 모두 펼칠 수는 없다. 문헌의 도구는 가지치기를 절차로
하므로 만드는 모델의 크기에만 묶인다. 이 모듈이 그 길이다.

하는 일
- 변수 값과 결정 집합을 받아 뿌리에서 아래로 내려간다. 선택 지점마다 규칙을 그 변수 값에서 평가하고
  결정을 적용해 선택지를 하나로 줄인다. 고른 것만 적는다.
- 결과는 그 변이 하나만 담은 SES(가지치기된 엔티티 구조, PES)와 확장들이다. 노드의 경로와 주석은 족
  전체를 펼쳤을 때의 것과 같다. 그래서 뼈대, 검사, 해석, 실행기의 계획을 만드는 코드를 그대로 쓴다.

족 전체를 펼치는 길과 다른 점
- 되돌아가지 않는다. 선택지가 둘 이상 남으면 Undecided 로 멈춘다. 제약이 나중에 걸러 낼 선택도
  미리 정해 주어야 한다. 다만 infer 를 켜면, 결정 집합이 족을 변이 하나로 줄일 때 규칙과 제약이 정한
  나머지를 정의 표 위의 분석으로 찾아 채운다(_narrowed). 선택지 표가 "남은 변이 1개"라고 하고 그 변이가
  핵 적격이면 만들어지게 하기 위해서다. 자리마다 찾아야 하는 것이 많거나(INFER_STEPS) 결정이 펼친 나무의 노드를
  가리키거나 족을 셀 수 없으면 찾지 않고 묻는다.
- 분해를 정하지 못하는 구성요소(후보 분해의 규칙이 모두 거짓)는 만들지 않고 Contradiction 으로 멈춘다.
  족 전체를 펼친 길에서는 그런 변이가 있되 핵 부적격(K1)이다.
- 없음이 된 구성요소의 아래는 만들지 않는다. 거기에 대한 결정과 규칙은 평가하지 않는다.
- 구성요소 경로나 노드로 가리킨 결정이 낡았는지는 판정하지 않는다. 쓰이지 않은 결정을 알려 줄 뿐이다.

선택 규칙과 개수는 고전 절차(classic.py)의 함수를 함께 쓴다.
"""

from __future__ import annotations

import sys
from dataclasses import dataclass, replace
from math import prod
from typing import Optional

from . import model as m
from .algebra import ASP, SPEC, AlgebraError, Tree, holds
from .classic import _allowed, _eval, counts_of
from .decisions import Choice, DecisionSet, override_problems, owners, with_overrides
from .extension import Layered
from .loader import fits
from .profile import Profile
from .folded import NO_DECOMPOSITION
from .skeleton import GONE, HIDDEN, PUSHED, skeleton
from .unfold import Unfolding, _domain, extensions_of, layered, reachable


class Undecided(AlgebraError):
    """선택 지점에 선택지가 둘 이상 남았다. 결정이 더 필요하다."""

    def __init__(self, where: tuple, kind: str, group: str, options: list) -> None:
        self.where, self.kind, self.group, self.options = tuple(where), kind, group, list(options)
        at = "/".join(where) if where else "문서"
        what = {"variable": f"변수 {group}", "alternative": f"specialization {group} 의 대안",
                "aspect": "분해", "count": f"multi-aspect {group} 의 개수"}[kind]
        super().__init__(f"{at}: {what}이(가) 정해지지 않았다. 남은 선택지: {self.options}")


class Contradiction(AlgebraError):
    """규칙, 결정, 제약이 서로 어긋나 만들 수 있는 변이가 없다."""


@dataclass(frozen=True)
class Built:
    layered: Layered            # 그 변이 하나만 담은 SES와 확장들. 결정 집합의 속성 재정의가 얹혀 있다
    variant: frozenset          # 그 변이. 나무의 모든 노드다
    sigma: dict                 # 변수 값
    used: tuple                 # 만드는 데 쓰인 결정의 열쇠들. infer 가 찾아 더한 결정도 든다
    unused: tuple               # 한 번도 쓰이지 않은 결정과 재정의의 열쇠들


def _check(doc: m.SesDocument, ds: DecisionSet) -> None:
    """정의 수준의 결정이 문서에 맞는지 본다. 족 전체를 펼친 나무에서의 판정(decisions.excluded)과 같다."""
    reach = {e.name for e in reachable(doc)}
    root = doc.root.name

    def rooted(where: str, path) -> None:
        """구성요소 경로는 뿌리에서 시작한다. 그렇지 않은 경로는 어느 변이에도 없다."""
        if path is not None and (not path or path[0] != root):
            raise AlgebraError(f"{where}: 구성요소 경로는 뿌리의 이름 {root} 에서 시작한다. 적힌 것은 {list(path)} 다. "
                               f"계획과 기록은 뿌리를 빼고 보이지만 결정에는 뿌리부터 적는다")

    for name, given in ds.variables.items():            # 변수의 결정. 문서의 탓이 아니라 결정의 탓으로 가려내려고 여기서 본다
        if name not in doc.variables:
            raise AlgebraError(f"variable/{name}: 결정이 가리키는 선택 지점이 대상에 없다. 있는 변수는 {sorted(doc.variables)} 다")
        try:
            domain = _domain(doc, name)
        except AlgebraError:
            continue                                    # 범위가 없는 변수다. 펼칠 때 알린다
        missing = sorted({str(v) for v in given} - {str(v) for v in domain})
        if missing:
            raise AlgebraError(f"variable/{name}: 남기려는 선택지가 대상에 없다: {missing}. 있는 것은 {_few(domain)} 다")
    for c in ds.choose:
        where = "/".join(map(str, c.key))
        bad = c.problems()
        if bad:
            raise AlgebraError(f"{where}: {'; '.join(bad)}")
        rooted(where, c.path)
        if c.at is None:
            continue
        e = doc.entities.get(c.at)
        if e is None or c.at not in reach:
            raise AlgebraError(f"{where}: 결정이 가리키는 곳이 대상에 없다")
        if c.specialization is not None:
            sp = e.specializations.get(c.specialization)
            have = set(sp.alternatives) if sp is not None else None
            want = set(c.alternative)
        elif c.multi_aspect is not None:
            ma = e.multi_aspects.get(c.multi_aspect)
            have, want = (None if ma is None else _Counts(doc, ma)), set(c.count)
        else:
            have = set(e.aspects) | set(e.multi_aspects) or None
            want = set(c.aspect) - {NO_DECOMPOSITION}
        if have is None:
            raise AlgebraError(f"{where}: 결정이 가리키는 선택 지점이 대상에 없다")
        missing = sorted(str(x) for x in want if x not in have)
        if missing:
            raise AlgebraError(f"{where}: 남기려는 선택지가 대상에 없다: {missing}. 있는 것은 {_few(have)} 다")
    for o in ds.set:                            # 정의 수준의 재정의는 그 정의가 적은 속성을 바꾼다. 문서만 보고 판정한다
        where = "/".join("/".join(x) if isinstance(x, tuple) else str(x) for x in o.key)
        bad = o.problems()
        if bad:
            raise AlgebraError(f"{where}: {'; '.join(bad)}")
        rooted(where, o.path)
        if o.at is None:
            continue
        e = doc.entities.get(o.at)
        if e is None or o.at not in reach:
            raise AlgebraError(f"{where}: 재정의가 가리키는 곳이 대상에 없다")
        if o.attribute not in e.attributes:
            below = sorted(a for a in _alternatives_under(doc, o.at) if o.attribute in doc.entities[a].attributes)
            raise AlgebraError(f"{where}: 정의 {o.at} 에 속성 {o.attribute} 가 없다. 있는 속성은 {sorted(e.attributes)} 다"
                               + (f". 그 속성은 대안 {below} 가 가진다. 대안의 이름으로 적는다" if below else ""))
        kind = e.attributes[o.attribute].type
        if not fits(o.value, kind):
            raise AlgebraError(f"{where}: 값 {o.value!r} 이 속성 {o.attribute} 의 타입 {kind.value} 에 맞지 않다")


class _Counts:
    """multi-aspect 가 가질 수 있는 개수의 집합. 상한이 없을 수 있어 목록으로 만들지 않는다."""

    def __init__(self, doc: m.SesDocument, ma: m.MultiAspect) -> None:
        self.doc, self.card = doc, ma.cardinality

    def __str__(self) -> str:
        c = self.card
        if isinstance(c, m.Fixed):
            return str([c.n])
        if isinstance(c, m.VarCard):
            return _few(_domain(self.doc, c.var))
        return f"{c.min} 이상" + (f" {c.max} 이하" if c.max is not None else "")

    def __contains__(self, n) -> bool:
        c = self.card
        if not isinstance(n, int) or isinstance(n, bool):
            return False
        if isinstance(c, m.Fixed):
            return n == c.n
        if isinstance(c, m.VarCard):
            return n in _domain(self.doc, c.var)
        return n >= c.min and (c.max is None or n <= c.max)


def _alternatives_under(doc: m.SesDocument, name: str) -> set:
    """정의의 대안들과, 그 대안들의 대안들."""
    out: set = set()
    stack = [name]
    while stack:
        e = doc.entities.get(stack.pop())
        for sp in (e.specializations.values() if e is not None else ()):
            for alt in sp.alternatives:
                if alt not in out:
                    out.add(alt)
                    stack.append(alt)
    return out


def _few(options) -> str:
    """선택지들을 글로. 많으면 앞의 몇 개와 수만 적는다. 개수처럼 목록이 아닌 것은 그대로 적는다."""
    if isinstance(options, _Counts):
        return str(options)
    items = sorted(options, key=str) if isinstance(options, (set, frozenset)) else list(options)
    return str(items) if len(items) <= 12 else f"{items[:12]} 등 {len(items)}개"


def _place(c: Choice) -> str:
    """결정이 어디를 가리켜 적혔는지: at/정의, path/자리, node/노드."""
    kind, where = c.key[0], c.key[1]
    return f"{kind}/{'/'.join(map(str, where)) if isinstance(where, tuple) else where}"


FOUND = "남은 변이들에서 정해진 것"


def _written(c: Choice, mine: Optional[tuple]) -> bool:
    """결정 c 는 사람이 적은 것인가. mine 은 사람이 적은 결정들이고, 주지 않으면 모두 사람이 적은 것이다.

    거짓이면 도구가 남은 변이들을 보고 채운 것이다(_narrowed). 같은 것을 다른 순서로 적은 것은 같은 결정이다.
    """
    return mine is None or any(c.key == x.key and set(c.keep) == set(x.keep) for x in mine)


def _named(c: Choice, mine: Optional[tuple]) -> str:
    """글에서 결정을 부르는 이름."""
    return f"{'결정' if _written(c, mine) else FOUND} {_place(c)}"


def _whose(cs: list, mine: Optional[tuple]) -> str:
    """어긋난 것들을 묶어 부르는 말. 사람이 적지 않은 것을 결정이라고 하지 않는다."""
    written = [_written(c, mine) for c in cs]
    return "결정" if all(written) else f"결정과 {FOUND}" if any(written) else FOUND


BOTH_APPLY = "정의로 적은 결정(at)과 자리로 적은 결정(path)은 둘 다 적용되고 서로 덮지 않는다"
PER_PLACE = "자리마다 다르게 하려면 at 의 결정을 지우고 자리마다 path 로 적는다"      # mine 을 주면 적지 않는다. 지워도 도구가 다시 채울 수 있다


def _together(kinds: set) -> list:
    """가리키는 법이 다른 결정들이 한 자리에서 어긋났을 때 덧붙일 말."""
    if len(kinds) < 2:
        return []
    return [BOTH_APPLY if kinds == {"at", "path"} else f"{', '.join(sorted(kinds))} 로 적은 결정은 모두 적용되고 서로 덮지 않는다"]


def _clash(here: list, field: str, ruled: list, declared: list, mine: Optional[tuple] = None) -> str:
    """한 선택 지점에 남는 것이 없는 까닭. 까닭이 되는 결정마다 무엇을 남기는지와, 규칙이 남기는 것을 적는다.

    정의로 적은 결정(at)과 자리로 적은 결정(path)은 둘 다 적용된다. 자리의 결정이 정의의 결정을 덮지 않는다.
    그래서 둘이 다른 것을 남기면 그 자리에 남는 것이 없다. 이 글은 그 경우를 바로 알아보게 하려는 것이다.
    """
    def left(cs: list, options: list) -> bool:
        return any(all(x in getattr(c, field) for c in cs) for x in options)

    if not ruled:
        return "문서의 선택 규칙이 이 변수 값에서 아무것도 남기지 않는다"
    alone = not left(here, declared)                             # 규칙이 없어도 남는 것이 없다. 결정들끼리 어긋난 것이다
    keep = list(here)
    for one in sorted(reversed(here), key=lambda c: _written(c, mine)):      # 까닭이 아닌 것을 뺀다. 도구가 채운 것부터다
        trial = [c for c in keep if c is not one]
        if not left(trial, declared if alone else ruled):
            keep = trial
    kept = ", ".join(f"{_named(c, mine)} 는 {list(getattr(c, field))} 를 남긴다" for c in keep)
    if not alone:
        return f"문서의 선택 규칙은 {list(ruled)} 를 남기고, {kept}. " + ("둘이 어긋난다" if len(keep) == 1 else "함께 따를 수 없다")
    whose = _whose(keep, mine)
    if len(keep) == 1:                                           # 하나가 이 자리에 없는 것만 남긴다. 어긋날 상대가 없다
        out = [f"{_named(keep[0], mine)} 는 {list(getattr(keep[0], field))} 를 남기는데 이 자리에서 고를 수 있는 것은 {_few(declared)} 이다"]
    else:
        out = [f"이 자리에 걸린 {'결정들' if whose == '결정' else whose}이 서로 어긋난다. {kept}"]
    if len(ruled) < len(declared):
        out.append(f"문서의 선택 규칙은 이 변수 값에서 {list(ruled)} 를 남긴다")
    if whose == "결정":                                          # 사람이 적지 않은 것이 걸렸으면 결정을 고치라는 조언이 맞지 않는다
        kinds = {c.key[0] for c in keep}
        out += _together(kinds)
        if mine is None and {"at", "path"} <= kinds and left([c for c in here if c.at is None or c not in keep], ruled):
            out.append(PER_PLACE)
    return ". ".join(out)


@dataclass(frozen=True)
class _Candidate:
    """한 구성요소의 후보 분해 하나와, 이 변수 값에서 문서가 그것에 허용하는 것."""
    owner: str                  # 그 분해를 적은 구성원의 정의
    name: str
    ruled: bool                 # 규칙이 참이거나 규칙이 없는가
    counts: object              # 문서와 변수 값이 남기는 개수들. 복제가 아니면 None. 범위로 적은 것은 _Counts


def _admits(c: Choice, said_of: Optional[str], owner: str, name: str, names: dict) -> bool:
    """구성요소가 구성원 owner 의 분해 name 으로 나뉘는 것을, 분해의 결정 c 가 허용하는가 (theory.md 정의 15).

    said_of 는 c 가 말하는 구성원이다. 자리(path)를 가리킨 결정은 구성요소에 대한 말이므로 None 이다. 다른 구성원에 대한
    결정은, 그 구성원이 분해를 내지 않아도 되는가를 정한다. names 는 정의에서 그것이 적은 분해들의 이름으로다.
    """
    if said_of is None or said_of == owner:
        return name in c.aspect
    return NO_DECOMPOSITION in c.aspect or not set(c.aspect) & names[said_of]


def _leaves(cands: list, said: list, names: dict, free: tuple = ()) -> bool:
    """결정들 said 를 모두 따르는 후보 분해가 남는가. free 에 든 것("rules", "counts")은 문서가 허용한다고 친다."""
    def fits(x: _Candidate) -> bool:
        if not x.ruled and "rules" not in free:
            return False
        if not all(_admits(c, of, x.owner, x.name, names) for c, of in said if c.kind == "aspect"):
            return False
        asked = [c.count for c, of in said if of == (x.owner, x.name)]
        if x.counts is None or not asked:
            return True
        return any(all(n in a for a in asked) and ("counts" in free or n in x.counts) for n in asked[0])

    return any(map(fits, cands))


def _blame(cands: list, said: list, names: dict, mine: Optional[tuple] = None) -> tuple:
    """후보 분해가 하나도 남지 않은 까닭: (문서의 것 가운데 걸린 것, 걸린 결정들). 앞의 것에는 "rules" 와 "counts" 가 들 수 있다.

    cands 는 후보(_Candidate)들이고 said 는 이 자리에 걸린 (결정, 그것이 말하는 것)들이다. 말하는 것은 분해의 결정이면
    구성원의 이름이나 None 이고 개수의 결정이면 (구성원, multi-aspect)다.

    문서가 허용하지 않는 것(거짓인 규칙, 문서의 개수)을 풀어 주어도 남는 분해가 없으면 결정들만으로 이미 어긋난 것이다.
    풀어 주었을 때 남는 것이 있으면 풀어 준 것이 까닭에 든다. 둘을 함께 풀어야만 남으면, 그때 남는 후보는 규칙이 거짓인
    것이므로 규칙만 까닭으로 든다. 그다음, 하나씩 빼도 여전히 남는 분해가 없는 결정을 뺀다.
    도구가 채운 것부터 빼므로, 사람이 적은 결정만으로 막히면 그것들만 남는다.
    """
    both = ("rules", "counts")
    blamed = (tuple(x for x in both if _leaves(cands, said, names, (x,))) or ("rules",)) if _leaves(cands, said, names, both) else ()
    free = tuple(x for x in both if x not in blamed)
    keep = list(said)
    for one in sorted(reversed(said), key=lambda x: _written(x[0], mine)):
        trial = [x for x in keep if x is not one]
        if not _leaves(cands, trial, names, free):
            keep = trial
    return blamed, keep


def _no_decomposition(cands: list, said: list, names: dict, hidden: list, mine: Optional[tuple] = None) -> str:
    """후보 분해가 하나도 남지 않은 까닭을 글로. 인자는 _blame 과 같고 hidden 은 redefines 로 가려진 분해들이다."""
    blamed, keep = _blame(cands, said, names, mine)
    whose = _whose([c for c, _ in keep], mine)

    def text(c: Choice, of) -> str:
        name = _named(c, mine)
        if c.kind == "multi_aspect":
            given = next(x.counts for x in cands if (x.owner, x.name) == of)
            if "counts" in blamed and not any(n in given for n in c.count):
                return f"multi-aspect {of[1]} 의 개수는 문서와 변수 값으로 {_few(given)} 인데 {name} 는 {list(c.count)} 를 남긴다"
            return f"{name} 는 multi-aspect {of[1]} 의 개수로 {list(c.count)} 를 남긴다"
        want = [x for x in c.aspect if x != NO_DECOMPOSITION and (of is None or x in names[of])]
        if of is None:
            return f"{name} 는 이 구성요소를 " + (f"나눌 분해로 {want} 를 쓰라고 한다" if want else "나누지 말라고 한다")
        if want and NO_DECOMPOSITION in c.aspect:
            return f"{name} 는 {of} 의 분해를 쓴다면 {want} 를 쓰라고 한다(쓰지 않아도 된다)"
        if want:
            return f"{name} 는 {of} 의 분해 가운데 {want} 를 쓰라고 한다"
        other = [x for x in c.aspect if x != NO_DECOMPOSITION]       # 노드를 가리킨 결정은 그 정의에 없는 이름을 적을 수 있다
        return f"{name} 는 {of} 의 분해를 쓰지 말라고 한다" + (f"({of} 에 분해 {other} 가 없다)" if other else "")

    def tell(xs) -> str:
        return "[" + ", ".join(f"{x.owner}/{x.name}" for x in xs) + "]"

    counted = [text(c, of) for c, of in keep if c.kind == "multi_aspect"]
    for x in cands:                                              # 결정이 적은 개수 가운데 문서가 허용하지 않는 것이 있는데 위의 글이 그것을 적지 않았으면
        asked = [n for c, of in keep if of == (x.owner, x.name) for n in c.count]
        if not asked:
            continue
        told = f"multi-aspect {x.name} 의 개수는 문서와 변수 값으로 {_few(x.counts)}"
        if not all(n in x.counts for n in asked) and not any(t.startswith(told) for t in counted):
            counted.append(told + "이다")
    others = [text(c, of) for c, of in keep if c.kind == "aspect"]
    if not others and blamed == ("counts",) and len({of for _, of in keep}) == 1:
        return "; ".join(counted)
    if "rules" in blamed and others:                             # 분해에 대한 결정이 없으면 규칙과 어긋난 것이 아니라 개수가 어긋난 것이다
        head = [f"{whose}이 분해의 규칙과 어긋난다"]
    elif "counts" in blamed:
        head = []                                                # 개수의 글이 무엇과 무엇이 어긋났는지를 적는다
    elif len(keep) > 1:
        head = ["결정들이 서로 어긋난다" if whose == "결정" else f"{whose}이 서로 어긋난다"]
    else:
        head = [f"{'이 결정' if whose == '결정' else whose}을 따르는 분해가 이 자리에 없다"]
    out = head + counted + others + [f"이 자리의 후보 분해는 {tell(cands)} 이고 그 가운데 꼭 하나를 쓴다"]
    if not all(x.ruled for x in cands):
        out.append(f"이 변수 값에서 {tell(x for x in cands if not x.ruled)} 는 규칙이 거짓이어서 쓸 수 없다")
    covered = [f"{y}/{x}" for y, x in hidden if any(
        x in c.aspect and (of == y if of is not None else all(z.name != x for z in cands)) for c, of in keep if c.kind == "aspect")]
    if covered:
        out.append(f"[{', '.join(covered)}] 는 redefines 로 가려져 후보가 아니다")
    if whose != "결정":
        return ". ".join(out)                                    # 사람이 적지 않은 것이 걸렸다. 결정을 고치라는 조언이 맞지 않는다

    # 조언은 그대로 했을 때 이 자리에 분해가 남는 것만 적는다
    if not blamed:
        kinds = {c.key[0] for c, _ in keep}
        out += _together(kinds)
        if mine is None and {"at", "path"} <= kinds and _leaves(cands, [x for x in said if x[0].at is None or x not in keep], names):
            out.append(PER_PLACE)
    firm = [c for c, of in keep if c.kind == "aspect" and of is not None and set(c.aspect) & names[of] and NO_DECOMPOSITION not in c.aspect]

    def eased(which: list) -> bool:
        """which 의 결정들에 "~" 를 더하면 남는 분해가 있는가."""
        return _leaves(cands, [(replace(c, aspect=(*c.aspect, NO_DECOMPOSITION)) if c in which else c, of) for c, of in said], names)

    helps = [c for c in firm if eased([c])]
    if helps or (len(firm) > 1 and eased(firm)):
        # 하나로는 안 되면 모두 고쳐야 한다. 정의가 다른 둘은 그것만으로 어긋나므로, 셋 이상이면 모두 한 정의에 대한 것이다
        where = " 나 ".join(map(_place, helps)) + " " if helps else f"{', '.join(dict.fromkeys(map(_place, firm)))} 로 적은 결정 {len(firm)}개 모두"
        kind = "정의로 적은 결정" if all(c.at is not None for c in firm) else "정의나 노드로 적은 결정"
        out.append(f"{kind}은 그 정의의 분해를 꼭 쓰라는 말이다. 다른 정의의 분해를 써도 되면 {where}의 aspect 에 "
                   f"\"{NO_DECOMPOSITION}\" 를 함께 적는다")
    return ". ".join(out)


def _sigma(doc: m.SesDocument, ds: DecisionSet, use_defaults: bool) -> dict:
    """결정 집합이 정한 변수 값. 값이 하나로 정해지지 않은 변수가 있으면 멈춘다."""
    sigma = {}
    for name in ds.variables:
        if name not in doc.variables:
            raise AlgebraError(f"variable/{name}: 결정이 가리키는 선택 지점이 대상에 없다")
    for name, var in doc.variables.items():
        domain = _domain(doc, name)
        given = ds.variables.get(name)
        if given is not None:
            want = {str(v) for v in given}
            missing = sorted(want - {str(v) for v in domain})
            if missing:
                raise AlgebraError(f"variable/{name}: 남기려는 선택지가 대상에 없다: {missing}. 있는 것은 {_few(domain)} 다")
            domain = [v for v in domain if str(v) in want]
        if len(domain) > 1 and use_defaults and var.default in domain:
            domain = [var.default]
        if len(domain) != 1:
            raise Undecided((), "variable", name, domain)
        sigma[name] = domain[0]
    return sigma


class _Stuck(Contradiction):
    """후보의 규칙이 모두 거짓인 자리에서 조립이 멈췄다. 그런 구성요소를 가진 것도 변이이므로(정의 4) 변이가 없는 까닭은 아니다."""


class _Demanded(_Stuck):
    """그런 자리인데 거기 걸린 결정이 분해를 내라고 한다. 이것은 변이가 없는 까닭이다(정의 15)."""


def why_none(doc: m.SesDocument, ds: Optional[DecisionSet], functions=None, use_defaults: bool = False) -> str:
    """결정을 따르는 변이가 없을 때의 까닭. 찾지 못하면 빈 글이다.

    조립이 막히면 그 자리와 거기서 어긋난 것을 적는다. 정하지 않은 것이 남아 막힌 자리까지 가지 못하면 족을 세어,
    변이를 모두 지우는 제약과 함께는 따를 수 없는 결정들을 적는다. 분해를 정할 수 없는 자리에서 조립이 멈췄을 때도 그렇다.

    결정은 적은 제약만 둔 문서에서 가린다. 그래서 적은 제약과 적은 결정을 함께 두는 것만으로 변이가 없다. 결정이 하나도 없어도 변이가
    없으면 제약도 결정 없이 가린다. 족을 다시 세는 데는 한도가 없다. 세어 보아 변이가 없는 것을 안 뒤에 부른다.
    """
    stopped = ""
    try:
        _build(doc, ds, None, functions, use_defaults)
    except _Demanded as e:
        stopped = str(e)
    except _Stuck:
        pass
    except Contradiction as e:
        return str(e)
    except Exception:                                            # noqa: BLE001  모자란 것과 그 밖의 것은 까닭이 아니다
        pass
    found, once = _seek(doc, ds, functions)
    if found != []:
        return stopped                                           # 셀 수 없다
    none = replace(ds, choose=(), variables={}) if ds is not None else None
    if none == ds or _seek(doc, none, functions, CAUSE_WORK + CAUSE_TIMES * once)[0] == []:
        text = _constraints_that_leave_none(doc, none, functions, once)[0]
        why = NOT_THE_DECISIONS
    else:
        text, lean, cost = _constraints_that_leave_none(doc, ds, functions, once)
        why = _decisions_that_leave_none(lean, ds, functions, cost)
    if text is None and why:
        why += MAYBE_CONSTRAINTS
    return ". ".join(x for x in (text, why) if x) or stopped


def _in_words(c: Choice) -> str:
    """결정 하나를 글로. 같은 자리에 결정이 여럿 걸릴 수 있으므로 무엇을 정한 것인지도 적는다."""
    what = {"specialization": c.specialization, "multi_aspect": f"{c.multi_aspect} 의 개수", "aspect": "분해"}[c.kind]
    return f"{_place(c)} ({what}: {list(c.keep)})"


def _seek(doc: m.SesDocument, ds: DecisionSet, functions, most: Optional[int] = None) -> tuple:
    """(결정을 따르는 변이가 있는 변수 값의 조합 하나를 담은 목록, 셈의 양). 그런 조합이 없으면 빈 목록이다.

    셀 수 없으면 목록 대신 None 이다. 셈의 양이 most 를 넘을 때와, most 가 없고 변수 값의 조합이 아주 많을 때도 그렇다.
    most 를 주는 것은 most 없이 이미 세어 본 문서이거나 거기서 제약을 뺀 것이다. 그래서 문서를 다시 살피지 않는다.
    """
    from . import folded
    full = sys.maxsize if most is None else most
    ev = None
    try:
        ev = folded.Evaluator(doc, functions, decisions=ds, work=full, checked=most is not None)
        found = ev.witness() if most is not None or ev.assignment_count() <= INFER_ASSIGNMENTS else None
    except (folded.TooMuchWork, *UNCOUNTABLE):
        found = None
    return found, 0 if ev is None else full - max(ev.work, 0)


def _least(doc: m.SesDocument, ds: Optional[DecisionSet], functions, once: Optional[int] = None) -> Optional[tuple]:
    """(변이가 남지 않게 하는 결정들만 남긴 것, 그 가운데 까닭인지 확인하지 못한 것들의 이름). 변수의 값을 정한 것도 든다.

    남긴 것만으로 변이가 없다. 확인한 것은 하나라도 빼면 변이가 있다. 변이가 남거나, 족을 셀 수 없거나, 결정이 아주 많으면 None.
    once 는 세어 보아 변이가 없는 것을 이미 안다는 뜻이고, 그때 든 양이다.

    먼저 다른 것을 모두 둔 채 하나씩 빼 본다. 그때 변이가 생기는 것은 반드시 까닭에 든다. 그것들만으로 변이가 없으면 끝이고,
    아니면 나머지를 하나씩 빼 나간다. 변수 값의 조합이 여럿이면 정의와 자리의 결정은 한 조합에서 먼저 가린다. 결정이 없으면
    변이가 있는 조합이다. 거기서 빼면 변이가 생기는 것은 모든 조합에서도 그렇다. 그래서 거기서 남은 것만으로 모든 조합에
    변이가 없으면 그것이 답이다. 아니면 모든 조합에서 가린다. 그다음 변수를 빼 본다. 셈은 모두 더해 CAUSE_WORK 와, 결정을 그대로 두고
    세는 데 드는 것의 CAUSE_TIMES 배를 넘지 않는다.
    """
    from . import folded
    if ds is None or len(ds.choose) + len(ds.variables) > INFER_OPTIONS or any(c.node is not None for c in ds.choose):
        return None
    if once is None:
        found, once = _seek(doc, ds, functions)
        if found != []:
            return None
    late = [c for c in doc.constraints if any(folded.selected_atoms(x) for x in (c.when, c.require, c.forbid))]
    early = tuple(c for c in doc.constraints if c not in late)
    left = CAUSE_WORK + CAUSE_TIMES * once
    unsure: list = []

    def seek(doc: m.SesDocument, trial: DecisionSet) -> Optional[list]:
        """_seek 과 같다. 남은 한도의 절반까지만 센다. 하나가 다 쓰지 않게 하려는 것이다."""
        nonlocal left
        found, spent = _seek(doc, trial, functions, left // 2)
        left -= spent
        return found

    # why_none 은 까닭인 제약만 둔 문서를 주지만, 제약을 가리지 못했으면 모두 둔 문서를 준다. 그때는 셀 것이 아주 많을 수 있다.
    # 제약을 덜어 낸 문서에 이미 변이가 없으면 문서에도 없으므로 그것부터 본다.
    # 그런 제약을 모두 뺀 것, 까닭에 드는 것만 둔 것(lean), 문서의 순서다
    docs = [*([replace(doc, constraints=early)] if late else []), doc]

    def lean(trial: DecisionSet) -> None:
        """docs 의 가운데에, trial 을 따르는 변이가 없게 하는 제약만 남긴 문서를 넣는다."""
        def none(cs: list) -> bool:
            return seek(replace(doc, constraints=(*early, *cs)), trial) == []

        keep = [] if none([]) else late
        for c in list(keep):
            less = [x for x in keep if x is not c]
            if none(less):
                keep = less
        docs[1:-1] = [replace(doc, constraints=(*early, *keep))] if keep else []

    def empty(trial: DecisionSet) -> Optional[bool]:
        """trial 을 따르는 변이가 없는가. 모르면 None."""
        for d in docs:
            some = seek(d, trial)
            if not some:
                return None if some is None else True
        return False

    def without(ds: DecisionSet, name: str, trial: DecisionSet) -> DecisionSet:
        """trial 에도 변이가 없으면 trial, 있거나 모르면 ds."""
        none = empty(trial)
        if none is None:
            unsure.append(name)
        return trial if none else ds

    def fewer(ds: DecisionSet) -> DecisionSet:
        unsure.clear()
        but = [replace(ds, choose=tuple(x for x in ds.choose if x is not c)) for c in ds.choose]
        sure = tuple(c for c, trial in zip(ds.choose, but) if empty(trial) is False)
        if len(sure) == len(ds.choose) or empty(replace(ds, choose=sure)):
            return replace(ds, choose=sure)
        for c in reversed([c for c in ds.choose if c not in sure]):
            ds = without(ds, _in_words(c), replace(ds, choose=tuple(x for x in ds.choose if x is not c)))
        return ds

    several = folded.Evaluator(doc, functions, decisions=ds, checked=True).assignment_count() > 1
    if several and (first := seek(doc, replace(ds, choose=()))):
        one = fewer(replace(ds, variables={v: (x,) for v, x in first[0].items()}))
        lean(one)
        some = replace(ds, choose=one.choose)
        ds = some if empty(some) else fewer(ds)
    else:
        ds = fewer(ds)
    for v in list(ds.variables):
        ds = without(ds, f"변수 {v}", replace(ds, variables={k: x for k, x in ds.variables.items() if k != v}))
    return ds, unsure


def _decisions_that_leave_none(doc: m.SesDocument, ds: Optional[DecisionSet], functions, once: Optional[int] = None) -> str:
    """함께는 따를 수 없는 결정들을 글로. 결정이 하나도 없어도 변이가 없으면 문서의 탓이라고 적는다."""
    found = _least(doc, ds, functions, once) if ds is not None and (ds.choose or ds.variables) else None
    if found is None:
        return ""
    ds, unsure = found
    told = [_in_words(c) for c in ds.choose] + [f"변수 {name} = {_few(values)}" for name, values in ds.variables.items()]
    if not told:
        return NOT_THE_DECISIONS
    out = ("다음 결정들은 함께 따를 수 없다. " if len(told) > 1 else "다음 결정을 따르는 변이가 없다. ") + ", ".join(told)
    if unsure:
        out += NOT_TRIED.format(", ".join(dict.fromkeys(unsure)))
    return out


def _constraints_that_leave_none(doc: m.SesDocument, ds: Optional[DecisionSet], functions, once: int = 0) -> tuple:
    """결정이 아직 모자라 조립이 막히는 자리까지 가지 못할 때, 변이를 모두 지우는 제약들을 (글로, 그것들만 둔 문서로, 그 문서를 센 양).

    제약이 없어도 변이가 없으면 빈 글이고, 가리지 못했으면 글이 None 이고 문서는 그대로다. 많으면 앞의 몇 개만 적으므로 까닭인지 확인한
    것부터 적는다. once 는 결정을 따르는 변이가 없는 것을 세어 보는 데 든 양이다. 문서를 센 양은 이미 세었을 때만 낸다."""
    if not doc.constraints:
        return "", doc, once
    try:
        free = _unconstrained(doc, ds, functions, once)
        if free[0] == []:
            return "", replace(doc, constraints=()), free[1]
        found = _least_constraints(doc, ds, functions, free)
    except UNCOUNTABLE:
        found = None
    if found is None:
        return None, doc, once
    keep, unsure = found
    names = [doc.constraints[i].name for i in sorted(keep, key=lambda i: i in unsure)]
    out = (f"결정을 따르는 어느 변이도 제약 {names[0]} 을 지키지 못한다" if len(names) == 1 else
           f"결정을 따르는 변이 가운데 제약 {_few(names)} 을 함께 지키는 것이 없다")
    if unsure:
        out += NOT_TRIED.format(_few([doc.constraints[i].name for i in unsure]))
    return out, replace(doc, constraints=tuple(doc.constraints[i] for i in keep)), None


def _unconstrained(doc: m.SesDocument, ds: Optional[DecisionSet], functions, once: int = 0) -> tuple:
    """제약을 모두 뺀 문서를 _seek 한 것. 한도 안에서만 센다."""
    from . import folded
    bare = replace(doc, constraints=())
    return _seek(bare, ds, functions, _enough(once, folded.Evaluator(bare, functions, decisions=ds, work=sys.maxsize, checked=True).assignment_count()))


def _enough(once: int, many: int) -> int:
    """까닭이 되는 제약을 가리는 셈의 한도. many 는 제약이 없을 때 돌아볼 변수 값의 조합의 수다. 아주 많으면 어차피 다 보지 못한다."""
    return CAUSE_WORK + CAUSE_TIMES * (once + (3 * many if many <= INFER_ASSIGNMENTS else 0))


def _least_constraints(doc: m.SesDocument, ds: Optional[DecisionSet], functions, free: Optional[tuple] = None) -> Optional[tuple]:
    """(결정을 따르는 변이를 모두 지우는 제약들, 그 가운데 까닭인지 확인하지 못한 것들). 문서에서의 순서를 번호로 적는다.

    든 제약들만으로 변이가 없다. 확인한 것은 하나라도 빼면 변이가 있다. 그런 묶음이 여럿이면 하나만 든다. 하나로 되는 것이 있으면
    한도 안에서 그 하나를 든다. 제약이 없어도 변이가 없으면 둘 다 비어 있다. 변이가 남아 있거나 가리지 못했으면 None 이다. free 는
    _unconstrained 의 답이다.

    변이를 돌아보며, 뽑은 것을 모두 지키는 변이를 만나면 그것이 지키지 않는 제약에서 하나를 더 뽑는다(_Search). 먼저 변수만 보는 제약을
    모두 지키는 변수 값에서 선택을 묻는 제약을 뽑는다. 다음에 나머지 변수 값에서 변수만 보는 제약을 뽑는다. 그 값의 변이는 그런
    제약이 모두 지우므로, 선택을 묻는 제약이 무엇을 지우는지 늘어놓지 않아도 된다. 뽑을 때마다 없어도 되는 것을 뺀다. 둘째 걸음부터는
    셈의 한도가 _least 와 같다. 한도에 닿으면 변수만 보는 제약을 모두 든다.
    """
    from . import folded
    ev = folded.Evaluator(doc, functions, decisions=ds, work=sys.maxsize)
    if ev.assignment_count() > INFER_ASSIGNMENTS:
        return None
    some = (free or _unconstrained(doc, ds, functions))[0]
    if some == []:
        return [], []
    s = _Search(doc, ds, functions)
    if s.scan(s.early, ev.space, s.late) is None:
        return None
    space = folded.Evaluator(replace(doc, constraints=()), functions, decisions=ds, checked=True).space
    s.left = _enough(sys.maxsize - s.left, prod(len(space[v]) for v in s.ruled))
    # 변수 하나만 보는 제약을 지키는 값부터 본다. 까닭이 아닌 제약을 덜 뽑는다
    good = {v: set(values) for v, values in ev.space.items()}
    whole = {v: sorted(values, key=lambda x: x not in good[v]) for v, values in space.items()}
    if s.alone(whole, 4):                                        # 볼 것이 많으면 한도를 다 쓸 수 있으므로 일부만 쓴다
        return s.keep, []
    s.trim(s.late, s.early, ev.space)
    if s.scan(s.keep, whole, s.early) is None:
        if not (s.met or some):
            return None                                          # 제약이 없으면 변이가 있는지 모른다
        s.keep += [i for i in s.early if i not in s.keep]
    elif not s.alone(whole):
        s.trim(s.early, (), whole)
    sure = s.sure() if len(s.keep) > 1 else s.keep               # 제약이 없으면 변이가 있으므로, 하나이면 그것이 까닭이다
    return sorted(s.keep), [i for i in sorted(s.keep) if i not in sure]


class _Search:
    """변이를 모두 지우는 제약들을 뽑는다. 제약은 문서에서의 순서로 가리킨다."""

    def __init__(self, doc: m.SesDocument, ds: Optional[DecisionSet], functions) -> None:
        from . import folded
        self.doc, self.ds, self.functions = doc, ds, functions
        self.asks = [{v for x in (c.when, c.require, c.forbid) for v in folded.variables_of(x)} for c in doc.constraints]
        self.late = {i for i, c in enumerate(doc.constraints) if any(folded.selected_atoms(x) for x in (c.when, c.require, c.forbid))}
        self.early = set(range(len(doc.constraints))) - self.late                        # 변수만 보는 것
        self.size = [folded.size(c) for c in doc.constraints]
        self.ruled = folded.asked_variables(replace(doc, constraints=()))                # 규칙이 묻거나 개수를 주는 변수
        self.keep: list = []                      # 뽑은 것
        self.met: list = []                       # 뽑게 한 변이마다 (지키지 않는 제약들, 셈하지 못했거나 보지 않은 제약들)
        self.needed: set = set()                  # keep 에서 빼 보니 변이가 있던 것
        self.left = sys.maxsize                   # 셈의 남은 한도

    def broken(self, these, sigma: dict, seen=frozenset()) -> tuple:
        """these 가운데 그 변이가 (지키지 않는 것들, 함수가 실패해 셈하지 못한 것들)."""
        out: set = set()
        unknown: set = set()
        for i in these:
            try:
                if not self.ev._satisfied(self.doc.constraints[i], sigma, seen):
                    out.add(i)
            except AlgebraError:
                unknown.add(i)
        return out, unknown

    def scan(self, held, space: dict, grow: Optional[set] = None) -> Optional[bool]:
        """held 를 모두 지키는 변이가 있는가. 모르면 None. 남은 한도의 절반까지만 센다.

        grow 를 주면 그런 변이를 만날 때마다 그것이 지키지 않는 제약을 grow 에서 하나 뽑아 held 와 keep 에 넣고 끝까지 본다. 뽑을 것이
        없으면 None 이다. 이때는 한도를 다 쓴다.

        변수 값을 하나씩 바꾸며 돌아본다. 어긴 제약이 묻지 않는 뒤의 변수와, 규칙도 held 도 묻지 않는 변수는 바꾸어도 같으므로 넘긴다.
        규칙이 묻는 변수를 앞에 두고, 그 값이 그대로이면 변이들(terms)도 그대로 쓴다.
        """
        from . import folded
        plain, asking = [i for i in held if i not in self.late], [i for i in held if i in self.late]      # 변수 값마다 볼 것, 변이마다 볼 것
        shown = {*asking, *(self.late & grow if grow else ())}                           # 셈은 이것이 묻는 선택만 가른다
        names, unsure = sorted(space, key=lambda v: v not in self.ruled), False
        at, fixed, terms = [0] * len(names), None, {}
        most = self.left if grow is not None else self.left // 2
        self.ev = ev = folded.Evaluator(replace(self.doc, constraints=tuple(self.doc.constraints[i] for i in shown)), self.functions,
                                        decisions=self.ds, work=most, checked=True)
        asked = self.ruled.union(*(self.asks[i] for i in held))

        def last(i: int) -> int:
            return max(map(names.index, self.asks[i]), default=-1)

        try:
            while all(space.values()):
                sigma = {v: space[v][k] for v, k in zip(names, at)}
                ev.spend(1 + sum(self.size[i] for i in plain))
                out, lost = self.broken(plain, sigma)
                level = min(map(last, out), default=len(names) - 1)
                if not out and fixed != at[:len(self.ruled)]:
                    fixed, terms = at[:len(self.ruled)], ev.terms(sigma)
                for seen in () if out else terms:
                    ev.spend(1 + sum(self.size[i] for i in asking))
                    out, unknown = self.broken(asking, sigma, seen)
                    if out:
                        continue
                    unknown |= lost
                    if grow is None:
                        if not unknown:
                            return True
                        unsure = True
                        continue
                    i = self.pick(grow, sigma, seen, unknown | self.late - shown)
                    if i is None:
                        return None
                    ev.spend(sum(self.size[i] for i in grow))
                    asked |= self.asks[i]
                    if i in shown:
                        asking.append(i)
                    else:
                        plain.append(i)
                        level = last(i)
                        break
                while level >= 0 and (names[level] not in asked or at[level] + 1 == len(space[names[level]])):
                    level -= 1
                if level < 0:
                    break
                at[level:] = [at[level] + 1] + [0] * (len(at) - level - 1)
            return None if unsure else False
        except (folded.TooMuchWork, *UNCOUNTABLE):
            return None
        finally:
            self.left -= most - max(ev.work, 0)

    def pick(self, grow: set, sigma: dict, seen, unknown: set) -> Optional[int]:
        """그 변이가 지키지 않는 제약을 grow 에서 하나 뽑는다. 늘 문서에서 앞의 것을 뽑아야 뽑는 것이 적다."""
        out, more = self.broken(grow, sigma, seen)
        self.met.append((out, unknown | more))
        if not out:
            return None
        self.keep.append(min(out))
        return self.keep[-1]

    def sure(self) -> set:
        """keep 에서 빼면 변이가 생기는 것을 아는 것들. 그 하나만 지키지 않는 변이를 만났거나, 빼 보니 변이가 있었다."""
        keep = set(self.keep)
        return self.needed.union(*(out & keep for out, unknown in self.met if len(out & keep) == 1 and not unknown & keep))

    def alone(self, space: dict, share: int = 1) -> bool:
        """하나로 변이를 모두 지우는 제약이 있으면 그것만 keep 에 둔다. 그런 것은 met 의 어느 변이도 지키지 않는다.

        남은 한도를 share 로 나눈 만큼만 쓴다."""
        aside = self.left - self.left // share
        self.left -= aside
        found = None
        if len(self.keep) > 1:
            for i in sorted(set.intersection(*(out | unknown for out, unknown in self.met))):
                if self.left > 1 and self.scan([i], space) is False:
                    found = self.keep = [i]
                    break
        self.left += aside
        return found is not None

    def trim(self, these: set, also, space: dict) -> None:
        """also 를 함께 둔 채, 없어도 되는 these 를 keep 에서 뺀다."""
        for i in [i for i in self.keep if i in these]:
            if self.left > 1 and i not in self.sure():
                some = self.scan([*also, *(x for x in self.keep if x != i)], space)
                if some:
                    self.needed.add(i)
                elif some is False:
                    self.keep.remove(i)


UNCOUNTABLE = (AlgebraError, AttributeError, TypeError)          # 함수가 실패하거나, 결정의 모양이 틀렸거나, 개수에 상한이 없다
NOT_THE_DECISIONS = "결정이 하나도 없어도 이 문서에는 변이가 없다. 문서를 먼저 고친다"
NOT_TRIED = ". 이 가운데 {} 는 까닭이 아닐 수 있다. 셀 것이 많거나 셀 수 없어 빼 보지 못했다"
MAYBE_CONSTRAINTS = ". 제약도 까닭일 수 있다. 셀 것이 많거나 셀 수 없어 가리지 못했다"
INFER_ASSIGNMENTS = 200000         # 정해진 것을 찾아 줄 때 돌아보는 변수 값의 조합의 한도
CAUSE_WORK = 300000                # 까닭이 되는 결정과 제약을 저마다 가리며 하는 셈의 양의 한도(folded.Evaluator 의 work)
CAUSE_TIMES = 4                    # 문서가 커서 한 번 세는 데도 많이 들면 그 몇 배까지 더 센다
INFER_STEPS = 200                  # 자리마다 하나씩 채워 갈 때의 걸음 수의 한도
INFER_OPTIONS = 40                 # 한 선택 지점에서 하나씩 시험해 보는 선택지의 수의 한도
DEFAULTS_CLASH = ("문서의 기본값을 쓰면 만들 수 있는 변이가 없다. 결정을 따르는 변이는 남아 있으므로, 기본값과 달라야 하는 것을 결정으로 적는다. "
                  "막힌 곳은 ")
MAYBE_DEFAULTS = ". 문서의 기본값을 쓴 탓일 수 있다"


def _family(doc: m.SesDocument, ds: DecisionSet, functions, limit: Optional[int] = None):
    """결정 집합을 따르는 족을 정의 표 위에서 분석한 것. 셀 수 없으면 None."""
    from . import folded
    if any(c.node is not None for c in ds.choose):
        return None
    try:
        return folded.analyze(doc, functions, ds, max_assignments=INFER_ASSIGNMENTS if limit is None else limit)
    except (folded.TooManyAssignments, AlgebraError, AttributeError, TypeError):
        return None


def _narrowed(doc: m.SesDocument, ds: DecisionSet, fam) -> DecisionSet:
    """족의 모든 변이가 따르는 것을 정의를 가리킨 결정으로 더한다. 족은 바뀌지 않는다.

    변수, 대안, 개수는 놓인 자리마다 반드시 하나를 고르므로, 남은 선택지가 하나이면 모든 남은 변이가 그것을 골랐다.
    분해는 다르다. 구성원은 자리에 따라 분해를 내기도 하고 밀리기도 한다. 그래서 어떤 변이에서든 낸 분해를 모두
    남기고, 분해를 내지 않은 일이 있으면(밀렸거나 정하지 못했으면) "분해를 내지 않는다"도 함께 남긴다. 그것을 빼면
    다른 자리에서 밀린 구성원이 그 분해를 내야 하게 되어, 남아 있던 변이가 없어진다.
    """
    from . import folded
    more: dict = {}                                              # 열쇠에서 결정으로. 여럿을 남기는 같은 열쇠의 결정이 있으면 좁힌 것으로 바꾼다
    for owner, kind, group, options in folded.choice_rows(doc, fam):
        left = [o for o, alive in options if alive]
        if len(left) != 1 or kind == "aspect":
            continue                                             # 자리마다 다르게 정해졌다. 정의의 결정으로 적을 수 없다
        if kind == "variable":
            if ds.variables.get(owner) != (left[0],):
                ds = ds.assign(owner, left[0])
            continue
        c = (Choice(at=owner, specialization=group, alternative=(left[0],)) if kind == "alternative" else
             Choice(at=owner, multi_aspect=group, count=(left[0],)))
        more[c.key] = c
    quiet = {e[1] for e in fam.live if e[0] == "pushed"} | {z for e in fam.live if e[0] == "stuck" for z in e[2]}
    for owner in folded.occurring(doc):
        names = [x.name for x in folded.decompositions(doc.entities[owner])]
        gave = tuple(x for x in names if ("aspect", owner, "", x) in fam.live)         # 어떤 변이에서든 이 구성원이 낸 분해들
        if len(gave) == len(names):                              # 분해가 없거나, 낸 것이 분해 모두다. 좁힐 것이 없다
            continue
        if gave or owner in quiet:
            c = Choice(at=owner, aspect=gave + ((NO_DECOMPOSITION,) if owner in quiet else ()))
            more[c.key] = c
    return replace(ds, choose=tuple(c for c in ds.choose if c.key not in more) + tuple(more.values()))


def completed(doc: m.SesDocument, ds: Optional[DecisionSet] = None, functions=None) -> Optional[DecisionSet]:
    """결정 집합이 족을 변이 하나로 줄이면, 그 변이에서 정해진 것을 결정으로 더한 결정 집합. 아니면 None.

    남은 변이가 정확히 하나이면 변수 값과, 정의마다 남은 선택지가 하나인 선택 지점은 그 변이가 정한 것이다.
    선택 규칙이나 제약이 정한 것을 사람이 다시 적지 않아도 되게 한다. 족은 정의 표 위에서 센다(theory.md 7절).
    펼친 나무의 노드를 가리킨 결정이 있거나, 돌아볼 변수 값의 조합이 한도를 넘거나, 결정이 문서에 맞지 않으면 None.
    """
    ds = ds or DecisionSet()
    fam = _family(doc, ds, functions)
    if fam is None or fam.variants != 1:
        return None
    return _narrowed(doc, ds, fam)


def _with(ds: DecisionSet, e: "Undecided", option) -> DecisionSet:
    """조립이 물은 그 자리에 선택지 하나를 고른 결정을 더한 결정 집합."""
    if e.kind == "variable":
        return ds.assign(e.group, option)
    path = tuple(e.where)
    return ds.decide(Choice(path=path, specialization=e.group, alternative=(option,)) if e.kind == "alternative" else
                     Choice(path=path, multi_aspect=e.group, count=(option,)) if e.kind == "count" else
                     Choice(path=path, aspect=(option,)))


def build(doc: m.SesDocument, ds: Optional[DecisionSet] = None, profile: Profile = None, functions=None,
          use_defaults: bool = False, infer: bool = False) -> Built:
    """변수 값과 결정 집합이 정하는 변이 하나를 만든다.

    선택지가 둘 이상 남는 선택 지점이 있으면 Undecided, 만들 수 있는 변이가 없으면 Contradiction 을 낸다.
    use_defaults 이면 정해지지 않은 변수와 specialization 에 문서가 적어 둔 기본값(default)을 쓴다.

    infer 이면, 적힌 결정만으로는 선택 지점이 남아도 결정 집합이 족을 변이 하나로 줄일 때 그 변이를 만든다.
    남은 변이가 하나라는 것은 족 전체를 세어야 알 수 있으므로 그때만 정의 표 위의 분석을 한다.
    명령줄 도구와 묶음의 검사는 이것을 켠다. 그래서 선택지 표가 "남은 변이 1개"라고 하고 그 변이가 핵 적격이면,
    아래의 한도 안에서 그 결정 집합은 만들어진다. 결정이 펼친 나무의 노드를 가리키거나 족을 셀 수 없으면(개수에 위가
    없거나 변수 값의 조합이 한도를 넘으면) 아무것도 채우지 않는다.

    채우는 법은 둘이다. 먼저 선택지 표에서 남은 선택지가 하나인 지점을 정의를 가리킨 결정으로 더한다. 그래도
    조립이 어떤 자리를 물으면(한 정의가 자리마다 다르게 정해진 경우), 그 자리의 선택지를 하나씩 더해 족을 다시
    세고, 변이가 남는 선택지가 하나뿐이면 그것을 그 자리의 결정으로 더하고 이어 간다.

    infer 일 때 조립이 물었는데 결정을 따르는 변이가 없으면 Contradiction 을 낸다. 모자란 것이 아니라 어긋난 것이다.
    변이가 남는 선택지가 둘 이상인 자리에서는 Undecided 를 내되, 그 선택지들만 적는다. 고르면 변이가 없어지는
    선택지는 남은 선택지가 아니다. 한 지점의 선택지가 INFER_OPTIONS 개를 넘거나 시험해 본 선택지가 모두 INFER_STEPS 개를
    넘으면 가려내지 않고 조립이 물은 그대로 낸다. 자리마다 다르게 정해진 곳이 많을 때다. 물은 것을 그 자리의 결정으로 적으면 된다.

    남은 변이가 하나이면 기본값이 정할 것이 없으므로 use_defaults 여도 그 변이를 만든다. 만들 수 있는 변이가 남았는데
    기본값을 쓰다가 막히면 Contradiction 을 내고, 결정이 아니라 기본값이 걸렸다고 적는다(DEFAULTS_CLASH). 족을 셀 수
    없으면 만들 수 있는 변이가 남았는지 모르므로, 기본값의 탓일 수 있다고만 적는다(MAYBE_DEFAULTS).
    """
    try:
        return _build(doc, ds, profile, functions, use_defaults)
    except (Undecided, Contradiction) as first:
        if not infer or (isinstance(first, Contradiction) and not use_defaults):
            raise
        asked = first
    given = ds or DecisionSet()
    fam = _family(doc, given, functions)
    if fam is None and isinstance(asked, Contradiction):         # 족을 셀 수 없다. 기본값을 쓰지 않으면 막히지 않는가만 본다
        try:
            _build(doc, ds, profile, functions, False)
        except Undecided:
            raise Contradiction(f"{asked}{MAYBE_DEFAULTS}") from asked
        except Contradiction:
            pass
    if fam is None:
        raise asked
    if fam.variants == 0:                                        # 기본값을 쓰지 않아도 막힌다. 까닭도 기본값 없이 찾는다
        raise Contradiction(why_none(doc, given, functions) or "결정을 따르는 변이가 없다. 결정들이 서로 어긋나거나 규칙과 제약에 걸린다")
    use_defaults = use_defaults and fam.variants > 1
    more = _narrowed(doc, given, fam)                            # 모든 남은 변이가 따르는 결정만 더한다. 족은 그대로다
    budget = INFER_STEPS
    while True:
        try:
            built = _build(doc, more, profile, functions, use_defaults, given.choose)
            break
        except Undecided as e:
            # 조립이 물은 자리. 선택지마다 그것을 고른 족을 세어, 변이가 남는 선택지만 남긴다
            budget -= len(e.options)
            if len(e.options) > INFER_OPTIONS or budget < 0:
                raise
            alive = [o for o in e.options if getattr(_family(doc, _with(more, e, o), functions), "variants", 1)]
            if not alive and not fam.wellformed:
                raise Contradiction("결정을 따르는 변이 가운데 만들 수 있는 것이 없다. 규칙이 분해를 정하지 못하는 곳이 있다") from e
            if not alive:                                        # 족에는 변이가 있다. 기본값을 따라왔기 때문이다
                raise Contradiction(f"{DEFAULTS_CLASH}{'/'.join(e.where)} 다") from e
            if len(alive) > 1:
                raise Undecided(e.where, e.kind, e.group, alive)
            more = _with(more, e, alive[0])                      # 하나만 남는다. 그 자리의 결정으로 더하고 이어 간다
        except Contradiction as e:
            if use_defaults and fam.wellformed:
                raise Contradiction(f"{DEFAULTS_CLASH}다음과 같다. {e}") from e
            raise
    mine = {c.key for c in given.choose} | {o.key for o in given.set}
    return Built(built.layered, built.variant, built.sigma, built.used,
                 tuple(k for k in built.unused if k in mine))       # 찾아 준 결정이 쓰이지 않았다고 알리지 않는다


def _build(doc: m.SesDocument, ds: Optional[DecisionSet], profile: Profile, functions, use_defaults: bool,
           mine: Optional[tuple] = None) -> Built:
    """결정 집합 ds 로 변이 하나를 만든다. mine 은 그 가운데 사람이 적은 결정들이다. 막힌 까닭을 적을 때만 쓴다."""
    ds = ds or DecisionSet()
    _check(doc, ds)
    sigma = _sigma(doc, ds, use_defaults)
    u = Unfolding(doc, functions, sigma)
    by_def: dict = {}
    by_path: dict = {}
    by_node: dict = {}
    for c in ds.choose:
        table, where = ((by_def, c.at) if c.at is not None else
                        (by_path, tuple(c.path)) if c.path is not None else (by_node, tuple(c.node)))
        table.setdefault(where, []).append(c)
    used: dict = {}

    def decisions(def_name: str, path: tuple, cp: tuple, kind: str, group: str = "") -> list:
        """그 엔티티 노드의 그 선택 지점에 걸린 결정들."""
        if not ds.choose:
            return []
        found = [c for c in by_def.get(def_name, []) + by_path.get(cp, []) + by_node.get(path, [])
                 if c.kind == kind and (kind == "aspect" or group == (c.specialization or c.multi_aspect))]
        for c in found:
            used[c.key] = True
        return found

    def cluster(def_name: str, path: tuple, cp: tuple, replicas: tuple) -> list:
        """엔티티와, specialization마다 고른 대안들. 합쳐져 구성요소 하나가 되는 (정의, 노드)의 목록이다."""
        e = u.entity(def_name, path, replicas)
        out = [(e, path)]
        for sp in e.specializations.values():
            ruled = options = _allowed(sp, sigma, functions)     # 선택 규칙이 정하면 그것 하나다
            here = decisions(def_name, path, cp, "specialization", sp.name)
            for c in here:
                options = [x for x in options if x in c.alternative]
            if len(options) > 1 and use_defaults and sp.default in options:
                options = [sp.default]
            if not options:
                raise Contradiction(f"{'/'.join(cp)}: specialization {sp.name} 에 남는 대안이 없다. "
                                    + _clash(here, "alternative", ruled, list(sp.alternatives), mine))
            if len(options) > 1:
                raise Undecided(cp, "alternative", sp.name, options)
            sp_path = path + (sp.name,)
            u.kinds[sp_path] = SPEC
            out += cluster(options[0], sp_path + (options[0],), cp, replicas)
        return out

    def component(def_name: str, path: tuple, cp: tuple, replicas: tuple) -> None:
        members = cluster(def_name, path, cp, replicas)
        if any(e.stereotype == m.Stereotype.VOID for e, _ in members):
            for e, y in members:                                 # 빠지는 구성요소. 분해 대신 "빠짐"을 고르고 그 아래는 없다
                if e.aspects or e.multi_aspects:
                    u.kinds[y + (GONE,)] = ASP
            return
        owners = [(e, y) for e, y in members if e.aspects or e.multi_aspects]
        if not owners:
            return

        def hidden(e, y, name: str) -> bool:
            """구성원 노드 y 의 분해 name 을, y 아래의 골라진 구성원이 redefines 로 가리는가."""
            return any(len(yz) > len(y) and yz[:len(y)] == y and
                       (z.redefines == "*" or (z.redefines is not None and name in z.redefines)) for z, yz in members)

        fams = {e.name: list(e.aspects.values()) + list(e.multi_aspects.values()) for e, _ in owners}
        cand = [(e, y, a) for e, y in owners for a in fams[e.name] if not hidden(e, y, a.name)]
        live = {e.name for e, _, _ in cand}                      # 후보를 가진 구성원
        for e, y in owners:                                      # 분해가 모두 가려진 구성원은 "가려짐"을 고른다
            if e.name not in live:
                u.kinds[y + (HIDDEN,)] = ASP
        if not cand:
            return
        node = {e.name: y for e, y in owners}
        names = {e.name: {a.name for a in fams[e.name]} for e, _ in owners}
        said: list = []                                          # 분해에 대한 (결정, 그것이 말하는 구성원)들
        for e, y in owners:
            for c in decisions(e.name, y, cp, "aspect"):
                one = (c, None if c.path is not None else e.name)    # 자리를 가리킨 것은 구성요소에 대한 말이다 (theory.md 정의 15)
                if one not in said and (one[1] is None or e.name in live):    # 분해가 모두 가려진 구성원에게는 할 말이 없다
                    said.append(one)
        options = []
        dec = [(e, a) for e, _, a in cand if a.rule is None or _eval(a.rule, sigma, functions)]
        if not dec:
            how = _Demanded if any(NO_DECOMPOSITION not in c.aspect for c, _ in said) else _Stuck
            raise how(f"{'/'.join(cp)}: 분해를 정할 수 없다. 후보 분해 {[f'{e.name}/{a.name}' for e, _, a in cand]} 의 규칙이 모두 거짓이다")
        for e, a in dec:
            if not all(_admits(c, of, e.name, a.name, names) for c, of in said):
                continue
            if isinstance(a, m.Aspect):
                options.append((e, a, None))
                continue
            card = a.cardinality
            here = decisions(e.name, node[e.name], cp, "multi_aspect", a.name)
            if isinstance(card, m.RangeCard) and (card.max is None or here):
                # 상한이 없으면 결정이 개수를 정해야 한다. 상한이 있어도 아주 클 수 있으므로 결정이 있으면 거기서 고른다
                counts = sorted({n for n in here[0].count if n in _Counts(doc, a)}) if here else None
            else:
                counts = counts_of(a, sigma)
            for c in here:
                counts = [n for n in counts if n in c.count]
            if counts is None:
                raise Undecided(cp, "count", a.name, [f"{card.min} 이상"])
            options += [(e, a, n) for n in counts]
        if not options:
            cands = []
            for e, _, a in cand:
                multi = isinstance(a, m.MultiAspect)
                span = multi and isinstance(a.cardinality, m.RangeCard)      # 범위는 늘어놓지 않는다. 아주 클 수 있다
                cands.append(_Candidate(e.name, a.name, any(a is x for _, x in dec),
                                        None if not multi else _Counts(doc, a) if span else counts_of(a, sigma)))
                if multi:
                    said += [(c, (e.name, a.name)) for c in decisions(e.name, node[e.name], cp, "multi_aspect", a.name)]
            hid = [(e.name, a.name) for e, y in owners for a in fams[e.name] if hidden(e, y, a.name)]
            raise Contradiction(f"{'/'.join(cp)}: 남는 분해가 없다. {_no_decomposition(cands, said, names, hid, mine)}")
        if len(options) > 1:
            names = list(dict.fromkeys(a.name for _, a, _ in options))
            if len(names) > 1:
                raise Undecided(cp, "aspect", "", names)
            raise Undecided(cp, "count", names[0], [n for _, _, n in options])
        e, a, n = options[0]
        y = node[e.name]
        for z, yz in owners:                                     # 밀린 구성원은 "밀림"을 고른다
            if z is not e and z.name in live:
                u.kinds[yz + (PUSHED,)] = ASP
        if isinstance(a, m.Aspect):
            a_path = u.aspect(e, a, y)
            for part in a.parts:
                component(part.def_name, a_path + (part.part_name,), cp + (part.part_name,), replicas)
        else:
            a_path, names = u.multi(e, a, n, y)
            for i, name in enumerate(names):
                component(a.part.def_name, a_path + (name,), cp + (name,), replicas + ((i, n),))

    component(doc.root.name, u.root, u.root, ())
    u.variables()
    u.tree = Tree(u.kinds, u.labels)
    start = len(u.clauses)
    u.constraints()
    V = frozenset(u.tree.nodes)
    for c, clause in zip(doc.constraints, u.clauses[start:]):
        if not holds(clause, V):
            raise Contradiction(f"제약 {c.name} 을 어긴다")
    L = layered(doc, u.result(), profile, extensions_of(doc))
    missing = []
    if ds.set:
        # 정의 수준의 것은 위에서 문서로 판정했다. 구성요소 경로로 가리킨 것은 만든 구조에서만 볼 수 있다.
        # 그 구성요소나 속성이 이 변이에 없으면 쓰이지 않은 것으로 알리고, 타입이 맞지 않으면 멈춘다
        for key, why in override_problems(L, ds):
            if "타입" in why:
                raise AlgebraError(f"{'/'.join('/'.join(x) if isinstance(x, tuple) else str(x) for x in key)}: {why}")
            missing.append(key)
        # 빠진 구성요소를 가리킨 재정의도 쓰이지 않은 것이다. 그 구성요소의 노드는 나무에 있지만 만들어지지 않는다
        live: set = set()
        stack = [skeleton(u.tree, L.void, V)]
        while stack:
            comp = stack.pop()
            if comp is not None:
                live.update(comp.members)
                stack += list(comp.parts.values())
        declared = next((x.decls for x in L.extensions if x.name == "attr"), {})
        for o in ds.set:
            if o.key not in missing and not any(y in live and o.attribute in (declared.get(y) or {})
                                                for y in owners(u.tree, o)):
                missing.append(o.key)
        L = with_overrides(L, ds, skip_invalid=True)
    unused = tuple(c.key for c in ds.choose if c.key not in used) + tuple(o.key for o in ds.set if o.key in missing)
    return Built(L, V, sigma, tuple(used), unused)
