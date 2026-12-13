"""예시 SES 를 적재하여 자료구조와 무결성 검사를 확인한다."""

import copy
import os
import sys

import pytest
import yaml

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from ses_core import load_ses, load_ses_dict, LoadError  # noqa: E402
from ses_core import loader  # noqa: E402
from ses_core import model as m  # noqa: E402

EXAMPLE = os.path.join(os.path.dirname(__file__), "..", "docs", "ses-platform",
                       "examples", "processing_system.ses.yaml")


@pytest.fixture
def raw():
    with open(EXAMPLE, encoding="utf-8") as f:
        return yaml.safe_load(f)


def test_load_example():
    doc = load_ses(EXAMPLE)
    assert doc.root.name == "ProcessingSystem"
    assert set(doc.entities) == {"ProcessingSystem", "Generator", "Buffer", "FifoBuffer",
                                 "PriorityBuffer", "ServerPool", "Server", "Collector"}
    assert doc.entities["Generator"].is_leaf
    assert not doc.entities["ServerPool"].is_leaf


def test_inheritance_and_contract():
    doc = load_ses(EXAMPLE)
    assert doc.ancestors("PriorityBuffer") == ("Buffer",)
    ports = doc.all_ports("PriorityBuffer")
    assert set(ports) == {"in", "ack", "out"}
    c = doc.contract("PriorityBuffer")
    assert set(c.parameters) == {"capacity", "levels"}
    assert c.ports["in"].type.fields["priority"] == m.ScalarType.INT
    assert c.ports["out"].direction == m.Direction.OUT


def test_expression_ast():
    doc = load_ses(EXAMPLE)
    sel = doc.entities["Buffer"].specializations["policySpec"].select
    assert isinstance(sel.when, m.Compare)
    assert sel.when == m.Compare("eq", m.Var("policy"), m.Const("fifo"))
    assert sel.then == "FifoBuffer" and sel.otherwise == "PriorityBuffer"
    cons = doc.constraints[0]
    assert cons.require == m.Compare("ge", m.Var("num_servers"), m.Const(2))


def test_multi_aspect_pattern():
    doc = load_ses(EXAMPLE)
    ma = doc.entities["ServerPool"].multi_aspects["serversMAsp"]
    assert ma.cardinality == m.VarCard("num_servers")
    assert ma.pattern.kind == m.PatternKind.FAN_OUT_FAN_IN
    assert str(ma.pattern.fan_out[0].dst) == "{part}.in"


def test_dangling_reference_rejected(raw):
    bad = copy.deepcopy(raw)
    bad["entities"]["ProcessingSystem"]["aspects"]["pipelineDec"]["parts"].append("Ghost")
    with pytest.raises(LoadError, match="Ghost"):
        load_ses_dict(bad)


def test_port_type_mismatch_rejected(raw):
    bad = copy.deepcopy(raw)
    bad["entities"]["ProcessingSystem"]["aspects"]["pipelineDec"]["couplings"].append(
        {"from": "ServerPool.done", "to": "Collector.in"})   # Ack 에서 Job 으로
    with pytest.raises(LoadError, match="포트 타입이 다르다"):
        load_ses_dict(bad)


def test_specialization_must_extend_parent(raw):
    bad = copy.deepcopy(raw)
    del bad["entities"]["FifoBuffer"]["extends"]
    with pytest.raises(LoadError, match="extends 하지 않는다"):
        load_ses_dict(bad)


def test_strict_hierarchy_rejected(raw):
    bad = copy.deepcopy(raw)
    bad["entities"]["Server"]["aspects"] = {"selfDec": {"parts": ["ServerPool"]}}
    del bad["entities"]["Server"]["stereotype"]
    with pytest.raises(LoadError, match="strict hierarchy"):
        load_ses_dict(bad)


def test_two_roots_rejected(raw):
    bad = copy.deepcopy(raw)
    bad["entities"]["Collector"]["root"] = True
    with pytest.raises(LoadError, match="root"):
        load_ses_dict(bad)


@pytest.mark.parametrize("card,var", [
    ({"min": 1, "max": 0}, None), ({"min": -1, "max": 2}, None), (-2, None), ({"min": 1.5}, None),
    ({"var": "v"}, {"type": "enum", "values": ["a", "b"]}), ({"var": "v"}, {"type": "int", "range": [-1, 2]}),
    ({"var": "v"}, {"type": "bool"}),
])
def test_counts_must_be_non_negative_integers_and_ranges_not_empty(raw, card, var):
    """개수는 0 이상의 정수다. 빈 범위(min 이 max 보다 큼)를 받으면 펼친 나무는 그 분해를 없는 것으로 보고 고전 절차는
    구성요소를 만들지 못해 두 뜻이 갈렸다(18 문서 8절). 적재할 때 막는다."""
    bad = copy.deepcopy(raw)
    bad["entities"]["ServerPool"]["multi_aspects"]["serversMAsp"]["cardinality"] = card
    if var is not None:
        bad["variables"]["v"] = var
    with pytest.raises(LoadError, match="개수"):
        load_ses_dict(bad)


def test_valid_counts_are_accepted(raw):
    for card in (0, {"min": 0, "max": 0}, {"min": 2}, {"min": 1, "max": 3}):
        d = copy.deepcopy(raw)
        d["entities"]["ServerPool"]["multi_aspects"]["serversMAsp"]["cardinality"] = card
        load_ses_dict(d)


@pytest.mark.parametrize("name", ["~", "-"])
def test_marker_names_are_reserved(raw, name):
    """펼침은 밀려난 구성원과 빠진 구성요소에 표시 노드를 붙인다. 그 이름은 문서의 분해나 specialization 에 쓸 수 없다."""
    bad = copy.deepcopy(raw)
    bad["entities"]["Generator"]["aspects"] = {name: {"parts": ["Collector"]}}
    del bad["entities"]["Generator"]["stereotype"]
    with pytest.raises(LoadError, match="쓸 수 없다"):
        load_ses_dict(bad)


def test_a_definition_cannot_be_merged_twice_into_one_component():
    """한 엔티티의 두 specialization 이 같은 정의에 닿으면 그 정의가 병합체에 두 번 든다. 대수는 그것을 분해 둘로
    보아 합칠 수 없다고 하고 고전 절차는 하나로 보아 만든다(18 문서 7절). 적재할 때 막는다."""
    def doc(entities):
        return {"ses": "1.0", "name": "R", "entities": entities}

    direct_twice = doc({"R": {"root": True, "specializations": {"s": {"alternatives": ["A"]}, "t": {"alternatives": ["A"]}}},
                        "A": {"extends": "R", "aspects": {"aa": {"parts": ["P"]}}}, "P": {}})
    with pytest.raises(LoadError, match=r"R: specialization s 와 t 가 같은 정의 \['A'\] 에 닿는다"):
        load_ses_dict(direct_twice)
    # 판 0.6의 W6'(대안은 그 부모의 specialization 한 곳에만)과 5-R(파생 정의는 부분이 아니다) 아래에서는 판 0.5의
    # 다른 예들이 모두 먼저 거부된다. 한 정의가 두 곳에 닿는 길은 위의 직접 적은 경우뿐이다
    nested_twice = doc({"R": {"root": True, "specializations": {"s": {"alternatives": ["A", "B"]}, "t": {"alternatives": ["C"]}}},
                        "A": {"extends": "R"}, "B": {"extends": "C", "specializations": {"u": {"alternatives": ["D"]}}},
                        "C": {"extends": "R", "specializations": {"w": {"alternatives": ["D", "E"]}}},
                        "D": {"extends": "B"}, "E": {"extends": "C"}})
    two_parts = doc({"R": {"root": True, "aspects": {"d": {"parts": ["X", "Y"]}}},
                     "X": {"extends": "Y", "specializations": {"s": {"alternatives": ["A"]}}},
                     "Y": {"specializations": {"t": {"alternatives": ["A"]}}}, "A": {"extends": "X"}})
    for bad, rule in ((nested_twice, "W6'"), (two_parts, "5-R")):
        with pytest.raises(LoadError, match=rule):
            load_ses_dict(bad)
    # 서로 다른 구성요소가 같은 정의를 쓰는 것은 괜찮다
    load_ses_dict(doc({"R": {"root": True, "aspects": {"d": {"parts": ["X", "Y"]}}},
                       "X": {"specializations": {"s": {"alternatives": ["A"]}}}, "Y": {}, "A": {"extends": "X"}}))


@pytest.mark.parametrize("bad", ["$s", "m[2]", "a/b", "1st", "has space", ""])
def test_names_are_identifiers(bad):
    """이름은 글자, 숫자, 밑줄이다. 펼친 나무가 변수($), 개수([n]), 주소(/)에 쓰는 글자가 이름에 들면
    정의 표 위의 뜻과 펼친 나무가 어긋난다 (theory.md 의 W4). 스키마의 identifier 와 같은 규칙이다."""
    def doc(entities, variables=None):
        d = {"ses": "1.0", "name": "R", "entities": entities}
        return dict(d, variables=variables) if variables else d

    cases = [doc({"R": {"root": True, "specializations": {bad: {"alternatives": ["A"]}}}, "A": {"extends": "R"}}),
             doc({"R": {"root": True, "aspects": {bad: {"parts": ["A"]}}}, "A": {}}),
             doc({"R": {"root": True, "multi_aspects": {bad: {"part": "A", "cardinality": 2}}}, "A": {}}),
             doc({"R": {"root": True, "aspects": {"d": {"parts": [{"def": "A", "alias": bad}]}}}, "A": {}}),
             doc({"R": {"root": True, "aspects": {"d": {"parts": [bad]}}}, bad: {}}),
             doc({"R": {"root": True}}, {bad: {"type": "int", "range": [1, 2]}})]
    for d in cases:
        with pytest.raises(LoadError, match="쓸 수 없다"):
            load_ses_dict(d)
    load_ses_dict(doc({"R": {"root": True, "aspects": {"분해_1": {"parts": [{"def": "A", "alias": "첫째"}]}}}, "A": {}}))


def test_unknown_keys_are_refused_and_the_table_of_keys_is_the_schema():
    """잘못 적은 항목을 조용히 넘기지 않는다. 속성의 값을 value 로 적으면 값이 없는 속성이 되기 때문이다.

    적재기가 아는 항목의 표(loader.KEYS)는 스키마의 properties 와 같다. 스키마를 고치면 이 시험이 알린다.
    """
    import json
    from ses_core import loader
    with open(os.path.join(os.path.dirname(__file__), "..", "docs", "ses-platform", "schema", "ses.schema.json"),
              encoding="utf-8") as f:
        schema = json.load(f)
    defs = schema["$defs"]
    multi = defs["multiAspect"]["properties"]
    of_schema = {
        "document": schema, "variable": defs["variable"], "portType": defs["portType"], "port": defs["port"],
        "attribute": defs["attribute"], "entity": defs["entity"], "aspect": defs["aspect"],
        "multiAspect": defs["multiAspect"], "pattern": multi["couplings"], "specialization": defs["specialization"],
        "selectRule": defs["selectRule"], "coupling": defs["coupling"], "constraint": defs["constraint"],
        "frame": schema["properties"]["experimental_frames"]["items"],
        "partRef": next(x for x in defs["partRef"]["oneOf"] if "properties" in x),
    }
    assert set(of_schema) == set(loader.KEYS)
    for kind, part in of_schema.items():
        assert set(part["properties"]) == loader.KEYS[kind], kind

    def doc(**changes):
        d = {"ses": "1.0", "name": "R", "variables": {"v": {"type": "int", "range": [1, 2]}},
             "entities": {"R": {"root": True, "attributes": {"a": {"type": "int", "default": 1}},
                                "aspects": {"x": {"parts": ["P"]}},
                                "specializations": {"s": {"alternatives": ["A", "B"]}}},
                          "A": {"extends": "R"}, "B": {"extends": "R"}, "P": {}}}
        for path, value in changes.items():
            at = d
            keys = path.split("/")
            for key in keys[:-1]:
                at = at[key]
            at[keys[-1]] = value
        return d

    load_ses_dict(doc())
    for changes, message in [
        ({"entities/R/attributes/a": {"type": "int", "value": 1}}, "R: 속성 a: 모르는 항목 value 가 있다. default 를 뜻했는가"),
        ({"entities/R/aspects/x": {"part": ["P"]}}, "R: aspect x: 모르는 항목 part 가 있다. parts 를 뜻했는가"),
        ({"entities/R/specializations/s": {"alternative": ["A", "B"]}}, "alternatives 를 뜻했는가"),
        ({"entities/R/aspect": {}}, "R: 정의: 모르는 항목 aspect 가 있다. aspects 를 뜻했는가"),
        ({"entities/R/colour": "red"}, "R: 정의: 모르는 항목 colour 가 있다. 쓸 수 있는 것은"),
        ({"variables/v": {"type": "int", "range": [1, 2], "note": "x"}}, "variables.v: 모르는 항목 note"),
        ({"entitys": {}}, "문서: 모르는 항목 entitys"),
        ({"entities/P": None}, "P: 정의: 이름과 값의 표로 적어야 한다"),
        ({"entities/R/attributes/a": 3}, "R: 속성 a: 이름과 값의 표로 적어야 한다"),
        ({"entities/R/attributes/a": {"default": 1}}, "R: 속성 a: type 가 없다"),
        ({"entities/R/aspects/x": {}}, "R: aspect x: parts 가 없다"),
    ]:
        with pytest.raises(LoadError, match=message):
            load_ses_dict(doc(**changes))


def test_values_of_a_variable_are_different_values():
    """글자는 달라도 같은 값으로 읽히는 두 값은 함께 둘 수 없다. 0 과 false, 1 과 true, 1 과 1.0 이 그렇다.

    선택 지점 표는 값으로 줄을 만든다. 그런 값들이 함께 있으면 표가 둘을 구별하지 못한다 (theory.md 의 W5).
    """
    def doc(values):
        return {"ses": "1.0", "name": "R", "variables": {"v": {"type": "enum", "values": values}},
                "entities": {"R": {"root": True}}}

    for values in ([0, False, "a"], [True, 1], [1, 1.0], ["x", 2, 2.0]):
        with pytest.raises(LoadError, match="같은 값으로 읽힌다"):
            load_ses_dict(doc(values))
    for values in ([0, 1, "a"], [True, False], [1, 2.5], ["0", "False"]):
        load_ses_dict(doc(values))


def test_values_of_a_variable_are_written_differently():
    """변수의 값은 글자로 적어 구별한다. 1 과 "1" 처럼 적으면 같은 두 값은 펼친 나무에서 한 노드가 된다 (theory.md 의 W5)."""
    def doc(values):
        return {"ses": "1.0", "name": "R", "variables": {"v": {"type": "enum", "values": values}},
                "entities": {"R": {"root": True}}}

    for values in ([1, "1"], ["a", "a"], [True, "True"]):
        with pytest.raises(LoadError, match="글자로 적으면 같다"):
            load_ses_dict(doc(values))
    load_ses_dict(doc([1, 2, "a"]))


def test_a_cycle_is_found_through_a_shared_definition_and_deep_sharing_is_fast():
    """쓰임 관계의 순환은 여러 곳에서 쓰이는 정의를 거쳐도 찾는다. 같은 정의를 여러 번 쓰는 깊은 문서도 금방 본다."""
    import time
    cyc = {"ses": "1.0", "name": "R",
           "entities": {"R": {"root": True, "aspects": {"d": {"parts": ["X", "Y"]}}},
                        "X": {"aspects": {"d": {"parts": ["S"]}}}, "Y": {"aspects": {"d": {"parts": ["S"]}}},
                        "S": {"aspects": {"d": {"parts": ["T"]}}}, "T": {"aspects": {"d": {"parts": ["Y"]}}}}}
    with pytest.raises(LoadError, match="strict hierarchy 위반"):
        load_ses_dict(cyc)
    depth = 60                                                # 경로의 수는 2의 60제곱이다
    entities = {"L0": {"root": True}}
    for i in range(depth):
        entities[f"L{i}"].update({"aspects": {"a": {"parts": [f"L{i + 1}", {"def": f"L{i + 1}", "alias": "again"}]}}})
        entities[f"L{i + 1}"] = {}
    started = time.time()
    load_ses_dict({"ses": "1.0", "name": "L0", "entities": entities})
    assert time.time() - started < 5


@pytest.mark.parametrize("why,entities,variables", [
    ("두 번 적었다", {"R": {"root": True, "specializations": {"s": {"alternatives": ["A", "A"]}}}, "A": {"extends": "R"}}, None),
    ("대안이 하나도 없다", {"R": {"root": True, "specializations": {"s": {"alternatives": []}}}}, None),
    ("이름의 틀", {"R": {"root": True, "multi_aspects": {"m": {"part": "P", "cardinality": 2, "naming": "x"}}}, "P": {}}, None),
    ("이름의 틀", {"R": {"root": True, "multi_aspects": {"m": {"part": "P", "cardinality": 2, "naming": "{part}_{n}"}}}, "P": {}}, None),
    ("이름의 틀", {"R": {"root": True, "multi_aspects": {"m": {"part": "P", "cardinality": 2, "naming": "{part}/{i}"}}}, "P": {}}, None),
    ("이름의 틀", {"R": {"root": True, "multi_aspects": {"m": {"part": "P", "cardinality": 2, "naming": "{who}_{i}"}}}, "P": {}}, None),
    ("부분이 될 수 없다", {"R": {"root": True, "multi_aspects": {"m": {"part": "V", "cardinality": 2}}}, "V": {"stereotype": "void"}}, None),
    ("쓸 수 없다", {"R": {"root": True, "aspects": {"a": {"parts": ["~"]}}}, "~": {}}, None),
    ("쓸 수 없다", {"R": {"root": True, "aspects": {"a": {"parts": [{"def": "P", "alias": "-"}]}}}, "P": {}}, None),
    ("값이 하나도 없다", {"R": {"root": True}}, {"v": {"type": "int", "range": [3, 1]}}),
    ("값이 하나도 없다", {"R": {"root": True}}, {"v": {"type": "enum", "values": []}}),
    # 판 0.6. 우선순위는 뜻에서 빠졌다. 적재기는 그 열쇠를 가져오기 경로와 함께 거부한다
    ("priority", {"R": {"root": True, "aspects": {"a": {"parts": ["P"], "priority": 1}}}, "P": {}}, None),
    ("priority", {"R": {"root": True, "multi_aspects": {"m": {"part": "P", "cardinality": 1, "priority": 0}}}, "P": {}}, None),
    # 판 0.6의 상속 조건. W6': extends 를 가진 정의는 그 부모의 specialization 하나의 대안이다
    ("W6'", {"R": {"root": True}, "A": {"extends": "R"}}, None),
    ("W6'", {"R": {"root": True, "specializations": {"s": {"alternatives": ["A"]}}}, "Q": {}, "A": {"extends": "Q"}}, None),
    ("W6'", {"R": {"root": True, "specializations": {"s": {"alternatives": ["A"]}}}, "A": {}}, None),
    ("W6'", {"R": {"root": True, "specializations": {"s": {"alternatives": ["A"]}, "t": {"alternatives": ["A"]}}},
             "A": {"extends": "R"}}, None),
    # 5-R: 파생 정의는 부분이나 뿌리가 될 수 없다
    ("5-R", {"R": {"root": True, "aspects": {"a": {"parts": ["A"]}}, "specializations": {"s": {"alternatives": ["A"]}}},
             "A": {"extends": "R"}}, None),
    # redefines: 파생 정의에만, 사슬 위의 분해 이름만
    ("redefines", {"R": {"root": True, "redefines": "*"}}, None),
    ("redefines", {"R": {"root": True, "aspects": {"a": {"parts": ["P"]}}, "specializations": {"s": {"alternatives": ["A"]}}},
                   "A": {"extends": "R", "redefines": ["b"]}, "P": {}}, None),
    ("redefines", {"R": {"root": True, "specializations": {"s": {"alternatives": ["A"]}}},
                   "A": {"extends": "R", "redefines": ["a", "a"]}}, None),
    # W8: 함께 골라질 수 있는 구성원들의 분해와 specialization 이름이 겹치지 않는다. 덮으려면 redefines 를 적는다
    ("W8", {"R": {"root": True, "aspects": {"a": {"parts": ["P"]}}, "specializations": {"s": {"alternatives": ["A"]}}},
            "A": {"extends": "R", "aspects": {"a": {"parts": ["P"]}}}, "P": {}}, None),
    ("W8", {"R": {"root": True, "specializations": {"s": {"alternatives": ["A"]}, "t": {"alternatives": ["B"]}}},
            "A": {"extends": "R", "aspects": {"x": {"parts": ["P"]}}},
            "B": {"extends": "R", "aspects": {"x": {"parts": ["P"]}}}, "P": {}}, None),
    ("W8", {"R": {"root": True, "specializations": {"s": {"alternatives": ["A"]}}},
            "A": {"extends": "R", "aspects": {"s": {"parts": ["P"]}}}, "P": {}}, None),
])
def test_the_conditions_of_a_document_are_enforced(why, entities, variables):
    """theory.md 의 정의 1과 W1에서 W5가 문서에 요구하는 것을 적재기가 본다. 독립된 검토가 찾은 빈 곳들이다.
    이 문서들에서 정의 표 위의 의미와 펼친 나무가 다른 수를 내거나 한쪽이 실패했다."""
    d = {"ses": "1.0", "name": "R", "entities": entities}
    if variables:
        d["variables"] = variables
    with pytest.raises(LoadError, match=why):
        load_ses_dict(d)


def test_definitions_that_the_root_does_not_reach_are_not_judged_for_cycles():
    """쓰임 관계의 순환은 뿌리에서 닿는 정의들에서만 본다. 닿지 않는 정의는 뜻에 관여하지 않는다 (theory.md 의 W1)."""
    load_ses_dict({"ses": "1.0", "name": "R",
                   "entities": {"R": {"root": True}, "A": {"aspects": {"a": {"parts": ["B"]}}},
                                "B": {"aspects": {"b": {"parts": ["A"]}}}}})


def test_valid_replica_names_and_redefinitions_are_accepted():
    load_ses_dict({"ses": "1.0", "name": "R",
                   "entities": {"R": {"root": True, "multi_aspects": {
                       "m": {"part": "P", "cardinality": 2, "naming": "unit{i}_of_{n}"},
                       "k": {"part": "P", "cardinality": 1}}}, "P": {}}})
    # 같은 이름으로 덮는 것은 redefines 와 함께면 받는다. 두 단계 위의 분해도 가릴 수 있다
    doc = load_ses_dict({"ses": "1.0", "name": "R",
                         "entities": {"R": {"root": True, "aspects": {"a": {"parts": ["P"]}},
                                            "specializations": {"s": {"alternatives": ["A"]}}},
                                      "A": {"extends": "R", "redefines": ["a"], "aspects": {"a": {"parts": ["P"]}},
                                            "specializations": {"t": {"alternatives": ["B"]}}},
                                      "B": {"extends": "A", "redefines": "*"}, "P": {}}})
    assert doc.entities["A"].redefines == ("a",) and doc.entities["B"].redefines == "*"


def test_a_document_of_the_wrong_shape_is_refused_with_a_load_error():
    """모양이 틀린 문서. 어디를 어떻게 틀려도 적재기는 LoadError 로만 알린다. 다른 예외가 새어 나가지 않는다.

    처음 온 연구자의 역할을 맡은 검증에서 나왔다. cardinality 의 열쇠를 잘못 적자 KeyError 가 그대로 나왔다."""
    import copy
    import glob
    import random

    import yaml

    here = os.path.dirname(__file__)
    paths = sorted(glob.glob(os.path.join(here, "..", "packs", "*", "*.ses.yaml"))
                   + glob.glob(os.path.join(here, "..", "docs", "ses-platform", "examples", "*.ses.yaml")))
    assert len(paths) >= 4
    junk = [None, 3, -1, 2.5, True, "x", "", [], ["x"], [1, 2], {}, {"x": 1}, {"var": 3}, {"min": "a"}, [{}], [[1]]]
    rng = random.Random(11)
    stats = {"loaded": 0, "refused": 0}

    def places(x, at=()):
        """문서 안의 모든 자리."""
        yield at
        if isinstance(x, dict):
            for k, v in x.items():
                yield from places(v, at + (k,))
        elif isinstance(x, list):
            for i, v in enumerate(x):
                yield from places(v, at + (i,))

    for path in paths:
        with open(path, encoding="utf-8") as f:
            original = yaml.safe_load(f)
        spots = [p for p in places(original) if p]
        for _ in range(400):
            d = copy.deepcopy(original)
            spot = rng.choice(spots)
            target = d
            for key in spot[:-1]:
                target = target[key]
            if rng.random() < 0.2 and isinstance(target, dict):
                target[str(spot[-1]) + "x"] = target.pop(spot[-1])      # 열쇠의 이름을 틀린다
            else:
                target[spot[-1]] = rng.choice(junk)                     # 값을 틀린 모양으로 바꾼다
            try:
                load_ses_dict(d)
                stats["loaded"] += 1
            except LoadError as e:
                assert str(e)
                stats["refused"] += 1
    assert stats["refused"] > 1000 and stats["loaded"] > 100, stats     # 설명 같은 자리는 바꿔도 적재된다

    d = {"ses": "1.0", "name": "S", "variables": {"n": {"type": "int", "range": [1, 3]}},
         "entities": {"S": {"root": True, "multi_aspects": {"many": {"part": "P", "cardinality": {"variable": "n"}}}},
                      "P": {}}}
    with pytest.raises(LoadError, match=r"S: cardinality: 개수는 정수, \{var: 변수\}, \{min: 수, max: 수\} 가운데 하나다"):
        load_ses_dict(d)


def test_a_replicated_part_written_by_its_definition_gets_a_hint():
    d = {"ses": "1.0", "name": "S", "port_types": {"T": {"fields": {}}},
         "entities": {"S": {"root": True, "ports": {"out": {"type": "T", "direction": "out"}},
                            "multi_aspects": {"many": {"part": "P", "cardinality": 2, "couplings": {
                                "pattern": "fan_out_fan_in", "fan_in": [{"from": "P.o", "to": "out"}]}}}},
                      "P": {"ports": {"o": {"type": "T", "direction": "out"}}}}}
    with pytest.raises(LoadError, match="부분 P 가 없다. 복제된 부분은 결합에서 {part} 로 적는다"):
        load_ses_dict(d)
    d["entities"]["S"]["multi_aspects"]["many"]["couplings"]["fan_in"] = [{"from": "{part}.o", "to": "out"}]
    load_ses_dict(d)


# ---------------------------------------------------------------------------
# 연산을 맡겨 본 검토에서 나온 것: 틀린 모양은 파이썬의 예외가 아니라 자리와 함께 알린다
# ---------------------------------------------------------------------------

def _line() -> dict:
    return {"ses": "1.0", "name": "Line",
            "variables": {"n": {"type": "int", "range": [1, 3]}},
            "entities": {
                "Line": {"root": True, "aspects": {"flow": {"parts": ["Pool"]}}},
                "Pool": {"multi_aspects": {"many": {"part": "Unit", "cardinality": {"var": "n"}, "naming": "u{i}"}}},
                "Unit": {"specializations": {"kind": {"alternatives": ["A", "B"]}}},
                "A": {"extends": "Unit"}, "B": {"extends": "Unit"}}}


def _error(d: dict) -> str:
    with pytest.raises(LoadError) as e:
        load_ses_dict(d)
    return str(e.value)


def test_a_variable_default_must_be_one_of_its_values():
    """범위 밖의 기본값을 받으면 기본값을 쓰는 사례가 "결정이 모자라다"만 듣는다."""
    d = _line()
    d["variables"]["n"]["default"] = 7
    assert "variables.n: 기본값 7 이 가질 수 있는 값에 들지 않는다" in _error(d)
    d["variables"]["n"]["default"] = 3
    assert load_ses_dict(d).variables["n"].default == 3
    d["variables"]["mode"] = {"type": "enum", "values": ["a", "b"], "default": "c"}
    assert "variables.mode: 기본값 'c' 이 가질 수 있는 값에 들지 않는다" in _error(d)
    d["variables"]["mode"] = {"type": "enum", "values": [1, 2], "default": True}      # 1 과 참은 같은 값으로 읽히지만 다른 글자다
    assert "variables.mode: 기본값 True" in _error(d)
    d["variables"]["mode"] = {"type": "bool", "default": 3}
    assert "variables.mode: 기본값 3" in _error(d)
    d["variables"]["mode"] = {"type": "bool", "default": False}
    assert load_ses_dict(d).variables["mode"].default is False


def test_a_variable_range_is_not_wider_than_what_can_be_listed():
    """정수 변수의 범위는 값을 하나씩 늘어놓아 쓴다. 지나치게 넓으면 기억을 다 쓴다."""
    d = _line()
    d["variables"]["big"] = {"type": "int", "range": [0, 10 ** 12]}
    assert "variables.big: 범위의 값이 100000개를 넘는다" in _error(d)
    d["variables"]["big"] = {"type": "int", "range": [0, loader.RANGE_LIMIT - 1]}
    assert load_ses_dict(d).variables["big"].domain.max == loader.RANGE_LIMIT - 1
    d["variables"]["big"] = {"type": "int", "range": [0, loader.RANGE_LIMIT]}
    assert "범위의 값이 100000개를 넘는다" in _error(d)


def test_a_name_that_is_not_there_is_reported_with_a_guess():
    d = _line()
    d["entities"]["A"]["extends"] = "Unt"
    text = _error(d)
    assert "A.extends: 정의되지 않은 엔티티 참조 Unt. Unit 를 뜻했는가" in text and "KeyError" not in text
    assert "Unit/kind: 대안 A 가 Unit 을 extends 하지 않는다" not in text        # 까닭이 같은 줄을 되풀이하지 않는다
    d = _line()
    d["entities"]["Line"]["aspects"]["flow"]["parts"] = ["Pol"]
    assert "Line/flow.parts: 정의되지 않은 엔티티 참조 Pol. Pool 를 뜻했는가" in _error(d)
    d = _line()
    d["entities"]["Line"]["aspects"]["flow"]["parts"] = ["Zebra"]
    assert _error(d).rstrip().endswith("정의되지 않은 엔티티 참조 Zebra")              # 닮은 이름이 없으면 묻지 않는다


@pytest.mark.parametrize("path,value,word", [
    (("Pool", "multi_aspects", "many", "naming"), 7, "Pool: multi-aspect many.naming: 복제본의 이름의 틀을 글로 적는다"),
    (("Pool", "multi_aspects", "many", "couplings"), {"pattern": "custom", "custom": 3},
     "Pool: 결합의 틀의 custom: 결합의 목록으로 적는다. 적힌 것은 3 다"),
    (("Line", "aspects", "flow", "parts"), "Pool", "Line: aspect flow.parts: 부분의 목록으로 적는다. 적힌 것은 'Pool' 다"),
    (("Line", "aspects", "flow", "couplings"), {"from": "a", "to": "b"}, "Line: aspect flow.couplings: 결합의 목록으로 적는다"),
])
def test_a_wrong_shape_is_reported_with_its_place(path, value, word):
    """표를 적을 곳에 수를, 목록을 적을 곳에 글을 적은 것. 파이썬의 예외 이름이 아니라 자리와 바라는 모양을 알린다."""
    d = _line()
    at = d["entities"]
    for key in path[:-1]:
        at = at[key]
    at[path[-1]] = value
    text = _error(d)
    assert word in text and "Error:" not in text and "ses check" not in text
