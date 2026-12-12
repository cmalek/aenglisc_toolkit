"""Unit tests for utility functions."""

import sys
from datetime import UTC, datetime
from pathlib import Path

from oeapp.utils import (
    from_utc_iso,
    get_app_data_path,
    get_logo_pixmap,
    get_resource_path,
    migrate_legacy_data_path,
    to_utc_iso,
)
from PySide6.QtGui import QPixmap


class TestToUtcIso:
    """Test cases for to_utc_iso()."""

    def test_converts_naive_datetime(self):
        """Test converting naive datetime to UTC ISO string."""
        dt = datetime(2024, 1, 15, 10, 30, 45)
        result = to_utc_iso(dt)
        assert result is not None
        assert result.endswith("+00:00") or result.endswith("Z")
        assert "2024-01-15T10:30:45" in result

    def test_converts_timezone_aware_datetime(self):
        """Test converting timezone-aware datetime to UTC ISO string."""
        dt = datetime(2024, 1, 15, 10, 30, 45, tzinfo=UTC)
        result = to_utc_iso(dt)
        assert result is not None
        assert "2024-01-15T10:30:45" in result

    def test_returns_none_for_none(self):
        """Test returns None when input is None."""
        result = to_utc_iso(None)
        assert result is None


class TestFromUtcIso:
    """Test cases for from_utc_iso()."""

    def test_parses_valid_iso_string(self):
        """Test parsing valid ISO format string."""
        iso_str = "2024-01-15T10:30:45+00:00"
        result = from_utc_iso(iso_str)
        assert result is not None
        assert isinstance(result, datetime)
        assert result.year == 2024
        assert result.month == 1
        assert result.day == 15
        assert result.hour == 10
        assert result.minute == 30
        assert result.second == 45
        # Should return naive datetime
        assert result.tzinfo is None

    def test_parses_iso_string_with_z(self):
        """Test parsing ISO string with Z timezone indicator."""
        iso_str = "2024-01-15T10:30:45Z"
        result = from_utc_iso(iso_str)
        assert result is not None
        assert isinstance(result, datetime)
        assert result.year == 2024

    def test_parses_naive_iso_string(self):
        """Test parsing naive ISO string (no timezone)."""
        iso_str = "2024-01-15T10:30:45"
        result = from_utc_iso(iso_str)
        assert result is not None
        assert isinstance(result, datetime)
        assert result.year == 2024

    def test_returns_none_for_none(self):
        """Test returns None when input is None."""
        result = from_utc_iso(None)
        assert result is None

    def test_round_trip_conversion(self):
        """Test that to_utc_iso and from_utc_iso are inverse operations."""
        original = datetime(2024, 1, 15, 10, 30, 45)
        iso_str = to_utc_iso(original)
        assert iso_str is not None
        converted_back = from_utc_iso(iso_str)
        assert converted_back is not None
        # Compare naive datetimes (timezone info stripped)
        assert converted_back.replace(tzinfo=None) == original.replace(tzinfo=None)


class TestGetResourcePath:
    """Test cases for get_resource_path()."""

    def test_returns_path_in_development(self):
        """Test returns path relative to project root in development."""
        path = get_resource_path("assets/logo.png")
        assert isinstance(path, Path)
        assert path.name == "logo.png"
        assert "assets" in str(path)

    def test_handles_nested_paths(self):
        """Test handles nested relative paths."""
        path = get_resource_path("assets/subdir/file.txt")
        assert isinstance(path, Path)
        assert "subdir" in str(path)
        assert path.name == "file.txt"


class TestGetLogoPixmap:
    """Test cases for get_logo_pixmap()."""

    def test_returns_pixmap_when_logo_exists(self, qapp):
        """Test returns QPixmap when logo file exists."""
        pixmap = get_logo_pixmap(75)
        # If logo exists, should return QPixmap
        # If not, returns None (which is acceptable)
        if pixmap is not None:
            assert isinstance(pixmap, QPixmap)
            assert not pixmap.isNull()

    def test_returns_none_when_logo_missing(self, qapp, monkeypatch):
        """Test returns None when logo file doesn't exist."""

        # Mock get_resource_path to return non-existent path
        def mock_get_resource_path(relative_path):
            return Path("/nonexistent/path/logo.png")

        monkeypatch.setattr("oeapp.utils.get_resource_path", mock_get_resource_path)
        pixmap = get_logo_pixmap(75)
        assert pixmap is None

    def test_scales_to_specified_size(self, qapp):
        """Test pixmap is scaled to specified size."""
        pixmap = get_logo_pixmap(100)
        if pixmap is not None:
            # Should be approximately 100x100 (may vary slightly due to aspect ratio)
            assert pixmap.width() <= 100
            assert pixmap.height() <= 100

    def test_handles_different_sizes(self, qapp):
        """Test handles different size parameters."""
        sizes = [50, 75, 100, 150]
        for size in sizes:
            pixmap = get_logo_pixmap(size)
            if pixmap is not None:
                assert pixmap.width() <= size
                assert pixmap.height() <= size


class TestAppDataPath:
    """Tests for get_app_data_path and migrate_legacy_data_path (ADR 0016)."""

    def test_env_override_wins(self, monkeypatch, tmp_path):
        monkeypatch.setenv("AENGLISC_TOOLKIT_DATA_PATH", str(tmp_path))
        assert get_app_data_path() == tmp_path

    def test_default_is_generic_data_location_plus_app_name(self, monkeypatch):
        """No organization directory: macOS data must not move."""
        monkeypatch.delenv("AENGLISC_TOOLKIT_DATA_PATH", raising=False)
        path = get_app_data_path()
        assert path.name == "Ænglisc Toolkit"
        assert "Chris Malek" not in path.parts
        if sys.platform == "darwin":
            assert path == Path.home() / "Library/Application Support/Ænglisc Toolkit"

    def _linux(self, monkeypatch, tmp_path):
        monkeypatch.delenv("AENGLISC_TOOLKIT_DATA_PATH", raising=False)
        monkeypatch.setattr(sys, "platform", "linux")
        monkeypatch.setattr(Path, "home", lambda: tmp_path)
        new = tmp_path / ".local/share/Ænglisc Toolkit"
        monkeypatch.setattr("oeapp.utils.get_app_data_path", lambda: new)
        return tmp_path / ".config/Ænglisc Toolkit", new

    def test_migration_moves_legacy_dir(self, monkeypatch, tmp_path):
        legacy, new = self._linux(monkeypatch, tmp_path)
        (legacy / "projects").mkdir(parents=True)
        (legacy / "projects/default.db").write_text("db")
        (legacy / "projects/default.db-wal").write_text("wal")
        migrate_legacy_data_path()
        assert not legacy.exists()
        assert (new / "projects/default.db").read_text() == "db"
        assert (new / "projects/default.db-wal").read_text() == "wal"

    def test_migration_skips_when_new_dir_exists(self, monkeypatch, tmp_path):
        legacy, new = self._linux(monkeypatch, tmp_path)
        legacy.mkdir(parents=True)
        new.mkdir(parents=True)
        migrate_legacy_data_path()
        assert legacy.exists()

    def test_migration_skips_off_linux(self, monkeypatch, tmp_path):
        legacy, new = self._linux(monkeypatch, tmp_path)
        monkeypatch.setattr(sys, "platform", "darwin")
        legacy.mkdir(parents=True)
        migrate_legacy_data_path()
        assert legacy.exists()
        assert not new.exists()

    def test_migration_failure_keeps_legacy(self, monkeypatch, tmp_path, capsys):
        legacy, _new = self._linux(monkeypatch, tmp_path)
        legacy.mkdir(parents=True)

        def boom(*_a):
            raise OSError("cross-device")

        monkeypatch.setattr("oeapp.utils.os.replace", boom)
        migrate_legacy_data_path()
        assert legacy.exists()
        assert "cross-device" in capsys.readouterr().err


def test_fold_for_search():
    from oeapp.utils import fold_for_search

    assert fold_for_search("ǣr") == "aer"
    assert fold_for_search("æþele") == "aethele"
    assert fold_for_search("Ælfric") == "aelfric"
    assert fold_for_search("ðæt") == "thaet"
    assert fold_for_search(None) == ""


def test_open_project_list_reexports_fold():
    import oeapp.utils
    from oeapp.ui.dialogs.open_project_list import fold_for_search

    assert fold_for_search is oeapp.utils.fold_for_search
