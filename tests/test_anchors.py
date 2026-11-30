from collections import Counter

from otobacklink.anchors import (
    ANCHOR_CYCLE,
    GENERIC_ANCHORS,
    PARTIAL_TEMPLATES,
    AnchorCycle,
    AnchorKind,
    kind_at,
    render_anchor,
)
from otobacklink.models import Keyword

KEYWORD = Keyword("kursus bahasa inggris online", "https://situskamu.test/kursus")
BRAND = "SitusKamu"


def classify(anchor: str) -> AnchorKind:
    if anchor == BRAND:
        return AnchorKind.BRAND
    if anchor == KEYWORD.domain:
        return AnchorKind.BARE_URL
    if anchor in GENERIC_ANCHORS:
        return AnchorKind.GENERIC
    if anchor == KEYWORD.text:
        return AnchorKind.EXACT
    assert any(anchor == t.format(keyword=KEYWORD.text) for t in PARTIAL_TEMPLATES)
    return AnchorKind.PARTIAL


def test_cycle_has_twenty_steps_with_expected_composition():
    assert len(ANCHOR_CYCLE) == 20
    counts = Counter(kind_at(step) for step in range(20))
    assert counts[AnchorKind.BRAND] == 10
    assert counts[AnchorKind.BARE_URL] == 4
    assert counts[AnchorKind.GENERIC] == 3
    assert counts[AnchorKind.PARTIAL] == 2
    assert counts[AnchorKind.EXACT] == 1


def test_one_cycle_produces_expected_anchors():
    cycle = AnchorCycle()
    anchors = [cycle.next(KEYWORD, BRAND) for _ in range(20)]
    counts = Counter(classify(anchor) for anchor in anchors)
    assert counts[AnchorKind.BRAND] == 10
    assert counts[AnchorKind.BARE_URL] == 4
    assert counts[AnchorKind.GENERIC] == 3
    assert counts[AnchorKind.PARTIAL] == 2
    assert counts[AnchorKind.EXACT] == 1
    assert anchors[0] == BRAND
    assert anchors[1] == "baca di sini"
    assert anchors[2] == "situskamu.test"
    assert anchors[4] == "panduan kursus bahasa inggris online"
    assert anchors[10] == "kursus bahasa inggris online"


def test_hundred_calls_match_distribution_within_two_percent():
    cycle = AnchorCycle()
    anchors = [cycle.next(KEYWORD, BRAND) for _ in range(100)]
    counts = Counter(classify(anchor) for anchor in anchors)
    expected = {
        AnchorKind.BRAND: 50,
        AnchorKind.BARE_URL: 20,
        AnchorKind.GENERIC: 15,
        AnchorKind.PARTIAL: 10,
        AnchorKind.EXACT: 5,
    }
    for kind, target in expected.items():
        assert abs(counts[kind] - target) <= 2, (kind, counts[kind], target)
    assert sum(counts.values()) == 100


def test_generic_and_partial_lists_rotate():
    cycle = AnchorCycle()
    anchors = [cycle.next(KEYWORD, BRAND) for _ in range(20)]
    generics = [a for a in anchors if a in GENERIC_ANCHORS]
    partials = [a for a in anchors if a.startswith(("panduan ", "info "))]
    assert generics == list(GENERIC_ANCHORS)
    assert partials == [
        PARTIAL_TEMPLATES[0].format(keyword=KEYWORD.text),
        PARTIAL_TEMPLATES[1].format(keyword=KEYWORD.text),
    ]


def test_render_anchor_for_each_kind():
    assert render_anchor(AnchorKind.BRAND, KEYWORD, BRAND) == BRAND
    assert render_anchor(AnchorKind.BARE_URL, KEYWORD, BRAND) == "situskamu.test"
    assert render_anchor(AnchorKind.GENERIC, KEYWORD, BRAND) in GENERIC_ANCHORS
    assert render_anchor(AnchorKind.PARTIAL, KEYWORD, BRAND) == (
        "panduan kursus bahasa inggris online"
    )
    assert render_anchor(AnchorKind.EXACT, KEYWORD, BRAND) == KEYWORD.text


def test_brand_falls_back_to_domain_when_empty():
    cycle = AnchorCycle()
    assert cycle.next(KEYWORD, "") == "situskamu.test"
