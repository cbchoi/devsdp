"""실험 E4: 객체지향 SES 사례를 결정 집합으로 고르고 pyevsim 으로 돌린다.

processing_oo.ses.yaml 의 변이마다 그것을 고르는 결정 집합을 적고, 열거 없이 조립(direct.build)한 뒤
pyevsim 실행기로 시각 HORIZON 까지 돌린다. 처리량과 평균 체류 시간을 낸다. 결과는 results/e4_runs.json.

쓰는 법: python paper/simulation/scripts/e4_case.py
"""

from __future__ import annotations

import json
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
sys.path.insert(0, ROOT)

from examples import processing_pyevsim  # noqa: E402
from ses_core import direct, load_ses  # noqa: E402
from ses_core import executor as X  # noqa: E402
from ses_core import folded as F  # noqa: E402
from ses_core.decisions import Choice, DecisionSet  # noqa: E402
from ses_core.pyevsim_executor import PyevsimExecutor  # noqa: E402

CASES = os.path.join(ROOT, "paper", "simulation", "cases")
OUT = os.path.join(ROOT, "paper", "simulation", "results")
HORIZON = 200.0
NO_DECOMPOSITION = "~"


SERVICE = (2.0, 3.0, 4.0)


def configurations():
    """(이름, 결정 집합). 문서의 변이 28개를 하나씩 고른다."""
    for policy in ("fifo", "priority"):
        for n in range(1, 5):
            if policy == "priority" and n < 2:
                continue
            for kind in ("Replicated", "Aggregated", "Dual"):
                splits = [("serversMAsp", "dualDec"), ("dualDec", "serversMAsp")] if kind == "Dual" else [None]
                for split in splits:
                    ds = DecisionSet.from_dict({"variables": {"policy": policy, "num_servers": n}})
                    ds = ds.decide(Choice(at="ServerPool", specialization="poolKind", alternative=(kind,)))
                    label = kind
                    if split is not None:
                        keep, drop = split
                        # 자리를 가리킨 분해의 결정: 이 구성요소의 분해가 keep 이다 (theory.md 정의 15)
                        ds = ds.decide(Choice(path=("ProcessingOO", "ServerPool"), aspect=(keep,)))
                        label = f"Dual/{keep}"
                    yield {"policy": policy, "num_servers": n, "pool": label}, ds


def run_one(doc, ds, binding):
    b = direct.build(doc, ds)
    px = PyevsimExecutor(1.0, engine_name="e4")
    L, ext = X.attach(b.layered, px, binding, processing_pyevsim.LIBRARY)
    sim = X.realize(L, ext, px, b.variant)
    try:
        started = time.perf_counter()
        sim.run(HORIZON)
        wall = time.perf_counter() - started
        leaves = sim.leaves()
        done = leaves[("Collector",)].done
        generated = leaves[("Generator",)].count
        servers = sorted("/".join(p) for p in leaves if p[0] == "ServerPool" or p == ("ServerPool",))
    finally:
        sim.close()
    # 일감 k 는 시각 k + 1 에 만들어진다(도착 간격 1.0). 체류 시간은 수집기에 닿은 시각과의 차다
    sojourn = [t - (k + 1) * 1.0 for k, t in done]
    return {"generated": generated, "completed": len(done), "throughput": len(done) / HORIZON,
            "mean_sojourn": sum(sojourn) / len(sojourn) if sojourn else None,
            "max_sojourn": max(sojourn) if sojourn else None, "leaves": servers, "wall_s": wall}


def main() -> int:
    doc = load_ses(os.path.join(CASES, "processing_oo.ses.yaml"))
    binding = X.load_binding(os.path.join(CASES, "processing_oo.binding.pyevsim.yaml"))
    total, wellformed = F.count(doc)
    rows = []
    for config, ds in configurations():
        assert F.count(doc, None, ds) == (1, 1), config            # 결정 집합이 변이 하나를 고른다
        for st in SERVICE:
            # 서버의 처리 시간을 결정 집합의 set 으로 바꾼다. 한 모델로 줄인 풀(Aggregated)에는 서버 수로 나눈
            # 시간을 시간 단위의 정수배로 올림해 준다. 그 어림이 낳는 차이도 결과에 남는다
            agg = float(max(1, -(-int(st) // config["num_servers"])))
            tuned = DecisionSet.from_dict(dict(ds.to_dict(), set=[
                {"at": "Server", "attribute": "service_time", "value": st},
                {"at": "Aggregated", "attribute": "service_time", "value": agg}]))
            rows.append(dict(config, service_time=st, **run_one(doc, tuned, binding)))
    assert len(rows) == total * len(SERVICE), (len(rows), total)
    os.makedirs(OUT, exist_ok=True)
    with open(os.path.join(OUT, "e4_runs.json"), "w") as f:
        json.dump({"variants": total, "wellformed": wellformed, "horizon": HORIZON, "runs": rows}, f, indent=1)
    for r in rows:
        print(r["policy"], r["num_servers"], r["pool"], r["service_time"], r["completed"],
              round(r["mean_sojourn"] or -1, 2), len(r["leaves"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
