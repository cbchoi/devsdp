"""정의마다 한 번씩 Ganak 으로 세는 기준선 (revision_plan.md, 2026-12-24 셋째 검토의 지적).

자리 부호화 전체를 계수기에 주는 대신(e3_counters.py 의 ganak), 구성요소의 바탕이 되는 정의마다 그 병합체만 부호화해 센다.
부분은 잎으로 바꾸고, 고른 분해마다 따로 센 뒤 부분의 정의의 수를 곱한다. 복제는 거듭제곱의 합이다. 이렇게 나누어도 되는
까닭은 정리 2 의 (a) 와 같다: 한 정의에서 나온 구성요소의 선택은 놓인 자리와 무관하다. 그래서 selected 를 가진 제약이 있는
문서에는 쓸 수 없다. 국소 부호화와 세는 일은 place_cnf.py 와 계수기가 하고, ses_core 를 부르지 않는다.
"""

from __future__ import annotations

import itertools

import place_cnf
from place_cnf import _domain, _has_selected, _part, _variables


class NotApplicable(Exception):
    """selected 를 가진 제약이 있어 정의마다 나누어 셀 수 없다."""


class ByDefinition:
    def __init__(self, d: dict, count):
        """count(절, 변수의 수) 가 모형의 수를 낸다."""
        self.constraints = d.get("constraints") or []
        if any(_has_selected(c) for c in self.constraints):
            raise NotApplicable
        self.ents = {n: e or {} for n, e in d["entities"].items()}
        self.root = next(n for n, e in self.ents.items() if e.get("root"))
        self.dom = {x: _domain(v) for x, v in (d.get("variables") or {}).items()}
        self.types = d.get("variables") or {}
        self.model_count, self.memo, self.needs, self.calls = count, {}, {}, 0

    def members(self, d: str) -> list:
        out, todo = [], [d]
        while todo:
            y = todo.pop()
            out.append(y)
            todo += [a for s in (self.ents[y].get("specializations") or {}).values() for a in s["alternatives"]]
        return out

    def parts(self, y: str) -> list:
        """[(분해의 이름, 부분의 정의들, 개수의 표기 또는 None)]."""
        e = self.ents[y]
        return [(x, [_part(p)[1] for p in a["parts"]], None) for x, a in (e.get("aspects") or {}).items()] + \
               [(x, [_part(a["part"])[1]], a["cardinality"]) for x, a in (e.get("multi_aspects") or {}).items()]

    def reads(self, d: str) -> list:
        """d 와 그 아래의 정의들이 읽는 변수들."""
        if d not in self.needs:
            found: set = set()
            for y in self.members(d):
                _variables(self.ents[y], found)
                for _, targets, _ in self.parts(y):
                    for t in targets:
                        found |= set(self.reads(t))
            self.needs[d] = sorted(found)
        return self.needs[d]

    def local(self, d: str, env: dict) -> tuple:
        """({(구성원, 분해): 그 분해를 고르는 선택의 수}, 분해를 고르지 않는 선택의 수, 그 가운데 정할 수 없지 않은 것, 빠지지도 않은 것)."""
        members, ents = self.members(d), {"": {}}
        for y in members:
            e = dict(self.ents[y], root=y == d)
            e.pop("multi_aspects", None)
            e["aspects"] = {}
            for x, a in list((self.ents[y].get("aspects") or {}).items()) + list((self.ents[y].get("multi_aspects") or {}).items()):
                e["aspects"][x] = {"parts": [""], **({"rule": a["rule"]} if a.get("rule") is not None else {})}
            ents[y] = e
        used = sorted(set().union(*(_variables({k: ents[y].get(k) for k in ("aspects", "specializations")}, set()) for y in members)))
        key = (d, tuple(env[x] for x in used))
        if key not in self.memo:
            c = place_cnf.Encoding({"entities": ents, "variables": {x: {"type": self.types[x]["type"], "values": [env[x]]} for x in used}})
            n, none = len(c.names) - 1, [[-v] for v in c.ch.values()]
            sure = [w for w in c.wf if len(w) > 1]            # 한 글자짜리 절은 "뿌리가 빠지지 않는다"뿐이다
            self.calls += len(c.ch) + 3
            self.memo[key] = ({(y, x): self.model_count(c.clauses + [[v]], n) for (_, y, x), v in c.ch.items()},
                              self.model_count(c.clauses + none, n), self.model_count(c.clauses + none + sure, n),
                              self.model_count(c.clauses + none + c.wf, n))
        return self.memo[key]

    def component(self, d: str, env: dict) -> tuple:
        """바탕이 d 인 구성요소의 (선택의 수, 핵 적격인 것, 핵 적격이고 빠지지 않은 것)."""
        key = (d, tuple(env[x] for x in self.reads(d)), "all")
        if key not in self.memo:
            chosen, every, sure, present = self.local(d, env)
            total, good = 0, 0
            for y in self.members(d):
                for x, targets, card in self.parts(y):
                    ways = chosen[y, x]
                    if not ways:
                        continue
                    a = b = 1
                    for t in targets:
                        u = self.component(t, env)
                        a, b = a * u[0], b * u[1]
                    if card is not None:
                        lo, hi = (card, card) if isinstance(card, int) else (env[card["var"]],) * 2 if "var" in card \
                            else (card["min"], card["max"])
                        a, b = powers(a, lo, hi), powers(b, lo, hi)
                    total, good = total + ways * a, good + ways * b
            self.memo[key] = (total + every, good + sure, good + present)
        return self.memo[key]

    def count(self) -> tuple:
        names = sorted(set(self.reads(self.root)) | _variables(self.constraints, set()))
        free = 1
        for x, values in self.dom.items():
            free *= 1 if x in names else len(values)
        test = place_cnf.Encoding({"entities": {"": {"root": True}}})
        total = good = 0
        for values in itertools.product(*(self.dom[x] for x in names)):
            env = dict(zip(names, values))
            if all(self.holds(test, c, env) for c in self.constraints):
                u = self.component(self.root, env)
                total, good = total + u[0], good + u[2]
        return total * free, good * free

    @staticmethod
    def holds(test, c: dict, env: dict) -> bool:
        if c.get("when") is not None and not test.value(c["when"], env):
            return True
        return (c.get("require") is None or bool(test.value(c["require"], env))) and \
            (c.get("forbid") is None or not test.value(c["forbid"], env))


def powers(c: int, lo: int, hi: int) -> int:
    """c 의 lo 제곱에서 hi 제곱까지의 합."""
    term, out = c ** lo, 0
    for _ in range(lo, hi + 1):
        out += term
        term *= c
    return out


def count(d: dict, model_count) -> tuple:
    return ByDefinition(d, model_count).count()
