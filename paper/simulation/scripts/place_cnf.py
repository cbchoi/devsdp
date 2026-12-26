"""자리 부호화: SES 문서의 변이를 명제식(CNF)의 모형으로 옮긴다. 모형의 수가 변이의 수다.

main.tex 의 정의를 글에서 바로 옮겼다. ses_core 를 부르지 않는다. 읽는 것도 적재기가 만든 모델이 아니라 YAML 의
표(dict)다. 다만 적재기가 받아들이는 문서만 다룬다. 문서의 조건(W1 에서 W8, 5-R, W-R)이 성립한다고 본다.

펼친 나무 T(D) 와 다른 점: 나무의 노드마다가 아니라 자리(부분의 이름의 열)마다 변수를 둔다. 서로 다른 분해가 같은
이름의 부분을 두면 그 부분의 변수를 함께 쓴다. 한 자리에는 구성요소가 많아야 하나이기 때문이다.

변수
  v[x, c]           변수 x 의 값이 c
  mem[q, y]         자리 q 의 병합체에 정의 y 가 든다. (W6') 때문에 y 의 바탕의 사슬이 하나라 y 가 그 자리의 바탕을 정한다
  rem[q]            자리 q 의 구성요소가 빠졌다
  cand/dec[q, y, x] 분해 (y, x) 가 후보다 / 규칙을 통과한 후보다
  ch[q, y, x(, n)]  자리 q 의 상태가 split(y, x(, n)) 이다
그 밖의 변수는 모두 위의 것에서 정해지므로 모형과 변이가 하나씩 대응한다.
"""

from __future__ import annotations

import itertools
import operator

OPS = {"eq": operator.eq, "ne": operator.ne, "lt": operator.lt, "le": operator.le, "gt": operator.gt, "ge": operator.ge,
       "in": lambda a, b: a in b}


def _part(p) -> tuple:
    """(부분의 이름, 정의의 이름)."""
    return (p, p) if isinstance(p, str) else (p.get("alias") or p["def"], p["def"])


def _domain(v: dict) -> list:
    if v.get("values") is not None:
        return list(v["values"])
    if v["type"] == "bool":
        return [False, True]
    lo, hi = v["range"]
    return list(range(lo, hi + 1))


def _variables(e, out: set) -> set:
    if isinstance(e, dict):
        if "var" in e:
            out.add(e["var"])
        for x in e.values():
            _variables(x, out)
    elif isinstance(e, list):
        for x in e:
            _variables(x, out)
    return out


def _has_selected(e) -> bool:
    if isinstance(e, dict):
        return "selected" in e or any(_has_selected(x) for x in e.values())
    return isinstance(e, list) and any(_has_selected(x) for x in e)


class Encoding:
    def __init__(self, d: dict, functions=None):
        self.ents, self.functions = d["entities"], functions or {}
        self.root = next(n for n, e in self.ents.items() if (e or {}).get("root"))
        self.clauses: list = []
        self.blocks: list = []                 # 자리마다 절이 시작하는 곳 (BDD 를 만들 때 쓴다)
        self.names: list = [None]              # 변수의 뜻. 1에서 센다
        self.near: list = [None]               # 변수가 딸린 자리. BDD 의 변수 순서를 정할 때 쓴다
        self.at: tuple = ()
        self.v, self.tables = {}, {}
        self.mem, self.ch, self.count = {}, {}, {}
        self.wf: list = []                     # 핵 적격의 절. variants 를 셀 때는 넣지 않는다
        self.dom = {x: _domain(v) for x, v in (d.get("variables") or {}).items()}
        for x, cs in self.dom.items():
            self.v[x] = [self.new(("v", x, c)) for c in cs]
            self.exactly_one(self.v[x])
        self.places(d)
        self.blocks.append(len(self.clauses))
        self.at = ()
        for c in d.get("constraints") or []:
            self.constraint(c)

    # 절 ---------------------------------------------------------------------

    def new(self, name) -> int:
        self.names.append(name)
        self.near.append(self.at)
        return len(self.names) - 1

    def add(self, *lits) -> None:
        self.clauses.append(list(lits))

    def at_most_one(self, xs: list) -> None:
        """짝마다의 절. 많으면 앞에서부터의 '또는'을 변수로 두고 이어 간다(값이 정해지는 변수다)."""
        if len(xs) <= 6:
            for a, b in itertools.combinations(xs, 2):
                self.add(-a, -b)
            return
        before = xs[0]
        for x in xs[1:-1]:
            self.add(-before, -x)
            before = self.either([before, x])
        self.add(-before, -xs[-1])

    def exactly_one(self, xs: list) -> None:
        self.add(*xs)
        self.at_most_one(xs)

    def either(self, xs: list) -> int:
        """xs 의 '또는'과 같은 변수."""
        if len(xs) == 1:
            return xs[0]
        o = self.new(("or", tuple(xs[:4])))
        self.add(-o, *xs)
        for x in xs:
            self.add(-x, o)
        return o

    def both(self, xs: list) -> int:
        return xs[0] if len(xs) == 1 else -self.either([-x for x in xs])

    # 변수에 대한 조건 ----------------------------------------------------------

    def value(self, e, env: dict):
        if not isinstance(e, dict):
            return e
        if "all" in e:
            return all([self.value(x, env) for x in e["all"]])
        if "any" in e:
            return any([self.value(x, env) for x in e["any"]])
        if "not" in e:
            return not self.value(e["not"], env)
        left = env[e["var"]] if "var" in e else self.functions[e["call"]](*[self.value(a, env) for a in e.get("args", [])])
        op = next((k for k in OPS if k in e), None)
        return left if op is None else OPS[op](left, self.value(e[op], env))

    def table(self, holds, xs: list) -> int:
        """변수들 xs 의 값의 조합마다 참과 거짓이 정해지는 조건의 변수."""
        r = self.new(("rule", tuple(xs)))
        for idx in itertools.product(*(range(len(self.dom[x])) for x in xs)):
            env = {x: self.dom[x][i] for x, i in zip(xs, idx)}
            self.add(*(-self.v[x][i] for x, i in zip(xs, idx)), r if holds(env) else -r)
        return r

    def condition(self, e) -> int:
        key = repr(e)
        if key not in self.tables:
            self.tables[key] = self.table(lambda env: bool(self.value(e, env)), sorted(_variables(e, set())))
        return self.tables[key]

    # 자리 --------------------------------------------------------------------

    def covers(self, z: str, name: str) -> bool:
        r = self.ents[z].get("redefines")
        return r is not None and (r == "*" or name == r or (not isinstance(r, str) and name in r))

    def places(self, d: dict) -> None:
        here = {(self.root,): {self.root: [None]}}     # 자리 -> 바탕 정의 -> 그것을 놓는 선택들. None 은 늘 참이다
        while here:
            below: dict = {}
            for q, bases in here.items():
                self.blocks.append(len(self.clauses))
                self.place(q, bases, below)
            here = below

    def place(self, q: tuple, bases: dict, below: dict) -> None:
        self.at, members = q, []
        for d, on in bases.items():
            lit = self.new(("mem", q, d))
            if on == [None]:
                self.add(lit)
            else:
                self.add(-lit, *on)
                for x in on:
                    self.add(-x, lit)
            members += self.merged(q, d, lit)
        void = [self.mem[q, y] for y, _ in members if self.ents[y].get("stereotype") == "void"]
        rem = self.either(void) if void else None
        if q == (self.root,) and rem:
            self.wf.append([-rem])
        cands, decs, chosen = [], [], []
        for y, under in members:
            e = self.ents[y]
            for multi, x, a in [(False, k, a) for k, a in (e.get("aspects") or {}).items()] \
                    + [(True, k, a) for k, a in (e.get("multi_aspects") or {}).items()]:
                need = [self.mem[q, y]] + ([-rem] if rem else []) + [-self.mem[q, z] for z in under if self.covers(z, x)]
                cand = self.both(need)
                dec = self.both([cand, self.condition(a["rule"])]) if a.get("rule") is not None else cand
                cands.append(cand)
                decs.append(dec)
                ch = self.new(("ch", q, y, x))
                self.ch[q, y, x] = ch
                self.add(-ch, dec)
                chosen.append(ch)
                if multi:
                    self.replicas(q, y, x, a, ch, below)
                else:
                    for name, target in map(_part, a["parts"]):
                        below.setdefault(q + (name,), {}).setdefault(target, []).append(ch)
        self.at_most_one(chosen)
        for dec in decs:
            self.add(-dec, *chosen)                    # 규칙을 통과한 후보가 있으면 그 가운데 하나로 나뉜다
        for cand in cands:
            self.wf.append([-cand, *decs])             # 정하지 못하는 구성요소가 없다

    def merged(self, q: tuple, y: str, lit: int) -> list:
        """[(구성원, 그 아래의 구성원들)]. 자리 q 의 병합체에 들 수 있는 것 전부다."""
        self.mem[q, y] = lit
        out = []
        for s in (self.ents[y].get("specializations") or {}).values():
            alts = {a: self.new(("mem", q, a)) for a in s["alternatives"]}
            for a in alts.values():
                self.add(-a, lit)
            self.add(-lit, *alts.values())
            self.at_most_one(list(alts.values()))
            if s.get("select") is not None:
                rule = s["select"]
                xs = sorted(_variables(rule, set()))

                def picks(env, rule=rule):
                    while isinstance(rule, dict):
                        rule = rule["then"] if self.value(rule["when"], env) else rule.get("else")
                    return rule

                for a, la in alts.items():
                    self.add(-lit, -self.table(lambda env, a=a: picks(env) == a, xs), la)
            for a, la in alts.items():
                out += self.merged(q, a, la)
        return [(y, [z for z, _ in out])] + out

    def replicas(self, q: tuple, y: str, x: str, a: dict, ch: int, below: dict) -> None:
        card, naming = a["cardinality"], a.get("naming", "{part}_{i}")
        name, target = _part(a["part"])
        if isinstance(card, int):
            counts = [card]
        elif "var" in card:
            counts = sorted(set(self.dom[card["var"]]))
        else:
            counts = list(range(card["min"], card["max"] + 1))
        lits = {n: self.new(("n", q, y, x, n)) for n in counts}
        self.count[q, y, x] = lits
        for n, l in lits.items():
            self.add(-l, ch)
            if isinstance(card, dict) and "var" in card:
                self.add(-l, self.v[card["var"]][self.dom[card["var"]].index(n)])
        self.add(-ch, *lits.values())
        if "{n}" in naming:                            # 이름이 개수에 달려 있으면 개수마다 자리가 다르다
            self.at_most_one(list(lits.values()))
            for n, l in lits.items():
                for i in range(n):
                    below.setdefault(q + (naming.format(i=i, n=n, part=name),), {}).setdefault(target, []).append(l)
            return
        more = None                                    # more: 개수가 i 보다 크다. 뒤에서부터 이어 간다
        for i in range(counts[-1] - 1, -1, -1):
            self.at = q + (naming.format(i=i, part=name),)
            l = lits.get(i + 1)
            if l is not None:                          # 개수 i + 1 의 변수는 i 번째 복제본의 곁에 둔다
                self.near[l] = self.at
                if isinstance(card, dict) and "var" in card:
                    self.near[self.v[card["var"]][self.dom[card["var"]].index(i + 1)]] = self.at
            if l is not None:
                if more is not None:
                    self.add(-l, -more)
                more = l if more is None else self.either([l, more])
            below.setdefault(q + (naming.format(i=i, part=name),), {}).setdefault(target, []).append(more)
        self.at = q
        if 0 in lits and more is not None:
            self.add(-lits[0], -more)

    def order(self) -> list:
        """자리를 깊이 우선으로 늘어놓고 변수를 자기 자리에 붙인 순서. 구조를 아는 사람이 고를 만한 BDD 의 순서다."""
        first: dict = {}
        for q in self.near[1:]:
            for k in range(len(q) + 1):
                first.setdefault(q[:k], len(first))    # 형제끼리는 처음 나온 순서
        key = {q: tuple(first[q[:k]] for k in range(len(q) + 1)) for q in set(self.near[1:])}
        return sorted(range(1, len(self.names)), key=lambda x: (key[self.near[x]], x))

    # 제약 --------------------------------------------------------------------

    def constraint(self, c: dict) -> None:
        out = []
        if c.get("require") is not None:
            out.append(self.formula(c["require"]))
        if c.get("forbid") is not None:
            out.append(-self.formula(c["forbid"]))
        when = [-self.formula(c["when"])] if c.get("when") is not None else []
        for l in out:
            self.add(*when, l)

    def formula(self, e) -> int:
        if not _has_selected(e):
            return self.condition(e)
        if "all" in e:
            return self.both([self.formula(x) for x in e["all"]])
        if "any" in e:
            return self.either([self.formula(x) for x in e["any"]])
        if "not" in e:
            return -self.formula(e["not"])
        found = self.selected(e["selected"])
        if found:
            return self.either(found)
        no = self.new(("false",))
        self.add(-no)
        return no

    def selected(self, s) -> list:
        """그 선택이 일어나는 자리마다의 변수들."""
        path = None
        if isinstance(s, str):
            node, _, choice = s.partition("=")
            y0, _, group = node.partition("/")
        else:
            y0, path = s.get("at"), tuple(s["path"]) if s.get("path") is not None else None
            group = s.get("specialization") or s.get("multi_aspect") or ""
            choice = s.get("alternative", s.get("count", s.get("aspect")))
        out = []
        for (q, y) in self.mem:
            if (path is None and y != y0) or (path is not None and q != path):
                continue
            e = self.ents[y]
            if not group:
                if (q, y, choice) in self.ch:
                    out.append(self.ch[q, y, choice])
            elif group in (e.get("specializations") or {}):
                if choice in e["specializations"][group]["alternatives"]:
                    out.append(self.mem[q, choice])
            elif group in (e.get("multi_aspects") or {}):
                n = self.count[q, y, group].get(int(choice))
                if n is not None:
                    out.append(n)
        return out


def counted(clauses: list, nvars: int) -> int:
    """작은 식의 모형의 수. 단위 전파를 하는 가장 단순한 되짚기다. E1 과 시험에서 쓴다."""
    def go(cs, free):
        while True:
            unit = next((c[0] for c in cs if len(c) == 1), None)
            if unit is None:
                break
            free -= 1
            cs = [[l for l in c if l != -unit] for c in cs if unit not in c]
            if any(not c for c in cs):
                return 0
        if not cs:
            return 2 ** free
        x = cs[0][0]
        return go(cs + [[x]], free) + go(cs + [[-x]], free)
    return go([list(dict.fromkeys(c)) for c in clauses], nvars)
