# ruff: noqa: S101
"""Tests for QtHelp path resolution and runtime sync."""

from pathlib import Path

import pytest
from oeapp.help import help_paths


def _bundle_dir(tmp_path: Path) -> Path:
    return tmp_path / "bundle" / "oeapp" / "help" / "assets"


def test_resolve_help_paths_uses_resource_and_app_data_locations(tmp_path, monkeypatch):
    """resolve_help_paths should compose expected bundled/runtime paths."""
    monkeypatch.setattr(
        help_paths,
        "get_resource_path",
        lambda relative: tmp_path / "bundle" / relative,
    )
    monkeypatch.setattr(help_paths, "get_app_data_path", lambda: tmp_path / "appdata")

    paths = help_paths.resolve_help_paths()

    assert paths.bundled_assets_dir == _bundle_dir(tmp_path)
    assert paths.bundled_qch_file == _bundle_dir(tmp_path) / "aenglisc_toolkit_help.qch"
    assert paths.bundled_qhc_file == _bundle_dir(tmp_path) / "aenglisc_toolkit_help.qhc"
    assert paths.runtime_help_dir == tmp_path / "appdata" / "help"
    assert (
        paths.runtime_qch_file
        == paths.runtime_help_dir / "aenglisc_toolkit_help.qch"
    )
    assert (
        paths.runtime_collection_file
        == paths.runtime_help_dir / "aenglisc_toolkit_help.qhc"
    )


def test_ensure_runtime_help_assets_raises_when_bundled_artifacts_missing(
    tmp_path, monkeypatch
):
    """ensure_runtime_help_assets should fail with clear error if files are missing."""
    monkeypatch.setattr(
        help_paths,
        "get_resource_path",
        lambda relative: tmp_path / "bundle" / relative,
    )
    monkeypatch.setattr(help_paths, "get_app_data_path", lambda: tmp_path / "appdata")

    with pytest.raises(FileNotFoundError):
        help_paths.ensure_runtime_help_assets()


def test_ensure_runtime_help_assets_copies_qch_and_qhc(
    tmp_path, monkeypatch
):
    """Runtime qch and qhc should sync from bundled assets."""
    bundled_assets_dir = _bundle_dir(tmp_path)
    bundled_assets_dir.mkdir(parents=True)
    bundled_qch = bundled_assets_dir / "aenglisc_toolkit_help.qch"
    bundled_qch.write_bytes(b"new-help-bytes")
    bundled_qhc = bundled_assets_dir / "aenglisc_toolkit_help.qhc"
    bundled_qhc.write_bytes(b"new-collection-bytes")

    runtime_help_dir = tmp_path / "appdata" / "help"
    runtime_help_dir.mkdir(parents=True)
    runtime_qch = runtime_help_dir / "aenglisc_toolkit_help.qch"
    runtime_qch.write_bytes(b"old-help-bytes")
    runtime_qhc = runtime_help_dir / "aenglisc_toolkit_help.qhc"
    runtime_qhc.write_bytes(b"stale-collection")

    monkeypatch.setattr(
        help_paths,
        "get_resource_path",
        lambda relative: tmp_path / "bundle" / relative,
    )
    monkeypatch.setattr(help_paths, "get_app_data_path", lambda: tmp_path / "appdata")

    paths = help_paths.ensure_runtime_help_assets()

    assert paths.runtime_qch_file.read_bytes() == b"new-help-bytes"
    assert runtime_qhc.read_bytes() == b"new-collection-bytes"

    runtime_qhc.write_bytes(b"new-collection-bytes")
    _ = help_paths.ensure_runtime_help_assets()
    assert runtime_qhc.exists()


def test_search_guide_markdown_exists():
    """Search guide markdown topic should exist in source topics."""
    topic_path = Path("oeapp/help/topics/search-guide.md")
    assert topic_path.exists()


def test_remembered_annotations_markdown_exists():
    """Remembered annotations help topic should exist in source topics."""
    topic_path = Path("oeapp/help/topics/remembered-annotations.md")
    assert topic_path.exists()


def test_settings_topic_describes_system_theme_and_no_restart():
    """The settings topic names every theme option and no longer demands a restart."""
    text = Path("oeapp/help/topics/settings.md").read_text().lower()
    assert "restart" not in text
    for option in ("system", "light", "dark"):
        assert f"`{option}`" in text


def test_settings_topic_documents_new_preferences():
    """The settings topic uses the Preferences labels, limits and Save button."""
    text = Path("oeapp/help/topics/settings.md").read_text()
    for needle in (
        "Back up every",
        "Backups to keep",
        "Show backups folder",
        "Save",
        "1 to 25",
        "30",
    ):
        assert needle in text
    for stale in ("(1-100)", "(1-1440)", "click **OK**"):
        assert stale not in text


def test_settings_topic_documents_units_and_revert():
    """Units, cancel-revert, the minimum interval and project docs are current."""
    text = Path("oeapp/help/topics/settings.md").read_text()
    for needle in ("hours", "minutes", "Cancel", "reverts"):
        assert needle in text
    backups = Path("oeapp/help/topics/automatic-backups.md").read_text()
    assert "Minimum interval is 30 minutes" in backups
    project = Path("doc/source/overview/project_organization.rst").read_text()
    for stale in ("1\u2013100", "1\u20131440", "fully quit and restart"):
        assert stale not in project


def test_backup_docs_use_new_limits():
    """The backup docs carry no old limits or old minimum interval."""
    for name in (
        "oeapp/help/topics/automatic-backups.md",
        "doc/source/overview/backups.rst",
    ):
        text = Path(name).read_text()
        for stale in ("1-100", "1\u2013100", "Minimum interval is 1 minute"):
            assert stale not in text


def test_annotation_guide_documents_inline_highlighting():
    """The annotation guide should describe the Highlight control and legend."""
    text = Path("oeapp/help/topics/annotation-guide.md").read_text()
    for needle in ("Highlight", "legend", "Low confidence", "Clear Highlighting", "ring"):
        assert needle in text
    assert "Highlighting:" not in text
    assert "filter dialog" not in text.lower()


def test_idioms_guide_has_no_idiom_highlight_mode():
    """The idioms guide should not mention an Idiom highlight mode."""
    assert "Idiom highlight" not in Path("oeapp/help/topics/idioms-guide.md").read_text()


REMEMBERED_DOC_NEEDLES = (
    "Part of speech",
    "Filter by token, root or meaning",
    "Enter",
    "Esc",
    "Edit…",
    "aer",
    "ǣr",
)


@pytest.mark.parametrize(
    "path",
    [
        "oeapp/help/topics/remembered-annotations.md",
        "doc/source/overview/remembered_annotations.rst",
    ],
)
def test_remembered_topic_documents_new_dialog(path):
    """The remembered-annotation docs describe the redesigned dialog."""
    text = Path(path).read_text()
    for needle in REMEMBERED_DOC_NEEDLES:
        assert needle in text
    flat = " ".join(text.replace("**", "").split()).lower()
    assert "token, root and modern english" in flat
    assert "every column" not in text
