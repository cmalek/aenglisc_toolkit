"""Scan documentation for screenshot references (ADR 0036, D8)."""

from __future__ import annotations

import re
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from pathlib import Path

#: Matches an RST ``image``, ``figure`` or ``thumbnail`` directive line.
_DIRECTIVE_RE = re.compile(
    r"^\s*\.\.\s+(?:image|figure|thumbnail)::\s*(?P<path>\S*screenshot-[^\s/]+\.png)\s*$"
)

#: Matches a Markdown image whose target is a screenshot file.
_MARKDOWN_RE = re.compile(r"!\[[^\]]*\]\((?P<path>[^)\s]*screenshot-[^)\s/]+\.png)\)")


class DocReferenceScanner:
    """
    Find which docs reference which screenshot files.

    Only ``doc/source/**/*.rst`` and ``README.md`` are scanned; prose mentions
    are ignored because only image directives and Markdown images match.

    Args:
        repo_root: Repository root directory.

    """

    def __init__(self, repo_root: Path) -> None:
        """
        Store the repository root.

        Args:
            repo_root: Repository root directory.

        """
        #: Repository root directory.
        self.repo_root = repo_root

    def scan(self) -> dict[str, tuple[str, ...]]:
        """
        Map each referenced screenshot file name to its referencing docs.

        Returns:
            File name to sorted repo-relative doc paths.

        """
        found: dict[str, set[str]] = {}
        for path in self._doc_files():
            rel = path.relative_to(self.repo_root).as_posix()
            pattern = _MARKDOWN_RE if path.suffix == ".md" else _DIRECTIVE_RE
            for line in path.read_text(encoding="utf-8").splitlines():
                for match in pattern.finditer(line):
                    name = match.group("path").rsplit("/", 1)[-1]
                    found.setdefault(name, set()).add(rel)
        return {name: tuple(sorted(refs)) for name, refs in found.items()}

    def _doc_files(self) -> list[Path]:
        """
        List the documentation files to scan.

        Returns:
            Sorted RST files under ``doc/source`` plus ``README.md`` if present.

        """
        files = sorted((self.repo_root / "doc" / "source").glob("**/*.rst"))
        readme = self.repo_root / "README.md"
        if readme.is_file():
            files.append(readme)
        return files
