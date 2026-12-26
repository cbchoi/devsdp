"""작은 문서의 전수 검사 (docs/ses-platform/theory.md 의 9절).

bounded_docs.py 가 열두 묶음의 작은 문서를 빠짐없이 낸다(서로 다른 문서 44,241개). 문서마다 bounded_check.py 의 검사를 한다.
정리 1 (c), 정리 2, 정리 3, 정리 5, 따름정리 5.1, 정리 6, 정의 9 와 10 의 글과 펼침의 구현, 고전 절차와의 대조다.
판 0.6의 조건(W6', 5-R, W8, redefines 의 가리킴)이 거부하는 문서 10,335개는 묶음에 남겨 두고 거부의 수를 본다.

전부 돌리면 코어 하나에서 15분쯤 걸린다. 그래서 여기서는 묶음마다 13번째 문서만 본다(3,409개).
전부는 다음 가운데 하나로 돌린다.
  python tools/bounded.py                 모든 코어를 써서 전부. 요약을 적는다
  SES_BOUNDED=all python -m pytest tests/test_bounded.py
무작위 시험(test_folded.py)과 달리 표본이 아니다. 한도 안의 문서는 빠짐없이 본다.
"""

import collections
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(__file__))

import bounded_check  # noqa: E402
import bounded_docs  # noqa: E402
from bounded_docs import REJECTED, SIZES  # noqa: E402

STEP = 1 if os.environ.get("SES_BOUNDED") == "all" else 13
STATS: collections.Counter = collections.Counter()


@pytest.mark.parametrize("family", list(bounded_docs.FAMILIES))
def test_every_document_of_the_family_passes(family):
    failures, n, rejected = [], 0, 0
    for i, d in enumerate(bounded_docs.FAMILIES[family]()):
        n += 1
        if i % STEP:
            continue
        stats, fails = bounded_check.check_document(d)
        STATS.update(stats)
        rejected += stats["rejected_by_rule"]
        failures += [(family, i, check, msg) for check, msg in fails]
    assert n == SIZES[family]                                # 열거기가 적힌 수만큼 낸다
    assert not failures, failures[:5]
    if STEP == 1:
        assert rejected == REJECTED.get(family, 0)


def test_the_enumeration_is_deterministic():
    """같은 (묶음, 번호)는 같은 문서다. 문서를 번호로 가리킬 수 있어야 실패를 다시 볼 수 있다."""
    for family in ("F6", "F9", "F11"):
        first = list(bounded_docs.FAMILIES[family]())
        assert first == list(bounded_docs.FAMILIES[family]())
        assert bounded_docs.document(family, 7) == first[7]
    assert sum(SIZES.values()) == 44241 and sum(REJECTED.values()) == 10335


def test_no_document_occurs_twice():
    """서로 다른 문서의 수를 적으려면 같은 글의 문서가 두 번 나오지 않아야 한다. 묶음 사이에서도 그렇다."""
    texts = [bounded_docs.text_of(d) for _, _, d in bounded_docs.documents()]
    assert len(texts) == len(set(texts)) == sum(SIZES.values())
    assert sum(1 for gen in bounded_docs.RAW.values() for _ in gen()) == 78813


def test_a_failure_is_reported():
    """검사가 실제로 견준다는 것. 정의 3 의 가림을 끄면(redefines 를 보지 않으면) 실패가 나온다."""
    from ses_core import folded as F
    d = bounded_docs.document("F12", 200)
    real = F.hides
    try:
        F.hides = lambda red, name: False
        broken = sum(bool(bounded_check.check_document(x)[1])
                     for i, x in enumerate(bounded_docs.FAMILIES["F12"]()) if i % 100 == 0)
    finally:
        F.hides = real
    assert not bounded_check.check_document(d)[1]
    assert broken >= 5


def test_the_documents_are_not_vacuous():
    """본 문서들이 검사할 거리를 가지고 있다. 앞의 시험들이 모은 수를 본다."""
    if not STATS["documents"]:
        pytest.skip("앞의 시험이 돌지 않았다")
    floor = 1 if STEP == 13 else 12
    assert STATS["documents"] >= 2300 * floor
    assert STATS["rejected_by_loader"] == 0 and STATS["unfold_raised"] == 0
    assert STATS["variants"] >= 22000 * floor and STATS["ill_variants"] >= 1300 * floor
    assert STATS["stuck_components"] >= 500 * floor and STATS["gone_components"] >= 7000 * floor
    assert STATS["docs_with_redefines"] >= 1700 * floor and STATS["clusters_hidden"] >= 3500 * floor
    assert STATS["docs_with_selected"] >= 1000 * floor and STATS["docs_with_path_selected"] >= 500 * floor
    assert STATS["docs_with_dead"] >= 1300 * floor and STATS["dead_options"] >= 2200 * floor
    assert STATS["dead_alone"] >= 800 * floor and STATS["dead_reasons"] >= 950 * floor
    assert STEP == 13 or STATS["dead_two_reasons"] >= 40         # 까닭이 둘인 것은 드물어 표본에는 없다. 무작위 문서의 시험이 따로 본다
    assert STATS["classic_models"] >= 16000 * floor
    assert STATS["clusters"] >= 14000 * floor
    assert STATS["variants"] == STATS["unfolded_variants"] == STATS["literal_tree_variants"]
