"""논문 초안의 수가 실험 결과 파일에서 온 것인지 본다.

paper/simulation/numbers.tex 는 scripts/make_numbers.py 가 results/ 의 파일에서 만든다. 결과 파일을 바꾸고
numbers.tex 를 다시 만들지 않았거나, 본문이 없는 매크로를 쓰면 여기서 걸린다.
"""
import copy
import os
import re
import subprocess
import sys

import yaml

from ses_core import folded
from ses_core.decisions import DecisionSet
from ses_core.loader import load_ses_dict

ROOT = os.path.join(os.path.dirname(__file__), "..", "paper", "simulation")


def test_numbers_tex_is_generated_from_the_result_files():
    out = subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "make_numbers.py"), "--check"],
                         capture_output=True, text=True)
    assert out.returncode == 0, out.stdout + out.stderr


def test_every_number_macro_in_the_text_is_defined():
    text = "".join(open(os.path.join(ROOT, f)).read() for f in ("main.tex", "supplement.tex"))
    defined = set(re.findall(r"\\newcommand\{\\(\w+)\}", open(os.path.join(ROOT, "numbers.tex")).read()))
    used = set(re.findall(r"\\(E(?:one|two|three|four|five|six)\w+)", text))
    assert used, "본문이 결과 매크로를 하나도 쓰지 않는다"
    assert used <= defined, sorted(used - defined)


def test_no_number_in_the_experiment_section_bypasses_the_macros():
    # 실험 절의 결과 문단에 쉼표로 묶은 큰 수(예: 12,345)가 그대로 적히면 결과 파일과 어긋날 수 있다.
    for name, first, last in (("main.tex", "\\section{Experiments}", "\\section{Related work}"),
                              ("supplement.tex", "\\section{Full report of the experiments}", "\\section{Detailed comparison")):
        text = open(os.path.join(ROOT, name)).read()
        assert not re.findall(r"\b\d{1,3},\d{3}\b", text[text.index(first):text.index(last)]), name


def pool(rule=False, kinds_of_server=1):
    """본문 2.2절의 서버 풀만 떼어 낸 문서."""
    with open(os.path.join(ROOT, "cases", "processing_oo.ses.yaml")) as f:
        doc = yaml.safe_load(f)
    names = ("ServerPool", "Replicated", "Aggregated", "Dual", "Server")
    doc = copy.deepcopy(dict(doc, constraints=[], variables={"num_servers": doc["variables"]["num_servers"]},
                             entities={n: doc["entities"][n] for n in names}))
    doc["entities"]["ServerPool"]["root"] = True
    if rule:
        doc["entities"]["ServerPool"]["multi_aspects"]["serversMAsp"]["rule"] = {"var": "num_servers", "ge": 2}
    if kinds_of_server > 1:
        kinds = [f"Kind{i}" for i in range(kinds_of_server)]
        doc["entities"]["Server"]["specializations"] = {"kind": {"alternatives": kinds}}
        doc["entities"].update({k: {"extends": "Server"} for k in kinds})
    return doc


def test_the_numbers_of_the_running_example():
    # 본문 3절과 4절에 손으로 적은 수: 16, 규칙을 달면 15와 14, 결정을 하나 내리면 12, 서버의 선택이 s개일 때의 식.
    text = open(os.path.join(ROOT, "main.tex")).read()
    assert folded.count(load_ses_dict(pool())) == (16, 16)
    assert folded.count(load_ses_dict(pool(rule=True))) == (15, 14)
    keep = DecisionSet.from_dict({"decisions": "1.0", "name": "own", "target": pool()["name"],
                                  "choose": [{"at": "Dual", "aspect": ["dualDec"]}]})
    assert folded.count(load_ses_dict(pool()), decisions=keep) == (12, 12)
    for s in (1, 2, 3):
        expected = sum(s ** n + 1 + s ** n + s ** 2 for n in range(1, 5))
        assert folded.count(load_ses_dict(pool(kinds_of_server=s))) == (expected, expected)
    for said in ("16 in total", "has 15 variants, of which 14 are well formed", "leaves 12 of the 16 variants"):
        assert said in text, said
