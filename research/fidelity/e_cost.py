"""관문 C: 정밀과 집약의 비용비 (24 문서 3.3절). 결과는 results/cost.json.

후보 설계마다 세 단이 모두 D, S, P 인 변이를 cevsim 고유 모델로 5번씩 돌려 CPU 시간의 중앙값과 전이의 수를 적는다.
돌릴 때마다 나가는 시각이 재귀식과 같은지 본다.
"""

from __future__ import annotations

import gc
import json
import os
import statistics
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from research.fidelity import engines as E  # noqa: E402
from research.fidelity import line as L  # noqa: E402

OUT = os.path.join(E.HERE, "results")
REPEATS = 5
SEED = 20261223


def measure(run, design, level: str, h: float, w, repeats: int = REPEATS) -> dict:
    want = L.recursion(w, design, level * 3, h)[0]
    cpu, events = [], 0
    for _ in range(repeats):
        gc.collect()
        gc.disable()
        try:
            left, events, t = run(design, level * 3, h, w)
        finally:
            gc.enable()
        assert np.array_equal(left, want), (design, level)
        cpu.append(t)
    return {"cpu": statistics.median(cpu), "events": events}


def ratios(rows: list, key: str) -> dict:
    total = {lv: sum(r[lv][key] for r in rows) for lv in L.LEVELS}
    each = [r["D"][key] / r["S"][key] for r in rows]
    return {"D/S": total["D"] / total["S"], "D/P": total["D"] / total["P"],
            "min_design": min(each), "max_design": max(each)}


def main() -> int:
    h = L.LOADS["mid"]
    w = L.workload(h, SEED)
    cands = L.candidates(h)
    engines = {
        "cevsim_native": E.run_cevsim,
        "cevsim_common": lambda *a: E.run_cevsim(*a, native=False),
        "reference": E.run_devs,
    }
    out = {"load": h, "jobs": L.JOBS, "repeats": REPEATS, "seed": SEED, "candidates": len(cands), "engines": {}}
    for name, run in engines.items():
        run(cands[0], "DDD", h, w)                       # 컴파일과 적재는 재지 않는다
        rows = [dict({lv: measure(run, d, lv, h, w) for lv in L.LEVELS}, design=[list(s) for s in d]) for d in cands]
        out["engines"][name] = {"cpu": ratios(rows, "cpu"), "events": ratios(rows, "events"),
                                "mean_cpu_ms": {lv: 1e3 * statistics.mean(r[lv]["cpu"] for r in rows) for lv in L.LEVELS},
                                "mean_events": {lv: statistics.mean(r[lv]["events"] for r in rows) for lv in L.LEVELS},
                                "rows": rows}
        print(name, json.dumps({k: v for k, v in out["engines"][name].items() if k != "rows"}, indent=1), flush=True)
    gate = {k: max(out["engines"]["cevsim_native"][k][x] for x in ("D/S", "D/P")) for k in ("cpu", "events")}
    out["gate"] = dict(gate, threshold=3.0, passed=all(v >= 3.0 for v in gate.values()))
    print(out["gate"])
    os.makedirs(OUT, exist_ok=True)
    with open(os.path.join(OUT, "cost.json"), "w") as f:
        json.dump(out, f, indent=1)
    return 0


if __name__ == "__main__":
    sys.exit(main())
