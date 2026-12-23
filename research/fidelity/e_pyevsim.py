"""pyevsim 의 비용은 사건이 아니라 눈금이 정한다 (24 문서 3.3절). 결과는 results/pyevsim.json.

같은 설계를 눈금의 크기만 바꾸어 돌린다. 눈금이 굵으면 같은 시각의 사건이 많아 재귀식과 순서가 갈릴 수 있으므로
답은 참조 시뮬레이터와 견준다.
"""

from __future__ import annotations

import json
import os
import statistics
import sys
import time

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from research.fidelity import engines as E  # noqa: E402
from research.fidelity import line as L  # noqa: E402
from research.fidelity import models  # noqa: E402
from ses_core.pyevsim_executor import PyevsimExecutor  # noqa: E402

SEED, REPEATS = 20261223, 3
TICKS = (10, 100, 400)                       # 시간 1에 드는 눈금의 수


def run(design, fidelity: str, h: float, w) -> tuple:
    models.load(w.arrivals[0], w.sizes[0])
    sim = E.realize(design, fidelity, h, PyevsimExecutor(engine_name="fidelity"), models.LIBRARY, "pyevsim")
    try:
        t = time.process_time()
        sim.run(float(L.recursion(w, design, fidelity, h).max() + 10 * L.TICK))
        cpu = time.process_time() - t
        left = sim.leaves()[("Sink",)].left
        return np.array([left[j] for j in range(len(left))]), cpu
    finally:
        sim.close()


def main() -> int:
    h = L.LOADS["mid"]
    cands = L.candidates(h)
    chosen = cands[:: len(cands) // 4][:5]
    rows, fine = [], L.TICK
    try:
        for tick in TICKS:
            L.TICK = tick
            w = L.workload(h, SEED)
            cost: dict = {}
            for lv in L.LEVELS:
                times = []
                for d in chosen:
                    want = E.run_devs(d, lv * 3, h, w)[0]
                    got = [run(d, lv * 3, h, w) for _ in range(REPEATS)]
                    assert all(np.array_equal(g, want) for g, _ in got), (tick, lv, d)
                    times.append(statistics.median(c for _, c in got))
                cost[lv] = sum(times)
            rows.append({"ticks_per_unit": tick, "cpu_s": cost, "D/S": cost["D"] / cost["S"], "D/P": cost["D"] / cost["P"]})
            print(rows[-1], flush=True)
    finally:
        L.TICK = fine
    with open(os.path.join(E.HERE, "results", "pyevsim.json"), "w") as f:
        json.dump({"load": h, "seed": SEED, "repeats": REPEATS, "jobs": L.JOBS, "designs": [[list(s) for s in d] for d in chosen],
                   "rows": rows}, f, indent=1)
    return 0


if __name__ == "__main__":
    sys.exit(main())
