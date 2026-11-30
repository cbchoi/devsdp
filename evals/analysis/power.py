"""에이전트 평가의 검정력: 과제를 짝지은 부호 뒤집기 순열 검정 (docs/ses-platform/22_comparison_and_evaluation_plan.md 3.9절).

세 조건 D(직접 코드), S(SES 묶음, 족 수준의 줄을 뺀 검사), SC(SES 묶음, 검사 전부)를 과제마다 K번씩 돌린다고 하고,
과제 i의 성공 확률을 로짓 눈금에서 이렇게 둔다.

    logit pD_i  = mD + b_i
    logit pS_i  = mS + b_i + r_i
    logit pSC_i = logit pS_i + d_i

    b_i ~ N(0, sb^2)      과제의 어려움. 세 조건에 같이 든다
    r_i ~ N(0, sr^2)      과제가 묶음의 형식에 얼마나 맞는가. 과제마다 다르다
    d_i ~ N(delta, sd^2)  족 수준 검사의 효과. 과제마다 다르다

mD, mS, delta 는 세 조건의 평균 성공률이 주어진 값이 되도록 맞춘다. 검정은 계획에 적은 것 그대로다.
과제마다 두 조건의 성공 횟수의 차를 구하고, 그 부호를 뒤집은 모든 경우의 분포에서 양측 p값을 정확히 계산한다.
대조는 둘(H1: SC 대 S, H2: SC 대 D)이고 Holm 보정으로 전체 유의수준 0.05 를 지킨다.

여기의 수는 가정이다. 실제 값은 실험을 해 보기 전에는 모른다. 표준 라이브러리만 쓴다.

    python evals/analysis/power.py            # 22 문서 3.9절의 표
    python evals/analysis/power.py --sims 500 # 빨리 훑어볼 때
"""
from __future__ import annotations

import argparse
import math
import random


def expit(x: float) -> float:
    if x >= 0:
        return 1.0 / (1.0 + math.exp(-x))
    e = math.exp(x)
    return e / (1.0 + e)


def _solve(f, target: float) -> float:
    """f 가 단조 증가일 때 f(x) = target 인 x."""
    lo, hi = -12.0, 12.0
    for _ in range(50):
        mid = (lo + hi) / 2
        if f(mid) < target:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def calibrate(pD: float, pS: float, pSC: float, sb: float, sr: float, sd: float, draws: int = 20000, seed: int = 1):
    """세 조건의 평균 성공률을 맞추는 (mD, mS, delta)."""
    rng = random.Random(seed)
    b = [rng.gauss(0, 1) for _ in range(draws)]
    r = [rng.gauss(0, 1) for _ in range(draws)]
    d = [rng.gauss(0, 1) for _ in range(draws)]
    mD = _solve(lambda m: sum(expit(m + sb * x) for x in b) / draws, pD)
    mS = _solve(lambda m: sum(expit(m + sb * x + sr * y) for x, y in zip(b, r)) / draws, pS)
    delta = _solve(lambda t: sum(expit(mS + sb * x + sr * y + t + sd * z) for x, y, z in zip(b, r, d)) / draws, pSC)
    return mD, mS, delta


def sign_flip_p(xs: list) -> float:
    """정수 차이 xs 에 대한 부호 뒤집기 검정의 정확한 양측 p값. 합의 분포를 하나씩 접어 구한다."""
    obs = abs(sum(xs))
    mags = [abs(x) for x in xs if x]
    if not mags:
        return 1.0
    total = sum(mags)
    dist = [0.0] * (2 * total + 1)                 # dist[s + total] = 합이 s 일 확률
    dist[total] = 1.0
    reach = 0
    for m in mags:
        new = [0.0] * (2 * total + 1)
        for s in range(total - reach, total + reach + 1):
            p = dist[s]
            if p:
                new[s + m] += p / 2
                new[s - m] += p / 2
        dist, reach = new, reach + m
    return sum(p for i, p in enumerate(dist) if abs(i - total) >= obs)


def power(N: int, K: int, pD: float, pS: float, pSC: float, sb: float = 1.5, sr: float = 0.0, sd: float = 1.0,
          sims: int = 2000, seed: int = 7, alpha: float = 0.05) -> dict:
    """H1(SC 대 S), H2(SC 대 D)를 Holm 으로 함께 검정할 때 각각, 그리고 둘 다 기각할 확률."""
    mD, mS, delta = calibrate(pD, pS, pSC, sb, sr, sd)
    rng = random.Random(seed)
    h1 = h2 = both = 0
    for _ in range(sims):
        x1, x2 = [], []
        for _ in range(N):
            b = rng.gauss(0, sb)
            lS = mS + b + rng.gauss(0, sr)
            qD, qS, qSC = expit(mD + b), expit(lS), expit(lS + rng.gauss(delta, sd))
            yD = sum(rng.random() < qD for _ in range(K))
            yS = sum(rng.random() < qS for _ in range(K))
            ySC = sum(rng.random() < qSC for _ in range(K))
            x1.append(ySC - yS)
            x2.append(ySC - yD)
        p1, p2 = sign_flip_p(x1), sign_flip_p(x2)
        lo, hi = min(p1, p2), max(p1, p2)
        r_lo = lo <= alpha / 2                       # Holm: 작은 것부터
        r_hi = r_lo and hi <= alpha
        r1 = r_lo if p1 <= p2 else r_hi
        r2 = r_lo if p2 < p1 else r_hi
        up1, up2 = sum(x1) > 0, sum(x2) > 0          # 방향이 맞는 기각만 센다
        h1 += r1 and up1
        h2 += r2 and up2
        both += r1 and r2 and up1 and up2
    return {"H1": h1 / sims, "H2": h2 / sims, "both": both / sims}


def table(sims: int) -> None:
    K = 5
    print("과제마다 조건마다 %d번. 과제의 어려움의 흩어짐 sb=1.5. 전체 유의수준 0.05 (Holm, 대조 둘)." % K)
    print()
    print("1. H1 하나의 검정력. S 의 성공률 0.45, 형식의 비용 없음(D 도 0.45). 효과의 흩어짐 sd 를 바꾼다.")
    print("   차이   sd   | 과제 12   16   24   32")
    for diff in (0.15, 0.20, 0.30):
        for sd in (0.5, 1.0, 2.0):
            row = [power(N, K, 0.45, 0.45, 0.45 + diff, sd=sd, sims=sims)["H1"] for N in (12, 16, 24, 32)]
            print("   %2d%%p  %.1f  |     %s" % (round(diff * 100), sd, "  ".join("%.2f" % x for x in row)))
    print()
    print("2. 형식의 비용이 있을 때. D 의 성공률 0.45, S 는 그보다 낮고, 검사가 20%p 를 더한다. sd=1.0, sr=1.0.")
    print("   비용   D     S     SC   | 과제 수 | H1    H2    둘 다")
    for cost in (0.0, 0.10, 0.20):
        for N in (16, 24, 32):
            r = power(N, K, 0.45, 0.45 - cost, 0.65 - cost, sr=1.0, sd=1.0, sims=sims)
            print("   %2d%%p  0.45  %.2f  %.2f |   %2d    | %.2f  %.2f  %.2f"
                  % (round(cost * 100), 0.45 - cost, 0.65 - cost, N, r["H1"], r["H2"], r["both"]))


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="에이전트 평가의 검정력 표")
    ap.add_argument("--sims", type=int, default=2000, help="칸마다의 모의실험 횟수")
    table(ap.parse_args().sims)
