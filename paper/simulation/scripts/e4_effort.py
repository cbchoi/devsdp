"""실험 E4의 모델링 노력: 같은 족을 세 가지로 적었을 때의 크기를 견준다.

- OO: 사례 문서 그대로(상속, redefines).
- 상속 없음: 파생 정의마다 바탕의 포트, 속성, 물려받는 분해(가려지지 않은 것)를 베껴 적은 것. 상속이 없는
  SES 도구에서 같은 족을 적으려면 이만큼 써야 한다. 기계적으로 만든다. 세기 위한 것이고 이 도구가 읽는 문서는 아니다.
- 변이마다 따로: 변이 28개의 구조(정의 8)를 저마다 따로 적은 것. 변이 모델링이 없을 때다.

변이는 변수 값과 구성요소 선택의 쌍이므로 쓰이지 않는 변수의 값만 다른 변이도 따로 센다. 그래서 서로 다른 구성요소 선택의
수도 함께 적는다(E6의 직렬 공정도).

세는 것: 정의 수, 선언 수(포트, 속성, 분해, 부분, 결합), 비어 있지 않은 YAML 줄 수, 두 번 이상 나오는 줄 수.
결과: results/e4_effort.json
"""

from __future__ import annotations

import collections
import copy
import json
import os
import sys

import yaml

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from e4_case import configurations  # noqa: E402

from ses_core import direct, folded, load_ses, load_ses_dict  # noqa: E402

CASE = os.path.join(ROOT, "paper", "simulation", "cases", "processing_oo.ses.yaml")
OUT = os.path.join(ROOT, "paper", "simulation", "results")


def declarations(d: dict) -> collections.Counter:
    c = collections.Counter()
    for body in d["entities"].values():
        c["definitions"] += 1
        c["ports"] += len(body.get("ports") or {})
        c["attributes"] += len(body.get("attributes") or {})
        for a in (body.get("aspects") or {}).values():
            c["decompositions"] += 1
            c["parts"] += len(a["parts"])
            c["couplings"] += len(a.get("couplings") or [])
        for ma in (body.get("multi_aspects") or {}).values():
            c["decompositions"] += 1
            c["parts"] += 1
            cp = ma.get("couplings") or {}
            c["couplings"] += sum(len(v) for k, v in cp.items() if k != "pattern")
        c["specializations"] += len(body.get("specializations") or {})
    c["total"] = sum(v for k, v in c.items() if k != "definitions")
    return c


def lines(d: dict) -> tuple:
    text = yaml.safe_dump(d, sort_keys=False, allow_unicode=True, default_flow_style=None, width=200)
    rows = [x.strip() for x in text.splitlines() if x.strip()]
    seen = collections.Counter(rows)
    return len(rows), sum(n for n in seen.values() if n > 1)


def without_inheritance(d: dict) -> dict:
    """파생 정의에 바탕의 선언을 베끼고 extends 와 redefines 를 지운다(물려받는 분해는 가려지지 않은 것만)."""
    d = copy.deepcopy(d)
    ents = d["entities"]

    def base_chain(name):
        out = []
        while "extends" in ents[name]:
            name = ents[name]["extends"]
            out.append(name)
        return out

    flat = {}
    for name, body in ents.items():
        new = copy.deepcopy(body)
        red = body.get("redefines")
        for b in base_chain(name):
            src = ents[b]
            for key in ("ports", "attributes"):
                for k, v in (src.get(key) or {}).items():
                    new.setdefault(key, {}).setdefault(k, copy.deepcopy(v))
            for key in ("aspects", "multi_aspects"):
                for k, v in (src.get(key) or {}).items():
                    if red == "*" or (isinstance(red, list) and k in red):
                        continue
                    new.setdefault(key, {}).setdefault(k, copy.deepcopy(v))
        new.pop("extends", None)
        new.pop("redefines", None)
        flat[name] = new
    d["entities"] = flat
    return d


def per_variant(d: dict) -> dict:
    doc = load_ses_dict(d)
    nodes = comps = 0
    for _, ds in configurations():
        b = direct.build(doc, ds)
        nodes += len(b.variant)
        T = b.layered.ses.tree
        comps += sum(1 for n in b.variant if T.kinds.get(n) == "ent")
    return {"variants": len(list(configurations())), "tree_nodes": nodes, "entity_nodes": comps}


def selections(name: str) -> dict:
    """족의 변이의 수와 서로 다른 구성요소 선택의 수."""
    found = [kappa for _, kappa in folded.Semantics(load_ses(os.path.join(os.path.dirname(CASE), name))).variants()]
    return {"variants": len(found), "selections": len(set(found))}


def main() -> int:
    d = yaml.safe_load(open(CASE))
    flat = without_inheritance(d)
    rows = {}
    for name, doc in (("OO", d), ("no_inheritance", flat)):
        c = declarations(doc)
        n, dup = lines(doc)
        rows[name] = dict(c, yaml_lines=n, duplicated_lines=dup)
    rows["per_variant"] = per_variant(d)
    rows["selections"] = {"processing": selections("processing_oo.ses.yaml"), "tandem": selections("tandem_oo.ses.yaml")}
    os.makedirs(OUT, exist_ok=True)
    with open(os.path.join(OUT, "e4_effort.json"), "w") as f:
        json.dump(rows, f, indent=1)
    print(json.dumps(rows, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
