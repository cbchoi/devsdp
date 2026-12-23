"""실험 E6: 족에서 고른 변이를 확률적으로 돌려 따로 구한 정답과 견준다 (revision_plan.md 2.4절).

1. 직렬 공정(cases/tandem_oo.ses.yaml. 단을 모델 하나로 접는 S 와 P 가 물려받은 분해를 가린다). 도착 간격과 처리 시간이 지수 분포다. 정답은 단마다 M/M/c 의 평균
   체류 시간의 합이다(Burke 의 정리). 단마다 종류 셋(복제한 서버 D, 묶음 S, 지연 P)을 저마다 돌린다. 실행마다 일감의
   나가는 시각을 엔진을 쓰지 않는 재귀식(line.recursion)과 눈금까지 견준다.
2. 센서장(packs/wsn). 사건이 센서장에 고르게 떨어진다. 정답은 감지 거리 안에 센서가 있는 격자점의 비율이다.
변이는 결정 집합으로 고르고 열거 없이 조립한다. 시뮬레이터는 도구의 참조 병렬 DEVS 시뮬레이터(ses_core.devs)다.

쓰는 법: python paper/simpat/scripts/e6_stochastic.py    (4 코어에서 1시간 안팎)
결과: results/e6_stochastic.json
"""

from __future__ import annotations

import importlib.util
import json
import math
import multiprocessing
import os
import sys
import time

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
sys.path.insert(0, ROOT)

from research.fidelity import engines, line  # noqa: E402
from ses_core import devs, direct, folded, load_ses  # noqa: E402
from ses_core import executor as X  # noqa: E402
from ses_core.decisions import DecisionSet  # noqa: E402

OUT = os.path.join(ROOT, "paper", "simpat", "results")
engines.DOC = load_ses(os.path.join(ROOT, "paper", "simpat", "cases", "tandem_oo.ses.yaml"))   # 가림을 쓰는 사례로 바꿔 끼운다
REPS, JOBS, WARM, LOAD = 20, 20_000, 5_000, 1.2
T19 = 2.093024                               # t 분포의 97.5% 분위수, 자유도 19
SENSORS, REACH, FIELD, EVENTS = (50, 100, 200, 500, 1000), (20, 40, 80), (100, 500, 1000), 200


def interval(xs) -> tuple:
    a = np.asarray(xs, dtype=float)
    assert len(a) == REPS
    return float(a.mean()), float(T19 * a.std(ddof=1) / math.sqrt(len(a)))


# 직렬 공정 ------------------------------------------------------------------

def mmc(c: int, tau: float, lam: float = 1.0) -> float:
    """M/M/c 의 평균 체류 시간. tau 는 평균 처리 시간이다 (Erlang C)."""
    a = lam * tau
    rho = a / c
    tail = a ** c / math.factorial(c) / (1.0 - rho)
    wait = tail / (sum(a ** k / math.factorial(k) for k in range(c)) + tail)
    return tau + wait / (c / tau - lam)


def exact(design) -> float:
    return sum(mmc(s.n, LOAD * w / line.SPEED[s.kind]) for s, w in zip(design, line.WORK))


def exponential(seed: int) -> line.Workload:
    rng = np.random.default_rng(seed)
    gaps = rng.exponential(1.0, (1, JOBS))
    sizes = rng.exponential(1.0, (1, JOBS, 3)) * (LOAD * np.asarray(line.WORK))
    return line.Workload(np.rint(np.cumsum(gaps, axis=1) * line.TICK).astype(np.int64),
                         np.maximum(1, np.rint(sizes * line.TICK)).astype(np.int64))


def tandem_run(job: tuple) -> tuple:
    d, r, level = job
    design = line.candidates(LOAD)[d]
    w = exponential(1_000_000 + 1000 * d + r)
    left, events, cpu = engines.run_devs(design, level * 3, LOAD, w)
    same = bool((left == line.recursion(w, design, level * 3, LOAD)[0]).all())
    return d, r, level, float((left - w.arrivals[0])[WARM:].mean() / line.TICK), events, cpu, same


# 센서장 ---------------------------------------------------------------------

def wsn():
    spec = importlib.util.spec_from_file_location("wsn_model_base", os.path.join(ROOT, "packs", "wsn", "model_base.py"))
    base = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(base)
    return base


def covered(base, n: int, reach: int, field: int) -> float:
    """감지 거리 안에 센서가 있는 격자점의 비율. 사건의 위치는 0 이상 field 미만의 정수 좌표 둘이다."""
    hit = np.zeros((field, field), dtype=bool)
    axis = np.arange(field)
    for i in range(n):
        x, y = base.grid_x(i, n, field), base.grid_y(i, n, field)
        hit |= ((axis - x) ** 2)[:, None] + ((axis - y) ** 2)[None, :] <= reach ** 2
    return float(hit.mean())


def wsn_run(job: tuple) -> tuple:
    k, r = job
    n, reach, field = WSN_POINTS[k]
    base = wsn()
    doc = load_ses(os.path.join(ROOT, "packs", "wsn", "wsn.ses.yaml"))
    ds = DecisionSet.from_dict({"variables": {"sensors": n, "field": field, "sensing": reach},
                                "set": [{"at": "GENR", "attribute": "events", "value": EVENTS},
                                        {"at": "GENR", "attribute": "seed", "value": 7_000_000 + 1000 * k + r}]})
    b = direct.build(doc, ds, functions=base.FUNCTIONS)
    ex = devs.DevsExecutor()
    L, ext = X.attach(b.layered, ex, X.load_binding(os.path.join(ROOT, "packs", "wsn", "binding.yaml")), base.LIBRARY)
    model = X.realize(L, ext, ex, b.variant)
    t = time.process_time()
    devs.simulate(model, devs.INF, max_steps=10 ** 9)
    cpu = time.process_time() - t
    seen = model.children["EF"].children["TRANSD"].by_event
    return k, r, len(seen) / EVENTS, cpu


WSN_POINTS = [(n, s, f) for n in SENSORS for s in REACH for f in FIELD]


def main() -> int:
    began = time.time()
    designs = line.candidates(LOAD)
    truth = [exact(d) for d in designs]
    tandem = {(d, level): [] for d in range(len(designs)) for level in line.LEVELS}
    events = {level: 0 for level in line.LEVELS}
    cpu = {level: 0.0 for level in line.LEVELS}
    differs = 0
    field = {k: [] for k in range(len(WSN_POINTS))}
    field_cpu = 0.0
    with multiprocessing.Pool() as pool:
        jobs = [(d, r, level) for d in range(len(designs)) for r in range(REPS) for level in line.LEVELS]
        for d, r, level, mean, ev, c, same in pool.imap_unordered(tandem_run, jobs):
            tandem[d, level].append(mean)
            events[level] += ev
            cpu[level] += c
            differs += not same
        print("tandem", round(time.time() - began), flush=True)
        for k, r, share, c in pool.imap_unordered(wsn_run, [(k, r) for k in range(len(WSN_POINTS)) for r in range(REPS)]):
            field[k].append(share)
            field_cpu += c
    base = wsn()
    doc = load_ses(os.path.join(ROOT, "packs", "wsn", "wsn.ses.yaml"))
    out = {"reps": REPS, "tandem": {
        "jobs": JOBS, "warmup": WARM, "load": LOAD, "runs": len(jobs), "differs_from_recursion": differs, "events": events,
        "cpu_s": cpu, "variants": list(folded.count(engines.DOC)),
        "rows": [dict({"design": [[s.n, s.kind] for s in d], "exact": truth[i], "utilisation": max(line.utilisation(d, LOAD))},
                      **{level: interval(tandem[i, level]) for level in line.LEVELS}) for i, d in enumerate(designs)]},
        "wsn": {"events": EVENTS, "runs": len(WSN_POINTS) * REPS, "cpu_s": field_cpu,
                "variants": list(folded.count(doc, base.FUNCTIONS)),
                "rows": [{"sensors": n, "reach": s, "field": f, "exact": covered(base, n, s, f), "sim": interval(field[k])}
                         for k, (n, s, f) in enumerate(WSN_POINTS)]},
        "seconds": round(time.time() - began)}
    with open(os.path.join(OUT, "e6_stochastic.json"), "w") as f:
        json.dump(out, f, indent=1)
    print("done", out["seconds"], differs)
    return 0


if __name__ == "__main__":
    sys.exit(main())
