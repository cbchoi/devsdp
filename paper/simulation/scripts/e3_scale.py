"""실험 E3: 족 수준 판정의 규모. 열거하지 않는 계산(theory.md 4절)과 펼쳐 열거하는 계산을 견준다.

두 모양의 생성 문서를 쓴다.
- 복제(pool): 뿌리가 Leaf 를 1에서 N개 복제한다. Leaf 는 대안 셋을 가지고, 그 가운데 K1 은 자기 분해를 더해
  물려받은 분해와 함께 후보가 된다(읽기 CF). K2 는 redefines: '*' 로 바탕의 분해를 가린다(읽기 A).
  분해 a 에는 변수 규칙을 달아 정하지 못하는 자리가 생기게 한다.
- 깊이(chain): 정의 D개가 사슬로 이어지고, 정의마다 대안 둘(하나는 분해를 더하고 하나는 가린다)을 가진다.

판정은 편집기의 진단(diagnose.analyze)이 정의 표 위의 길로 내는 것이다. max_nodes=0 으로 그 길을 고정한다.
작은 문서에서 진단은 원래 펼친 나무를 먼저 만들므로, 고정하지 않으면 작은 크기에서 오히려 느리게 잰다.
시간은 열한 번 재어 중앙값, 가장 짧은 것, 가장 긴 것을 적는다. 진단은 변이 수, 핵 적격 변이 수, 분해를 정하지
못하는 곳(K1), 죽은 선택지(DEAD), 구성원 사이의 열린 선택(OPEN)을 낸다. 열거하는 쪽은 펼친 나무의 변이를 모두 늘어놓고 핵 적격을
본다. 열거는 한 점에 LIMIT 초를 넘기면 그 뒤의 크기를 돌리지 않는다.

쓰는 법: python paper/simulation/scripts/e3_scale.py   (결과: results/e3_scale.json)
"""

from __future__ import annotations

import gc
import json
import multiprocessing
import os
import platform
import sys
import time
import tracemalloc

sys.set_int_max_str_digits(0)   # 복제본 수천 개의 변이 수는 수천 자리다

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
sys.path.insert(0, ROOT)

OUT = os.path.join(ROOT, "paper", "simulation", "results")
LIMIT = 60.0
RUNS = 11
MEMORY = 3 * 2 ** 30
POOL_N = [1, 2, 3, 4, 5, 6, 10, 30, 100, 300, 1000, 3000, 10000]
CHAIN_D = [1, 2, 3, 4, 5, 6, 8, 10, 20, 40, 80, 160, 320]


def pool(n: int) -> dict:
    return {"ses": "1.0", "name": "R",
            "variables": {"v": {"type": "int", "range": [1, 2]}},
            "entities": {
                "R": {"root": True, "multi_aspects": {"m": {"part": "Leaf", "cardinality": {"min": 1, "max": n},
                                                             "naming": "leaf_{i}"}}},
                "Leaf": {"aspects": {"a": {"parts": ["P"], "rule": {"var": "v", "eq": 1}}},
                         "specializations": {"k": {"alternatives": ["K0", "K1", "K2"]}}},
                "K0": {"extends": "Leaf"},
                "K1": {"extends": "Leaf", "aspects": {"b": {"parts": ["P", "Q"]}}},
                "K2": {"extends": "Leaf", "redefines": "*"},
                "P": {}, "Q": {}}}


def chain(depth: int) -> dict:
    ents = {}
    for i in range(depth):
        nxt = [f"E{i + 1}"] if i + 1 < depth else ["P"]
        ents[f"E{i}"] = {"aspects": {f"a{i}": {"parts": nxt}},
                         "specializations": {f"s{i}": {"alternatives": [f"E{i}x", f"E{i}y"]}}}
        ents[f"E{i}x"] = {"extends": f"E{i}", "aspects": {f"b{i}": {"parts": nxt + ["Q"]}}}
        ents[f"E{i}y"] = {"extends": f"E{i}", "redefines": "*"}
    ents["E0"]["root"] = True
    ents["P"], ents["Q"] = {}, {}
    return {"ses": "1.0", "name": "E0", "entities": ents}


def family_level(d: dict) -> dict:
    from ses_core import edit as E
    from ses_core.diagnose import analyze
    times = []
    for _ in range(RUNS):
        gc.collect()
        started = time.perf_counter()
        a = analyze(E.from_dict(d), max_nodes=0)
        times.append(time.perf_counter() - started)
    times.sort()
    gc.collect()
    tracemalloc.start()
    analyze(E.from_dict(d), max_nodes=0)
    peak = tracemalloc.get_traced_memory()[1]
    tracemalloc.stop()
    assert a.of("LIMIT") and a.core is not None
    core = a.core
    text = str(core.variants)
    short = text if len(text) <= 60 else f"{text[:6]}...({len(text)} digits)"   # 큰 수는 앞자리와 자리 수만 남긴다
    return {"seconds": times[RUNS // 2], "seconds_min": times[0], "seconds_max": times[-1], "peak_mb": peak / 2 ** 20, "variants": short,
            "digits": len(text), "wellformed": str(core.wellformed) if len(text) <= 60 else None,
            "wellformed_equals_variants": core.wellformed == core.variants,
            "k1": len(a.of("K1")), "dead": len(a.of("DEAD")), "open": len(a.of("OPEN"))}


def _enumerate(d: dict, q) -> None:
    import resource
    resource.setrlimit(resource.RLIMIT_AS, (MEMORY, MEMORY))   # 다른 작업을 죽이지 않게 메모리를 묶는다
    from ses_core import load_ses_dict
    from ses_core.algebra import count_variants, sem
    from ses_core.extension import Layered, violations
    from ses_core.unfold import unfold_annotated
    tracemalloc.start()
    started = time.perf_counter()
    S, ann = unfold_annotated(load_ses_dict(d))
    q.put({"structural": str(count_variants(S.tree)), "tree_nodes": len(S.tree.nodes)})
    core = Layered(S, ann.void)
    try:
        vs = sem(S)
    except MemoryError:
        q.put({"memory": True})
        return
    good = sum(not violations(core, V) for V in vs)
    q.put({"seconds": time.perf_counter() - started, "peak_mb": tracemalloc.get_traced_memory()[1] / 2 ** 20,
           "variants": str(len(vs)), "wellformed": str(good)})


def enumeration(d: dict):
    """따로 띄운 프로세스에서 열거한다. LIMIT 초나 MEMORY 바이트를 넘기면 끊고, 펼친 나무의 크기와 끊긴 까닭만 낸다."""
    q = multiprocessing.Queue()
    p = multiprocessing.Process(target=_enumerate, args=(d, q))
    p.start()
    p.join(LIMIT)
    stopped = None
    if p.is_alive():
        p.terminate()
        p.join()
        stopped = "time"
    got = {}
    while not q.empty():
        got.update(q.get())
    if got.pop("memory", False) or (stopped is None and "seconds" not in got):
        stopped = "memory"
    if stopped:
        got["stopped"] = stopped
    return got


def run(shape: str, sizes: list, make) -> list:
    rows, enum_alive = [], True
    for n in sizes:
        d = make(n)
        row = {"shape": shape, "size": n, "family": family_level(d)}
        if enum_alive:
            row["enumeration"] = enumeration(d)
            if "stopped" in row["enumeration"]:
                enum_alive = False
            else:
                assert row["enumeration"]["variants"] == row["family"]["variants"], row
                assert row["enumeration"]["wellformed"] == row["family"]["wellformed"], row
        else:
            row["enumeration"] = "skipped"
        f = row["family"]
        e = row["enumeration"]
        print(shape, n, f["digits"], round(f["seconds"], 4), round(f["peak_mb"], 1),
              e if isinstance(e, str) else (e.get("stopped") or round(e["seconds"], 3), e.get("structural")),
              flush=True)
        rows.append(row)
    return rows


def main() -> int:
    rows = run("pool", POOL_N, pool) + run("chain", CHAIN_D, chain)
    os.makedirs(OUT, exist_ok=True)
    with open(os.path.join(OUT, "e3_scale.json"), "w") as f:
        json.dump({"limit_s": LIMIT, "runs": RUNS, "python": platform.python_version(), "machine": platform.machine(),
                   "cpus": os.cpu_count(), "rows": rows}, f, indent=1)
    return 0


if __name__ == "__main__":
    sys.exit(main())
