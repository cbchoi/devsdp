"""실험 E2 의 첫 단계: SESToPy 의 예제 24개를 이 플랫폼의 문서로 옮기고 판정을 적는다 (22 문서의 A-1).

예제마다 변환기(tools/compare/import_sestopy.py)를 부르고, 옮긴 문서가 적재되면 변이의 수와 핵 적격 변이의 수를
열거 없이 센다(folded.count). 우선순위를 옮긴 결정 집합이 있으면 그것을 따르는 수도 센다. 변수의 수와 돌아본
변수 값의 수(변수만 보는 제약을 통과한 조합, folded.analyze)도 적는다. 결과는 results/e2_import.json.

그 도구의 코드는 부르지 않는다. 예제 파일을 글로만 읽는다. 그 도구의 디렉터리 밖에서 격리 모드로 돌린다.

쓰는 법: python3 -I paper/simulation/scripts/e2_import.py [EXAMPLES_DIR]
"""

from __future__ import annotations

import datetime
import glob
import json
import math
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
for _p in (ROOT, os.path.join(ROOT, "tools", "compare")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import import_sestopy as I  # noqa: E402
from ses_core import load_ses_dict  # noqa: E402
from ses_core import folded as F  # noqa: E402
from ses_core.decisions import DecisionSet  # noqa: E402

DEFAULT = "/tmp/claude-0/s/902587832518/scratchpad/lit/sestopy/repo/Examples"
OUT = os.path.join(ROOT, "paper", "simulation", "results", "e2_import.json")
COMMIT = "28ec67d"
MAX_ASSIGNMENTS = 100000

# 22 문서 2.3절: 범위가 없는 낱값 변수를 쓰는 두 예제는 개수 1에서 3 으로 돌린다. 다른 예제의 열린 변수는 기본값 하나로 좁힌다
PLAN_BOUNDS = {"1_MA": {"NumPools": (1, 3)}, "5_Priority_wih_PATH": {"NumA": (1, 3)}}


def name_of(path, base):
    rel = os.path.relpath(path, base)
    parts = rel.split(os.sep)
    return parts[-2] if len(parts) > 1 else os.path.splitext(parts[0])[0]


def measure(doc, decisions):
    out = {"variables": len(doc.variables)}
    try:
        out["assignments_declared"] = math.prod(len(F.domain(doc, v)) for v in doc.variables)
        fam = F.analyze(doc, max_assignments=MAX_ASSIGNMENTS)
        out["assignments_tried"] = fam.assignments
        out["variants"], out["wellformed"] = F.count(doc)
        if decisions is not None:
            out["variants_with_decisions"], out["wellformed_with_decisions"] = \
                F.count(doc, decisions=DecisionSet.from_dict(decisions))
    except Exception as e:                    # noqa: BLE001  셀 수 없는 문서는 까닭을 적는다
        out["count_error"] = f"{type(e).__name__}: {e}"
    return out


def main(argv):
    base = argv[1] if len(argv) > 1 else DEFAULT
    pats = ("*.jsonsestree", "*/*.jsonsestree", "*/*/*.jsonsestree")
    files = sorted(p for pat in pats for p in glob.glob(os.path.join(base, pat)))
    rows = []
    for path in files:
        name = name_of(path, base)
        bounds = PLAN_BOUNDS.get(name)
        ses, decisions, rep = I.convert(path, bounds=bounds)
        row = {"name": name, "file": os.path.relpath(path, base), "verdict": rep["verdict"],
               "variables_in_file": rep["variables_in_file"],
               "reasons": [f"{i['level']} {i['where']}: {i['construct']}. {i['why']}" + (f" [{i['ref']}]" if i.get("ref") else "")
                           for i in rep["items"] if i["level"] != I.NOTE],
               "notes": [f"{i['where']}: {i['construct']}. {i['why']}" + (f" [{i['ref']}]" if i.get("ref") else "")
                         for i in rep["items"] if i["level"] == I.NOTE],
               "decisions": decisions["choose"] if decisions else None}
        if bounds:
            row["bounds"] = {k: list(v) for k, v in bounds.items()}
        if rep["loads"]:
            row.update(measure(load_ses_dict(ses), decisions))
        else:
            row["load_error"] = rep["load_error"]
        rows.append(row)
        print(f"{name:28} {row['verdict']:4} variants={row.get('variants', '-')} wellformed={row.get('wellformed', '-')}"
              f" assignments={row.get('assignments_tried', '-')} {row.get('count_error', '')}")
    summary = {v: sum(r["verdict"] == v for r in rows) for v in (I.FULL, I.PARTIAL, I.FAILED)}
    result = {"experiment": "E2 import (22 문서 A-1)", "tool": f"SESToPy {COMMIT}", "examples": len(rows),
              "date": datetime.date.today().isoformat(), "converter": "tools/compare/import_sestopy.py",
              "verdict_meaning": {I.FULL: "구성을 모두 옮겼다", I.PARTIAL: "옮기지 못했거나 바꾸어 옮긴 구성이 있다",
                                  I.FAILED: "옮긴 문서를 적재기가 거부했다"},
              "note": "판정은 구성을 옮겼는가만 본다. 그 도구의 결과나 문서의 그림과 견주지 않았다",
              "summary": summary, "rows": rows}
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=1)
        f.write("\n")
    print(summary, OUT)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
