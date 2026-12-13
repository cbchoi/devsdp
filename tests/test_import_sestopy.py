"""SESToPy 문서의 변환기(tools/compare/import_sestopy.py)의 시험.

그 도구의 복사본 없이 돈다. 문서는 이 파일 안에서 손으로 적은 작은 .jsonsestree 글이다.
구성마다 옮긴 문서가 적재되는지, 변이의 수가 기대와 같은지, 보고에 무엇이 적히는지를 본다.
복사본이 있으면 예제 전부를 옮겨 보는 시험이 하나 더 돈다. 없으면 건너뛴다.
"""

from __future__ import annotations

import glob
import importlib.util
import json
import os

import pytest
import yaml

from ses_core import load_ses_dict
from ses_core import folded
from ses_core.decisions import DecisionSet

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_spec = importlib.util.spec_from_file_location("import_sestopy", os.path.join(ROOT, "tools", "compare", "import_sestopy.py"))
I = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(I)

EXAMPLES = "/tmp/claude-0/s/902587832518/scratchpad/lit/sestopy/repo/Examples"


def N(uid, typ, name, parent, depth, attrs=(), arule=(), cpl=(), numrep="1", srule=(), prio="1"):
    kind = {"E": "Entity Node", "A": "Aspect Node", "M": "Maspect Node", "S": "Spec Node"}[typ]
    return [str(uid), kind, name, str(parent), "#000000", "False", [list(a) for a in attrs],
            [list(r) for r in arule], [list(c) for c in cpl], numrep, [list(r) for r in srule], prio, str(depth)]


def text(nodes, variables=(), semcons=(), selcons=(), functions=(), kind="ses", comment=""):
    head = [I.HEADER, "Generated for a test", "test document", "Created: 2026-12-13 00:00:00"]
    body = [nodes, [[kind, comment]], [list(v) for v in variables], [list(s) for s in semcons],
            [list(s) for s in selcons], [list(f) for f in functions]]
    return "\n".join(head + [json.dumps(x) for x in body])


def run(nodes, variables=(), semcons=(), selcons=(), functions=(), bounds=None, higher_wins=True):
    src = text(nodes, variables=variables, semcons=semcons, selcons=selcons, functions=functions)
    ses, dec, rep = I.convert_text(src, "t", bounds, higher_wins)
    assert rep["loads"], rep["load_error"]
    doc = load_ses_dict(ses)
    return ses, dec, rep, doc


def kinds(rep, level=None):
    return [(i["construct"], i.get("ref")) for i in rep["items"] if level is None or i["level"] == level]


def rule(name, uid, cond):
    return [name, str(uid), cond, "", ""]


def spec_rule(alt, uid, cond):
    return [alt, str(uid), cond, "", ""]


def cp(sn, su, sp, dn, du, dp, fn="", kind=""):
    return [sn, str(su), f"{sp} / SPR", dn, str(du), f"{dp} / SPR", fn, kind]


# ---------------------------------------------------------------------------
# 읽기
# ---------------------------------------------------------------------------

def test_reader_builds_the_tree_and_keeps_the_other_lines():
    nodes = [N(1, "E", "a", 0, 0), N(2, "A", "aDEC", 1, 1), N(3, "E", "b", 2, 2), N(4, "E", "c", 2, 2)]
    data = I.read_text(text(nodes, variables=[["VAR", "1", ""]], comment="설명"))
    assert data["root"].name == "a"
    assert [c.name for c in data["root"].children] == ["aDEC"]
    assert [c.name for c in data["root"].children[0].children] == ["b", "c"]
    assert data["kind"] == "ses" and data["comment"] == "설명"
    assert data["variables"] == [["VAR", "1", ""]]


def test_reader_refuses_other_files():
    with pytest.raises(I.FormatError):
        I.read_text("not a sestree\n[]")
    with pytest.raises(I.FormatError):
        I.read_text("\n".join([I.HEADER, "", "", "", "[]", "[]", "[]", "[]", "[]", "[]"]))
    with pytest.raises(I.FormatError):
        I.read_text("\n".join([I.HEADER, "", "", "", "{broken", "[]", "[]", "[]", "[]", "[]"]))


def test_conditions_become_condition_dicts():
    vs = {"VAR": "int", "S": "str", "B": "bool"}
    assert I.condition("VAR==1", vs) == {"var": "VAR", "eq": 1}
    assert I.condition("2 < VAR", vs) == {"var": "VAR", "gt": 2}
    assert I.condition('S=="d"', vs) == {"var": "S", "eq": "d"}
    assert I.condition("VAR in [1, 2]", vs) == {"var": "VAR", "in": [1, 2]}
    assert I.condition("not(VAR==2 and S=='l')", vs) == \
        {"not": {"all": [{"var": "VAR", "eq": 2}, {"var": "S", "eq": "l"}]}}
    assert I.condition("VAR==1 or B", vs) == {"any": [{"var": "VAR", "eq": 1}, {"var": "B", "eq": True}]}
    assert I.condition("1 <= VAR <= 3", vs) == {"all": [{"var": "VAR", "ge": 1}, {"var": "VAR", "le": 3}]}
    for bad in ("fun(PATH,Types)=='nb'", "nR1 > 2", "VAR%2==1", "len(VAR)==1", "VAR =="):
        with pytest.raises(I.Untranslatable):
            I.condition(bad, vs)


# ---------------------------------------------------------------------------
# 구성마다
# ---------------------------------------------------------------------------

def test_variables_and_specialization_rules():
    nodes = [N(1, "E", "a", 0, 0), N(2, "S", "aSPEC", 1, 1, srule=[spec_rule("b", 3, "VAR==1"), spec_rule("c", 4, "VAR==2")]),
             N(3, "E", "b", 2, 2), N(4, "E", "c", 2, 2)]
    ses, dec, rep, doc = run(nodes, variables=[["VAR", "1", "주석"]], semcons=[["VAR in [1,2]", "T"]])
    assert ses["variables"]["VAR"] == {"type": "int", "range": [1, 2], "default": 1, "doc": "주석"}
    sp = ses["entities"]["a"]["specializations"]["aSPEC"]
    assert sp["alternatives"] == ["b", "c"]
    assert sp["select"] == {"when": {"var": "VAR", "eq": 1}, "then": "b",
                            "else": {"when": {"var": "VAR", "eq": 2}, "then": "c"}}
    assert ses["entities"]["b"]["extends"] == "a"
    assert folded.count(doc) == (2, 2)
    assert rep["verdict"] == I.FULL and dec is None


def test_overlapping_specialization_rules_get_the_others_are_false_guard():
    nodes = [N(1, "E", "a", 0, 0), N(2, "S", "aSPEC", 1, 1, srule=[spec_rule("b", 3, "VAR>=1"), spec_rule("c", 4, "VAR>=2")]),
             N(3, "E", "b", 2, 2), N(4, "E", "c", 2, 2)]
    ses, _, rep, doc = run(nodes, variables=[["VAR", "1", ""]], semcons=[["VAR in [1,2]", "T"]])
    first = ses["entities"]["a"]["specializations"]["aSPEC"]["select"]
    assert first["when"] == {"all": [{"var": "VAR", "ge": 1}, {"not": {"var": "VAR", "ge": 2}}]}
    # VAR=1 이면 b 하나, VAR=2 이면 둘 다 참이라 고르지 않는다. 그때는 두 대안이 모두 남는다
    assert folded.count(doc) == (3, 3)
    assert ("specialization 규칙", "P8b") in kinds(rep, I.NOTE)


def test_aspect_rules_on_siblings():
    nodes = [N(1, "E", "a", 0, 0),
             N(2, "A", "aDEC1", 1, 1, arule=[rule("aDEC1", 2, "VAR==1")]), N(3, "E", "b", 2, 2),
             N(4, "A", "aDEC2", 1, 1, arule=[rule("aDEC2", 4, "VAR==2")]), N(5, "E", "c", 4, 2)]
    ses, _, rep, doc = run(nodes, variables=[["VAR", "1", ""]], semcons=[["VAR in [1,2]", "T"]])
    asp = ses["entities"]["a"]["aspects"]
    assert asp["aDEC1"]["rule"] == {"var": "VAR", "eq": 1} and asp["aDEC2"]["rule"] == {"var": "VAR", "eq": 2}
    assert folded.count(doc) == (2, 2)
    assert rep["verdict"] == I.FULL


def _merge_nodes(p_base="1", p_alt="2"):
    return [N(1, "E", "a", 0, 0),
            N(2, "A", "aDEC", 1, 1, prio=p_base), N(4, "E", "b", 2, 2), N(5, "E", "c", 2, 2),
            N(3, "S", "aSPEC", 1, 1, srule=[spec_rule("d", 6, "VAR==1"), spec_rule("e", 7, "VAR==2")]),
            N(6, "E", "d", 3, 2), N(7, "E", "e", 3, 2),
            N(8, "A", "eDEC", 7, 3, prio=p_alt), N(9, "E", "f", 8, 4), N(10, "E", "g", 8, 4)]


def test_priority_of_merged_decompositions_becomes_a_decision_set():
    ses, dec, rep, doc = run(_merge_nodes(), variables=[["VAR", "1", ""]], semcons=[["VAR in [1,2]", "T"]])
    assert folded.count(doc) == (3, 3)                      # 판 0.6: 병합된 두 분해가 모두 후보다
    assert dec["choose"] == [{"at": "e", "aspect": "eDEC"}]
    assert folded.count(doc, decisions=DecisionSet.from_dict(dec)) == (2, 2)
    assert ("우선순위", "P4") in kinds(rep, I.NOTE)


def test_priority_direction_is_a_parameter():
    _, dec, _, doc = run(_merge_nodes(), variables=[["VAR", "1", ""]], semcons=[["VAR in [1,2]", "T"]],
                         higher_wins=False)
    assert dec["choose"] == [{"at": "a", "aspect": "aDEC"}]
    assert folded.count(doc, decisions=DecisionSet.from_dict(dec)) == (2, 2)


def test_tied_priorities_leave_a_choice_and_are_reported():
    _, dec, rep, doc = run(_merge_nodes("2", "2"), variables=[["VAR", "1", ""]], semcons=[["VAR in [1,2]", "T"]])
    assert dec is None
    assert ("우선순위", "P4") in kinds(rep, I.CHANGED)
    assert rep["verdict"] == I.PARTIAL


def test_priority_given_by_an_expression_is_lost():
    _, dec, rep, _ = run(_merge_nodes("fun(PATH)", "3"), variables=[["VAR", "1", ""]], semcons=[["VAR in [1,2]", "T"]],
                         functions=[["fun", "def fun(p):\n\treturn 2\n"]])
    assert dec is None
    assert ("우선순위", "P14") in kinds(rep, I.LOST)
    assert ("SES 함수", None) in kinds(rep, I.LOST)


def test_multi_aspects_with_fixed_and_variable_counts():
    nodes = [N(1, "E", "a", 0, 0),
             N(2, "M", "bMASP", 1, 1, numrep="3", cpl=[cp("a", 1, "in", "b", 3, "in"), cp("b", 3, "out", "a", 1, "out")]),
             N(3, "E", "b", 2, 2, attrs=[["_b", "0", "", "internal variable"]]),
             N(5, "A", "aDEC", 1, 1), N(6, "E", "h", 5, 2),
             N(7, "M", "kMASP", 6, 3, numrep="NumK"), N(8, "E", "k", 7, 4)]
    ses, _, rep, doc = run(nodes, variables=[["NumK", "2", ""]], semcons=[["NumK in [1,2,3]", "T"]])
    ma = ses["entities"]["a"]["multi_aspects"]["bMASP"]
    assert ma["part"] == "b" and ma["cardinality"] == 3
    assert ma["couplings"] == {"pattern": "fan_out_fan_in", "fan_out": [{"from": "in", "to": "{part}.in"}],
                               "fan_in": [{"from": "{part}.out", "to": "out"}]}
    assert "attributes" not in ses["entities"]["b"]          # 밑줄 속성은 복제본의 번호다
    assert ses["entities"]["h"]["multi_aspects"]["kMASP"]["cardinality"] == {"var": "NumK"}
    # a 는 bMASP 와 aDEC 를 고르고, aDEC 아래 kMASP 의 개수는 NumK 가 정한다
    assert folded.count(doc) == (2 * 3, 2 * 3)
    assert ("복제본의 이름", "P11") in kinds(rep, I.NOTE) and ("결합", None) in kinds(rep, I.CHANGED)


def test_couplings_declare_ports_and_parent_through_coupling_is_dropped():
    nodes = [N(1, "E", "a", 0, 0),
             N(2, "A", "aDEC", 1, 1, cpl=[cp("a", 1, "in1", "b", 3, "in"), cp("b", 3, "out", "c", 4, "in"),
                                          cp("c", 4, "out", "a", 1, "out1"), cp("a", 1, "in2", "a", 1, "out2")]),
             N(3, "E", "b", 2, 2), N(4, "E", "c", 2, 2)]
    ses, _, rep, doc = run(nodes)
    asp = ses["entities"]["a"]["aspects"]["aDEC"]
    assert asp["couplings"] == [{"from": "in1", "to": "b.in"}, {"from": "b.out", "to": "c.in"},
                                {"from": "c.out", "to": "out1"}]
    assert ses["entities"]["a"]["ports"] == {"in1": {"type": "SPR", "direction": "in"},
                                             "out1": {"type": "SPR", "direction": "out"}}
    assert ses["port_types"] == {"SPR": {}}
    assert ("결합", "P10") in kinds(rep, I.LOST)
    assert folded.count(doc) == (1, 1)


def test_coupling_functions_are_reported_as_lost():
    nodes = [N(1, "E", "a", 0, 0), N(2, "A", "aDEC", 1, 1, cpl=[["", "", "", "", "", "", "cpl(VAR,CHILDREN)", ""]]),
             N(3, "E", "b", 2, 2)]
    ses, _, rep, _ = run(nodes, variables=[["VAR", "1", ""]], semcons=[["VAR in [1]", "T"]],
                         functions=[["cpl", "def cpl(v, c):\n\treturn []\n"]])
    assert "couplings" not in ses["entities"]["a"]["aspects"]["aDEC"]
    assert ("결합 함수", "P15") in kinds(rep, I.LOST)
    assert rep["verdict"] == I.PARTIAL


def test_attributes_mb_scalars_lists_and_variables():
    attrs = [["mb", '"MB/B"', "", ""], ["k", "1", "", "이득"], ["t", "0.5", "", ""], ["s", "'{20,1}'", "", ""],
             ["para", "[1, 2]", "", ""], ["n", "NumB", "x", ""], ["f", "fun(PATH)", "x", ""]]
    nodes = [N(1, "E", "a", 0, 0), N(2, "A", "aDEC", 1, 1), N(3, "E", "b", 2, 2, attrs=attrs)]
    ses, _, rep, _ = run(nodes, variables=[["NumB", "2", ""]], semcons=[["NumB in [1,2]", "T"]])
    b = ses["entities"]["b"]
    assert b["attributes"] == {"k": {"type": "int", "default": 1, "doc": "이득"}, "t": {"type": "float", "default": 0.5},
                               "s": {"type": "str", "default": "{20,1}"},
                               "n": {"type": "int", "expr": {"var": "NumB"}}}
    assert b["metadata"]["sestopy"]["mb"] == "MB/B"
    assert b["metadata"]["sestopy"]["attributes"] == {"para": "[1, 2]", "f": "fun(PATH)"}
    assert ("속성", "P16") in kinds(rep, I.LOST)


def test_selection_constraints_become_constraints_with_selected():
    nodes = [N(1, "E", "a", 0, 0),
             N(2, "S", "s1", 1, 1), N(3, "E", "b", 2, 2), N(4, "E", "c", 2, 2),
             N(5, "S", "s2", 1, 1), N(6, "E", "d", 5, 2), N(7, "E", "e", 5, 2)]
    ses, _, rep, doc = run(nodes, selcons=[["b", "3", "d", "6", "#ff0000", ""]])
    c = ses["constraints"][0]
    assert c["when"] == {"selected": {"at": "a", "specialization": "s1", "alternative": "b"}}
    assert c["require"] == {"selected": {"at": "a", "specialization": "s2", "alternative": "d"}}
    assert folded.count(doc) == (3, 3)                       # 넷 가운데 b 와 e 의 조합이 빠진다
    assert ("선택 제약", "P13") in kinds(rep, I.CHANGED)


def test_semantic_conditions():
    nodes = [N(1, "E", "a", 0, 0),
             N(2, "S", "s1", 1, 1, srule=[spec_rule("b", 3, "A==1"), spec_rule("c", 4, "A==2")]),
             N(3, "E", "b", 2, 2), N(4, "E", "c", 2, 2),
             N(5, "S", "s2", 1, 1, srule=[spec_rule("d", 6, "B==1"), spec_rule("e", 7, "B==2")]),
             N(6, "E", "d", 5, 2), N(7, "E", "e", 5, 2)]
    semcons = [["A in [1,2]", "T"], ["B==int(B) and B>0 and B<=2", "T"], ["not(A==2 and B==2)", "T"],
               ["nR1 > 2", ""], ["L[0]==1", "T"]]
    ses, _, rep, doc = run(nodes, variables=[["A", "1", ""], ["B", "1", ""], ["L", "[1, 2]", ""]], semcons=semcons)
    assert ses["variables"]["B"]["range"] == [1, 2]
    assert ses["constraints"] == [{"name": "semcon_3", "doc": "그 도구의 의미 조건: not(A==2 and B==2)",
                                   "require": {"not": {"all": [{"var": "A", "eq": 2}, {"var": "B", "eq": 2}]}}}]
    assert folded.count(doc) == (3, 3)
    notes, lost = kinds(rep, I.NOTE), kinds(rep, I.LOST)
    assert ("의미 조건", None) in notes                      # 변수가 아닌 이름만 쓰는 조건
    assert ("의미 조건", None) in lost and ("목록 값의 SES 변수", "P16") in lost


def test_variables_without_an_upper_bound():
    nodes = [N(1, "E", "a", 0, 0), N(2, "M", "bMASP", 1, 1, numrep="NumB"), N(3, "E", "b", 2, 2)]
    semcons = [["NumB==int(NumB) and NumB>0", "T"]]
    ses, _, rep, doc = run(nodes, variables=[["NumB", "2", ""]], semcons=semcons)
    assert ses["variables"]["NumB"]["values"] == [2]
    assert folded.count(doc) == (1, 1)
    assert ("변수의 범위", None) in kinds(rep, I.CHANGED)
    ses, _, rep, doc = run(nodes, variables=[["NumB", "2", ""]], semcons=semcons, bounds={"NumB": (1, 3)})
    assert ses["variables"]["NumB"]["range"] == [1, 3]
    assert folded.count(doc) == (3, 3)


def test_path_rules_and_counts_cannot_be_translated():
    nodes = [N(1, "E", "pools", 0, 0), N(2, "M", "poolsMASP", 1, 1, numrep="2"),
             N(3, "E", "pool", 2, 2, attrs=[["_pool", "0", "", "internal variable"]]),
             N(4, "S", "poolSPEC", 3, 3, srule=[spec_rule("nb", 5, "fun(PATH,T)=='nb'"), spec_rule("dt", 6, "fun(PATH,T)=='dt'")]),
             N(5, "E", "nb", 4, 4), N(6, "E", "dt", 4, 4),
             N(7, "M", "coresMASP", 6, 5, numrep="cnt(PATH,C)"), N(8, "E", "core", 7, 6)]
    ses, _, rep, doc = run(nodes, variables=[["T", "['nb', 'dt']", ""], ["C", "[1, 2]", ""]],
                           functions=[["fun", "def fun(p, t):\n\treturn t[0]\n"], ["cnt", "def cnt(p, c):\n\treturn 1\n"]])
    assert "select" not in ses["entities"]["pool"]["specializations"]["poolSPEC"]
    assert ses["entities"]["dt"]["multi_aspects"]["coresMASP"]["cardinality"] == {"min": 1}
    lost = kinds(rep, I.LOST)
    assert ("specialization 규칙", None) in lost and ("복제 수", "P14") in lost
    with pytest.raises(Exception):
        folded.count(doc)                                    # 위가 열린 개수는 셀 수 없다
    assert rep["verdict"] == I.PARTIAL


def test_none_alternatives_become_void_definitions_per_base():
    nodes = [N(1, "E", "a", 0, 0), N(2, "A", "aDEC", 1, 1),
             N(3, "E", "b", 2, 2), N(5, "S", "bSPEC", 3, 3), N(7, "E", "bs", 5, 4), N(8, "E", "NONE", 5, 4),
             N(4, "E", "c", 2, 2), N(6, "S", "cSPEC", 4, 3), N(9, "E", "cs", 6, 4), N(10, "E", "NONE", 6, 4)]
    ses, _, rep, doc = run(nodes)
    ents = ses["entities"]
    assert ents["NONE"] == {"extends": "b", "stereotype": "void", "metadata": {"sestopy": {"uid": ["8"]}}}
    assert ents["NONE_c"]["extends"] == "c" and ents["NONE_c"]["stereotype"] == "void"
    assert ents["c"]["specializations"]["cSPEC"]["alternatives"] == ["cs", "NONE_c"]
    assert folded.count(doc) == (4, 4)
    assert ("없음 대안", "P9") in kinds(rep, I.NOTE) and ("uniformity", None) in kinds(rep, I.NOTE)
    assert rep["verdict"] == I.FULL


def test_none_at_the_root_is_reported():
    nodes = [N(1, "E", "a", 0, 0), N(2, "S", "aSPEC", 1, 1), N(3, "E", "b", 2, 2), N(4, "E", "NONE", 2, 2)]
    _, _, rep, doc = run(nodes)
    assert folded.count(doc) == (2, 1)
    assert ("없음 대안", "P9") in kinds(rep, I.CHANGED)


def test_uniformity_reuses_equal_subtrees_and_renames_different_ones():
    nodes = [N(1, "E", "r", 0, 0), N(2, "A", "rDEC", 1, 1),
             N(3, "E", "x", 2, 2), N(4, "A", "xDEC", 3, 3), N(5, "E", "p", 4, 4),
             N(6, "E", "y", 2, 2), N(7, "A", "yDEC", 6, 3),
             N(8, "E", "x", 7, 4), N(9, "A", "xDEC", 8, 5), N(10, "E", "p", 9, 6),
             N(11, "E", "z", 2, 2), N(12, "A", "zDEC", 11, 3), N(13, "E", "x", 12, 4, attrs=[["k", "1", "", ""]])]
    ses, _, rep, doc = run(nodes)
    ents = ses["entities"]
    assert ents["y"]["aspects"]["yDEC"]["parts"] == ["x"]                  # 같은 나무는 같은 정의
    assert ents["x"]["metadata"]["sestopy"]["uid"] == ["3", "8"]
    assert ents["z"]["aspects"]["zDEC"]["parts"] == [{"def": "x_2", "alias": "x"}]
    assert ents["x_2"]["attributes"] == {"k": {"type": "int", "default": 1}}
    assert folded.count(doc) == (1, 1)
    assert ("uniformity", None) in kinds(rep, I.NOTE)


def test_sibling_specializations_giving_one_attribute_two_values():
    nodes = [N(1, "E", "a", 0, 0),
             N(2, "S", "s1", 1, 1), N(3, "E", "b", 2, 2, attrs=[["k", "1", "", ""]]), N(4, "E", "c", 2, 2),
             N(5, "S", "s2", 1, 1), N(6, "E", "d", 5, 2, attrs=[["k", "2", "", ""]]), N(7, "E", "e", 5, 2)]
    _, _, rep, _ = run(nodes)
    assert ("속성의 병합", "P12") in kinds(rep, I.CHANGED)


def test_a_document_the_loader_refuses_is_failed():
    # aspect 와 specialization 의 이름이 같다. 적재기가 형제 이름의 충돌로 거부한다
    nodes = [N(1, "E", "a", 0, 0), N(2, "A", "x", 1, 1), N(3, "E", "b", 2, 2),
             N(4, "S", "x", 1, 1), N(5, "E", "c", 4, 2), N(6, "E", "d", 4, 2)]
    ses, dec, rep = I.convert_text(text(nodes), "t")
    assert not rep["loads"] and rep["verdict"] == I.FAILED and rep["load_error"]


def test_cli_writes_the_document_the_decisions_and_the_report(tmp_path):
    src = tmp_path / "m.jsonsestree"
    src.write_text(text(_merge_nodes(), variables=[["VAR", "1", ""]], semcons=[["VAR in [1,2]", "T"]]), encoding="utf-8")
    out, dec, rep = tmp_path / "m.ses.yaml", tmp_path / "m.decisions.yaml", tmp_path / "m.json"
    assert I.main([str(src), "-o", str(out), "--decisions", str(dec), "--report", str(rep)]) == 0
    doc = load_ses_dict(yaml.safe_load(out.read_text(encoding="utf-8")))
    ds = DecisionSet.from_dict(yaml.safe_load(dec.read_text(encoding="utf-8")))
    assert folded.count(doc, decisions=ds) == (2, 2)
    assert json.loads(rep.read_text(encoding="utf-8"))["verdict"] == I.FULL


# ---------------------------------------------------------------------------
# 복사본이 있을 때만
# ---------------------------------------------------------------------------

def _example_files():
    pats = ("*.jsonsestree", "*/*.jsonsestree", "*/*/*.jsonsestree")
    return sorted(p for pat in pats for p in glob.glob(os.path.join(EXAMPLES, pat)))


@pytest.mark.skipif(not os.path.isdir(EXAMPLES), reason="SESToPy 예제의 복사본이 없다")
def test_all_examples_of_the_copy_convert_and_load():
    files = _example_files()
    assert len(files) == 24
    for path in files:
        ses, dec, rep = I.convert(path)
        assert rep["loads"], (path, rep["load_error"])
        assert rep["verdict"] in (I.FULL, I.PARTIAL)
