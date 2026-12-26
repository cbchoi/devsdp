"""실험 E4의 기준선: 손으로 다듬은 고전 SES 와 견준다 (revision_plan.md 2.3절).

1. processing_classic.ses.yaml 이 processing_oo.ses.yaml 과 같은 족인지 본다. 변수 값과 구조(theory.md 정의 8)가 같아야
   한다. 견줄 때 잊는 것은 가운데 정의의 이름(Distributed)과 분해를 낸 구성원의 이름뿐이다.
2. 선언 수와 줄 수를 e4_effort.py 와 같은 방법으로 센다. 고전 쪽은 extends 줄을 뺀다. 나무의 자리가 말하는 것이기 때문이다.
   도구가 읽는 형식 그대로(extends 를 둔 것)의 줄 수와 변경도 따로 적는다. extends 를 빼는 것이 고전 쪽에 유리하기 때문이다.
3. 집약 모델이 없던 문서에 그것을 더하는 변경의 크기를 두 쪽에서 잰다. 이 지표는 가림에 유리한 것을 고른 것이다.

쓰는 법: python paper/simulation/scripts/e4_baseline.py     (결과: results/e4_baseline.json)
"""

from __future__ import annotations

import copy
import difflib
import json
import os
import sys

import yaml

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
sys.path[:0] = [ROOT, HERE]

from e4_effort import OUT, declarations, lines  # noqa: E402

from ses_core import folded as F  # noqa: E402
from ses_core import load_ses_dict  # noqa: E402

CASES = os.path.join(ROOT, "paper", "simulation", "cases")
MIDDLE = "Distributed"


def family(d: dict) -> set:
    s = F.Semantics(load_ses_dict(d))

    def forget(shape):
        if shape is None:
            return None
        names, chosen, kids = shape
        return tuple(n for n in names if n != MIDDLE), chosen and chosen[1], tuple((n, forget(k)) for n, k in kids)

    listed = [(tuple(sorted(sigma.items())), forget(s.shape(kappa))) for sigma, kappa in s.variants()]
    assert len(set(listed)) == len(listed)
    return set(listed)


def positional(d: dict) -> dict:
    """extends 를 뺀 것. 고전 SES 에서는 대안의 자리가 바탕을 정한다."""
    d = copy.deepcopy(d)
    for e in d["entities"].values():
        e.pop("extends", None)
    return d


def before_oo(d: dict) -> dict:
    d = copy.deepcopy(d)
    del d["entities"]["Aggregated"]
    d["entities"]["ServerPool"]["specializations"]["poolKind"]["alternatives"].remove("Aggregated")
    return d


def text(d: dict) -> list:
    return yaml.safe_dump(d["entities"], sort_keys=False, default_flow_style=None, width=200).splitlines()


def change(old: dict, new: dict) -> dict:
    diff = [x for x in difflib.unified_diff(text(old), text(new), lineterm="", n=0) if x[0] in "+-" and x[:3] not in ("+++", "---")]
    a, b = old["entities"], new["entities"]
    return {"lines_added": sum(x[0] == "+" for x in diff), "lines_removed": sum(x[0] == "-" for x in diff),
            "definitions_added": sorted(set(b) - set(a)), "definitions_changed": sorted(n for n in a if n in b and a[n] != b[n])}


def main() -> int:
    oo, classic = (yaml.safe_load(open(os.path.join(CASES, f"processing_{x}.ses.yaml"))) for x in ("oo", "classic"))
    a, b = family(oo), family(classic)
    old = before_oo(oo)
    assert family(old) < a
    rows = {"same_family": a == b, "variants": [len(a), len(b)]}
    for name, d in (("OO", oo), ("classic", positional(classic))):
        n, dup = lines(d)
        rows[name] = dict(declarations(d), yaml_lines=n, duplicated_lines=dup)
    # 집약 모델이 없을 때 가장 작은 고전 문서는 상속 쪽의 이전 문서와 같다(가림이 필요 없다)
    rows["change"] = {"OO": change(old, oo), "classic": change(positional(old), positional(classic))}
    rows["tool_format"] = {"classic_yaml_lines": lines(classic)[0], "classic_change": change(old, classic)}
    with open(os.path.join(OUT, "e4_baseline.json"), "w") as f:
        json.dump(rows, f, indent=1)
    print(json.dumps(rows, indent=1))
    return 0 if rows["same_family"] else 1


if __name__ == "__main__":
    sys.exit(main())
