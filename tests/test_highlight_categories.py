import pytest
from oeapp.ui.highlight_categories import HighlightCategories, HighlightMode
from oeapp.ui.mixins import AnnotationLookupsMixin as Maps
from oeapp.ui.theming import theme


def codes(mode):
    return set().union(*(c.codes for c in HighlightCategories.categories(mode)))


def test_none_mode_has_no_categories():
    assert HighlightCategories.categories(HighlightMode.NONE) == ()


@pytest.mark.parametrize(
    ("mode", "expected"),
    [
        (HighlightMode.POS, {k for k in Maps.PART_OF_SPEECH_MAP if k}),
        (HighlightMode.CASE, {k for k in Maps.CASE_MAP if k}),
        (
            HighlightMode.NUMBER,
            {k for k in (*Maps.NUMBER_MAP, *Maps.PRONOUN_NUMBER_MAP) if k},
        ),
    ],
)
def test_catalog_covers_exactly_the_codes_the_commands_read(mode, expected):
    assert codes(mode) == expected


def test_category_counts_match_the_brief():
    assert [
        len(HighlightCategories.categories(m))
        for m in (HighlightMode.POS, HighlightMode.CASE, HighlightMode.NUMBER)
    ] == [10, 5, 3]


def test_mode_labels():
    assert [m.label for m in HighlightMode] == [
        "None",
        "Part of speech",
        "Case",
        "Number",
    ]


def test_plural_is_one_category_for_p_and_pl():
    key = HighlightCategories.key_for_code
    assert key(HighlightMode.NUMBER, "p") == key(HighlightMode.NUMBER, "pl") == "plural"
    assert key(HighlightMode.NUMBER, "x") is None
    assert key(HighlightMode.NUMBER, None) is None


@pytest.mark.parametrize(
    "mode", [HighlightMode.POS, HighlightMode.CASE, HighlightMode.NUMBER]
)
def test_every_code_of_every_category_has_a_palette_colour(mode):
    palette = theme().current()
    for category in HighlightCategories.categories(mode):
        for code in category.codes:
            assert palette.category_color(mode.value, code).isValid()


def test_find_maps_a_stored_code_to_its_category():
    assert HighlightCategories.find("case", "d").name == "Dative"
    assert HighlightCategories.find("number", "pl").key == "plural"
    assert HighlightCategories.find("number", "p").key == "plural"
    assert HighlightCategories.find("pos", "N").name == "Noun"
    assert HighlightCategories.find("case", "pl") is None
    assert HighlightCategories.find("accent", None) is None
