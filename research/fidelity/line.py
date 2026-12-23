"""직렬 공정 3단의 설계, 집약의 식, 난수, 재귀식 (docs/ses-platform/24_fidelity_exploration.md 3절).

시각은 모두 정수 눈금이다. 시간 1(평균 도착 간격)이 눈금 TICK 개다. 설계 하나는 단마다 (서버 수, 종류)이고,
충실도 하나는 단마다 D(정밀), S(묶음), P(지연) 가운데 하나다.
"""

from __future__ import annotations

import heapq
import itertools
import math
from typing import NamedTuple, Sequence

import numpy as np

TICK = 1_000_000
JOBS = 500
WORK = (1.0, 1.5, 0.75)                      # 단마다의 평균 작업량. 부하 h 를 곱한다
SPEED = {"slow": 1.0, "fast": 2.0}
PRICE = {"slow": 2, "fast": 5}
SCV = 1.0                                    # 작업량의 변동계수의 제곱
BUDGET = 22
RHO_MAX = 0.95
LOADS = {"low": 0.8, "mid": 1.2, "high": 1.6}
LEVELS = ("D", "S", "P")


class Station(NamedTuple):
    n: int
    kind: str


def price(design: Sequence[Station]) -> int:
    return sum(s.n * PRICE[s.kind] for s in design)


def utilisation(design: Sequence[Station], h: float) -> list:
    return [h * w / (s.n * SPEED[s.kind]) for w, s in zip(WORK, design)]


def designs() -> list:
    one = [Station(n, k) for n in range(1, 5) for k in SPEED]
    return list(itertools.product(one, repeat=3))


def candidates(h: float) -> list:
    return [d for d in designs() if price(d) <= BUDGET and max(utilisation(d, h)) <= RHO_MAX]


# 집약의 식 ------------------------------------------------------------------

def pooled(s: Station, work: float) -> tuple:
    """S: (빠른 서버 하나의 속도, 그 뒤의 고정 지연). 지연의 단위는 시간 1이다."""
    rate = s.n * SPEED[s.kind]
    return rate, work * (s.n - 1) / rate


def delay_only(s: Station, work: float, scv: float = SCV) -> float:
    """P: 평균 처리 시간에 다중 서버의 평균 대기 시간의 어림을 더한 값. 도착의 변동은 1로 둔다."""
    tau = work / SPEED[s.kind]
    rho = tau / s.n
    if rho >= 1.0:
        raise ValueError(f"이용률이 {rho:.2f} 인 단에는 평균 대기 시간이 없어 지연의 식을 쓸 수 없다")
    wait = (1.0 + scv) / 2.0 * rho ** (math.sqrt(2.0 * (s.n + 1)) - 1.0) / (s.n * (1.0 - rho)) * tau
    return tau + wait


# 난수 -----------------------------------------------------------------------

class Workload(NamedTuple):
    arrivals: np.ndarray                     # (반복, 일감), 눈금
    sizes: np.ndarray                        # (반복, 일감, 단), 눈금. 속도 1인 서버에서의 처리 시간


def workload(h: float, seed: int, reps: int = 1, jobs: int = JOBS, scv: float = SCV) -> Workload:
    rng = np.random.default_rng(seed)
    gaps = rng.exponential(1.0, (reps, jobs))
    s2 = math.log(1.0 + scv)
    sizes = np.exp(rng.normal(-s2 / 2.0, math.sqrt(s2), (reps, jobs, 3))) * (h * np.asarray(WORK))
    return Workload(np.rint(np.cumsum(gaps, axis=1) * TICK).astype(np.int64),
                    np.maximum(1, np.rint(sizes * TICK)).astype(np.int64))


def ticks(x: float) -> int:
    return int(round(x * TICK))


# 재귀식: 엔진을 거치지 않는 두 번째 계산 --------------------------------------

def _station(t: np.ndarray, size: np.ndarray, level: str, s: Station, work: float) -> np.ndarray:
    """단 하나. t 는 도착 시각(오름차순이 아니어도 된다), 돌려주는 것은 같은 일감의 나가는 시각이다."""
    if level == "P":
        return t + ticks(delay_only(s, work))
    n, speed, extra = (1, *pooled(s, work)) if level == "S" else (s.n, SPEED[s.kind], 0.0)
    need = np.rint(size / speed).astype(np.int64)
    out = np.empty_like(t)
    for r in range(t.shape[0]):              # 먼저 온 일감이 가장 먼저 비는 서버로 간다
        free = [0] * n
        for j in np.argsort(t[r], kind="stable"):
            begin = max(int(t[r, j]), heapq.heappop(free))
            heapq.heappush(free, begin + int(need[r, j]))
            out[r, j] = begin + int(need[r, j])
    return out + ticks(extra)


def recursion(w: Workload, design: Sequence[Station], fidelity: str, h: float) -> np.ndarray:
    """일감마다 마지막 단을 나가는 시각 (반복, 일감)."""
    t = w.arrivals
    for i in range(3):
        t = _station(t, w.sizes[:, :, i], fidelity[i], design[i], h * WORK[i])
    return t


def response(w: Workload, left: np.ndarray) -> np.ndarray:
    """반복마다의 평균 체류 시간. 단위는 시간 1이다."""
    return (left - w.arrivals).mean(axis=1) / TICK
