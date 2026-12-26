"""실험 E3의 덧붙임: 족 수준 계산을 기존 계수기와 견준다 (revision_plan.md 2.2절).

같은 일을 시킨다. 변이 수와 핵 적격인 변이 수, 둘을 센다.
- family: 정의 표 위의 계산(folded.count).
- ganak: 자리 부호화(place_cnf.py)를 정확한 모형 계수기 Ganak 으로 센다. 두 번 센다.
- bdd: 같은 CNF 를 CUDD 의 BDD 로 만들어 센다. 자리마다 절을 묶고 뒤의 자리부터 합친다. 변수 순서는 부호화의 순서에서
  시작해 CUDD 가 바꾼다. 정해진 방법 하나이고 가장 좋은 BDD 는 아니다.
- bdd_sched: bdd 와 같되 절을 가장 앞의 변수로 묶어 뒤에서부터 합친다. 두 번째 검토에서 이쪽이 더 빠른 크기가 있다는
  지적을 받고 더했다. 논문에는 문서마다 둘 가운데 빠른 쪽을 "자동 순서"로 적는다. 비교 대상에 유리한 것이다.
- bdd_order: 변수 순서를 자리마다 붙여 놓은 것(place_cnf.Encoding.order)으로 고정하고 뒤의 변수부터 합친다. 앞의 bdd 가
  순서 때문에 느린 것인지 보려고 결과를 일부 본 뒤에 더했다(revision_plan.md 3절). 비교 대상에 유리한 것이다.
- direct: 정의 표에서 변이를 하나씩 늘어놓으며 센다(folded.Semantics.variants). 열거의 기준선이다. 펼친 나무의 선택을 모두
  만든 뒤 거르는 것(e3_scale.py)은 변이가 수십 개인 문서에서도 멈추므로 기준선으로 쓰지 않는다. 검토에서 받은 지적이다.
- modular: 정의마다 그 병합체만 부호화해 Ganak 으로 세고 곱과 거듭제곱으로 잇는다(by_definition.py). selected 를 가진 제약이
  있는 문서에는 쓸 수 없다. 우리 이득이 정의 단위로 나누는 데서 나오는지 가르려고 셋째 검토 뒤에 더했다.
준비(문서를 읽거나 부호화하는 일)와 세는 일의 시간을 따로 잰다. 점 하나는 따로 띄운 프로세스에서 LIMIT 초와 MEMORY 바이트
안에서 돈다. 한도를 넘긴 방법은 그 모양의 더 큰 크기를 돌리지 않는다.

준비: pip install pyganak==2.11.0 dd==0.6.0
쓰는 법: python paper/simulation/scripts/e3_counters.py         (결과: results/e3_counters.json. 다른 일이 없는 기계에서 돌린다)
         python paper/simulation/scripts/e3_counters.py --add modular processing wsn
                                                          (그 방법과 그 사례만 다시 재어 결과 파일에 더한다)
"""

from __future__ import annotations

import importlib
import json
import multiprocessing
import os
import platform
import sys
import time

sys.set_int_max_str_digits(0)

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
sys.path[:0] = [ROOT, os.path.dirname(os.path.abspath(__file__))]

import yaml  # noqa: E402

import by_definition  # noqa: E402
import place_cnf  # noqa: E402
from e3_scale import chain, pool  # noqa: E402

OUT = os.path.join(ROOT, "paper", "simulation", "results")
LIMIT, MEMORY, ONCE = 60.0, 3 * 2 ** 30, 20.0
METHODS = ("family", "ganak", "bdd", "bdd_sched", "bdd_order", "direct", "modular")


def twin(depth: int) -> dict:
    """정의마다 부분 둘이 모두 다음 정의다. 정의는 depth 에 비례하고 자리는 2의 depth 제곱이다."""
    ents = {"P": {}}
    for i in range(depth):
        nxt = f"E{i + 1}" if i + 1 < depth else "P"
        ents[f"E{i}"] = {"aspects": {f"a{i}": {"parts": [{"def": nxt, "alias": "l"}, {"def": nxt, "alias": "r"}]}},
                         "specializations": {f"s{i}": {"alternatives": [f"E{i}x", f"E{i}y"]}}}
        ents[f"E{i}x"] = {"extends": f"E{i}"}
        ents[f"E{i}y"] = {"extends": f"E{i}", "redefines": "*"}
    ents["E0"]["root"] = True
    return {"ses": "1.0", "name": "E0", "entities": ents}


def wide(k: int) -> dict:
    """정의 하나에 서로 독립된 specialization k 개. 대안 하나는 분해를 더하고 하나는 더하지 않는다."""
    ents = {"R": {"root": True, "specializations": {f"s{i}": {"alternatives": [f"A{i}", f"B{i}"]} for i in range(k)}}, "P": {}}
    for i in range(k):
        ents[f"A{i}"] = {"extends": "R", "aspects": {f"a{i}": {"parts": ["P"]}}}
        ents[f"B{i}"] = {"extends": "R"}
    return {"ses": "1.0", "name": "R", "entities": ents}


def variables(m: int) -> dict:
    """부분 m 개. 부분마다 분해 하나가 있고 그 규칙이 저마다 다른 두 값짜리 변수를 본다. 배정이 2의 m 제곱이다."""
    ents = {"R": {"root": True, "aspects": {"d": {"parts": [f"C{i}" for i in range(m)]}}}, "P": {}}
    for i in range(m):
        ents[f"C{i}"] = {"aspects": {f"a{i}": {"parts": ["P"], "rule": {"var": f"v{i}", "eq": 1}}}}
    return {"ses": "1.0", "name": "R", "entities": ents, "variables": {f"v{i}": {"type": "int", "range": [1, 2]} for i in range(m)}}


def linked(k: int) -> dict:
    """부분 k 개에 specialization 이 하나씩. 앞 부분의 고름이 다음 부분의 고름을 요구하는 제약 k-1 개. 선택 원자가 k 개다."""
    ents = {"R": {"root": True, "aspects": {"d": {"parts": [f"C{i}" for i in range(k)]}}}}
    for i in range(k):
        ents[f"C{i}"] = {"specializations": {f"s{i}": {"alternatives": [f"A{i}", f"B{i}"]}}}
        ents[f"A{i}"], ents[f"B{i}"] = {"extends": f"C{i}"}, {"extends": f"C{i}"}
    rules = [{"name": f"c{i}", "when": {"selected": f"C{i}/s{i}=A{i}"}, "require": {"selected": f"C{i + 1}/s{i + 1}=A{i + 1}"}}
             for i in range(k - 1)]
    return {"ses": "1.0", "name": "R", "entities": ents, "constraints": rules}


SHAPES = {"pool": (pool, [1, 3, 10, 30, 100, 300, 1000, 3000, 10000]),
          "chain": (chain, [1, 5, 10, 20, 40, 80, 160, 320]),
          "twin": (twin, list(range(1, 23))),
          "wide": (wide, [2, 4, 6, 8, 10, 12, 14, 16, 18, 20, 40, 80]),
          "variables": (variables, [2, 4, 6, 8, 10, 12, 14, 16, 18, 20, 40, 80]),
          "linked": (linked, [2, 4, 6, 8, 10, 12, 14, 16, 18, 20, 40, 80])}
CASES = {"processing": "paper/simulation/cases/processing_oo.ses.yaml", "wsn": "packs/wsn/wsn.ses.yaml",
         "tandem": "research/fidelity/cases/tandem.ses.yaml",
         "feedback": "packs/feedback_control/feedback_control.ses.yaml"}


# 센서장의 시간이 복제본 때문인지 값이 1,000개인 변수 때문인지 가르는 문서. 그런 변수 하나뿐이다
ONEVAR = {"ses": "1.0", "name": "R", "entities": {"R": {"root": True}}, "variables": {"n": {"type": "int", "range": [1, 1000]}}}


def ganak(clauses: list, nvars: int) -> int:
    from pyganak import Counter
    c = Counter()
    c.new_vars(nvars)
    c.add_clauses(clauses)
    return c.count()


def bdd_counts(e: place_cnf.Encoding, fixed: bool = False, by_top: bool = False) -> tuple:
    from dd import cudd
    n = len(e.names) - 1
    B = cudd.BDD()
    B.configure(reordering=not fixed)
    order = e.order() if fixed else list(range(1, n + 1))
    rank = {x: k for k, x in enumerate(order)}
    B.declare(*(f"x{x}" for x in order))
    lit = lambda l: B.var(f"x{l}") if l > 0 else ~B.var(f"x{-l}")   # noqa: E731

    def clause(c):
        out = B.false
        for l in sorted(c, key=lambda l: -rank[abs(l)]):
            out = out | lit(l)
        return out

    def block(cs):
        out = B.true
        for c in cs:
            out = out & clause(c)
        return out

    def ordered(cs, u):                       # 절을 가장 앞의 변수로 묶어 뒤에서부터 합친다
        for c in sorted(cs, key=lambda c: -min(rank[abs(l)] for l in c)):
            u = clause(c) & u
        return u

    if fixed or by_top:
        u = ordered(e.clauses, B.true)
        return models(B, u, n), models(B, ordered(e.clauses + e.wf, B.true), n)
    cuts = [0] + sorted(set(e.blocks)) + [len(e.clauses)]
    u = B.true
    for a, b in reversed(list(zip(cuts, cuts[1:]))):
        u = block(e.clauses[a:b]) & u
    return models(B, u, n), models(B, block(e.wf) & u, n)


def models(B, root, n: int) -> int:
    """BDD 의 모형의 수를 정수로 정확히 센다 (CUDD 의 count 는 부동소수점이다)."""
    B.configure(reordering=False)
    memo: dict = {}
    level = lambda u: n if u in (B.true, B.false) else u.level       # noqa: E731
    stack = [root]
    while stack:
        u = stack[-1]
        k = int(u)
        if k in memo:
            stack.pop()
            continue
        if u == B.true or u == B.false:
            memo[k] = int(u == B.true)
            stack.pop()
            continue
        lo, hi = (~u.low, ~u.high) if u.negated else (u.low, u.high)
        todo = [v for v in (lo, hi) if int(v) not in memo]
        if todo:
            stack += todo
            continue
        memo[k] = sum(memo[int(v)] << (level(v) - level(u) - 1) for v in (lo, hi))
        stack.pop()
    return memo[int(root)] << level(root)


def _run(method: str, d: dict, q) -> None:
    import resource
    resource.setrlimit(resource.RLIMIT_AS, (MEMORY, MEMORY))
    try:
        t0 = time.perf_counter()
        if method == "family":
            from ses_core import folded, load_ses_dict
            t0 = time.perf_counter()
            doc = load_ses_dict(d)
            t1 = time.perf_counter()
            got, size = folded.count(doc), None
        elif method == "direct":
            from ses_core import folded, load_ses_dict
            t0 = time.perf_counter()
            doc = load_ses_dict(d)
            t1 = time.perf_counter()
            meaning, total, good = folded.Semantics(doc), 0, 0
            for _, kappa in meaning.variants():
                total, good = total + 1, good + meaning.well_formed(kappa)
            got, size = (total, good), None
        elif method == "modular":
            importlib.import_module("pyganak")
            t0 = t1 = time.perf_counter()
            m = by_definition.ByDefinition(d, ganak)
            got, size = m.count(), m.calls
        else:
            if method == "ganak":
                importlib.import_module("pyganak")
            else:
                importlib.import_module("dd.cudd")
            t0 = time.perf_counter()
            e = place_cnf.Encoding(d)
            t1 = time.perf_counter()
            n, size = len(e.names) - 1, [len(e.names) - 1, len(e.clauses)]
            got = (ganak(e.clauses, n), ganak(e.clauses + e.wf, n)) if method == "ganak" \
                else bdd_counts(e, fixed=method == "bdd_order", by_top=method == "bdd_sched")
        t2 = time.perf_counter()
        q.put({"prepare": t1 - t0, "count": t2 - t1, "cnf": size, "got": [str(x) for x in got]})
    except MemoryError:
        q.put({"stopped": "memory"})
    except by_definition.NotApplicable:
        q.put({"stopped": "constraint"})


def once(method: str, d: dict) -> dict:
    """따로 띄운 프로세스에서 한 번. 큰 수를 받아야 하므로 끝나기를 기다리기 전에 줄에서 읽는다."""
    import queue
    q = multiprocessing.Queue()
    p = multiprocessing.Process(target=_run, args=(method, d, q))
    p.start()
    deadline, got = time.time() + LIMIT + 2, None
    while got is None and time.time() < deadline:
        try:
            got = q.get(timeout=0.2)
        except queue.Empty:
            if not p.is_alive() and q.empty():
                got = {"stopped": "memory"}              # 메모리 한도에 걸린 C++ 쪽은 말없이 죽는다
    p.terminate()
    p.join()
    got = got or {"stopped": "time"}
    if "count" in got and got["prepare"] + got["count"] > LIMIT:
        got = {"stopped": "time"}
    return got


def measure(method: str, d: dict) -> dict:
    runs = [once(method, d)]
    if "stopped" in runs[0]:
        return runs[0]
    if runs[0]["prepare"] + runs[0]["count"] < ONCE:
        runs += [once(method, d) for _ in range(2)]
        if any("stopped" in r for r in runs):
            return next(r for r in runs if "stopped" in r)
    runs.sort(key=lambda r: r["prepare"] + r["count"])
    return dict(runs[len(runs) // 2], runs=len(runs))


def point(d: dict, alive: set, methods=METHODS) -> dict:
    row, got = {}, set()
    for method in methods:
        if method not in alive:
            row[method] = "skipped"
            continue
        r = measure(method, d)
        if "got" in r:
            got.add(tuple(r["got"]))
            r["digits"] = len(r["got"][0])
            r["got"] = [x if len(x) <= 60 else f"{x[:6]}...({len(x)} digits)" for x in r["got"]]
        else:
            alive.discard(method)
        row[method] = r
    assert len(got) <= 1, "세는 방법마다 수가 다르다"
    return row


def add(names: list) -> int:
    """결과 파일의 행에 방법이나 사례를 다시 재어 넣는다. 앞에 잰 방법들과 수가 같아야 한다."""
    path = os.path.join(OUT, "e3_counters.json")
    with open(path) as f:
        out = json.load(f)
    methods, alive = [m for m in METHODS if m in names], {}
    for row in out["rows"]:
        shape, size = row["shape"], row["size"]
        if shape in names:                                   # 그 사례를 모든 방법으로 다시 잰다
            with open(os.path.join(ROOT, CASES[shape])) as f:
                row.update(point(yaml.safe_load(f), set(METHODS)))
        else:
            left = alive.setdefault(shape, set(methods))
            if shape in SHAPES:
                d = SHAPES[shape][0](size)
            elif shape == "onevar":
                d = ONEVAR
            else:
                with open(os.path.join(ROOT, CASES[shape])) as f:
                    d = yaml.safe_load(f)
            fresh = point(d, left, methods)
            for m in methods:
                theirs = next((row[k] for k in METHODS if k != m and isinstance(row.get(k), dict) and "got" in row[k]), None)
                assert theirs is None or "got" not in fresh[m] or theirs["got"] == fresh[m]["got"], (shape, size)
                row[m] = fresh[m]
        print(shape, size, {m: row[m] if isinstance(row[m], str) else row[m].get("stopped") or round(row[m]["prepare"] + row[m]["count"], 4)
                            for m in (METHODS if shape in names else methods)}, flush=True)
    out["measured_again"] = names
    with open(path, "w") as f:
        json.dump(out, f, indent=1)
    return 0


def main() -> int:
    from importlib.metadata import version
    rows = []

    def report(shape, size, row):
        rows.append(dict({"shape": shape, "size": size}, **row))
        cell = lambda r: r if isinstance(r, str) else r.get("stopped") or f"{r['prepare']:.3f}+{r['count']:.3f}"  # noqa: E731
        print(shape, size, " ".join(f"{m}={cell(row[m])}" for m in METHODS), flush=True)

    for name, path in CASES.items():
        with open(os.path.join(ROOT, path)) as f:
            report(name, None, point(yaml.safe_load(f), set(METHODS)))
    report("onevar", None, point(ONEVAR, set(METHODS)))
    for shape, (make, sizes) in SHAPES.items():
        alive = set(METHODS)
        for n in sizes:
            if alive:
                report(shape, n, point(make(n), alive))
    with open(os.path.join(OUT, "e3_counters.json"), "w") as f:
        json.dump({"limit_s": LIMIT, "memory": MEMORY, "python": platform.python_version(), "cpus": os.cpu_count(),
                   "pyganak": version("pyganak"), "dd": version("dd"), "rows": rows}, f, indent=1)
    return 0


if __name__ == "__main__":
    sys.exit(add(sys.argv[2:]) if sys.argv[1:2] == ["--add"] else main())
