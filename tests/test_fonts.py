import re
from pathlib import Path

from oeapp.ui.application import FONTS, apply_ui_font, register_fonts
from oeapp.utils import get_resource_path


def test_every_font_name_matches_file_case(qapp):
    for entry in FONTS:
        path = get_resource_path(entry)
        assert path.name in {p.name for p in path.parent.iterdir()}, entry


def test_register_fonts_loads_doe_and_inter(qapp):
    families = {f for fams in register_fonts().values() for f in fams}
    assert {"DOE", "Inter"} <= families


def test_redistributed_fonts_ship_license_files():
    lic = get_resource_path("assets/licenses")
    assert (lic / "Inter-OFL.txt").read_text().startswith("Copyright")
    assert (lic / "DOE-LICENSE.txt").stat().st_size > 0


def test_no_retired_families_in_code():
    hits = [
        p
        for p in Path("oeapp").rglob("*.py")
        if re.search(r"\b(Anvers|Maranatha)\b", p.read_text())
    ]
    assert hits == []


def test_apply_ui_font_sets_inter_and_keeps_size(qapp):
    before = qapp.font().pointSizeF()
    apply_ui_font(qapp)
    assert qapp.font().family() == "Inter"
    assert qapp.font().pointSizeF() == before
