#!/usr/bin/env python3
"""Build the Store and test MSIX packages from a PyInstaller output directory."""

from __future__ import annotations

import argparse
import enum
import glob
import os
import re
import shutil
import subprocess
import sys
import tempfile
import tomllib
from pathlib import Path
from string import Template
from xml.sax.saxutils import escape

from PIL import Image

#: Path to the project root directory
PROJECT_ROOT = Path(__file__).resolve().parents[1]
#: Manifest template with ``$``-style identity placeholders
TEMPLATE_PATH = PROJECT_ROOT / "packaging" / "msix" / "AppxManifest.xml.template"
#: Source logo for the Store tiles
LOGO_PATH = PROJECT_ROOT / "assets" / "logo.png"
#: Glob for the Windows SDK ``makeappx.exe`` on a build machine
SDK_BIN_GLOB = "C:/Program Files (x86)/Windows Kits/10/bin/*/x64/makeappx.exe"
#: Publisher suffix that lets Windows 11 install an unsigned test package
TEST_OID_SUFFIX = ", OID.2.25.311729368913984317654407730594956997722=1"
#: Tile file names and their pixel sizes
LOGO_SIZES = {
    "StoreLogo.png": 50,
    "Square44x44Logo.png": 44,
    "Square150x150Logo.png": 150,
}
#: Names an MSIX payload may not contain; ``makeappx`` fails with 0x8007007b.
#: They are reserved by the package format (OPC ``_rels`` parts, content types).
#: python-docx ships an unused unzipped template with them under
#: ``docx/templates/default-docx-template``; it opens ``default.docx`` instead.
RESERVED_PAYLOAD_NAMES = frozenset(
    {"[Content_Types].xml", "_rels", "AppxBlockMap.xml", "AppxSignature.p7x"}
)
#: Identity fields that must be real Store values, not stand-ins
_PLACEHOLDER_MARKERS = ("REPLACE", "PLACEHOLDER")


class Variant(enum.StrEnum):
    """Which package to build."""

    STORE = "store"
    TEST = "test"


def msix_version(project_version: str) -> str:
    """
    Convert a project version to a four-part MSIX version.

    Args:
        project_version: The ``X.Y.Z`` project version.

    Returns:
        The version with a trailing ``.0``.

    Raises:
        ValueError: If the version is not exactly three dotted digit groups.

    """
    if not re.fullmatch(r"\d+\.\d+\.\d+", project_version):
        msg = f"MSIX needs an X.Y.Z version, got: {project_version!r}"
        raise ValueError(msg)
    return f"{project_version}.0"


def render_manifest(  # noqa: PLR0913
    template: str,
    *,
    name: str,
    publisher: str,
    publisher_display_name: str,
    version: str,
    executable: str,
    variant: Variant,
) -> str:
    """
    Fill the manifest template for one package variant.

    Args:
        template: The manifest template text.

    Keyword Args:
        name: The Store package identity name.
        publisher: The Store publisher subject.
        publisher_display_name: The Store publisher display name.
        version: The four-part MSIX version.
        executable: The top-level executable file name.
        variant: Which package this manifest is for.

    Returns:
        The finished manifest XML.

    Raises:
        ValueError: If an identity value is empty or still a placeholder.

    """
    for label, value in (
        ("name", name),
        ("publisher", publisher),
        ("publisher_display_name", publisher_display_name),
    ):
        if not value or any(marker in value for marker in _PLACEHOLDER_MARKERS):
            msg = f"MSIX identity {label} is empty or a placeholder: {value!r}"
            raise ValueError(msg)
    if variant is Variant.TEST:
        name = f"{name}.Test"
        publisher = f"{publisher}{TEST_OID_SUFFIX}"
    values = {
        "name": name,
        "publisher": publisher,
        "publisher_display_name": publisher_display_name,
        "version": version,
        "executable": executable,
    }
    # Values land in attributes and element text, so escape &, <, > and quotes.
    return Template(template).substitute(
        {key: escape(value, {'"': "&quot;"}) for key, value in values.items()}
    )


def write_logos(source: Path, destination: Path) -> None:
    """
    Write the Store tile images derived from the app logo.

    Args:
        source: The source logo PNG.
        destination: The directory to write the tiles into.

    Side Effects:
        Creates ``destination`` and writes three PNG files into it.

    """
    destination.mkdir(parents=True, exist_ok=True)
    with Image.open(source) as image:
        for filename, size in LOGO_SIZES.items():
            image.convert("RGBA").resize((size, size), Image.Resampling.LANCZOS).save(
                destination / filename
            )


def find_makeappx() -> Path:
    """
    Locate ``makeappx``.

    Returns:
        ``$MAKEAPPX`` if set, otherwise the newest Windows SDK copy.

    Raises:
        FileNotFoundError: If neither is available.

    """
    env_path = os.environ.get("MAKEAPPX")
    if env_path:
        return Path(env_path)
    candidates = sorted(glob.glob(SDK_BIN_GLOB))  # noqa: PTH207
    if not candidates:
        msg = "makeappx not found: install the Windows SDK or set MAKEAPPX."
        raise FileNotFoundError(msg)
    return Path(candidates[-1])


def pack(app_dir: Path, manifest: str, output: Path, makeappx: Path) -> None:
    """
    Stage the app with a manifest and logos, then run ``makeappx pack``.

    Files are hard-linked into the staging directory where possible, so a
    multi-gigabyte app is not copied for each variant.

    Args:
        app_dir: The PyInstaller output directory.
        manifest: The finished manifest XML.
        output: The ``.msix`` file to write.
        makeappx: The ``makeappx`` executable.

    Side Effects:
        Writes ``output`` and a temporary staging directory.

    Raises:
        RuntimeError: If ``makeappx`` exits non-zero.

    """
    output.parent.mkdir(parents=True, exist_ok=True)
    # Stage beside the output so hard links stay on one volume
    # (CI has the repo on D: and the system temp directory on C:).
    with tempfile.TemporaryDirectory(prefix="msix-stage-", dir=output.parent) as tmp:
        stage = Path(tmp) / "stage"
        shutil.copytree(
            app_dir,
            stage,
            copy_function=_link_or_copy,
            ignore=lambda _dir, names: RESERVED_PAYLOAD_NAMES.intersection(names),
        )
        (stage / "AppxManifest.xml").write_text(manifest, encoding="utf-8")
        write_logos(LOGO_PATH, stage / "Assets")
        result = subprocess.run(
            [str(makeappx), "pack", "/d", str(stage), "/p", str(output), "/o"],
            capture_output=True,
            text=True,
            check=False,
        )
    if result.returncode != 0:
        msg = f"makeappx failed ({result.returncode}): {result.stdout}{result.stderr}"
        raise RuntimeError(msg)


def _link_or_copy(src: str, dst: str) -> None:
    """Hard-link ``src`` to ``dst``, falling back to a copy across volumes."""
    try:
        os.link(src, dst)
    except OSError:
        shutil.copy2(src, dst)


def _project_version() -> str:
    """Return ``[project].version`` from ``pyproject.toml``."""
    data = tomllib.loads((PROJECT_ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    return str(data["project"]["version"])


def _single_executable(app_dir: Path) -> str:
    """Return the only top-level ``.exe`` name in ``app_dir``."""
    executables = sorted(path.name for path in app_dir.glob("*.exe"))
    if len(executables) != 1:
        msg = f"expected exactly one top-level .exe in {app_dir}, found {executables}"
        raise SystemExit(msg)
    return executables[0]


def _identity_from_env() -> dict[str, str]:
    """Read the Store identity from the environment."""
    names = {
        "name": "MSIX_IDENTITY_NAME",
        "publisher": "MSIX_PUBLISHER",
        "publisher_display_name": "MSIX_PUBLISHER_DISPLAY_NAME",
    }
    missing = [var for var in names.values() if not os.environ.get(var)]
    if missing:
        msg = f"set these environment variables: {', '.join(missing)}"
        raise SystemExit(msg)
    return {key: os.environ[var] for key, var in names.items()}


def main(argv: list[str] | None = None) -> int:
    """
    Build the requested MSIX package variants.

    Args:
        argv: Command-line arguments; defaults to ``sys.argv``.

    Returns:
        The process exit code.

    Side Effects:
        Writes one ``.msix`` file per variant into ``--output-dir``.

    """
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--app-dir", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--variant", choices=["store", "test", "both"], default="both")
    args = parser.parse_args(argv)

    executable = _single_executable(args.app_dir)
    identity = _identity_from_env()
    version = msix_version(_project_version())
    template = TEMPLATE_PATH.read_text(encoding="utf-8")
    makeappx = find_makeappx()
    variants = list(Variant) if args.variant == "both" else [Variant(args.variant)]
    for variant in variants:
        manifest = render_manifest(
            template,
            version=version,
            executable=executable,
            variant=variant,
            **identity,
        )
        output = args.output_dir / f"aenglisc-toolkit-{variant.value}.msix"
        pack(args.app_dir, manifest, output, makeappx)
        print(f"Wrote {output}")  # noqa: T201
    return 0


if __name__ == "__main__":
    sys.exit(main())
