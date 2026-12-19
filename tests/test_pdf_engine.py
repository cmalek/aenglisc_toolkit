"""Unit tests for bundled PDF engine helpers."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

from oeapp.services.pdf_engine import (
    PDFEngineError,
    TectonicEnginePaths,
    _normalize_platform,
    compile_latex_with_tectonic,
    resolve_tectonic_engine_paths,
)


def test_compile_uses_bundle_and_offline_flags(monkeypatch, tmp_path):
    """Compile command should include bundle and only-cached when bundle exists."""
    captured: list[list[str]] = []

    def fake_run(cmd, **kwargs):  # noqa: ANN001
        captured.append(cmd)
        return subprocess.CompletedProcess(args=cmd, returncode=0, stdout="", stderr="")

    monkeypatch.setattr("oeapp.services.pdf_engine.subprocess.run", fake_run)
    monkeypatch.setattr(
        "oeapp.services.pdf_engine.resolve_tectonic_engine_paths",
        lambda: TectonicEnginePaths(
            binary_path=Path("/tmp/tectonic"),
            bundle_path=Path("/tmp/bundle"),
        ),
    )

    tex_path = tmp_path / "in.tex"
    tex_path.write_text("x", encoding="utf-8")
    compile_latex_with_tectonic(tex_path, tmp_path)

    assert captured
    cmd = captured[0]
    assert "--bundle" in cmd
    assert "/tmp/bundle" in cmd
    assert "--only-cached" in cmd


def test_compile_omits_bundle_flags_when_bundle_missing(monkeypatch, tmp_path):
    """Compile command should omit offline bundle flags when bundle is None."""
    captured: list[list[str]] = []

    def fake_run(cmd, **kwargs):  # noqa: ANN001
        captured.append(cmd)
        return subprocess.CompletedProcess(args=cmd, returncode=0, stdout="", stderr="")

    monkeypatch.setattr("oeapp.services.pdf_engine.subprocess.run", fake_run)
    monkeypatch.setattr(
        "oeapp.services.pdf_engine.resolve_tectonic_engine_paths",
        lambda: TectonicEnginePaths(
            binary_path=Path("/tmp/tectonic"),
            bundle_path=None,
        ),
    )

    tex_path = tmp_path / "in.tex"
    tex_path.write_text("x", encoding="utf-8")
    compile_latex_with_tectonic(tex_path, tmp_path)

    assert captured
    cmd = captured[0]
    assert "--bundle" not in cmd
    assert "--only-cached" not in cmd


def test_resolve_ignores_placeholder_bundle_in_development(monkeypatch, tmp_path):
    """Resolver should ignore placeholder bundle dirs lacking SHA256SUM."""
    binary_path = tmp_path / "assets" / "tectonic" / "binaries" / "macos" / "arm64" / "tectonic"
    binary_path.parent.mkdir(parents=True, exist_ok=True)
    binary_path.write_text("binary", encoding="utf-8")

    bundle_path = tmp_path / "assets" / "tectonic" / "bundle" / "default"
    bundle_path.mkdir(parents=True, exist_ok=True)
    (bundle_path / ".gitkeep").write_text("", encoding="utf-8")

    monkeypatch.setattr("oeapp.services.pdf_engine._normalize_platform", lambda: ("macos", "arm64"))
    monkeypatch.setattr("oeapp.services.pdf_engine.get_resource_path", lambda _: tmp_path / "assets" / "tectonic")
    monkeypatch.setattr("oeapp.services.pdf_engine.shutil.which", lambda _: None)
    monkeypatch.setattr("oeapp.services.pdf_engine.sys.frozen", False, raising=False)

    paths = resolve_tectonic_engine_paths()
    assert paths.binary_path == binary_path
    assert paths.bundle_path is None


def test_resolve_rejects_invalid_env_bundle(monkeypatch, tmp_path):
    """Explicit env bundle path must include SHA256SUM metadata index."""
    binary_path = tmp_path / "tectonic"
    binary_path.write_text("binary", encoding="utf-8")
    bundle_path = tmp_path / "bundle"
    bundle_path.mkdir(parents=True, exist_ok=True)

    monkeypatch.setenv("AENGLISC_TOOLKIT_TECTONIC_BINARY", str(binary_path))
    monkeypatch.setenv("AENGLISC_TOOLKIT_TECTONIC_BUNDLE", str(bundle_path))

    with pytest.raises(PDFEngineError, match="missing SHA256SUM"):
        resolve_tectonic_engine_paths()


def test_compile_timeout_is_a_pdf_engine_error(monkeypatch, tmp_path):
    """A timed-out Tectonic process surfaces as PDFEngineError."""
    seen: dict[str, object] = {}

    def fake_run(cmd, **kwargs):  # noqa: ANN001
        seen["timeout"] = kwargs.get("timeout")
        raise subprocess.TimeoutExpired(cmd=cmd, timeout=0.01)

    monkeypatch.setattr("oeapp.services.pdf_engine.subprocess.run", fake_run)
    monkeypatch.setattr(
        "oeapp.services.pdf_engine.resolve_tectonic_engine_paths",
        lambda: TectonicEnginePaths(
            binary_path=Path("/tmp/tectonic"),
            bundle_path=None,
        ),
    )
    tex_path = tmp_path / "in.tex"
    tex_path.write_text("x", encoding="utf-8")

    with pytest.raises(PDFEngineError, match="timed out"):
        compile_latex_with_tectonic(tex_path, tmp_path, timeout=0.01)

    assert seen["timeout"] == 0.01


def test_compile_hides_the_console_window(monkeypatch, tmp_path):
    """The blocking compile passes the no-console-window flag to the child."""
    seen: dict[str, object] = {}

    def fake_run(cmd, **kwargs):  # noqa: ANN001
        seen.update(kwargs)
        return subprocess.CompletedProcess(args=cmd, returncode=0, stdout="", stderr="")

    monkeypatch.setattr("oeapp.services.pdf_engine.subprocess.run", fake_run)
    monkeypatch.setattr("oeapp.services.pdf_engine._NO_CONSOLE_WINDOW", 0x08000000)
    monkeypatch.setattr(
        "oeapp.services.pdf_engine.resolve_tectonic_engine_paths",
        lambda: TectonicEnginePaths(binary_path=Path("/tmp/tectonic"), bundle_path=None),
    )
    tex_path = tmp_path / "in.tex"
    tex_path.write_text("x", encoding="utf-8")

    compile_latex_with_tectonic(tex_path, tmp_path)

    assert seen["creationflags"] == 0x08000000


_BINARY_ENV = "AENGLISC_TOOLKIT_TECTONIC_BINARY"
_BUNDLE_ENV = "AENGLISC_TOOLKIT_TECTONIC_BUNDLE"


@pytest.fixture
def clean_engine_env(monkeypatch):
    """Clear the Tectonic override variables so resolution is deterministic."""
    monkeypatch.delenv(_BINARY_ENV, raising=False)
    monkeypatch.delenv(_BUNDLE_ENV, raising=False)


def _bundled_binary(tmp_path: Path) -> Path:
    """Create the bundled binary path that ``_normalize_platform()`` selects."""
    platform_name, arch = _normalize_platform()
    name = "tectonic.exe" if platform_name == "windows" else "tectonic"
    binary = tmp_path / "binaries" / platform_name / arch / name
    binary.parent.mkdir(parents=True)
    binary.write_text("binary", encoding="utf-8")
    return binary


@pytest.mark.usefixtures("clean_engine_env")
def test_unsupported_platform_raises(monkeypatch):
    """An unknown operating system is reported by name."""
    monkeypatch.setattr("oeapp.services.pdf_engine.platform.system", lambda: "Plan9")

    with pytest.raises(PDFEngineError) as excinfo:
        resolve_tectonic_engine_paths()

    assert type(excinfo.value) is PDFEngineError
    assert "Unsupported platform: plan9" in str(excinfo.value)


@pytest.mark.usefixtures("clean_engine_env")
def test_unsupported_architecture_raises(monkeypatch):
    """A known OS with an unknown CPU architecture is reported by name."""
    monkeypatch.setattr("oeapp.services.pdf_engine.platform.system", lambda: "Darwin")
    monkeypatch.setattr("oeapp.services.pdf_engine.platform.machine", lambda: "mips")

    with pytest.raises(PDFEngineError) as excinfo:
        resolve_tectonic_engine_paths()

    assert type(excinfo.value) is PDFEngineError
    assert "Unsupported architecture: mips" in str(excinfo.value)


@pytest.mark.usefixtures("clean_engine_env")
def test_resolve_rejects_missing_env_binary(monkeypatch, tmp_path):
    """An env binary override pointing nowhere is rejected."""
    missing = tmp_path / "nope"
    monkeypatch.setenv(_BINARY_ENV, str(missing))

    with pytest.raises(PDFEngineError) as excinfo:
        resolve_tectonic_engine_paths()

    assert type(excinfo.value) is PDFEngineError
    assert f"{_BINARY_ENV} not found: {missing}" in str(excinfo.value)


@pytest.mark.usefixtures("clean_engine_env")
def test_resolve_rejects_missing_env_bundle(monkeypatch, tmp_path):
    """An env bundle override pointing nowhere is rejected."""
    binary = tmp_path / "tectonic"
    binary.write_text("binary", encoding="utf-8")
    missing = tmp_path / "no-bundle"
    monkeypatch.setenv(_BINARY_ENV, str(binary))
    monkeypatch.setenv(_BUNDLE_ENV, str(missing))

    with pytest.raises(PDFEngineError) as excinfo:
        resolve_tectonic_engine_paths()

    assert type(excinfo.value) is PDFEngineError
    assert f"{_BUNDLE_ENV} not found: {missing}" in str(excinfo.value)


@pytest.mark.usefixtures("clean_engine_env")
def test_missing_bundled_binary_without_path_fallback_raises(monkeypatch, tmp_path):
    """No bundled binary and no PATH tectonic means resolution fails."""
    monkeypatch.setattr(
        "oeapp.services.pdf_engine.get_resource_path", lambda _: tmp_path
    )
    monkeypatch.setattr("oeapp.services.pdf_engine.shutil.which", lambda _: None)

    with pytest.raises(PDFEngineError) as excinfo:
        resolve_tectonic_engine_paths()

    assert type(excinfo.value) is PDFEngineError
    assert "Bundled Tectonic binary is missing" in str(excinfo.value)


@pytest.mark.usefixtures("clean_engine_env")
def test_frozen_app_rejects_an_invalid_bundle(monkeypatch, tmp_path):
    """A frozen app refuses a bundle directory lacking SHA256SUM."""
    _bundled_binary(tmp_path)
    (tmp_path / "bundle" / "default").mkdir(parents=True)
    monkeypatch.setattr(
        "oeapp.services.pdf_engine.get_resource_path", lambda _: tmp_path
    )
    monkeypatch.setattr(sys, "frozen", True, raising=False)

    with pytest.raises(PDFEngineError) as excinfo:
        resolve_tectonic_engine_paths()

    assert type(excinfo.value) is PDFEngineError
    assert "Bundled Tectonic bundle is invalid: missing SHA256SUM" in str(excinfo.value)


@pytest.mark.usefixtures("clean_engine_env")
def test_windows_arm64_runs_the_bundled_x64_tectonic(monkeypatch, tmp_path):
    """Windows on Arm falls back to the x64 binary, which it runs by emulation."""
    monkeypatch.setattr("oeapp.services.pdf_engine.platform.system", lambda: "Windows")
    monkeypatch.setattr("oeapp.services.pdf_engine.platform.machine", lambda: "ARM64")
    monkeypatch.setattr("oeapp.services.pdf_engine.get_resource_path", lambda _: tmp_path)
    x64 = tmp_path / "binaries" / "windows" / "x86_64" / "tectonic.exe"
    x64.parent.mkdir(parents=True)
    x64.write_text("binary", encoding="utf-8")

    paths = resolve_tectonic_engine_paths()

    assert paths.binary_path == x64


@pytest.mark.usefixtures("clean_engine_env")
def test_windows_arm64_prefers_a_native_binary(monkeypatch, tmp_path):
    """A bundled native arm64 binary wins over the x64 fallback."""
    monkeypatch.setattr("oeapp.services.pdf_engine.platform.system", lambda: "Windows")
    monkeypatch.setattr("oeapp.services.pdf_engine.platform.machine", lambda: "ARM64")
    monkeypatch.setattr("oeapp.services.pdf_engine.get_resource_path", lambda _: tmp_path)
    for arch in ("x86_64", "arm64"):
        binary = tmp_path / "binaries" / "windows" / arch / "tectonic.exe"
        binary.parent.mkdir(parents=True)
        binary.write_text("binary", encoding="utf-8")

    paths = resolve_tectonic_engine_paths()

    assert paths.binary_path.parent.name == "arm64"
