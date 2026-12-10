"""Tests for the Full Translation performance gate script (ADR 0030 D6)."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
_spec = importlib.util.spec_from_file_location(
    "gate_full_translation_table", ROOT / "scripts" / "gate_full_translation_table.py"
)
assert _spec is not None
assert _spec.loader is not None
gate = importlib.util.module_from_spec(_spec)
sys.modules["gate_full_translation_table"] = gate
_spec.loader.exec_module(gate)


def test_lorem_fill_is_deterministic_and_only_fills_empty() -> None:
    sentences: list[dict[str, str | None]] = [
        {"text_oe": "Hwæt we gardena in geardagum", "text_modern": ""},
        {"text_oe": "þæt wæs god cyning", "text_modern": "That was a good king"},
        {"text_oe": "ond þā", "text_modern": None},
    ]
    first: list[dict[str, str]] = gate.fill_empty_modern(sentences)
    assert first == gate.fill_empty_modern(sentences)
    assert first[1]["text_modern"] == "That was a good king"
    assert first[0]["text_modern"].strip()
    assert first[2]["text_modern"].strip()
    assert sentences[0]["text_modern"] == ""
    ratio = len(first[0]["text_modern"]) / len("Hwæt we gardena in geardagum")
    assert 1.0 <= ratio <= 1.6


def test_lorem_fill_keeps_verse_lines_and_gaps() -> None:
    out = gate.lorem_fill("alpha beta     gamma\ndelta epsilon", 3)
    assert out.count("\n") == 1
    assert " " * 5 in out.split("\n")[0]


def test_simulated_projects_are_deterministic() -> None:
    assert gate.simulated_prose(4, 40) == gate.simulated_prose(4, 40)
    assert gate.simulated_prose(4, 40) != gate.simulated_prose(4, 40, seed=1)
    assert gate.synthetic_rows(20, 2) == gate.synthetic_rows(20, 2)
    chapters = gate.simulated_prose(4, 40)
    assert len(chapters) == 4
    assert chapters[0][0].role == "chapter"
    body = chapters[0][1]
    assert len(body.marks) == len(body.oe.split())


def test_beowulf_rows_are_deterministic_stanzas() -> None:
    path = ROOT / "texts" / "Beowulf.txt"
    rows = gate.beowulf_rows(path)
    assert rows == gate.beowulf_rows(path)
    assert all(row.is_verse and row.me for chapter in rows for row in chapter)


def test_load_json_rows_maldon_is_verse() -> None:
    chapters = gate.load_json_rows(ROOT / "tests/fixtures/The_Battle_of_Maldon.json")
    assert sum(len(c) for c in chapters) == 66
    assert sum(r.is_verse for c in chapters for r in c) >= 65


def test_institutes_empty_modern_filled_in_memory() -> None:
    chapters = gate.load_json_rows(
        ROOT / "tests/fixtures/The_Institutes_of_Polity_2.json"
    )
    rows = [r for c in chapters for r in c]
    assert len(rows) == 230
    assert all(r.me.strip() for r in rows if r.oe.strip())


@pytest.mark.usefixtures("qapp")
def test_caesura_spacing_matches_pinned_values() -> None:
    from oeapp.ui.application import register_fonts  # noqa: PLC0415

    register_fonts()
    font = gate.make_font(gate.OE_FAMILY, gate.OE_FONT_PX)
    assert gate.caesura_spacing(font, 5) == pytest.approx(0.172, abs=0.02)
    assert gate.caesura_spacing(font, 3) == pytest.approx(4.005, abs=0.02)


@pytest.mark.usefixtures("qapp")
def test_measure_small_input_reports_consistent_numbers() -> None:
    from oeapp.ui.application import register_fonts  # noqa: PLC0415

    register_fonts()
    oe = gate.make_font(gate.OE_FAMILY, gate.OE_FONT_PX)
    me = gate.make_font(gate.ME_FAMILY, gate.ME_FONT_PX)
    result = gate.measure("tiny", gate.synthetic_rows(10, 2), oe, me)
    assert (result.rows, result.chapters) == (10, 2)
    assert result.row_px > 0
    assert "tiny" in gate.format_result(result)
