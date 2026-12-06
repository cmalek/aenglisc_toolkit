from oeapp.ui.application import FONTS, register_fonts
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
