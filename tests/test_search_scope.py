"""Tests for the SearchScope enum."""

import pytest
from oeapp.ui.search_scope import SearchScope


def test_labels_match_the_historical_strings():
    assert [s.label for s in SearchScope] == ["OE Text", "ModE text", "Notes", "All"]


def test_from_label_round_trips_and_rejects_unknown():
    assert all(SearchScope.from_label(s.label) is s for s in SearchScope)
    with pytest.raises(ValueError):
        SearchScope.from_label("oe text")


def test_includes_flags_match_old_membership_checks():
    assert [s for s in SearchScope if s.includes_old_english] == [
        SearchScope.OE_TEXT,
        SearchScope.NOTES,
        SearchScope.ALL,
    ]
    assert [s for s in SearchScope if s.includes_modern_english] == [
        SearchScope.MODERN_ENGLISH_TEXT,
        SearchScope.ALL,
    ]
