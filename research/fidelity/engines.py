"""설계와 충실도를 SES의 결정 집합으로 적고, 조립해서 세 엔진으로 돌린다 (24 문서 3절)."""

from __future__ import annotations

import ctypes
import os
import sys
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, ROOT)

from research.fidelity import line, models  # noqa: E402
from ses_core import devs, direct, load_ses  # noqa: E402
from ses_core import executor as X  # noqa: E402
from ses_core.cevsim_executor import CevsimExecutor, Native  # noqa: E402
from ses_core.decisions import Choice, DecisionSet  # noqa: E402

CASES = os.path.join(HERE, "cases")
DOC = load_ses(os.path.join(CASES, "tandem.ses.yaml"))
ALTERNATIVE = {"D": "Detailed", "S": "Pooled", "P": "DelayOnly"}
CEVSIM_HOME = os.environ.get("CEVSIM_HOME")          # cevsim의 main을 받아 둔 자리. 없으면 cevsim 측정은 돌지 않는다
NATIVE = {n: X.Module(m.name, m.ports, m.required, m.params, Native(n)) for n, m in models.LIBRARY.items()}


def decisions(design, fidelity: str, h: float) -> DecisionSet:
    """설계(단마다 서버 수와 종류)와 충실도(단마다 D, S, P)를 고르는 결정 집합. 집약의 매개변수도 넣는다."""
    variables, sets = {}, []
    for i, (s, level) in enumerate(zip(design, fidelity), 1):
        variables.update({f"n{i}": s.n, f"k{i}": s.kind})
        work = h * line.WORK[i - 1]
        if level == "S":
            rate, delay = line.pooled(s, work)
            sets += [{"at": f"Pooled{i}", "attribute": "rate", "value": rate},
                     {"at": f"Pooled{i}", "attribute": "delay", "value": float(line.ticks(delay))}]
        elif level == "P":
            sets.append({"at": f"DelayOnly{i}", "attribute": "delay",
                         "value": float(line.ticks(line.delay_only(s, work)))})
    ds = DecisionSet.from_dict({"variables": variables, "set": sets})
    for i, level in enumerate(fidelity, 1):
        ds = ds.decide(Choice(at=f"Stage{i}", specialization=f"fidelity{i}", alternative=(f"{ALTERNATIVE[level]}{i}",)))
    return ds


def realize(design, fidelity: str, h: float, executor, library, binding: str):
    b = direct.build(DOC, decisions(design, fidelity, h))
    L, ext = X.attach(b.layered, executor, X.load_binding(os.path.join(CASES, f"tandem.binding.{binding}.yaml")), library)
    return X.realize(L, ext, executor, b.variant)


def run_devs(design, fidelity, h, w: line.Workload, r: int = 0):
    """참조 시뮬레이터. (나가는 시각, 전이의 수, 실행 CPU 시간)."""
    models.load(w.arrivals[r], w.sizes[r])
    model = realize(design, fidelity, h, devs.DevsExecutor(), models.LIBRARY, "devs")
    t = time.process_time()
    devs.simulate(model, devs.INF, max_steps=10**9)
    cpu = time.process_time() - t
    left = model.children["Sink"].left
    return np.array([left[j] for j in range(len(left))]), sum(models.EVENTS.values()), cpu


_CX = None


def cevsim() -> CevsimExecutor:
    global _CX
    if _CX is None:
        _CX = CevsimExecutor(CEVSIM_HOME, sources=[os.path.join(HERE, "models.cpp")], record=False)
        lib = _CX.lib
        lib.fid_events.restype = ctypes.c_int64
        lib.fid_load.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_int]
        lib.fid_left.argtypes = [ctypes.c_void_p]
    return _CX


def run_cevsim(design, fidelity, h, w: line.Workload, r: int = 0, native: bool = True):
    """cevsim. native 이면 C++ 모델, 아니면 Python 의 공통 모델이다. 돌려주는 것은 run_devs 와 같다."""
    cx, arrive, size = cevsim(), np.ascontiguousarray(w.arrivals[r]), np.ascontiguousarray(w.sizes[r])
    if native:
        cx.lib.fid_load(arrive.ctypes.data, size.ctypes.data, len(arrive))
    else:
        models.load(arrive, size)
    sim = realize(design, fidelity, h, cx, NATIVE if native else models.LIBRARY, "cevsim")
    try:
        t = time.process_time()
        sim.run(1e15)
        cpu = time.process_time() - t
        if native:
            left = np.empty(len(arrive), dtype=np.int64)
            cx.lib.fid_left(left.ctypes.data)
            return left, int(cx.lib.fid_events()), cpu
        out = next(a for p, a in sim.leaves().items() if p == ("Sink",)).left
        return np.array([out[j] for j in range(len(out))]), sum(models.EVENTS.values()), cpu
    finally:
        sim.close()
