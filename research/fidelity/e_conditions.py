"""관문 C가 실패한 뒤: 비용비가 커지는 조건 (24 문서 3.4절). 결과는 results/conditions.json.

사례 문서를 기억 안에서만 고쳐 쓴다. 서버 수의 상한을 64로 늘리고, 서버에 안쪽 공정 단계의 수(steps)를 주고,
서버 n개인 단을 어림 없이 원자 모델 하나로 쓴 대안(Exact)을 더한다. 세 단은 같은 크기이고 작업량의 평균은
이용률 rho 에 맞춘다. 모두 cevsim 고유 모델이다.
"""

from __future__ import annotations

import ctypes
import gc
import json
import os
import statistics
import sys

import numpy as np
import yaml

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from research.fidelity import engines as E  # noqa: E402
from research.fidelity import line as L  # noqa: E402
from ses_core import direct  # noqa: E402
from ses_core import executor as X  # noqa: E402
from ses_core.cevsim_executor import Native  # noqa: E402
from ses_core.decisions import Choice, DecisionSet  # noqa: E402
from ses_core.loader import load_ses_dict  # noqa: E402

REPEATS, SEED = 5, 20261223
SERVERS = (1, 2, 4, 8, 16, 32, 64)
RHOS = (0.3, 0.5, 0.7, 0.9)
STEPS = (1, 2, 4, 8, 16, 32)


def document():
    with open(os.path.join(E.CASES, "tandem.ses.yaml"), encoding="utf-8") as f:
        d = yaml.safe_load(f)
    for i in "123":
        d["variables"]["n" + i]["range"] = [1, 64]
        d["entities"]["Server" + i]["attributes"]["steps"] = {"type": "int", "default": 1}
        d["entities"]["Stage" + i]["specializations"]["fidelity" + i]["alternatives"].append("Exact" + i)
        d["entities"]["Exact" + i] = {"extends": "Stage" + i, "attributes": {
            "stage": {"type": "int", "default": int(i)}, "speed": {"type": "float", "default": 1.0},
            "servers": {"type": "int", "default": 1}}}
    return load_ses_dict(d)


DOC = document()
BINDING = X.load_binding(os.path.join(E.CASES, "tandem.binding.cevsim.yaml"))
BINDING = X.Binding.from_dict({"binding": "1.0", "executor": "cevsim", "target": "Tandem", "time_unit": 1.0, "map": dict(
    {k: {"module": m} for k, m in [("Source", "Source"), ("Sink", "Sink"), ("Buffer", "Buffer")]},
    **{f"{k}{i}": {"module": m} for i in "123" for k, m in
       [("Slow", "Server"), ("Fast", "Server"), ("Pooled", "Pooled"), ("DelayOnly", "DelayOnly"), ("Exact", "Exact")]})})
_P = E.NATIVE["Pooled"]
LIBRARY = dict(E.NATIVE)
LIBRARY["Server"] = X.Module("Server", E.NATIVE["Server"].ports, E.NATIVE["Server"].required,
                             dict(E.NATIVE["Server"].params, steps=("int", 1)), Native("Server"))
LIBRARY["Exact"] = X.Module("Exact", _P.ports, _P.required,
                            {"stage": ("int", 0), "speed": ("float", 1.0), "servers": ("int", 1)}, Native("Exact"))


def run(level: str, n: int, steps: int, w, work: float) -> dict:
    """세 단이 모두 (느린 서버 n개, 수준 level)인 변이를 돌린다."""
    sets = []
    for i in "123":
        if level == "D":
            sets.append({"at": "Server" + i, "attribute": "steps", "value": steps})
        elif level == "S":
            rate, delay = L.pooled(L.Station(n, "slow"), work)
            sets += [{"at": "Pooled" + i, "attribute": "rate", "value": rate},
                     {"at": "Pooled" + i, "attribute": "delay", "value": float(L.ticks(delay))}]
        else:
            sets.append({"at": "Exact" + i, "attribute": "servers", "value": n})
    ds = DecisionSet.from_dict({"variables": {**{"n" + i: n for i in "123"}, **{"k" + i: "slow" for i in "123"}}, "set": sets})
    name = {"D": "Detailed", "S": "Pooled", "E": "Exact"}[level]
    for i in "123":
        ds = ds.decide(Choice(at="Stage" + i, specialization="fidelity" + i, alternative=(name + i,)))
    cx = E.cevsim()
    cx.lib.fid_ignored.restype = ctypes.c_int64
    b = direct.build(DOC, ds)
    layered, ext = X.attach(b.layered, cx, BINDING, LIBRARY)
    arrive, size = np.ascontiguousarray(w.arrivals[0]), np.ascontiguousarray(w.sizes[0])
    cpu = []
    import time
    for _ in range(REPEATS):
        cx.lib.fid_load(arrive.ctypes.data, size.ctypes.data, len(arrive))
        sim = X.realize(layered, ext, cx, b.variant)
        gc.collect()
        gc.disable()
        try:
            t = time.process_time()
            sim.run(1e15)
            cpu.append(time.process_time() - t)
        finally:
            gc.enable()
            sim.close()
    left = np.empty(len(arrive), dtype=np.int64)
    cx.lib.fid_left(left.ctypes.data)
    return {"cpu": statistics.median(cpu), "events": int(cx.lib.fid_events()), "ignored": int(cx.lib.fid_ignored()),
            "left": left}


def point(n: int, rho: float, steps: int) -> dict:
    work = rho * n
    base = L.workload(1.0, SEED)                              # 단마다 평균이 WORK 인 작업량을 평균 work 로 맞춘다
    sizes = np.maximum(1, np.rint(base.sizes / np.asarray(L.WORK) * work)).astype(np.int64)
    w = L.Workload(base.arrivals, sizes)
    d, s, e = (run(lv, n, steps, w, work) for lv in "DSE")
    assert np.array_equal(d["left"], e["left"]), (n, rho, steps)     # Exact 는 정밀 모델과 일감마다 같은 답을 낸다
    return {"n": n, "rho": rho, "steps": steps,
            "events_D_over_S": d["events"] / s["events"], "events_directed_over_S": (d["events"] - d["ignored"]) / s["events"],
            "events_exact_over_S": e["events"] / s["events"], "cpu_D_over_S": d["cpu"] / s["cpu"],
            "cpu_exact_over_S": e["cpu"] / s["cpu"], "cpu_ms": {"D": 1e3 * d["cpu"], "S": 1e3 * s["cpu"], "Exact": 1e3 * e["cpu"]}}


def main() -> int:
    out = {"servers": [point(n, 0.6, 1) for n in SERVERS], "rho": [point(3, r, 1) for r in RHOS],
           "steps": [point(2, 0.6, k) for k in STEPS]}
    with open(os.path.join(E.HERE, "results", "conditions.json"), "w") as f:
        json.dump(dict(out, repeats=REPEATS, seed=SEED, jobs=L.JOBS), f, indent=1)
    for k, rows in out.items():
        for r in rows:
            print(k, r["n"], r["rho"], r["steps"], *(f"{x}={r[x]:.2f}" for x in r if "over" in x))
    return 0


if __name__ == "__main__":
    sys.exit(main())
