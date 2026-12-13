"""실험 E5: 두 읽기를 고르는 표기의 효과. 같은 문서를 표시 없이(읽기 CF)와 모든 파생 정의에 redefines: '*'를
적어(읽기 A) 읽고 견준다.

재는 것
- 변이 수와 핵 적격 변이 수
- 분해를 정하지 못하는 자리가 있는 문서 (족의 부적격 원인 가운데 stuck)
- 열린 분해의 선택 지점: 핵 적격 변이에서 자기 분해 둘 이상이 살아 있거나 다른 구성원의 분해에 밀릴 수 있는
  정의. 결정 집합이 정해야 하는 것이다
- CF 읽기에서 같은 이름을 표시 없이 다시 적어 거부되는 문서 (W8)

문서: E4 사례, 저장소의 예 두 개, 무작위 문서 300개(tests/docgen.py, 대안이 자기 분해를 가진다).
결과: results/e5_readings.json

쓰는 법: python paper/simpat/scripts/e5_readings.py
"""

from __future__ import annotations

import collections
import copy
import json
import os
import random
import sys

import yaml

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))

from docgen import rand_document  # noqa: E402

from ses_core import LoadError, load_ses_dict  # noqa: E402
from ses_core import folded as F  # noqa: E402

OUT = os.path.join(ROOT, "paper", "simpat", "results")
SEEDS = 300


def reading(d: dict, kind: str) -> dict:
    d = copy.deepcopy(d)
    for body in d["entities"].values():
        body.pop("redefines", None)
        if kind == "A" and "extends" in body:
            body["redefines"] = "*"
    return d


def measure(d: dict) -> dict:
    try:
        doc = load_ses_dict(d)
    except LoadError as e:
        return {"rejected": str(e).split(":")[0][:80]}
    fam = F.analyze(doc)
    alive = collections.defaultdict(set)
    for kind, owner, group, option in F.declared(doc):
        if kind == "aspect" and (kind, owner, group, option) in fam.live_wf:
            alive[owner].add(option)
    stuck = sorted({e[1] for e in fam.examples if e != F.ROOT_GONE})
    return {"variants": fam.variants, "wellformed": fam.wellformed, "stuck_definitions": stuck,
            # 열린 분해의 선택: 자기 분해 둘 이상이 살아 있거나, 다른 구성원의 분해에 밀리는 변이가 있는 정의
            "open_points": sorted({o for o, opts in alive.items() if len(opts) > 1}
                                  | {e[1] for e in fam.live_wf if isinstance(e, tuple) and e[0] == "pushed"}),
            "decomposition_points": sum(1 for p in F.points(doc) if p[0] == "aspect")}


def ruled(seed: int) -> dict:
    """무작위 문서의 분해 절반에 변수 규칙을 단다(정하지 못하는 자리가 생길 수 있게)."""
    rng = random.Random(seed)
    d = copy.deepcopy(rand_document(rng))
    d.setdefault("variables", {})["r"] = {"type": "int", "range": [1, 3]}
    for body in d["entities"].values():
        for a in (body.get("aspects") or {}).values():
            if rng.random() < 0.5:
                a["rule"] = {"var": "r", "eq": rng.randint(1, 2)}
    return d


def main() -> int:
    named = {
        "E4 processing_oo": os.path.join(ROOT, "paper", "simpat", "cases", "processing_oo.ses.yaml"),
        "processing_system": os.path.join(ROOT, "docs", "ses-platform", "examples", "processing_system.ses.yaml"),
        "sensor_node": os.path.join(ROOT, "docs", "ses-platform", "examples", "sensor_node.ses.yaml"),
    }
    rows = []
    for name, path in named.items():
        d = yaml.safe_load(open(path))
        rows.append({"doc": name, "CF": measure(reading(d, "CF")), "A": measure(reading(d, "A"))})
    for group, make in (("random", lambda s: rand_document(random.Random(s))), ("random_ruled", ruled)):
        for seed in range(SEEDS):
            d = make(seed)
            rows.append({"doc": f"{group}/{seed}", "CF": measure(reading(d, "CF")), "A": measure(reading(d, "A"))})
    summary = collections.Counter()
    for r in rows:
        g = r["doc"].split("/")[0]
        cf, a = r["CF"], r["A"]
        summary[(g, "docs")] += 1
        for tag, x in (("CF", cf), ("A", a)):
            if "rejected" in x:
                summary[(g, tag, "rejected")] += 1
                continue
            summary[(g, tag, "variants")] += x["variants"]
            summary[(g, tag, "wellformed")] += x["wellformed"]
            summary[(g, tag, "docs_with_stuck")] += bool(x["stuck_definitions"])
            summary[(g, tag, "open_points")] += len(x["open_points"])
        if "rejected" not in cf and "rejected" not in a:
            summary[(g, "both_loaded")] += 1
            summary[(g, "CF_more_variants")] += cf["variants"] > a["variants"]
            summary[(g, "same_variants")] += cf["variants"] == a["variants"]
            summary[(g, "A_more_variants")] += cf["variants"] < a["variants"]
    os.makedirs(OUT, exist_ok=True)
    with open(os.path.join(OUT, "e5_readings.json"), "w") as f:
        json.dump({"summary": {"|".join(k): v for k, v in sorted(summary.items())}, "rows": rows}, f, indent=1,
                  ensure_ascii=False)
    for k, v in sorted(summary.items()):
        print("|".join(k), v)
    return 0


if __name__ == "__main__":
    sys.exit(main())
