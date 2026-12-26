"""Park, Lee, Kim (1994)의 관계 대수 가지치기를 그림 3과 그림 5에서 옮긴 것.

논문의 관련 연구 절이 이 알고리즘에 대해 하는 말의 근거다. 도구(ses_core)와는 관계가 없다.

    Park, H.C., Lee, W.B., Kim, T.G. (1994). A relational algebraic framework for models management.
    Proceedings of the 1994 Winter Simulation Conference, 649-656.

관계는 튜플의 집합이다.
    ASP[ent, asp, subent], SPEC[ent, spec, specent], EVAR[ent, variable], ACOUP[asp, ent1, port1, ent2, port2]
EVAR 의 값(value) 열은 그림 6에 나오지 않으므로 뺐다. 선택 규칙과 선택 제약(SSEL, GSEL)은 그 논문의 알고리즘도 쓰지
않는다("with some additional work"라고만 적었다). select()는 논문이 정하지 않으므로 모든 고르기를 만든다.

    python3 paper/simulation/scripts/rases1994.py
"""
from itertools import product

# 그림 1과 2의 예
ASP = {("A", "A-dec", "B"), ("A", "A-dec", "C"), ("B", "B-dec", "D"), ("B", "B-dec", "E"),
       ("C", "C-dec1", "B"), ("C", "C-dec1", "G"), ("C", "C-dec2", "H"), ("C", "C-dec2", "I")}
SPEC = {("B", "B-spec", "B1"), ("B", "B-spec", "B2"), ("D", "D-spec", "D1"), ("D", "D-spec", "D2"),
        ("G", "G-spec", "G1"), ("G", "G-spec", "G2")}
EVAR = {("A", "v1"), ("B", "v2"), ("B", "v3"), ("C", "v4"), ("B1", "v5"), ("B2", "v6"), ("D", "v7"), ("G", "v8"),
        ("H", "v10"), ("D1", "v9"), ("D2", "v11"), ("G1", "v12"), ("G2", "v10")}
ACOUP = {("A-dec", "A", "in", "B", "in"), ("A-dec", "A", "in", "C", "in"), ("A-dec", "B", "out", "A", "out"),
         ("A-dec", "C", "out", "A", "out"), ("B-dec", "B", "in", "D", "in"), ("B-dec", "D", "out", "E", "in"),
         ("B-dec", "E", "out", "B", "out"), ("C-dec1", "C", "in", "B", "in"), ("C-dec1", "B", "out", "G", "in"),
         ("C-dec1", "G", "out", "C", "out"), ("C-dec2", "C", "in", "H", "in"), ("C-dec2", "H", "out", "I", "in"),
         ("C-dec2", "I", "out", "C", "out")}

# 부모 P 와, 그 대안 Q 가 둘 다 분해를 가진 가장 작은 예. R 은 분해가 없는 대안이다.
BOTH_ASP = {("S", "s-dec", "P"), ("P", "p-dec", "X"), ("Q", "q-dec", "Y")}
BOTH_SPEC = {("P", "p-spec", "Q"), ("P", "p-spec", "R")}


def selections(asp: set, spec: set, root: str) -> list:
    """그림 5의 prune_select. 찾아간 개체마다 분해 하나와 특수화된 개체 하나를 고른다. 모든 고르기를 돌려준다.

    한 개체를 두 번 찾아가면 처음 고른 것을 쓴다. 그림 5에는 이 규칙이 없다(지금 개체만 NEXT 에서 뺀다). 653쪽의 글이
    개체마다 하나만 고른다고 하므로 그것을 따랐다. 그림대로 다시 고르면 이름 하나에 특수화된 개체가 둘일 수 있고,
    그때는 단계 2의 치환이 정해지지 않는다. BOTH 의 예에는 두 번 찾아가는 개체가 없다."""
    out = []

    def visit(todo: list, seen: frozenset, asp_sel: frozenset, spec_sel: frozenset) -> None:
        todo = [n for n in todo if n not in seen]
        if not todo:
            out.append((asp_sel, spec_sel))
            return
        n, rest = todo[0], todo[1:]
        for a, s in product(sorted({t[1] for t in asp if t[0] == n}) or [None],
                            sorted({t[2] for t in spec if t[0] == n}) or [None]):
            asp_n = {t for t in asp if t[0] == n and t[1] == a}
            spec_n = {t for t in spec if t[0] == n and t[2] == s}
            visit(rest + sorted(t[2] for t in asp_n) + sorted(t[2] for t in spec_n),
                  seen | {n}, asp_sel | asp_n, spec_sel | spec_n)

    visit([root], frozenset(), frozenset(), frozenset())
    return out


def replace(rel: set, column: int, by: dict) -> set:
    """치환 연산. column 열의 값이 일반 개체이면 고른 특수화된 개체로 바꾼다. 논문처럼 한 번만 한다."""
    return {t[:column] + (by.get(t[column], t[column]),) + t[column + 1:] for t in rel}


def prune(asp_sel: set, spec_sel: set, evar: set = frozenset(), acoup: set = frozenset()) -> tuple:
    """그림 3의 단계 2, 3, 4. (ASPpruned, EVARpruned, ACOUPpruned)"""
    by = {ent: specent for ent, _, specent in spec_sel}
    asp_pruned = replace(replace(asp_sel, 2, by), 0, by)
    chosen = {t[1] for t in asp_sel}
    acoup_pruned = replace(replace({t for t in acoup if t[0] in chosen}, 1, by), 3, by)
    ents = {e for t in asp_sel for e in (t[0], t[2])} | {e for t in spec_sel for e in (t[0], t[2])}
    evar_pruned = replace({t for t in evar if t[0] in ents}, 0, by)
    return asp_pruned, evar_pruned, acoup_pruned


def crowded(asp_pruned: set) -> dict:
    """분해가 둘 이상 남은 개체. 가지친 구조에서는 개체마다 분해가 하나이거나 없다(같은 논문 3.3절)."""
    per = {}
    for ent, a, _ in asp_pruned:
        per.setdefault(ent, set()).add(a)
    return {e: sorted(a) for e, a in per.items() if len(a) > 1}


if __name__ == "__main__":
    for title, a, s, root in (("example of the article", ASP, SPEC, "A"),
                              ("parent and alternative both decomposed", BOTH_ASP, BOTH_SPEC, "S")):
        print(title)
        for asp_sel, spec_sel in selections(a, s, root):
            pruned = prune(asp_sel, spec_sel)[0]
            print("  selected", sorted(t[2] for t in spec_sel), "| more than one aspect:", crowded(pruned) or "none")
