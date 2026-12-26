"""실험 E1의 덧붙임: 작은 문서마다 변이 수를 도구 밖의 계수기로 다시 센다 (revision_plan.md 2.1절).

문서를 자리 부호화(place_cnf.py. ses_core 를 부르지 않는다)로 CNF 로 옮기고 계수기 둘로 센다. Ganak 은 남이 만든 것이지만
요소의 값을 해시로 기억하므로 아주 작은 확률로 틀릴 수 있고, pyganak 에서는 이것을 끌 수 없다. place_cnf.counted 는 우리가
쓴 스무 줄짜리 되짚기로, 확률에 기대지 않는다. 족 수준 계산(folded.count)의 변이 수, 핵 적격인 변이 수와 견준다. 부호화의 조항을 하나씩 뺀 것도 돌려, 이 대조가
어긋남을 잡는지 본다.

준비: pip install pyganak==2.11.0      쓰는 법: python paper/simulation/scripts/e1_counter.py   (4 코어에서 5분쯤)
"""

from __future__ import annotations

import collections
import json
import multiprocessing
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
sys.path[:0] = [ROOT, os.path.join(ROOT, "tests"), os.path.dirname(os.path.abspath(__file__))]

import bounded_docs  # noqa: E402
import place_cnf  # noqa: E402

OUT = os.path.join(ROOT, "paper", "simulation", "results")


def ganak(clauses: list, nvars: int) -> int:
    from pyganak import Counter
    c = Counter()
    c.new_vars(nvars)
    c.add_clauses(clauses)
    return c.count()


class NoHiding(place_cnf.Encoding):
    def covers(self, z, name):
        return False


class NamesIgnored(place_cnf.Encoding):
    def covers(self, z, name):
        return self.ents[z].get("redefines") is not None


class NoRules(place_cnf.Encoding):
    def place(self, q, bases, below):
        saved = {}
        for y in self.ents:
            for kind in ("aspects", "multi_aspects"):
                for a in (self.ents[y].get(kind) or {}).values():
                    if "rule" in a:
                        saved[id(a)] = (a, a.pop("rule"))
        try:
            super().place(q, bases, below)
        finally:
            for a, r in saved.values():
                a["rule"] = r


class NoVoid(place_cnf.Encoding):
    def place(self, q, bases, below):
        voids = [e for e in self.ents.values() if e.get("stereotype") == "void"]
        for e in voids:
            e["stereotype"] = "atomic"
        try:
            super().place(q, bases, below)
        finally:
            for e in voids:
                e["stereotype"] = "void"


BROKEN = {"no_hiding": NoHiding, "names_ignored": NamesIgnored, "no_rules": NoRules, "no_void": NoVoid}


def both(e, count=ganak) -> tuple:
    n = len(e.names) - 1
    return count(e.clauses, n), count(e.clauses + e.wf, n)


def work(job: tuple) -> tuple:
    from ses_core import folded, load_ses_dict
    from ses_core.loader import LoadError
    family, start, step = job
    st: collections.Counter = collections.Counter()
    differs = []
    for i, d in enumerate(bounded_docs.FAMILIES[family]()):
        if i % step != start:
            continue
        try:
            doc = load_ses_dict(d)
        except LoadError:
            st["rejected"] += 1
            continue
        want = folded.count(doc)
        e = place_cnf.Encoding(d)
        got, sure = both(e), both(e, place_cnf.counted)
        st["documents"] += 1
        st["variants"] += got[0]
        st["wellformed"] += got[1]
        if not got == sure == want:
            differs.append({"family": family, "index": i, "ganak": got, "counted": sure, "folded": want})
        if i % 20 == start % 20:                       # 망가뜨린 부호화는 일부 문서에서만 본다
            st["broken_documents"] += 1
            for name, cls in BROKEN.items():
                st[name] += both(cls(d)) != want
    return family, st, differs


def main() -> int:
    from importlib.metadata import version
    began, step = time.time(), 4 * (os.cpu_count() or 1)
    total, differs, per = collections.Counter(), [], {}
    with multiprocessing.Pool() as pool:
        for family, st, bad in pool.imap_unordered(work, [(f, k, step) for f in bounded_docs.FAMILIES for k in range(step)]):
            total.update(st)
            per.setdefault(family, collections.Counter()).update(st)
            differs += bad
    out = {"counters": [f"pyganak {version('pyganak')}", "place_cnf.counted"], "seconds": round(time.time() - began), "total": dict(total),
           "families": {f: dict(c) for f, c in sorted(per.items())}, "differs": len(differs), "examples": differs[:20]}
    os.makedirs(OUT, exist_ok=True)
    with open(os.path.join(OUT, "e1_counter.json"), "w") as f:
        json.dump(out, f, indent=1)
    print(json.dumps({k: v for k, v in out.items() if k != "families"}, indent=1))
    return 1 if differs else 0


if __name__ == "__main__":
    sys.exit(main())
