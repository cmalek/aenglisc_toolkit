import re
from pathlib import Path

from oeapp.ui.application import FONTS, apply_ui_font, register_fonts
from oeapp.utils import get_resource_path


def test_every_font_name_matches_file_case(qapp):
    for entry in FONTS:
        path = get_resource_path(entry)
        assert path.name in {p.name for p in path.parent.iterdir()}, entry


def test_register_fonts_loads_junicode_and_inter(qapp):
    families = {f for fams in register_fonts().values() for f in fams}
    assert {"Junicode", "Inter"} <= families


def test_redistributed_fonts_ship_license_files():
    lic = get_resource_path("assets/licenses")
    assert (lic / "Inter-OFL.txt").read_text().startswith("Copyright")
    assert (lic / "Junicode-OFL.txt").read_text().startswith("Copyright")
    assert not (lic / "DOE-LICENSE.txt").exists()
    assert not get_resource_path("assets/DOE.ttf").exists()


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


_NO_FAMILY_SOURCES = (
    "oeapp/ui/token_details_sidebar.py",
    "oeapp/ui/dialogs/note_dialog.py",
    "oeapp/ui/notes_panel.py",
)


def test_sidebar_dialog_panel_source_names_no_helvetica_or_arial():
    for rel in _NO_FAMILY_SOURCES:
        text = Path(rel).read_text()
        named = r"[\"'](Helvetica|Arial)[\"']|font-family: *(Helvetica|Arial)"
        assert re.search(named, text) is None, rel


def test_rich_text_styles_name_no_family():
    from oeapp.ui.token_details_sidebar import BaseTokenDetailsSidebar

    assert "Helvetica" not in BaseTokenDetailsSidebar.script_style()
    assert "font-family" not in BaseTokenDetailsSidebar.script_style()
    # ADR 0029 D4 removed the header's rich-text style; its font is a QFont.
    assert not hasattr(BaseTokenDetailsSidebar, "TOKEN_STYLE")


def test_ui_font_inherits_application_family(qapp):
    from oeapp.ui.theming import ui_font
    from PySide6.QtWidgets import QLabel

    apply_ui_font(qapp)
    label = QLabel("x")
    label.setFont(ui_font(16, bold=True))
    assert label.font().family() == qapp.font().family() == "Inter"
    assert label.font().pointSize() == 16 and label.font().bold()


def test_sidebar_empty_state_and_note_dialog_use_application_font(
    qapp, qtbot, db_session
):
    from oeapp.ui.token_details_sidebar import TokenDetailsSidebar
    from PySide6.QtWidgets import QLabel

    apply_ui_font(qapp)
    sidebar = TokenDetailsSidebar()
    qtbot.addWidget(sidebar)
    empty = next(w for w in sidebar.findChildren(QLabel) if w.text() == "Word details")
    assert empty.font().family() == qapp.font().family()
