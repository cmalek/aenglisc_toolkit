"""Packaging smoke tests for bundled Tectonic integration."""

import importlib.util
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]


def read_text(path: Path) -> str:
    """Read file content as UTF-8 text."""
    return path.read_text(encoding="utf-8")


def test_spec_includes_tectonic_assets() -> None:
    """PyInstaller spec should bundle Tectonic assets directory."""
    spec_path = PROJECT_ROOT / "aenglisc_toolkit.spec"
    content = read_text(spec_path)
    assert "assets/tectonic" in content


def test_spec_includes_alembic_runtime_assets() -> None:
    """PyInstaller spec should bundle Alembic config + migration scripts."""
    spec_path = PROJECT_ROOT / "aenglisc_toolkit.spec"
    content = read_text(spec_path)
    assert "oeapp/etc" in content
    assert "oeapp/models/alembic" in content


def test_macos_build_verifies_tectonic_assets() -> None:
    """macOS build script should verify bundled assets before packaging."""
    script_path = PROJECT_ROOT / "build_macos.sh"
    content = read_text(script_path)
    assert "python scripts/verify_tectonic_assets.py" in content
    assert "pyinstaller aenglisc_toolkit.spec" in content


def test_windows_build_verifies_tectonic_assets() -> None:
    """Windows build script should verify bundled assets before packaging."""
    script_path = PROJECT_ROOT / "build_windows.bat"
    content = read_text(script_path)
    assert "python scripts\\verify_tectonic_assets.py" in content
    assert "pyinstaller aenglisc_toolkit.spec" in content


def test_make_dmg_uses_single_applications_link_strategy() -> None:
    """`make dmg` should rely on create-dmg app-drop-link without precreating symlink."""
    makefile_path = PROJECT_ROOT / "Makefile"
    content = read_text(makefile_path)
    assert '--app-drop-link 600 185 "dist/Ænglisc Toolkit.dmg" "dist/dmg-root"' in content
    assert 'ln -sfn /Applications "dist/dmg-root/Applications"' not in content


def test_verify_requires_the_macos_arm64_binary(tmp_path: Path) -> None:
    """Asset verification should demand the arm64 macOS binary (no Intel Macs)."""
    spec = importlib.util.spec_from_file_location(
        "verify_tectonic_assets",
        PROJECT_ROOT / "scripts" / "verify_tectonic_assets.py",
    )
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    windows = tmp_path / "binaries" / "windows" / "x86_64"
    windows.mkdir(parents=True)
    (windows / "tectonic.exe").write_bytes(b"x")
    bundle = tmp_path / "bundle" / "default"
    bundle.mkdir(parents=True)
    (bundle / "SHA256SUM").write_text("x")
    errors: list[str] = []
    module.verify_required_layout(tmp_path, errors)
    arm = tmp_path / "binaries" / "macos" / "arm64" / "tectonic"
    assert errors == [f"Missing macOS arm64 binary: {arm}"]


def test_prepare_drops_the_lowercase_case_collision(tmp_path: Path) -> None:
    """Only the lowercase twin of a case-colliding pair is removed."""
    spec = importlib.util.spec_from_file_location(
        "prepare_tectonic_assets", PROJECT_ROOT / "scripts" / "prepare_tectonic_assets.py"
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    (tmp_path / "Cherokee.tfm").write_bytes(b"upper")
    (tmp_path / "cherokee.tfm").write_bytes(b"lower")
    if len({path.name for path in tmp_path.iterdir()}) < 2:  # noqa: PLR2004
        return  # case-insensitive volume: the collision cannot be reproduced
    module.drop_case_collisions(tmp_path)
    assert [path.name for path in tmp_path.iterdir()] == ["Cherokee.tfm"]


WINDOWS_WORKFLOW = PROJECT_ROOT / ".github" / "workflows" / "windows-build.yml"


def test_windows_workflow_triggers_on_version_tags() -> None:
    """Releases build on plain X.Y.Z tags, and manual runs still work."""
    content = read_text(WINDOWS_WORKFLOW)
    assert "workflow_dispatch" in content
    assert "tags:" in content
    assert "'[0-9]+.[0-9]+.[0-9]+'" in content


def test_windows_workflow_builds_both_msix_variants() -> None:
    """The workflow packs and uploads the Store and the test package."""
    content = read_text(WINDOWS_WORKFLOW)
    assert "scripts\\build_msix.py" in content
    assert "aenglisc-toolkit-msix-store" in content
    assert "aenglisc-toolkit-msix-test" in content


def test_windows_workflow_passes_identity_from_variables() -> None:
    """The Store identity comes from repository variables, not the repo."""
    content = read_text(WINDOWS_WORKFLOW)
    assert "vars.MSIX_IDENTITY_NAME" in content
    assert "vars.MSIX_PUBLISHER " in content or "vars.MSIX_PUBLISHER }}" in content
    assert "vars.MSIX_PUBLISHER_DISPLAY_NAME" in content
