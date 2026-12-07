"""객체지향 읽기의 귀결 (docs/ses-platform/23_object_oriented_ses.md).

23 문서는 정해야 할 것 1, 4, 5 의 답을 제안하고 그 귀결을 수로 적는다. 이 시험은 그 수를 tools/oo_census.py 의
계산과 견준다. 제안은 뜻이 아니다. ses_core 는 바뀌지 않았고, 이 시험은 제안을 구현했다고 말하지 않는다.
문서의 표와 계산이 어긋나지 않게 붙들 뿐이다. "지금"의 칸은 지금의 도구가 낸 것이다.

작은 문서 전체(73,693개)는 묶음마다 23번째 문서만 본다(3,209개). 전부는 다음으로 돌린다.
  python tools/oo_census.py --bounded
  python tools/oo_census.py --markers 1
  SES_BOUNDED=all python -m pytest tests/test_oo_census.py
"""

import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "tools"))
sys.path.insert(0, os.path.dirname(__file__))

import oo_census as census  # noqa: E402

ALL = os.environ.get("SES_BOUNDED") == "all"


@pytest.fixture(scope="module")
def witnesses():
    return census.witnesses()


def body(w: dict, members: str, sigma=None) -> dict:
    found = [b for b in w["bodies"] if "+".join(b["members"]) == members and (sigma is None or b["sigma"] == sigma)]
    assert len(found) == 1, (members, sigma)
    return found[0]


# ---------------------------------------------------------------------------
# 정해야 할 것 1: 병합체의 분해
# ---------------------------------------------------------------------------

COUNTS = {
    # 문서: (지금, 읽기 A, 읽기 B, 읽기 C, 읽기 L, 읽기 G). 저마다 [변이, 핵 적격]
    "D1-1": ([3, 2], [3, 3], [4, 4], [4, 4], [2, 1], [3, 3]),
    "D1-2": ([2, 2], [2, 2], [3, 3], [3, 3], [2, 2], [2, 2]),
    "D1-2 수 없음": ([2, 1], [2, 2], [3, 3], [3, 3], [2, 1], [2, 2]),
    "D1-2 수를 바꿈": ([2, 2], [2, 2], [3, 3], [3, 3], [2, 2], [2, 2]),
    "D1-3": ([4, 4], [4, 3], [8, 8], [8, 8], [4, 4], [4, 3]),
    "D1-3 바탕의 수 없음": ([4, 3], [4, 3], [8, 8], [8, 8], [4, 3], [4, 3]),
    "D1-4": ([4, 2], [4, 4], [5, 5], [5, 5], [4, 3], [4, 3]),
    "D1-5": ([4, 4], [5, 4], [6, 5], [6, 5], [4, 4], [4, 2]),
    "D1-6": ([2, 1], [2, 2], [3, 3], [2, 2], [2, 1], [2, 2]),
    "D1-7": ([8, 8], [8, 8], [9, 9], [9, 9], [8, 8], [8, 6]),
    "D1-8": ([4, 2], [4, 4], [4, 4], [4, 4], [4, 2], [4, 4]),
    "D4-2": ([9, 4], [9, 9], [16, 16], [16, 16], [4, 1], [9, 9]),
    "D4-3": ([6, 5], [4, 4], [7, 7], [7, 7], [4, 4], [4, 4]),
    "D4-4": ([6, 6], [6, 6], [10, 10], [10, 10], [6, 6], [6, 6]),
    "D5-1": ([1, 1], [1, 1], [1, 1], [1, 1], [1, 1], [1, 1]),
    "D5-1 바탕을 놓음": ([4, 4], [4, 4], [4, 4], [4, 4], [4, 4], [4, 4]),
    "D5-2": ([2, 2], [2, 2], [2, 2], [2, 2], [2, 2], [2, 2]),
    "D5-3": ([1, 1], [1, 1], [1, 1], [1, 1], [1, 1], [1, 1]),
    "D5-4": ([2, 2], [2, 2], [2, 2], [2, 2], [2, 2], [2, 2]),
    "D5-5": ([1, 1], [1, 1], [1, 1], [1, 1], [1, 1], [1, 1]),
    "D5-6": ([3, 3], [3, 3], [3, 3], [3, 3], [3, 3], [3, 3]),
    "D5-6 바탕을 놓음": ([4, 4], [4, 4], [4, 4], [4, 4], [4, 4], [4, 4]),
}


# 결정 1 의 다른 두 답을 재려고 더한 읽기: (읽기 CF, 방향만 뒤집음). 저마다 [변이, 핵 적격]
MORE = {
    "D1-1": ([4, 4], [3, 2]),
    "D1-2": ([3, 3], [2, 2]),
    "D1-2 수 없음": ([3, 3], [2, 1]),
    "D1-2 수를 바꿈": ([3, 3], [2, 2]),
    "D1-3": ([8, 8], [4, 3]),
    "D1-3 바탕의 수 없음": ([8, 8], [4, 3]),
    "D1-4": ([5, 5], [4, 2]),
    "D1-5": ([6, 6], [5, 4]),
    "D1-6": ([2, 2], [2, 1]),
    "D1-7": ([9, 8], [8, 8]),
    "D1-8": ([6, 6], [4, 2]),
    "D4-2": ([16, 16], [9, 4]),
    "D4-3": ([7, 7], [6, 5]),
    "D4-4": ([10, 10], [6, 6]),
    "D5-1": ([1, 1], [1, 1]),
    "D5-1 바탕을 놓음": ([4, 4], [4, 4]),
    "D5-2": ([2, 2], [2, 2]),
    "D5-3": ([1, 1], [1, 1]),
    "D5-4": ([2, 2], [2, 2]),
    "D5-5": ([1, 1], [1, 1]),
    "D5-6": ([3, 3], [3, 3]),
    "D5-6 바탕을 놓음": ([4, 4], [4, 4]),
}


def test_the_small_documents_have_the_counts_the_document_gives(witnesses):
    assert set(witnesses) == set(COUNTS) == set(MORE)
    for name, want in COUNTS.items():
        w = witnesses[name]
        assert tuple(w[k] for k in ("now", "a", "b", "c", "l", "g")) == want, name
        assert (w["cf"], w["flip"]) == MORE[name], name


def test_the_most_specific_owner_gives_the_decomposition_under_reading_a(witnesses):
    # theory.md 2.4절의 문서. 지금은 바탕의 a 가 되거나 정하지 못한다. 읽기 A 에서는 대안 E 가 b 나 c 를 낸다
    e = body(witnesses["D1-1"], "R+E")
    assert (e["owners"], e["frontier"]) == (["R", "E"], ["E"])
    assert (e["now"], e["a"], e["b"]) == ("a, 정하지 못함", "b, c", "a, b, c")
    # 대안이 필수 포트를 더한 문서. 지금은 수가 정한다. 읽기 A 는 수와 무관하게 대안의 분해다
    assert [body(witnesses[n], "R+E")["now"] for n in ("D1-2", "D1-2 수를 바꿈", "D1-2 수 없음")] == \
        ["a", "b", "정하지 못함"]
    assert [body(witnesses[n], "R+E")["a"] for n in ("D1-2", "D1-2 수를 바꿈", "D1-2 수 없음")] == ["b", "b", "b"]


def test_the_readings_set_beside_the_proposal(witnesses):
    # 읽기 L (ROADMAP 에 적혀 있던 권고): 모든 분해가 수로 겨룬다. 2.4절의 문서에서는 a 와 b 가 같은 자리여서 정하지 못한다
    assert body(witnesses["D1-1"], "R+E")["l"] == "정하지 못함"
    assert [body(witnesses[n], "R+E")["l"] for n in ("D1-2", "D1-2 수를 바꿈", "D1-2 수 없음")] == \
        ["a", "b", "정하지 못함"]
    # 읽기 C: 같은 이름이면 더 구체적인 구성원의 것이 덮고, 다른 이름이면 모두 후보다
    same = body(witnesses["D1-6"], "R+E")
    assert (same["a"], same["b"], same["c"]) == ("a", "E.a, R.a", "a")
    assert body(witnesses["D1-2 수 없음"], "R+E")["c"] == "a, b"
    # 위아래로 놓인 구성원이 같은 이름을 쓴 것은 약한 꼴의 W8 이 받는다
    assert len(witnesses["D1-6"]["w8"]) == 1 and witnesses["D1-6"]["w8_unrelated"] == []
    # 바탕의 참인 규칙은 읽기 C 에서 대안의 분해를 밀어낸다 (D1-5 의 v == 2 에서는 바탕의 규칙이 거짓이다)
    assert body(witnesses["D1-5"], "R+E", {"v": 2})["c"] == "a, b, c"


def test_reading_c_with_rules_that_only_filter(witnesses):
    """읽기 CF. 읽기 C 의 후보에서 규칙은 거르기만 한다. 거짓이면 빠지고, 참이어도 다른 분해를 밀어내지 않는다.
    23 문서가 읽기 C 와 함께 보아야 한다고 적은 읽기다."""
    # D1-4: 대안의 b 는 v == 1 일 때만이다. 읽기 C 는 v == 1 에서 참인 규칙의 b 만 남긴다. CF 는 바탕의 a 도 후보로 둔다
    assert [body(witnesses["D1-4"], "R+E", {"v": v})["c"] for v in (1, 2)] == ["b", "a, b"]
    assert [body(witnesses["D1-4"], "R+E", {"v": v})["cf_body"] for v in (1, 2)] == ["a, b", "a"]
    # D1-5: 대안의 참인 규칙 둘이 비긴다. 읽기 C 는 정하지 못하고 CF 는 셋을 모두 후보로 둔다
    tied = body(witnesses["D1-5"], "R+E", {"v": 1})
    assert (tied["c"], tied["cf_body"]) == ("정하지 못함", "a, b, c")
    # 끝 주인의 분해가 모두 거짓인 규칙을 가졌으면 바탕의 분해만 남는다. 바탕이 막은 것이 아니고 대안이 자기 조건으로
    # 물러난 것이다
    assert body(witnesses["D1-5"], "R+E", {"v": 2})["cf_body"] == "a"
    # D1-8: 바탕의 규칙 둘이 변수 값을 빠짐없이 덮고 대안의 b 에는 규칙이 없다. 규칙의 뜻을 그대로 두고 한데 모아
    # 읽는 C 에서는 b 가 어느 값에서도 쓰이지 않는다. CF 에서는 늘 후보다. 읽기 A 에서는 b 하나다
    covered = [body(witnesses["D1-8"], "R+E", {"v": v}) for v in (1, 2)]
    assert [(x["now"], x["a"], x["c"], x["cf_body"]) for x in covered] == \
        [("정하지 못함", "b", "a", "a, b"), ("정하지 못함", "b", "a2", "a2, b")]
    # 무관한 두 끝 주인. 낼 것이 있는 쪽의 분해가 후보다. 수는 쓰이지 않는다
    assert [body(witnesses["D1-7"], "X+A+C", {"v": v})["cf_body"] for v in (1, 2)] == ["da, dc", "dc"]
    # 규칙이 없는 문서에서는 읽기 C 와 같다
    for name in ("D1-1", "D1-2", "D1-3", "D1-6", "D4-2", "D4-3", "D4-4"):
        assert witnesses[name]["cf"] == witnesses[name]["c"], name


def test_today_s_definition_with_only_the_direction_turned(witnesses):
    """결정 1 의 셋째 답. 지금의 정의 3 을 두고 수의 방향만 뒤집는다(큰 수가 앞선다)."""
    # 수가 구조를 정한다는 것은 그대로다. 적힌 수가 같으면 결과가 맞바뀐다
    assert [body(witnesses[n], "R+E")["now"] for n in ("D1-2", "D1-2 수를 바꿈", "D1-2 수 없음")] == \
        ["a", "b", "정하지 못함"]
    assert [body(witnesses[n], "R+E")["flip_body"] for n in ("D1-2", "D1-2 수를 바꿈", "D1-2 수 없음")] == \
        ["b", "a", "정하지 못함"]
    # theory.md 2.4절의 문서. 지금은 바탕의 a 가 되거나 정하지 못한다. 뒤집으면 대안의 c 가 되거나 정하지 못한다
    assert body(witnesses["D1-1"], "R+E")["flip_body"] == "c, 정하지 못함"
    # 문헌 도구의 예제 12 를 적힌 수 그대로 읽으면 그 도구의 글이 적은 결과(eDEC)가 나온다
    lit = census.literature()
    assert body(lit["예제 12 적힌 수"], "a+e")["flip_body"] == "eDEC"
    assert body(lit["예제 12 수를 뒤집음"], "a+e")["flip_body"] == "aDEC"


def test_reading_a_loses_two_things(witnesses):
    # 바탕이 무관한 두 주인 사이를 가르지 못한다
    both = body(witnesses["D1-3"], "X+A+C")
    assert (both["frontier"], both["now"], both["a"]) == (["A", "C"], "ax", "정하지 못함")
    assert body(witnesses["D1-3 바탕의 수 없음"], "X+A+C")["now"] == "정하지 못함"
    # 가려진 바탕이 끝 주인의 참인 규칙 둘 사이를 가르지 못한다
    tied = body(witnesses["D1-5"], "R+E", {"v": 1})
    assert (tied["now"], tied["a"], tied["b"]) == ("a", "정하지 못함", "정하지 못함")
    assert body(witnesses["D1-5"], "R+E", {"v": 2})["a"] == "b, c"


def test_a_rule_keeps_its_meaning_under_reading_a(witnesses):
    # 바탕의 aspect 는 규칙이 없고 대안의 aspect 는 v == 1 이다. 규칙이 거짓인 v == 2 에서도 대안의 분해가 된다
    assert [body(witnesses["D1-4"], "R+E", {"v": v})["a"] for v in (1, 2)] == ["b", "b"]
    assert [body(witnesses["D1-4"], "R+E", {"v": v})["b"] for v in (1, 2)] == ["b", "a, b"]


def test_a_false_rule_that_excludes(witnesses):
    """읽기 G: 읽기 A 에 더해 규칙이 거짓인 분해는 고를 수 없다. 23 문서 5.1절이 권하는 읽기다. 결정 1의 읽기와는 따로 정한다."""
    # 대안의 분해가 v == 1 하나뿐이면 v == 2 에서 대안은 낼 분해가 없다. 가려진 바탕의 a 로 돌아가지 않는다
    assert [body(witnesses["D1-4"], "R+E", {"v": v})["g"] for v in (1, 2)] == ["b", "정하지 못함"]
    # 규칙이 없는 문서에서는 읽기 A 와 같다
    for name in ("D1-1", "D1-2", "D1-3", "D1-6", "D4-2"):
        assert witnesses[name]["g"] == witnesses[name]["a"], name


def test_reading_g_when_one_of_two_unrelated_end_owners_has_nothing_to_give(witnesses):
    """읽기 G 의 견줄 갈래 G2. 낼 분해가 없는 끝 주인을 빼고 남은 끝 주인들끼리 겨룬다. 23 문서 5.1절은 G 를 권하고
    G2 는 견주기만 한다. 둘이 갈리는 것은 무관한 끝 주인이 둘 이상이고 그 가운데 하나만 낼 분해가 없을 때다."""
    w = witnesses["D1-7"]
    assert (w["g"], w["g2_counts"]) == ([8, 6], [8, 7])
    # v == 2 에서 A 의 하나뿐인 분해의 규칙이 거짓이다. 지금과 읽기 A 는 그 분해를 낸다. 읽기 G 는 정하지 못하고
    # G2 는 남은 끝 주인 C 의 분해를 낸다
    both = body(w, "X+A+C", {"v": 2})
    assert (both["frontier"], both["now"], both["a"], both["g"], both["g2"]) == \
        (["A", "C"], "da", "da", "정하지 못함", "dc")
    one = body(w, "X+A+C", {"v": 1})
    assert (one["g"], one["g2"]) == ("da", "da")
    # 끝 주인이 하나뿐이면 G 와 G2 는 같다
    for name in ("D1-4", "D1-5"):
        assert witnesses[name]["g2_counts"] == witnesses[name]["g"], name


def test_the_requirement_on_the_added_port_is_met_only_by_the_derived_decomposition():
    """D1-2 의 근거. 지금의 도구로 본다. 바탕의 분해가 이기면 대안이 더한 필수 포트 ack 가 구동되지 않는다."""
    from ses_core import load_ses_dict, local
    found = {name: [(f.code, f.message) for f in local.check(load_ses_dict(census.WITNESSES[name]))[0]]
             for name in ("D1-2", "D1-2 수를 바꿈")}
    assert [code for code, _ in found["D1-2"]] == ["C4"]
    assert "self.ack" in found["D1-2"][0][1]
    assert found["D1-2 수를 바꿈"] == []


# ---------------------------------------------------------------------------
# 정해야 할 것 4: 자리를 가리킨 분해의 결정
# ---------------------------------------------------------------------------

def test_the_decision_table_of_the_section_2_4_document(witnesses):
    table = {tuple(keep): (now, new, new_a) for keep, now, new, new_a in witnesses["D1-1"]["decision4"]}
    assert table == {
        ("a",): (2, 2, 1), ("b",): (0, 0, 1), ("c",): (0, 0, 1), ("~",): (1, 1, 0),
        ("a", "b"): (1, 2, 2), ("a", "c"): (1, 2, 2), ("a", "~"): (3, 3, 1), ("b", "c"): (0, 0, 2),
        ("b", "~"): (1, 1, 1), ("c", "~"): (1, 1, 1),
        ("a", "b", "c"): (1, 2, 3), ("a", "b", "~"): (3, 3, 2), ("a", "c", "~"): (3, 3, 2), ("b", "c", "~"): (1, 1, 2),
        ("a", "b", "c", "~"): (3, 3, 3),
    }
    # 지금의 읽기에서는 남길 것을 늘리면 변이가 준다. 제안한 읽기에서는 늘거나 그대로다
    assert table[("a",)][0] > table[("a", "b")][0]
    for keep, (_, new, new_a) in table.items():
        for more, (_, new2, new_a2) in table.items():
            if set(keep) < set(more):
                assert new <= new2 and new_a <= new_a2


def test_the_same_definition_in_two_places(witnesses):
    table = {tuple(keep): (now, new, new_a) for keep, now, new, new_a in witnesses["D4-2"]["decision4"]}
    assert table[("a",)] == (6, 6, 3)
    assert table[("a", "b")] == (3, 6, 6)
    assert table[("a", "b", "c")] == (3, 6, 9)


def test_decisions_under_the_proposals(witnesses):
    rows = {name: {str(choices): (now, a_old, a_new) for choices, now, a_old, a_new in witnesses[name]["decisions"]}
            for name in ("D1-1", "D4-2")}
    one = rows["D1-1"]
    # 정의를 가리킨 결정. 가려진 주인에게도 물으면 더 구체적인 주인이 있는 변이가 모두 지워진다 (가운데 칸)
    assert one[str([{"at": "R", "aspect": "a"}])] == ([2, 2], [1, 1], [3, 3])
    assert one[str([{"at": "E", "aspect": "b"}])] == ([1, 1], [2, 2], [2, 2])
    assert one[str([{"at": "E", "aspect": ["b", "c"]}])] == ([1, 1], [3, 3], [3, 3])
    assert one[str([{"path": ["R"], "aspect": ["a", "b"]}])] == ([1, 1], [1, 1], [2, 2])
    two = rows["D4-2"]
    assert two[str([{"at": "R", "aspect": "a"}])] == ([4, 4], [1, 1], [9, 9])
    assert two[str([{"path": ["Top", "r1"], "aspect": ["a", "b"]}])] == ([3, 2], [3, 3], [6, 6])
    # 정의를 가리킨 결정과 자리를 가리킨 결정이 어긋나면 변이가 없다. 덮지 않고 함께 적용된다
    clash = [{"at": "R", "specialization": "s", "alternative": "D"},
             {"path": ["Top", "r1"], "specialization": "s", "alternative": "E"}]
    assert two[str(clash)] == ([0, 0], [0, 0], [0, 0])


def test_markers_split_by_cause(witnesses):
    """펼친 나무는 분해를 내지 않은 구성원에게 "~" 하나를 준다. 제안한 결정 가운데 그 표시로는 배제할 노드의
    집합으로 적히지 않는 것이 있다. 표시를 까닭에 따라 나누면(가려졌다, 밀렸다, 정하지 못했다) 적힌다."""
    place = witnesses["D4-3"]["markers"]
    # 자리 (X)의 분해는 hi 또는 mid. 지금의 정의 3 에서 eq 와 mid 가 비긴 변이 하나를 "~" 로는 가르지 못한다
    assert place["now"] == {"variants": 6, "kept": 3, "one_marker": False, "split_markers": True, "exact": True}
    assert place["a"] == {"variants": 4, "kept": 2, "one_marker": True, "split_markers": True, "exact": True}
    # 정의 Y 의 분해는 ya. 읽기 A 에서 Y 가 Z 에 가려진 변이는 남고 Y 가 C 에 밀린 변이는 빠진다. 둘이 같은 "~" 를 고른다
    assert witnesses["D4-4"]["markers"]["a"] == \
        {"variants": 6, "kept": 5, "one_marker": False, "split_markers": True, "exact": True}


# ---------------------------------------------------------------------------
# 정해야 할 것 5: extends 와 직접 놓인 대안
# ---------------------------------------------------------------------------

def test_a_directly_placed_alternative(witnesses):
    w = witnesses["D5-1"]
    assert w["direct"] == [["Root", "top", "Derived"]] and w["w6"] == []
    assert w["now"] == [1, 1]                          # 지금: Derived 가 적은 것만 가진다
    assert w["fixed"] == [2, 2]                        # 고정된 선택: 바탕의 mode 가 열린다
    assert w["fixed_bodies"] == w["decided_bodies"] == [["Base", "Derived", "M1"], ["Base", "Derived", "M2"]]
    assert witnesses["D5-1 바탕을 놓음"]["kind_other_everywhere"] == [0, 0]


def test_a_derived_definition_as_the_root(witnesses):
    """뿌리가 파생 정의이면 부분으로 적히지 않았어도 그 정의가 그대로 한 구성요소가 된다. 직접 놓인 것과 같은 일이
    일어나는데 direct 는 부분만 보므로 따로 센다."""
    w = witnesses["D5-5"]
    assert w["direct"] == [] and w["root_extends"] is True and w["w6"] == []
    assert w["now"] == [1, 1]                          # 지금: Derived 가 적은 것만 가진다
    assert w["fixed"] == [2, 2]                        # 고정된 선택: 바탕의 mode 가 열린다


def test_property_da_needs_every_part_at_the_place_to_place_the_same_definition(witnesses):
    """성질 (다)의 반례. 고정된 선택은 부분에 붙고 결정은 자리에 붙는다. 뿌리의 두 분해가 같은 이름 x 의 부분에
    하나는 Derived 를, 하나는 Base 를 놓았다. 고정된 선택의 변이는 3개다(a1 에서 1개, a2 에서 2개). 두 부분에 모두
    Base 를 놓고 자리 (Top, x)에 kind=Derived 를 건 변이는 2개다."""
    assert witnesses["D5-6"]["direct"] == [["Top", "a1", "Derived"]]
    assert witnesses["D5-6"]["w6"] == [] and witnesses["D5-6"]["w8"] == []
    assert witnesses["D5-6"]["fixed"] == [3, 3]
    assert witnesses["D5-6 바탕을 놓음"]["now"] == [4, 4]
    assert witnesses["D5-6 바탕을 놓음"]["decided"] == [2, 2]


def test_documents_the_proposed_condition_refuses(witnesses):
    assert witnesses["D5-2"]["w6"] == ["open B", "chain C"]             # 사슬 중간의 정의
    assert witnesses["D5-3"]["w6"] == ["chain B"]                       # 구성원의 순서와 extends 의 순서가 갈린다
    assert body(witnesses["D5-3"], "Base+A+B")["value_clash"] == ["x"]  # 지금의 도구는 값의 충돌로 본다
    assert witnesses["D5-4"]["fixed"] == "순환"                         # 자기 대안을 부분으로 가진 분해


def test_a_fixed_selection_against_a_selection_rule():
    """저장소의 예에서 W9 가 막는 것. 부분 Buffer 를 그 대안 FifoBuffer 로 바꿔 놓는다(파일은 고치지 않는다)."""
    r = census.fixed_against_rule()
    assert r["direct"] == [["ProcessingSystem", "pipelineDec", "FifoBuffer"]] and r["w6"] == []
    assert r["now"] == [15, 15] and r["local"] == {"C1": 3}     # 지금: 바탕의 포트가 없어 결합이 걸린다
    assert r["fixed"] == [8, 8]                                 # policy 가 priority 인 변수 값 7개에서 병합체가 없다
    assert r["w9"] == [["ProcessingSystem", "pipelineDec", "FifoBuffer", 1]]


# ---------------------------------------------------------------------------
# 문헌의 예제와 저장소의 문서
# ---------------------------------------------------------------------------

def test_the_literature_examples_written_again_by_structure():
    lit = census.literature()
    assert [lit[n]["now"] for n in ("예제 7", "예제 10", "예제 12 적힌 수", "예제 12 수를 뒤집음")] == \
        [[4, 4], [6, 4], [2, 2], [2, 2]]
    for n in ("예제 7", "예제 10"):
        assert lit[n]["now"] == lit[n]["a"] == lit[n]["b"] == lit[n]["c"] == lit[n]["l"] == lit[n]["g"]
        assert lit[n]["now"] == lit[n]["cf"] == lit[n]["flip"]
    assert [b["value_clash"] for b in lit["예제 7"]["bodies"]] == [["mb"]] * 4
    written, turned = (body(lit[n], "a+e") for n in ("예제 12 적힌 수", "예제 12 수를 뒤집음"))
    assert (written["now"], written["a"], written["c"], written["l"]) == ("aDEC", "eDEC", "aDEC, eDEC", "aDEC")
    assert (turned["now"], turned["a"], turned["c"], turned["l"]) == ("eDEC", "eDEC", "aDEC, eDEC", "eDEC")


def test_no_document_of_the_repository_changes():
    repo = census.repository()
    docs = repo["documents"]
    assert len(docs) == 9
    for rel, x in docs.items():
        for key in ("w8", "direct", "root_extends", "bodies_two_owners", "a_changed", "b_changed", "c_changed",
                    "l_changed", "g_changed", "cf_changed", "flip_changed",
                    "bodies_false_rule_choosable", "priorities", "abstract",
                    "bodies_with_attribute_clash", "bodies_with_attribute_set_twice", "alternatives_with_ports",
                    "alternatives_redeclaring"):
            assert x[key] == 0, (rel, key)
        assert x["w6"] == [] and x["extends"] == x["alternatives"], rel
    total = {k: sum(x[k] for x in docs.values()) for k in
             ("definitions", "alternatives", "bodies", "rules", "alternatives_with_attributes",
              "alternatives_with_decompositions", "bases_with_decompositions",
              "specializations", "specializations_with_rule", "alternatives_under_rule")}
    assert total == {"definitions": 114, "alternatives": 32, "bodies": 22, "rules": 4,
                     "alternatives_with_attributes": 11, "alternatives_with_decompositions": 1,
                     "bases_with_decompositions": 1,
                     "specializations": 16, "specializations_with_rule": 3, "alternatives_under_rule": 6}
    sets = repo["decision_sets"]
    assert len(sets) == 12
    assert {k: sum(x[k] for x in sets.values()) for k in
            ("choose", "decomposition", "placed", "placed_decomposition", "set", "set_placed")} == \
        {"choose": 8, "decomposition": 0, "placed": 0, "placed_decomposition": 0, "set": 6, "set_placed": 2}


# ---------------------------------------------------------------------------
# 문서의 표
# ---------------------------------------------------------------------------

DOCUMENT = os.path.join(os.path.dirname(__file__), "..", "docs", "ses-platform", "23_object_oriented_ses.md")
COLUMNS = {"지금": "now", "읽기 A": "a", "읽기 C": "c", "읽기 CF": "cf", "읽기 L": "l", "읽기 G": "g",
           "방향만 뒤집음": "flip"}


def tables(section: str) -> list:
    """23 문서의 한 절(## 로 시작하는 제목의 앞머리로 가리킨다)에 있는 표들. 표마다 (머리의 칸들, 줄들)이다."""
    with open(DOCUMENT, encoding="utf-8") as f:
        text = f.read()
    assert text.count("\n## " + section) == 1, section
    start = text.index("\n## " + section)
    end = text.find("\n## ", start + 1)
    out, rows = [], []
    for line in text[start:end if end > 0 else len(text)].splitlines() + [""]:
        if line.startswith("|"):
            rows.append([c.strip() for c in line.strip().strip("|").split("|")])
        elif rows:
            out.append((rows[0], rows[2:]))
            rows = []
    return out


def test_appendix_a_of_the_document_is_what_the_script_computes(witnesses):
    """23 문서의 부록 A 를 읽어 칸마다 스크립트의 계산과 견준다. 문서에 옮겨 적다가 틀리면 여기서 잡힌다."""
    (head, rows), (lit_head, lit_rows) = tables("부록 A.")
    assert head == ["문서", "무엇을 보이는가"] + list(COLUMNS)
    assert sorted(r[0] for r in rows) == sorted(witnesses)
    for r in rows:
        for title, cell in zip(head[2:], r[2:]):
            assert [int(x) for x in cell.split(", ")] == witnesses[r[0]][COLUMNS[title]], (r[0], title)
    lit = census.literature()
    assert lit_head == ["문서"] + list(COLUMNS)
    of_body = {"now": "now", "a": "a", "c": "c", "cf": "cf_body", "l": "l", "g": "g", "flip": "flip_body"}
    twelve = [n for n in lit if n.startswith("예제 12")]
    assert sorted(r[0] for r in lit_rows) == sorted(list(lit) + [n + ", {a, e}의 분해" for n in twelve])
    for r in lit_rows:
        name, _, what = r[0].partition(", ")
        for title, cell in zip(lit_head[1:], r[1:]):
            key = COLUMNS[title]
            if what:
                assert cell == body(lit[name], "a+e")[of_body[key]], (r[0], title)
            else:
                assert [int(x) for x in cell.split(", ")] == lit[name][key], (r[0], title)


# ---------------------------------------------------------------------------
# 작은 문서 전체
# ---------------------------------------------------------------------------

SAMPLE = {
    "documents": 3209, "bodies": 11518, "bodies_two_owners": 7554, "bodies_chained": 7413,
    "bodies_frontier_two": 729, "a_frontier_two_decided": 296, "a_frontier_two_amb": 433, "a_amb_removed": 2849,
    "a_dec_changed": 1672, "a_amb_added": 94, "a_amb_added_unrelated": 49, "a_amb_added_one_owner": 45,
    "a_stuck_only_now": 1931, "b_amb_removed": 2762, "b_dec_changed": 3076, "b_amb_added": 90,
    "c_amb_removed": 2762, "c_dec_changed": 3076, "c_amb_added": 90, "c_differs_from_b": 48, "l_amb_removed": 995,
    "l_dec_changed": 1030, "l_amb_added": 531, "now_base_only": 2058, "c_base_only": 1490, "l_base_only": 1747,
    "docs_a_changed": 1896, "docs_b_changed": 2724, "docs_c_changed": 2724, "docs_l_changed": 1247,
    "docs_counts_a_differ": 1706, "docs_ill_now": 1996, "docs_ill_a": 955, "docs_ill_b": 996, "docs_ill_c": 996,
    "docs_ill_l": 2007, "variants_now": 22464, "wf_now": 16800, "variants_a": 22589, "wf_a": 20482,
    "variants_b": 46707, "wf_b": 44902, "variants_c": 46632, "wf_c": 44827, "variants_l": 20688, "wf_l": 15487,
    "docs_w6": 17, "docs_w8": 321, "docs_w8_unrelated": 321, "docs_direct": 5, "docs_fixed_cyclic": 5,
    "d4_decisions": 82615, "d4_same": 63460, "d4_more": 16559, "d4_fewer": 2591, "d4_incomparable": 5,
    "d4_pairs": 196609, "d4_now_shrinks": 21091, "docs_d4_now_shrinks": 2447, "docs_d4_differs": 2470,
    "da_checked": 4433, "da_w8_violated_checked": 125, "da_w8_violated_fails": 94, "da_cyclic": 26,
    "bodies_false_rule_choosable": 3040, "bodies_only_false_rules": 2182,
    "bodies_false_rule_choosable_end_owner": 2090, "bodies_false_rule_in_dec_now": 1735,
    "bodies_false_rule_in_dec_a": 2019,
    "g_amb_removed": 24, "g_dec_changed": 775, "g_amb_added": 1267, "docs_g_changed": 1257, "docs_ill_g": 1439,
    "g2_amb_removed": 80, "g2_dec_changed": 758, "g2_amb_added": 1224, "g_differs_from_g2": 99,
    "variants_g": 21136, "wf_g": 17787, "da_rule_contradicts": 550,
    "cf_amb_removed": 3291, "cf_dec_changed": 4263, "cf_amb_added": 585, "cf_differs_from_c": 5519,
    "cf_base_only": 522, "docs_cf_changed": 2843, "docs_ill_cf": 1003, "variants_cf": 48950, "wf_cf": 47174,
    "flip_amb_removed": 351, "flip_dec_changed": 2119, "flip_amb_added": 138, "flip_base_only": 2698,
    "docs_flip_changed": 1275, "docs_ill_flip": 1898, "docs_counts_flip_differ": 873, "variants_flip": 27488,
    "wf_flip": 22451, "a_flip_differs_from_a": 314, "c_flip_differs_from_c": 425,
}
FULL = {
    "documents": 73693, "bodies": 265089, "bodies_two_owners": 174123, "bodies_chained": 170846,
    "bodies_frontier_two": 16678, "a_frontier_two_decided": 6832, "a_frontier_two_amb": 9846,
    "a_amb_removed": 65952, "a_dec_changed": 38732, "a_amb_added": 2215, "a_amb_added_unrelated": 1095,
    "a_amb_added_one_owner": 1120, "a_stuck_only_now": 44731, "b_amb_removed": 63623, "b_dec_changed": 70731,
    "b_amb_added": 2184, "c_amb_removed": 63623, "c_dec_changed": 70731, "c_amb_added": 2184,
    "c_differs_from_b": 1142, "l_amb_removed": 23057, "l_dec_changed": 23675, "l_amb_added": 12023,
    "now_base_only": 47711, "c_base_only": 34152, "l_base_only": 40610, "docs_a_changed": 43689,
    "docs_b_changed": 62583, "docs_c_changed": 62583, "docs_l_changed": 28484, "docs_counts_a_differ": 39210,
    "docs_ill_now": 45819, "docs_ill_a": 21927, "docs_ill_b": 22972, "docs_ill_c": 22972, "docs_ill_l": 45706,
    "variants_now": 526045, "wf_now": 396260, "variants_a": 527881, "wf_a": 480717, "variants_b": 1076827,
    "wf_b": 1034622, "variants_c": 1075186, "wf_c": 1032981, "variants_l": 485265, "wf_l": 366534, "docs_w6": 378,
    "docs_w8": 7337, "docs_w8_unrelated": 7337, "docs_direct": 126, "docs_fixed_cyclic": 126,
    "d4_decisions": 1900049, "d4_same": 1459346, "d4_more": 381141, "d4_fewer": 59362, "d4_incomparable": 200,
    "d4_pairs": 4524508, "d4_now_shrinks": 484356, "docs_d4_now_shrinks": 56200, "docs_d4_differs": 56660,
    "da_checked": 101533, "da_w8_violated_checked": 2828, "da_w8_violated_fails": 2175, "da_cyclic": 606,
    "bodies_false_rule_choosable": 69955, "bodies_only_false_rules": 50564,
    "bodies_false_rule_choosable_end_owner": 47932, "bodies_false_rule_in_dec_now": 39490,
    "bodies_false_rule_in_dec_a": 46336,
    "g_amb_removed": 504, "g_dec_changed": 17625, "g_amb_added": 29166, "docs_g_changed": 28904, "docs_ill_g": 32969,
    "g2_amb_removed": 1890, "g2_dec_changed": 17149, "g2_amb_added": 28284, "g_differs_from_g2": 2268,
    "variants_g": 494863, "wf_g": 419111, "da_rule_contradicts": 12787,
    "cf_amb_removed": 76271, "cf_dec_changed": 97653, "cf_amb_added": 13317, "cf_differs_from_c": 126987,
    "cf_base_only": 12224, "docs_cf_changed": 65446, "docs_ill_cf": 22766, "variants_cf": 1128122, "wf_cf": 1087427,
    "flip_amb_removed": 8030, "flip_dec_changed": 48615, "flip_amb_added": 3052, "flip_base_only": 62466,
    "docs_flip_changed": 28904, "docs_ill_flip": 43612, "docs_counts_flip_differ": 19624, "variants_flip": 641497,
    "wf_flip": 525316, "a_flip_differs_from_a": 7163, "c_flip_differs_from_c": 9558,
}
# 문서가 성질로 적은 것. 반례가 하나라도 있으면 0 이 아니다
HOLDS = ("property_ga_counterexamples", "property_ga_iff_fails", "na_mismatches_w6_holds", "da_fails",
         "d4_new_shrinks", "b_amb_without_true_rule", "docs_b_fewer_wf_than_a_no_rules", "load_errors",
         "d4_places_skipped", "da_refused_by_loader",
         # 위아래로 놓인 구성원만 같은 이름의 분해를 가진 문서는 작은 문서 전체에 없다. 그 경우는 D1-6 하나로만 보았다
         "da_w8_stacked_checked",
         # 뿌리가 파생 정의인 문서도 작은 문서 전체에 없다. 그 경우는 D5-5 하나로만 보았다
         "docs_root_extends",
         # 읽기 CF 에서 끝 주인의 분해가 후보에서 빠지는 것은 자기 규칙이 거짓일 때뿐이다 (읽기의 정의에서 바로 나온다)
         "cf_end_owner_not_candidate")


@pytest.fixture(scope="module")
def bounded():
    return census.bounded(jobs=(os.cpu_count() or 1) if ALL else 1, step=1 if ALL else 23)


def test_the_counts_over_the_small_documents(bounded):
    want = FULL if ALL else SAMPLE
    assert {k: bounded["total"].get(k, 0) for k in want} == want


def test_the_four_properties_have_no_counterexample(bounded):
    """(가) 주인들이 위아래로 놓이지 않으면 읽기 A 는 지금과 같다. (나) W6' 아래에서 구성원의 순서는 extends 의
    순서다. (다) 직접 놓인 대안은 바탕을 놓고 그 선택을 결정한 것과 같다. 작은 문서 전체가 본 것은 그 자리에 닿는
    부분이 하나뿐이고 그 부분이 닿는 자리도 하나뿐인 쌍이다. 닿는 부분이 둘이고 놓은 정의가 다르면 깨진다(D5-6).
    한 부분이 여러 자리에 닿는데 결정을 한 자리에만 걸어도 깨진다(23 문서 4.1절. 이 시험은 그 꼴을 만들지 않는다). (라) 제안한 결정 4 의 읽기에서
    남길 것을 늘리면 변이가 줄지 않는다."""
    assert {k: bounded["total"].get(k, 0) for k in HOLDS} == dict.fromkeys(HOLDS, 0)
    assert bounded["total"]["da_checked"] > 0 and bounded["total"]["d4_pairs"] > 0


def test_what_the_proposed_conditions_refuse(bounded):
    fam = bounded["families"]
    # W6' 은 한 정의가 두 주인의 대안인 묶음 F11 을 모두 거부하고 다른 묶음에서는 아무것도 거부하지 않는다
    assert {f for f, st in fam.items() if st.get("docs_w6")} == {"F11"}
    assert fam["F11"]["docs_w6"] == fam["F11"]["documents"]
    assert fam["F11"]["na_mismatches_w6_violated"] > 0
    # W8 은 같은 이름의 specialization 이나 분해가 한 병합체에 든 문서를 거부한다. 묶음 F4, F7, F8 에만 있다
    assert {f for f, st in fam.items() if st.get("docs_w8")} == {"F4", "F7", "F8"}
    # 성질 (다)가 깨지는 것은 W8 을 어긴 문서뿐이다
    assert bounded["total"]["da_w8_violated_fails"] > 0
    # 고정된 선택의 읽기에서 자기 대안을 부분으로 가진 분해는 순환이다. 그런 문서는 묶음 F9 에만 있다
    assert {f for f, st in fam.items() if st.get("docs_direct")} == {"F9"}
    assert fam["F9"]["docs_fixed_cyclic"] == fam["F9"]["docs_direct"]


# ---------------------------------------------------------------------------
# 표시 노드 (23 문서의 4.3절과 5.1절)
# ---------------------------------------------------------------------------

MARKERS_SAMPLE = {
    "mk_documents": 3209, "mk_now_variants": 22464, "mk_a_variants": 22589, "mk_g_variants": 21136,
    "mk_g_outside_tree": 37, "mk_g_docs_outside_tree": 27,
    "mk_now_place": 40535, "mk_now_place_tilde": 40535, "mk_now_place_one_marker_fails": 2399,
    "mk_a_place": 40535, "mk_a_place_tilde": 40535, "mk_a_place_one_marker_fails": 1005,
    "mk_now_def": 13207, "mk_now_def_tilde": 13207,
    "mk_a_def": 13194, "mk_a_def_tilde": 13194, "mk_a_def_one_marker_fails": 177,
}
MARKERS_FULL = {
    "mk_documents": 73693, "mk_now_variants": 526045, "mk_a_variants": 527881, "mk_g_variants": 494863,
    "mk_g_outside_tree": 832, "mk_g_docs_outside_tree": 683,
    "mk_now_place": 931889, "mk_now_place_tilde": 931889, "mk_now_place_one_marker_fails": 56903,
    "mk_a_place": 932074, "mk_a_place_tilde": 932074, "mk_a_place_one_marker_fails": 23941,
    "mk_now_def": 302733, "mk_now_def_tilde": 302733,
    "mk_a_def": 302461, "mk_a_def_tilde": 302461, "mk_a_def_one_marker_fails": 4343,
}


@pytest.fixture(scope="module")
def markers():
    return census.markers(jobs=(os.cpu_count() or 1) if ALL else 1, step=1 if ALL else 23)


def test_the_marker_counts_over_the_small_documents(markers):
    """세는 것은 모두 MARKERS 에 적은 것이고 나머지는 0 이다.

    0 이어야 하는 것이 문서의 말이다. 지금의 뜻과 읽기 A 의 변이는 지금의 펼친 나무 밖의 노드를 고르지 않는다.
    나눈 표시에서는 모든 결정이 배제할 노드의 집합으로 적히고(_split_fails), 23 문서가 적은 노드 집합이 바로 그것이다
    (_not_exact). 지금의 표시에서 적히지 않는 것은 "분해를 내지 않는다"를 남기지 않은 결정뿐이고, 지금의 조항으로
    읽은 정의의 결정은 지금의 표시에서도 모두 적힌다(정리 9)."""
    want = MARKERS_FULL if ALL else MARKERS_SAMPLE
    assert {k: v for k, v in markers["total"].items() if v} == want


# 23 문서의 본문이 적은 전체 실행의 수. 문장의 {열쇠} 자리에 FULL 과 MARKERS_FULL 의 수를 넣은 것이 문서에 있어야 한다.
# 그 두 표는 SES_BOUNDED=all 일 때 스크립트의 계산과 견준다. 그러므로 본문의 수, 시험에 적은 수, 계산이 한 줄로 이어진다.
# 요약(0.1절), 11절, 12절처럼 같은 수를 되풀이해 적은 곳은 읽지 않는다
BODY_SENTENCES = (
    "분해 주인이 있는 것은 {bodies}개다. 주인이 둘 이상인 것이 {bodies_two_owners}개, 주인이 위아래로 놓인 것이 "
    "{bodies_chained}개, 끝 주인이 둘 이상인 것이 {bodies_frontier_two}개다.",
    "바탕의 수가 가르던 것이 {a_amb_added_unrelated}개(D1-3의 꼴), 가려진 바탕이 끝 주인의 참인 규칙 둘 사이를 가르던 것이 "
    "{a_amb_added_one_owner}개(D1-5의 꼴)다.",
    "끝 주인이 둘 이상인 {bodies_frontier_two}개 가운데 읽기 A에서 정하지 못하는 조합이 없는 것이 {a_frontier_two_decided}개, "
    "있는 것이 {a_frontier_two_amb}개다.",
    "작은 문서 전체에서 변이가 {variants_now}개에서 {variants_cf}개가 된다.",
    "작은 문서 전체에서는 {docs_w6}개이고 모두 묶음 F11(함께 쓰임)이다.",
    "작은 문서에서 만든 {da_checked}쌍에서 어긋난 것은 0이다.",
    "W8을 어긴 문서에서 만든 {da_w8_violated_checked}쌍 가운데는 {da_w8_violated_fails}쌍이 어긋난다.",
    "가운데 {da_rule_contradicts}쌍에 그런 변수 값이 있다.",
    "파생 정의를 직접 놓은 문서 {docs_direct}개(모두 묶음 F9)",
    "W에 선택지 하나를 더한 {d4_pairs}쌍 가운데 지금의 읽기는 {d4_now_shrinks}쌍(문서 {docs_d4_now_shrinks}개)에서 변이를 잃고, "
    "제안한 읽기는 0쌍에서 잃는다.",
    "결정 {d4_decisions}개 가운데 두 읽기가 같은 것이 {d4_same}개, 제안이 더 남기는 것이 {d4_more}개, 덜 남기는 것이 "
    "{d4_fewer}개, 서로 견줄 수 없는 것이 {d4_incomparable}개다.",
    "작은 문서 전체에서는 {docs_w8}개다(묶음 F4에",
    "그런 결정이 지금의 뜻에서 {mk_now_place}개 가운데 {mk_now_place_one_marker_fails}개, 읽기 A에서 {mk_a_place}개 가운데 "
    "{mk_a_place_one_marker_fails}개다.",
    "지금의 조항은 모두 적힌다({mk_now_def}개 가운데 0개. 정리 9 그대로다). 읽기 A의 조항(끝 주인에게만 묻는다)은 "
    "{mk_a_def}개 가운데 {mk_a_def_one_marker_fails}개가 적히지 않는다.",
    "자리를 가리킨 것 {split_place}개(지금의 뜻과 읽기 A를 합친 수)와 정의를 가리킨 것 {split_def}개",
    "병합체 {bodies}개 가운데 {bodies_false_rule_choosable}개에, 참인 규칙이 하나도 없으면서",
    "{bodies_false_rule_choosable_end_owner}개에서는 그런 주인이 끝 주인이고, {bodies_only_false_rules}개에서는",
    "지금의 뜻에서 {bodies_false_rule_in_dec_now}개, 읽기 A에서 {bodies_false_rule_in_dec_a}개다.",
    "읽기 A에서 읽기 G로 바꾸면 {g_amb_added}개 병합체가 정해짐에서 정하지 못함으로 가고, {g_dec_changed}개에서 고를 수 있는 "
    "분해가 줄고, {g_amb_removed}개가 정하지 못함에서 정해짐으로 간다. 부적격인 변이가 있는 문서는 {docs_ill_a}개에서 "
    "{docs_ill_g}개로 는다.",
    "읽기 G의 변이 {mk_g_variants}개 가운데 {mk_g_outside_tree}개(문서 {mk_g_docs_outside_tree}개)는",
    "{g_amb_added}개에서 {g2_amb_added}개로 줄 뿐이고, 읽기 G와 결과가 다른 병합체는 {g_differs_from_g2}개다.",
    "결과가 달라지는 병합체는 {bodies}개 가운데 {a_flip_differs_from_a}개다.",
    "끝 주인이 둘 이상인 병합체는 {bodies_frontier_two}개이고 그 가운데 {a_frontier_two_amb}개에 정하지 못하는 조합이 있다.",
)
# 4.2절의 표 "작은 문서 전체에서의 결과"의 줄. 줄마다 (지금의 수의 열쇠 또는 None, 읽기마다의 열쇠의 틀)
BODY_TABLE = ((None, "{}_amb_removed"), (None, "{}_amb_added"), (None, "{}_dec_changed"), (None, "{}_same"),
              (None, "docs_{}_changed"), ("docs_ill_now", "docs_ill_{}"), ("variants_now", "variants_{}"),
              ("wf_now", "wf_{}"), ("now_base_only", "{}_base_only"))


def test_the_numbers_in_the_body_of_the_document_are_those_of_the_full_run():
    """23 문서의 본문을 읽는다. 옮겨 적다가 틀린 수는 여기서 잡힌다."""
    n = dict(FULL, **MARKERS_FULL)
    n["split_place"] = 2 * (n["mk_now_place"] + n["mk_a_place"])
    n["split_def"] = 2 * (n["mk_now_def"] + n["mk_a_def"])
    n["a_base_only"] = 0                                    # 읽기 A 에서는 정의에 의해 0 이다
    for r in ("a", "c", "cf", "l", "flip"):
        n[r + "_same"] = n["bodies"] - n[r + "_amb_removed"] - n[r + "_amb_added"] - n[r + "_dec_changed"]
    with open(DOCUMENT, encoding="utf-8") as f:
        text = f.read()
    written = {k: format(v, ",") for k, v in n.items()}
    for sentence in BODY_SENTENCES:
        assert sentence.format(**written) in text, sentence
    table, = [t for t in tables("4. 세 결정") if t[0][0] == "지금에 견준 것"]
    head, rows = table
    assert head[1:] == ["읽기 A", "읽기 C", "읽기 CF", "읽기 L", "방향만 뒤집음"] and len(rows) == len(BODY_TABLE)
    for row, (now, key) in zip(rows, BODY_TABLE):
        assert now is None or "지금 " + written[now] + ")" in row[0], row[0]
        assert row[1:] == [written[key.format(COLUMNS[title])] for title in head[1:]], row[0]


def test_reading_g_picks_a_marker_node_that_today_s_tree_does_not_have(markers):
    """읽기 G 에서는 주인이 하나뿐인 병합체도 참인 규칙이 없으면 정하지 못한다. 정의 9 는 그런 주인에게 표시 노드를
    두지 않는다. 그래서 읽기 G 의 변이 가운데 지금의 펼친 나무에 없는 "~" 를 고르는 것이 있다."""
    d = {"ses": "1.0", "name": "R", "version": "0.1.0", "variables": {"v": {"type": "int", "range": [1, 2]}},
         "entities": {"R": {"root": True, "aspects": {"a": {"parts": ["P"], "rule": {"var": "v", "eq": 1}}}},
                      "P": {}}}
    st = census.marker_census(d)
    assert (st["mk_now_variants"], st["mk_now_outside_tree"]) == (2, 0)
    assert (st["mk_a_variants"], st["mk_a_outside_tree"]) == (2, 0)
    assert (st["mk_g_variants"], st["mk_g_outside_tree"]) == (2, 1)
    total = markers["total"]
    # 나무 밖의 노드는 모두 "~" 이고, 그런 변이마다 주인이 하나뿐인데 정하지 못한 구성요소가 있다
    assert total["mk_g_outside_tree"] > 0
    assert total.get("mk_g_outside_other_than_marker", 0) == 0
    assert total.get("mk_g_outside_no_single_owner_stuck", 0) == 0


def test_reading_a_is_today_where_owners_do_not_stack():
    """성질 (가)를 한 문서에서. 무관한 두 주인만 있는 병합체에서는 끝 주인이 주인 전부다."""
    from ses_core import folded, load_ses_dict
    doc = load_ses_dict(census.WITNESSES["D1-3 바탕의 수 없음"])
    S = folded.Semantics(doc)
    for mu in S.members("X", {}):
        if not census.chained(doc, mu):
            assert census.frontier(doc, mu) == S.owners(mu)
    doc = load_ses_dict(census._unrelated(None))
    assert census.frontier(doc, folded.Semantics(doc).members("X", {})[0]) == ["A", "C"]


def test_the_census_does_not_change_the_tool():
    """세는 스크립트는 ses_core 를 고치지 않는다. 지금의 뜻은 그대로다."""
    from ses_core import folded, load_ses_dict
    doc = load_ses_dict(census.WITNESSES["D1-1"])
    vs = list(folded.Semantics(doc).variants())
    assert len(vs) == 3 and folded.above(1, 2) and not folded.above(2, 1)
