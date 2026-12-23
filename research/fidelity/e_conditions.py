"""관문 C가 실패한 뒤: 비용비가 커지는 조건 (24 문서 3.4절). 결과는 results/conditions.json.

사례 문서를 기억 안에서만 고쳐 쓴다. 서버 수의 상한을 64로 늘리고, 서버에 안쪽 공정 단계의 수(steps)를 주고,
단마다 대안 둘을 더한다. 세 단은 같은 크기이고 작업량의 평균은 이용률 rho 에 맞춘다. 모두 cevsim 고유 모델이다.
- Exact: 서버 n개인 단을 어림 없이 원자 모델 하나로 쓴 것.
- Directed: 정밀 모델과 같되 일감을 받을 서버에만 보내는 것. 버퍼에 서버마다의 출력 포트가 있다.
한 점의 네 모델은 번갈아 5번 돌려 중앙값의 비를 낸다. 모든 점을 이렇게 도는 것을 9바퀴 되풀이해 CPU의 비의 중앙값과
가장 작은 값, 가장 큰 값을 적는다. 사건 수는 바퀴마다 같다.
"""

from __future__ import annotations

import ctypes
import gc
import json
import os
import statistics
import sys
import time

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

ROUNDS, REPEATS, SEED = 9, 5, 20261223
SERVERS = (1, 2, 4, 8, 16, 32, 64)
RHOS = (0.3, 0.5, 0.7, 0.9)
STEPS = (1, 2, 4, 8, 16, 32)


LEVELS = {"D": "Detailed", "T": "Directed", "S": "Pooled", "E": "Exact"}


def document(n: int):
    with open(os.path.join(E.CASES, "tandem.ses.yaml"), encoding="utf-8") as f:
        d = yaml.safe_load(f)
    units = [f"{k:02d}" for k in range(n)]
    job = {"type": "Job", "direction": "in", "required": True}
    d["entities"]["DirectedBuffer"] = {"attributes": {"servers": {"type": "int", "default": n}}, "ports": dict(
        {"in": job, "ack": dict(job, type="Ack")}, **{"out" + u: {"type": "Job", "direction": "out"} for u in units})}
    for i in "123":
        d["variables"]["n" + i]["range"] = [1, 64]
        d["entities"]["Server" + i]["attributes"]["steps"] = {"type": "int", "default": 1}
        d["entities"]["Stage" + i]["specializations"]["fidelity" + i]["alternatives"] += ["Exact" + i, "Directed" + i]
        d["entities"]["Exact" + i] = {"extends": "Stage" + i, "attributes": {
            "stage": {"type": "int", "default": int(i)}, "speed": {"type": "float", "default": 1.0},
            "servers": {"type": "int", "default": 1}}}
        d["entities"]["Directed" + i] = {"extends": "Stage" + i, "aspects": {"directedDec" + i: {
            "parts": [{"def": "DirectedBuffer", "alias": "buffer"}] + [{"def": "Server" + i, "alias": "s" + u} for u in units],
            "couplings": [{"from": "in", "to": "buffer.in"}] + [c for u in units for c in (
                {"from": f"buffer.out{u}", "to": f"s{u}.in"}, {"from": f"s{u}.done", "to": "buffer.ack"},
                {"from": f"s{u}.out", "to": "out"})]}}}
    return load_ses_dict(d)


BINDING = X.Binding.from_dict({"binding": "1.0", "executor": "cevsim", "target": "Tandem", "time_unit": 1.0, "map": dict(
    {k: {"module": m} for k, m in [("Source", "Source"), ("Sink", "Sink"), ("Buffer", "Buffer"), ("DirectedBuffer", "Directed")]},
    **{f"{k}{i}": {"module": m} for i in "123" for k, m in
       [("Slow", "Server"), ("Fast", "Server"), ("Pooled", "Pooled"), ("DelayOnly", "DelayOnly"), ("Exact", "Exact")]})})


def library(n: int) -> dict:
    out, server, pooled, buffer = dict(E.NATIVE), E.NATIVE["Server"], E.NATIVE["Pooled"], E.NATIVE["Buffer"]
    out["Server"] = X.Module("Server", server.ports, server.required, dict(server.params, steps=("int", 1)), Native("Server"))
    out["Exact"] = X.Module("Exact", pooled.ports, pooled.required,
                            {"stage": ("int", 0), "speed": ("float", 1.0), "servers": ("int", 1)}, Native("Exact"))
    ports = {k: v for k, v in buffer.ports.items() if k != "out"}
    out["Directed"] = X.Module("Directed", dict(ports, **{f"out{k:02d}": buffer.ports["out"] for k in range(n)}),
                               buffer.required, {"servers": ("int", 1)}, Native("Directed"))
    return out


def prepare(doc, lib: dict, level: str, n: int, steps: int, work: float):
    """세 단이 모두 (느린 서버 n개, 수준 level)인 변이. 부르면 새 시뮬레이션을 만든다."""
    sets = []
    for i in "123":
        if level in "DT":
            sets.append({"at": "Server" + i, "attribute": "steps", "value": steps})
        elif level == "S":
            rate, delay = L.pooled(L.Station(n, "slow"), work)
            sets += [{"at": "Pooled" + i, "attribute": "rate", "value": rate},
                     {"at": "Pooled" + i, "attribute": "delay", "value": float(L.ticks(delay))}]
        else:
            sets.append({"at": "Exact" + i, "attribute": "servers", "value": n})
    ds = DecisionSet.from_dict({"variables": {**{"n" + i: n for i in "123"}, **{"k" + i: "slow" for i in "123"}}, "set": sets})
    for i in "123":
        ds = ds.decide(Choice(at="Stage" + i, specialization="fidelity" + i, alternative=(LEVELS[level] + i,)))
    b = direct.build(doc, ds)
    layered, ext = X.attach(b.layered, E.cevsim(), BINDING, lib)
    return lambda: X.realize(layered, ext, E.cevsim(), b.variant)


def once(make, w) -> tuple:
    """한 번 돌린다. (실행 CPU 시간, 전이의 수, 서버가 버린 입력의 수, 일감마다 나가는 시각)."""
    lib = E.cevsim().lib
    lib.fid_ignored.restype = ctypes.c_int64
    arrive, size = np.ascontiguousarray(w.arrivals[0]), np.ascontiguousarray(w.sizes[0])
    lib.fid_load(arrive.ctypes.data, size.ctypes.data, len(arrive))
    sim = make()
    gc.collect()
    gc.disable()
    try:
        t = time.process_time()
        sim.run(1e15)
        cpu = time.process_time() - t
    finally:
        gc.enable()
        sim.close()
    left = np.empty(len(arrive), dtype=np.int64)
    lib.fid_left(left.ctypes.data)
    return cpu, int(lib.fid_events()), int(lib.fid_ignored()), left


def point(n: int, rho: float, steps: int, repeats: int = REPEATS, jobs: int = L.JOBS) -> dict:
    work = rho * n
    base = L.workload(1.0, SEED, jobs=jobs)                   # 단마다 평균이 WORK 인 작업량을 평균 work 로 맞춘다
    sizes = np.maximum(1, np.rint(base.sizes / np.asarray(L.WORK) * work)).astype(np.int64)
    w = L.Workload(base.arrivals, sizes)
    doc, lib = document(n), library(n)
    makes = {lv: prepare(doc, lib, lv, n, steps, work) for lv in LEVELS}
    runs: dict = {lv: [] for lv in LEVELS}
    for _ in range(repeats):
        for lv in LEVELS:
            runs[lv].append(once(makes[lv], w))
    _, events, ignored, left = ({lv: runs[lv][0][k] for lv in LEVELS} for k in range(4))
    for lv in "DT":                                           # Exact, Directed 는 정밀 모델과 일감마다 같은 답을 낸다
        assert np.array_equal(left[lv], left["E"]), (n, rho, steps, lv)
    assert ignored["T"] == 0 and events["T"] == events["D"] - ignored["D"], (n, rho, steps)
    cpu = {lv: statistics.median(r[0] for r in runs[lv]) for lv in LEVELS}
    out = {"n": n, "rho": rho, "steps": steps}
    for lv, name in (("D", "D"), ("T", "directed"), ("E", "exact")):
        out[f"events_{name}_over_S"] = events[lv] / events["S"]
        out[f"cpu_{name}_over_S"] = cpu[lv] / cpu["S"]
    return dict(out, cpu_ms={LEVELS[lv]: 1e3 * c for lv, c in cpu.items()})


def main() -> int:
    groups = {"servers": [(n, 0.6, 1) for n in SERVERS], "rho": [(3, r, 1) for r in RHOS],
              "steps": [(2, 0.6, k) for k in STEPS]}
    places = [(g, a) for g, rows in groups.items() for a in rows]
    seen: dict = {p: [] for p in places}
    for _ in range(ROUNDS):
        for g, a in places:
            seen[g, a].append(point(*a))
    out: dict = {g: [] for g in groups}
    for (g, _), rounds in seen.items():
        row = dict(rounds[0], cpu_ms={k: statistics.median(r["cpu_ms"][k] for r in rounds) for k in rounds[0]["cpu_ms"]})
        for key in [k for k in row if k.startswith("cpu_") and k != "cpu_ms"]:
            values = [r[key] for r in rounds]
            row[key], row[key + "_range"] = statistics.median(values), [min(values), max(values)]
        assert all(r[k] == row[k] for r in rounds for k in row if k.startswith("events_"))
        out[g].append(row)
        print(g, row["n"], row["rho"], row["steps"], *(f"{k}={v:.2f}" for k, v in row.items() if k.endswith("over_S")),
              *("{}=[{:.2f}, {:.2f}]".format(k, *v) for k, v in row.items() if k.endswith("range")))
    with open(os.path.join(E.HERE, "results", "conditions.json"), "w") as f:
        json.dump(dict(out, rounds=ROUNDS, repeats=REPEATS, seed=SEED, jobs=L.JOBS), f, indent=1)
    return 0


if __name__ == "__main__":
    sys.exit(main())
