"""Tests for the MSIX packaging script."""

from __future__ import annotations

import importlib.util
import stat
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest
from PIL import Image

PROJECT_ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = PROJECT_ROOT / "packaging" / "msix" / "AppxManifest.xml.template"


def _load_module():
    """Load ``scripts/build_msix.py`` without making ``scripts`` a package."""
    spec = importlib.util.spec_from_file_location(
        "build_msix", PROJECT_ROOT / "scripts" / "build_msix.py"
    )
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


build_msix = _load_module()

IDENTITY = {
    "name": "Example.AengliscToolkit",
    "publisher": "CN=00000000-0000-0000-0000-000000000000",
    "publisher_display_name": "Example Publisher",
    "version": "1.4.0.0",
    "executable": "Ænglisc Toolkit.exe",
}


def _render(variant):
    return build_msix.render_manifest(
        TEMPLATE.read_text(encoding="utf-8"), variant=variant, **IDENTITY
    )


def _identity(xml: str) -> dict[str, str]:
    root = ET.fromstring(xml)  # noqa: S314
    ns = "{http://schemas.microsoft.com/appx/manifest/foundation/windows10}"
    node = root.find(f"{ns}Identity")
    assert node is not None
    return dict(node.attrib)


def test_msix_version_appends_zero():
    """A project version becomes a four-part MSIX version."""
    assert build_msix.msix_version("1.4.0") == "1.4.0.0"


@pytest.mark.parametrize("bad", ["1.5.0-dev.1", "1.4", "1.4.0.0", "v1.4.0", ""])
def test_msix_version_rejects_dev_versions(bad):
    """Only exact ``X.Y.Z`` digits are accepted."""
    with pytest.raises(ValueError, match="version"):
        build_msix.msix_version(bad)


def test_store_manifest_has_the_store_identity_and_no_oid():
    """The Store variant keeps the reserved identity untouched."""
    identity = _identity(_render(build_msix.Variant.STORE))
    assert identity["Publisher"] == IDENTITY["publisher"]
    assert identity["Name"] == IDENTITY["name"]
    assert "OID." not in identity["Publisher"]
    assert identity["Version"] == "1.4.0.0"


def test_test_manifest_adds_the_oid_and_a_distinct_name():
    """The unsigned test variant can never share identity with the Store one."""
    identity = _identity(_render(build_msix.Variant.TEST))
    assert identity["Publisher"].endswith(build_msix.TEST_OID_SUFFIX)
    assert identity["Name"].endswith(".Test")


@pytest.mark.parametrize(
    "override",
    [
        {"name": ""},
        {"publisher": "CN=PLACEHOLDER"},
        {"publisher_display_name": "REPLACE ME"},
    ],
)
def test_render_rejects_placeholder_or_empty_identity(override):
    """A real Store identity is required; stand-ins never reach a package."""
    with pytest.raises(ValueError, match="identity"):
        build_msix.render_manifest(
            TEMPLATE.read_text(encoding="utf-8"),
            variant=build_msix.Variant.STORE,
            **{**IDENTITY, **override},
        )


def test_manifest_declares_the_required_capabilities():
    """Full trust plus unvirtualized AppData, and no registry virtualization."""
    xml = _render(build_msix.Variant.STORE)
    root = ET.fromstring(xml)  # noqa: S314
    tags = [element.tag.rsplit("}", 1)[-1] for element in root.iter()]
    assert "FileSystemWriteVirtualization" in tags
    assert "RegistryWriteVirtualization" not in tags
    capabilities = {
        element.attrib["Name"]
        for element in root.iter()
        if element.tag.endswith("}Capability")
    }
    assert capabilities == {"runFullTrust", "unvirtualizedResources"}
    virtualization = next(
        element
        for element in root.iter()
        if element.tag.endswith("FileSystemWriteVirtualization")
    )
    assert virtualization.text == "disabled"


def test_manifest_uses_an_ascii_application_id_and_the_executable():
    """``Application Id`` may not contain Æ; the executable name may."""
    root = ET.fromstring(_render(build_msix.Variant.STORE))  # noqa: S314
    application = next(e for e in root.iter() if e.tag.endswith("}Application"))
    assert application.attrib["Id"] == "App"
    assert application.attrib["Executable"] == "Ænglisc Toolkit.exe"


def test_write_logos_makes_the_three_sizes(tmp_path):
    """Store tiles are derived from the app logo at their pinned sizes."""
    source = tmp_path / "logo.png"
    Image.new("RGBA", (1024, 1024), (10, 20, 30, 255)).save(source)
    build_msix.write_logos(source, tmp_path / "Assets")
    sizes = {
        name: Image.open(tmp_path / "Assets" / name).size
        for name in ("StoreLogo.png", "Square44x44Logo.png", "Square150x150Logo.png")
    }
    assert sizes == {
        "StoreLogo.png": (50, 50),
        "Square44x44Logo.png": (44, 44),
        "Square150x150Logo.png": (150, 150),
    }


def test_pack_surfaces_makeappx_failure(tmp_path):
    """A failing ``makeappx`` raises with its own message."""
    fake = tmp_path / "makeappx"
    fake.write_text("#!/bin/sh\necho 'boom: bad manifest' >&2\nexit 1\n")
    fake.chmod(fake.stat().st_mode | stat.S_IEXEC)
    app_dir = tmp_path / "app"
    app_dir.mkdir()
    (app_dir / "app.exe").write_text("x")
    with pytest.raises(RuntimeError, match="boom: bad manifest"):
        build_msix.pack(app_dir, "<Package/>", tmp_path / "out.msix", fake)


def test_pack_stages_the_manifest_and_assets(tmp_path):
    """The staging directory holds the app, the manifest and the logos."""
    fake = tmp_path / "makeappx"
    log = tmp_path / "stage.txt"
    fake.write_text(
        f'#!/bin/sh\nls "$3" > {log}\ntouch "$5"\n'
    )
    fake.chmod(fake.stat().st_mode | stat.S_IEXEC)
    app_dir = tmp_path / "app"
    app_dir.mkdir()
    (app_dir / "app.exe").write_text("x")
    build_msix.pack(app_dir, "<Package/>", tmp_path / "out.msix", fake)
    staged = set(log.read_text().split())
    assert {"app.exe", "AppxManifest.xml", "Assets"} <= staged
    assert (tmp_path / "out.msix").exists()


def test_find_makeappx_honours_the_environment(tmp_path, monkeypatch):
    """``MAKEAPPX`` wins over any SDK lookup."""
    tool = tmp_path / "makeappx.exe"
    tool.write_text("x")
    monkeypatch.setenv("MAKEAPPX", str(tool))
    assert build_msix.find_makeappx() == tool


def test_find_makeappx_reports_when_missing(monkeypatch):
    """No env var and no Windows SDK is a clear error."""
    monkeypatch.delenv("MAKEAPPX", raising=False)
    monkeypatch.setattr(build_msix, "SDK_BIN_GLOB", "/nonexistent/*/x64/makeappx.exe")
    with pytest.raises(FileNotFoundError, match="makeappx"):
        build_msix.find_makeappx()


def test_main_requires_exactly_one_top_level_exe(tmp_path, monkeypatch):
    """Executable auto-detection refuses an ambiguous app directory."""
    app_dir = tmp_path / "app"
    app_dir.mkdir()
    (app_dir / "a.exe").write_text("x")
    (app_dir / "b.exe").write_text("x")
    monkeypatch.setenv("MSIX_IDENTITY_NAME", IDENTITY["name"])
    monkeypatch.setenv("MSIX_PUBLISHER", IDENTITY["publisher"])
    monkeypatch.setenv(
        "MSIX_PUBLISHER_DISPLAY_NAME", IDENTITY["publisher_display_name"]
    )
    with pytest.raises(SystemExit):
        build_msix.main(
            ["--app-dir", str(app_dir), "--output-dir", str(tmp_path / "o")]
        )


def test_identity_values_are_xml_escaped():
    """A publisher name such as ``Steward & Spark`` must not break the XML."""
    xml = build_msix.render_manifest(
        TEMPLATE.read_text(encoding="utf-8"),
        variant=build_msix.Variant.STORE,
        **{
            **IDENTITY,
            "publisher": 'CN="Q" & <X>',
            "publisher_display_name": "Steward & Spark",
        },
    )
    root = ET.fromstring(xml)  # noqa: S314
    ns = "{http://schemas.microsoft.com/appx/manifest/foundation/windows10}"
    assert root.find(f"{ns}Identity").attrib["Publisher"] == 'CN="Q" & <X>'
    assert root.find(f"{ns}Properties/{ns}PublisherDisplayName").text == (
        "Steward & Spark"
    )


def test_pack_leaves_out_names_the_package_format_reserves(tmp_path):
    """``[Content_Types].xml`` in the payload makes makeappx fail (0x8007007b)."""
    fake = tmp_path / "makeappx"
    log = tmp_path / "stage.txt"
    fake.write_text(f'#!/bin/sh\nfind "$3" -type f > {log}\ntouch "$5"\n')
    fake.chmod(fake.stat().st_mode | stat.S_IEXEC)
    app_dir = tmp_path / "app"
    (app_dir / "docx" / "tpl").mkdir(parents=True)
    (app_dir / "app.exe").write_text("x")
    (app_dir / "docx" / "tpl" / "[Content_Types].xml").write_text("x")
    (app_dir / "docx" / "tpl" / "keep.xml").write_text("x")
    build_msix.pack(app_dir, "<Package/>", tmp_path / "out.msix", fake)
    staged = log.read_text()
    assert "keep.xml" in staged
    assert "Content_Types" not in staged


def test_pack_leaves_out_opc_relationship_folders(tmp_path):
    """``_rels/.rels`` parts are reserved by the package format (makeappx 0x8007007b)."""
    fake = tmp_path / "makeappx"
    log = tmp_path / "stage.txt"
    fake.write_text(f'#!/bin/sh\nfind "$3" -type f > {log}\ntouch "$5"\n')
    fake.chmod(fake.stat().st_mode | stat.S_IEXEC)
    app_dir = tmp_path / "app"
    (app_dir / "tpl" / "word" / "_rels").mkdir(parents=True)
    (app_dir / "app.exe").write_text("x")
    (app_dir / "tpl" / "word" / "_rels" / "document.xml.rels").write_text("x")
    (app_dir / "tpl" / "word" / "document.xml").write_text("x")
    build_msix.pack(app_dir, "<Package/>", tmp_path / "out.msix", fake)
    staged = log.read_text()
    assert "document.xml" in staged
    assert "_rels" not in staged
