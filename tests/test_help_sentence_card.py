"""Help topics describe the sentence card as built (ADR 0027)."""

import pathlib

from oeapp.ui.sentence_actions import SENTENCE_SHORTCUTS

TOPICS = pathlib.Path("oeapp/help/topics")


def _read(name):
    return (TOPICS / f"{name}.md").read_text()


def test_keybindings_lists_every_sentence_shortcut():
    text = _read("keybindings")
    assert "## Sentence" in text
    for key in (k for k in SENTENCE_SHORTCUTS.values() if k):
        assert key.replace("Return", "Enter") in text or key in text, key
    assert "Export to DOCX | **Ctrl+Shift+E**" in text


def test_notes_guide_describes_footnotes_not_the_old_button_position():
    text = _read("notes-guide")
    assert "footnote" in text.lower()
    assert 'to the left of the "Edit OE" button' not in text


def test_idioms_guide_has_no_idiom_highlight_mode():
    text = _read("idioms-guide").lower()
    assert "idiom highlight" not in text
    assert "highlighting mode" not in text


def test_headings_guide_names_the_pill():
    assert "pill" in _read("headings").lower()
