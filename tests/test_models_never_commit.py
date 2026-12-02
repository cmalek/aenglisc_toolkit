"""Guards for ADR 0023 D6: models never own a transaction boundary."""

import ast
from pathlib import Path
from typing import Final

import pytest
from tests.conftest import UOW_EXEMPT_MODULES, UOW_GUARDED_MODULES

REPO: Final[Path] = Path(__file__).resolve().parent.parent
MODELS_DIR: Final[Path] = REPO / "oeapp" / "models"
FORBIDDEN_CALLS: Final[frozenset[str]] = frozenset(
    {
        "commit",
        "rollback",
        "close",
        "reset",
        "invalidate",
        "expunge_all",
        "begin",
        "begin_nested",
    }
)
ALLOWED_SERVICE_IMPORTS: Final[frozenset[str]] = frozenset({"logs", "glossary"})
GUARDED_IMPORT_PREFIXES: Final[tuple[str, ...]] = (
    "oeapp.commands",
    "oeapp.services",
    "oeapp.ui.dialogs",
)


def scan_source(source: str, filename: str = "<planted>") -> list[str]:
    """
    Return one ``file:line: reason`` string per forbidden transaction construct.

    Only direct syntax is matched: an attribute call such as
    ``session.commit()``, the string ``"COMMIT"``, a parameter named
    ``commit`` and imports from ``oeapp.services``. Indirection through
    ``getattr`` or ``functools.partial`` is not matched.
    """
    violations: list[str] = []
    for node in ast.walk(ast.parse(source)):
        where = f"{filename}:{getattr(node, 'lineno', 0)}"
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr in FORBIDDEN_CALLS
        ):
            violations.append(f"{where}: call to .{node.func.attr}()")
        elif isinstance(node, ast.Constant) and node.value == "COMMIT":
            violations.append(f"{where}: string constant 'COMMIT'")
        elif isinstance(node, ast.arg) and node.arg == "commit":
            violations.append(f"{where}: parameter named 'commit'")
        elif isinstance(node, ast.ImportFrom) and node.module:
            parts = node.module.split(".")
            if node.module == "oeapp.services":
                names = [a.name for a in node.names]
                if any(n not in ALLOWED_SERVICE_IMPORTS for n in names):
                    violations.append(f"{where}: import from oeapp.services")
            elif (
                parts[:2] == ["oeapp", "services"]
                and len(parts) > 2
                and parts[2] not in ALLOWED_SERVICE_IMPORTS
            ):
                violations.append(f"{where}: import from {node.module}")
        elif isinstance(node, ast.Import):
            violations.extend(
                f"{where}: import {a.name}"
                for a in node.names
                if a.name.startswith("oeapp.services.")
                and a.name.split(".")[2] not in ALLOWED_SERVICE_IMPORTS
            )
    return violations


def test_models_never_commit() -> None:
    """No model module commits, rolls back, closes or imports services."""
    violations: list[str] = []
    for path in sorted(MODELS_DIR.rglob("*.py")):
        if "alembic" in path.relative_to(MODELS_DIR).parts:
            continue
        rel = str(path.relative_to(REPO))
        violations.extend(scan_source(path.read_text(), rel))
    assert not violations, "\n".join(violations)


@pytest.mark.parametrize(
    "source",
    [
        "session.commit()\n",
        "session.rollback()\n",
        "session.close()\n",
        "session.reset()\n",
        "session.invalidate()\n",
        "session.expunge_all()\n",
        "session.begin()\n",
        "session.begin_nested()\n",
        "x = 'COMMIT'\n",
        "def f(commit=True):\n    pass\n",
        "from oeapp.services.autosave import AutosaveService\n",
        "from oeapp.services import migration\n",
    ],
)
def test_scan_catches_each_forbidden_construct(source: str) -> None:
    """Each planted construct yields exactly one violation naming file:line."""
    violations = scan_source(source, "planted.py")
    assert len(violations) == 1
    assert violations[0].startswith("planted.py:")


def test_scan_allows_logs_and_glossary_imports() -> None:
    """Imports of the logs and glossary services are permitted."""
    assert scan_source("from oeapp.services.logs import get_logger\n") == []
    assert scan_source("from oeapp.services import glossary\n") == []


def test_every_ui_unit_of_work_test_module_is_classified() -> None:
    """db_session test modules importing commands/services/dialogs are classified."""
    overlap = UOW_GUARDED_MODULES & UOW_EXEMPT_MODULES
    assert not overlap, f"in both sets: {sorted(overlap)}"
    unclassified = []
    for path in sorted((REPO / "tests").glob("test_*.py")):
        if path.stem in UOW_GUARDED_MODULES | UOW_EXEMPT_MODULES:
            continue
        text = path.read_text()
        if "db_session" not in text:
            continue  # the guard only applies to tests using db_session
        tree = ast.parse(text)
        for node in ast.walk(tree):
            names = []
            if isinstance(node, ast.ImportFrom) and node.module:
                names = [node.module]
            elif isinstance(node, ast.Import):
                names = [a.name for a in node.names]
            if any(
                n == p or n.startswith(p + ".")
                for n in names
                for p in GUARDED_IMPORT_PREFIXES
            ):
                unclassified.append(path.stem)
                break
    assert not unclassified, (
        "Add to UOW_GUARDED_MODULES or UOW_EXEMPT_MODULES in tests/conftest.py: "
        f"{unclassified}"
    )
