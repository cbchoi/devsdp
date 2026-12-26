"""실험 E6: 족에서 고른 변이를 확률적으로 돌려 따로 구한 정답과 견준다 (revision_plan.md 2.4절).

1. 직렬 공정(cases/tandem_oo.ses.yaml. 단을 모델 하나로 접는 S 와 P 가 물려받은 분해를 가린다). 도착 간격과 처리 시간이 지수 분포다. 정답은 단마다 M/M/c 의 평균
   체류 시간의 합이다(Burke 의 정리). 단마다 종류 셋(복제한 서버 D, 묶음 S, 지연 P)을 저마다 돌린다. 실행마다 일감의
   나가는 시각을 엔진을 쓰지 않는 재귀식(line.recursion)과 눈금까지 견준다.
2. 센서장(packs/wsn). 사건이 센서장에 고르게 떨어진다. 정답은 감지 거리 안에 센서가 있는 격자점의 비율이다.
변이는 결정 집합으로 고르고 열거 없이 조립한다. 시뮬레이터는 도구의 참조 병렬 DEVS 시뮬레이터(ses_core.devs)다.

쓰는 법: python paper/simulation/scripts/e6_stochastic.py [tandem|wsn|ties]    (4 코어에서 직렬 공정 1시간 반, 센서장 3분, 갈래 5분)
결과: results/e6_stochastic.json. 세 부분을 따로 써 넣는다. 하나만 다시 돌릴 수 있다. ties 는 아래의 경우를 갈라 센다.

직렬 공정의 재귀식과 시뮬레이터가 어긋날 수 있는 경우가 하나 있다. 일감 둘이 같은 눈금에 한 단을 나가면 다음 단의
줄에 서는 순서를 모델이 정하지 않는다. 재귀식은 일감의 번호 순으로 세운다. 어긋난 실행마다 그런 일감이 있는지 적는다.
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

OUT = os.path.join(ROOT, "paper", "simulation", "results")
engines.DOC = load_ses(os.path.join(ROOT, "paper", "simulation", "cases", "tandem_oo.ses.yaml"))   # 가림을 쓰는 사례로 바꿔 끼운다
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


def mean_time(left, w: line.Workload) -> float:
    return float((left - w.arrivals[0])[WARM:].mean() / line.TICK)


def ties(w: line.Workload, design, level: str) -> int:
    """앞의 두 단에서 다른 일감과 같은 눈금에 나가는 일감의 수. 재귀식으로 센다."""
    t, n = w.arrivals, 0
    for i in range(2):
        t = line._station(t, w.sizes[:, :, i], level, design[i], LOAD * line.WORK[i])
        n += int((np.diff(np.sort(t[0])) == 0).sum())
    return n


def tandem_run(job: tuple) -> tuple:
    """(설계, 반복, 종류, 평균 체류 시간, 전이의 수, CPU 시간, 재귀식과 견준 것)."""
    d, r, level = job
    design = line.candidates(LOAD)[d]
    w = exponential(1_000_000 + 1000 * d + r)
    left, events, cpu = engines.run_devs(design, level * 3, LOAD, w)
    again = line.recursion(w, design, level * 3, LOAD)[0]
    check = {"design": d, "rep": r, "level": level, "jobs_that_differ": int((left != again).sum()), "ties": ties(w, design, level),
             "mean": mean_time(left, w), "mean_recursion": mean_time(again, w)}
    return d, r, level, check["mean"], events, cpu, check


def reversed_recursion(w: line.Workload, design) -> np.ndarray:
    """정밀한 종류의 재귀식에서, 같은 눈금에 앞 단을 나간 일감들을 번호의 거꾸로 줄 세운 것."""
    t = w.arrivals
    for i in range(3):
        flip = slice(None, None, -1) if i else slice(None)         # 첫 단의 순서는 도착의 차례가 정한다
        t = line._station(t[:, flip], w.sizes[:, flip, i], "D", design[i], LOAD * line.WORK[i])[:, flip]
    return t[0]


def tie_run(job: tuple) -> str:
    """정밀한 종류의 실행 하나의 갈래: none, no_effect, as_recursion, reversed, neither."""
    d, r = job
    design, w = line.candidates(LOAD)[d], exponential(1_000_000 + 1000 * d + r)
    if not ties(w, design, "D"):
        return "none"
    forward, backward = line.recursion(w, design, "DDD", LOAD)[0], reversed_recursion(w, design)
    if (forward == backward).all():
        return "no_effect"
    left = engines.run_devs(design, "DDD", LOAD, w)[0]
    return "as_recursion" if (left == forward).all() else "reversed" if (left == backward).all() else "neither"


def tie_section(pool) -> dict:
    """앞의 두 단에서 일감 둘이 같은 눈금에 나간 정밀한 종류의 실행을, 시뮬레이터가 어느 순서로 세웠는가로 가른다."""
    found = list(pool.imap_unordered(tie_run, [(d, r) for d in range(len(line.candidates(LOAD))) for r in range(REPS)]))
    return {k: found.count(k) for k in ("none", "no_effect", "as_recursion", "reversed", "neither")}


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


def tandem_section(means: dict, events: dict, cpu: dict, checks: list) -> dict:
    """means[설계, 종류] 는 반복마다의 평균 체류 시간이다. 더하는 순서가 결과의 끝자리를 바꾸지 않게 정렬한다."""
    designs = line.candidates(LOAD)
    runs = sum(map(len, means.values()))
    assert runs == len(checks)
    return {"jobs": JOBS, "warmup": WARM, "load": LOAD, "runs": runs, "events": events, "cpu_s": cpu,
            "runs_with_ties": sum(c["ties"] > 0 for c in checks),
            "differs_from_recursion": sorted((c for c in checks if c["jobs_that_differ"]), key=lambda c: (c["design"], c["rep"], c["level"])),
            "variants": list(folded.count(engines.DOC)),
            "rows": [dict({"design": [[s.n, s.kind] for s in d], "exact": exact(d), "utilisation": max(line.utilisation(d, LOAD))},
                          **{level: interval(sorted(means[i, level])) for level in line.LEVELS}) for i, d in enumerate(designs)]}


def tandem(pool) -> dict:
    designs = line.candidates(LOAD)
    means = {(d, level): [] for d in range(len(designs)) for level in line.LEVELS}
    events, cpu, checks = dict.fromkeys(line.LEVELS, 0), dict.fromkeys(line.LEVELS, 0.0), []
    jobs = [(d, r, level) for d in range(len(designs)) for r in range(REPS) for level in line.LEVELS]
    for d, r, level, mean, ev, c, check in pool.imap_unordered(tandem_run, jobs):
        means[d, level].append(mean)
        events[level] += ev
        cpu[level] += c
        checks.append(check)
    return tandem_section(means, events, cpu, checks)


def sensor_field(pool) -> dict:
    share, cpu = {k: [] for k in range(len(WSN_POINTS))}, 0.0
    for k, r, x, c in pool.imap_unordered(wsn_run, [(k, r) for k in range(len(WSN_POINTS)) for r in range(REPS)]):
        share[k].append(x)
        cpu += c
    base = wsn()
    doc = load_ses(os.path.join(ROOT, "packs", "wsn", "wsn.ses.yaml"))
    return {"events": EVENTS, "runs": len(WSN_POINTS) * REPS, "cpu_s": cpu, "variants": list(folded.count(doc, base.FUNCTIONS)),
            "rows": [{"sensors": n, "reach": s, "field": f, "exact": covered(base, n, s, f), "sim": interval(sorted(share[k]))}
                     for k, (n, s, f) in enumerate(WSN_POINTS)]}


def save(part: str, section: dict) -> None:
    path = os.path.join(OUT, "e6_stochastic.json")
    out = {"reps": REPS}
    if os.path.exists(path):
        with open(path) as f:
            out = json.load(f)
    assert out["reps"] == REPS
    out[part] = section
    with open(path, "w") as f:
        json.dump(out, f, indent=1)


def main(argv: list) -> int:
    parts = {"tandem": tandem, "wsn": sensor_field, "ties": tie_section}
    with multiprocessing.Pool() as pool:
        for part in argv or parts:
            began = time.time()
            save(part, parts[part](pool))
            print(part, round(time.time() - began), "s", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
