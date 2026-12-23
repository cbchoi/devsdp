"""다충실도 탐침 (docs/ses-platform/24_fidelity_exploration.md).

- 사례의 세 엔진(참조 시뮬레이터, cevsim 고유 모델, cevsim 공통 모델)과 재귀식이 일감마다 같은 시각을 낸다.
- 재귀식이 대기행렬의 이론값(M/M/n, M/M/1)과 맞는다.
- 문서 24에 적은 수가 결과 파일의 수와 같고, 관문 C의 판정이 그 수에서 나온다.
"""

import json
import math
import os
import random
import re
import sys

import pytest

np = pytest.importorskip("numpy")

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, ROOT)

from research.fidelity import engines as E  # noqa: E402
from research.fidelity import line as L  # noqa: E402
from ses_core import cevsim_executor as C  # noqa: E402
from ses_core import folded as F  # noqa: E402

RESULTS = os.path.join(E.HERE, "results")
needs_cevsim = pytest.mark.skipif(not C.available(E.CEVSIM_HOME), reason="cevsim의 소스나 C++ 컴파일러가 없다")


def picks(k: int, seed: int) -> list:
    """후보(이용률 0.95 이하)에서 고른 설계, 충실도, 부하, 씨앗."""
    rng, out = random.Random(seed), []
    for _ in range(k):
        h = rng.choice(list(L.LOADS.values()))
        out.append((rng.choice(L.candidates(h)), "".join(rng.choice(L.LEVELS) for _ in range(3)), h, rng.randrange(10**6)))
    return out


def saved(name: str) -> dict:
    with open(os.path.join(RESULTS, name)) as f:
        return json.load(f)


def test_the_case_has_every_design_at_every_fidelity():
    assert len(L.designs()) == 512
    assert F.count(E.DOC) == (512 * 27, 512 * 27)
    assert [len(L.candidates(h)) for h in L.LOADS.values()] == [160, 125, 50]


@pytest.mark.parametrize("design, fidelity, h, seed", picks(12, 1))
def test_the_reference_simulator_agrees_with_the_recursion(design, fidelity, h, seed):
    w = L.workload(h, seed, jobs=120)
    left, events, _ = E.run_devs(design, fidelity, h, w)
    assert np.array_equal(left, L.recursion(w, design, fidelity, h)[0])
    per_job = 2 + sum(4 + s.n if lv == "D" else 2 for s, lv in zip(design, fidelity))
    # 처음의 알림(서버마다 하나와 그것을 받는 버퍼마다 하나)이 더해진다. 같은 시각에 겹친 것은 한 번으로 센다
    extra = sum(s.n + 1 for s, lv in zip(design, fidelity) if lv == "D")
    assert events == per_job * 120 + extra


@needs_cevsim
@pytest.mark.parametrize("design, fidelity, h, seed", picks(12, 2))
def test_cevsim_agrees_with_the_recursion(design, fidelity, h, seed):
    w = L.workload(h, seed, jobs=120)
    want = L.recursion(w, design, fidelity, h)[0]
    for native in (True, False):
        assert np.array_equal(E.run_cevsim(design, fidelity, h, w, native=native)[0], want)


def erlang_wait(n: int, rho: float, tau: float) -> float:
    """M/M/n 의 평균 대기 시간."""
    a = n * rho
    top = a ** n / math.factorial(n) / (1 - rho)
    return top / (sum(a ** k / math.factorial(k) for k in range(n)) + top) * tau / (n * (1 - rho))


@pytest.mark.parametrize("n, rho", [(1, 0.6), (2, 0.6), (4, 0.7)])
def test_the_recursion_agrees_with_queueing_theory(n, rho):
    """단 하나, 지수 분포의 처리 시간. 묶음(S)은 M/M/1 의 값에 고정 지연을 더한 것이다."""
    reps, jobs, warm, tau = 40, 6000, 1000, rho * n
    rng = np.random.default_rng(7)
    t = np.rint(np.cumsum(rng.exponential(1.0, (reps, jobs)), axis=1) * L.TICK).astype(np.int64)
    size = np.rint(rng.exponential(tau, (reps, jobs)) * L.TICK).astype(np.int64)
    s = L.Station(n, "slow")
    theory = {"D": tau + erlang_wait(n, rho, tau),
              "S": tau / n / (1 - rho) + tau * (n - 1) / n}
    for level, want in theory.items():
        x = ((L._station(t, size, level, s, tau) - t)[:, warm:] / L.TICK).mean(axis=1)
        half = 2.71 * x.std(ddof=1) / math.sqrt(reps)                # 자유도 39의 99% 구간
        assert abs(x.mean() - want) < half, (level, x.mean(), want, half)


def test_the_delay_formula_refuses_an_unstable_station():
    with pytest.raises(ValueError):
        L.delay_only(L.Station(1, "slow"), 1.0)


def test_with_one_server_the_pooled_model_is_the_detailed_model():
    w = L.workload(1.2, 3, jobs=200)
    d = (L.Station(1, "fast"),) * 3
    assert np.array_equal(L.recursion(w, d, "SSS", 1.2), L.recursion(w, d, "DDD", 1.2))


def test_gate_c_follows_from_the_saved_costs():
    c = saved("cost.json")
    rows = c["engines"]["cevsim_native"]["rows"]
    assert len(rows) == c["candidates"] == 125
    for key in ("cpu", "events"):
        best = max(sum(r["D"][key] for r in rows) / sum(r[lv][key] for r in rows) for lv in "SP")
        assert c["gate"][key] == pytest.approx(best)
    assert c["gate"]["threshold"] == 3.0
    assert c["gate"]["passed"] is (c["gate"]["cpu"] >= 3 and c["gate"]["events"] >= 3) is False


@needs_cevsim
def test_a_saved_event_count_is_reproduced():
    c = saved("cost.json")
    w = L.workload(c["load"], c["seed"])
    for r in c["engines"]["cevsim_native"]["rows"][::25]:
        d = tuple(L.Station(n, k) for n, k in r["design"])
        for lv in L.LEVELS:
            assert E.run_cevsim(d, lv * 3, c["load"], w)[1] == r[lv]["events"]


def test_the_document_quotes_the_saved_numbers():
    with open(os.path.join(ROOT, "docs", "ses-platform", "24_fidelity_exploration.md"), encoding="utf-8") as f:
        text = f.read()
    c, k = saved("cost.json"), saved("conditions.json")
    quoted = [f"{c['gate']['events']:.2f}", f"{c['gate']['cpu']:.2f}"]
    for r in k["servers"] + k["steps"]:
        quoted += [f"{r['events_D_over_S']:.2f}", f"{r['cpu_D_over_S']:.2f}", f"{r['cpu_exact_over_S']:.2f}"]
    section = text[text.index("## 6."):]
    missing = [q for q in quoted if not re.search(rf"(?<![\d.]){re.escape(q)}(?!\d)", section)]
    assert not missing, missing
    # 표는 줄마다 통째로 견준다
    rows = {line.strip() for line in section.splitlines() if line.startswith("|")}
    for key, table in (("n", k["servers"]), ("steps", k["steps"])):
        for r in table:
            cpu = ["{:.2f} ({:.2f}에서 {:.2f})".format(r[c], *r[c + "_range"])
                   for c in ("cpu_D_over_S", "cpu_directed_over_S", "cpu_exact_over_S")]
            cells = [str(r[key]), f"{r['events_D_over_S']:.2f}", f"{r['events_directed_over_S']:.2f}", *cpu]
            assert "| " + " | ".join(cells) + " |" in rows, cells
    for name in ("cevsim_native", "cevsim_common", "reference"):
        per = c["engines"][name]["rows"]
        ms = [1e3 * sum(r[lv]["cpu"] for r in per) / len(per) for lv in L.LEVELS]
        cells = [f"{x:.2f}" for x in ms + [ms[0] / ms[1], ms[0] / ms[2]]]
        assert any(line.endswith("| " + " | ".join(cells) + " |") for line in rows), (name, cells)


@needs_cevsim
@pytest.mark.parametrize("n, steps", [(1, 1), (3, 2), (12, 1)])
def test_sending_to_one_server_only_drops_the_ignored_inputs(n, steps):
    """24 문서 6.2절. 답이 같은지와, 줄어든 사건이 서버가 버린 입력뿐인지는 point 안에서 확인한다."""
    from research.fidelity import e_conditions as K

    r = K.point(n, 0.6, steps, repeats=1, jobs=60)
    assert r["events_exact_over_S"] == 1.0
    assert r["events_D_over_S"] - r["events_directed_over_S"] == pytest.approx(3 * (n - 1) / 8)


def test_no_two_candidates_share_an_aggregate():
    """24 문서 5.2절: 집약의 매개변수가 설계에서 계산되므로, 집약하면 같아지는 설계의 묶음이 모두 크기 1이다."""
    sizes = []
    for h in L.LOADS.values():
        cs = L.candidates(h)
        sizes.append(len(cs))
        for image in (L.pooled, L.delay_only):
            images = {tuple(np.round(np.hstack([image(s, h * w) for s, w in zip(d, L.WORK)]), 9)) for d in cs}
            assert len(images) == len(cs)
    assert sizes == [160, 125, 50]
    # 모든 단이 P이면 답은 세 지연의 합에만 기댄다
    answers = [len({sum(L.ticks(L.delay_only(s, h * w)) for s, w in zip(d, L.WORK)) for d in L.candidates(h)})
               for h in L.LOADS.values()]
    assert answers == [150, 118, 50]
