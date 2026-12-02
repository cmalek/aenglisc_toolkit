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


def _is_services(dotted: str) -> list[str] | None:
    """Return the parts after ``oeapp.services`` for a dotted name, else None."""
    parts = dotted.split(".")
    if parts[:2] == ["oeapp", "services"]:
        return parts[2:]
    return None


def _import_violation(node: ast.AST, package: str) -> str | None:
    """Return a reason if the import node reaches a forbidden service module."""
    if isinstance(node, ast.Import):
        for alias in node.names:
            rest = _is_services(alias.name)
            if rest is not None and (
                not rest or rest[0] not in ALLOWED_SERVICE_IMPORTS
            ):
                return f"import {alias.name}"
    elif isinstance(node, ast.ImportFrom):
        module = node.module or ""
        if node.level:
            base = package.split(".")[: len(package.split(".")) - node.level + 1]
            module = ".".join([*base, *([module] if module else [])])
        rest = _is_services(module)
        if rest is None and module == "oeapp":
            if any(a.name == "services" for a in node.names):
                return "import services from oeapp"
        elif rest is not None:
            if rest:
                if rest[0] not in ALLOWED_SERVICE_IMPORTS:
                    return f"import from {module}"
            elif any(a.name not in ALLOWED_SERVICE_IMPORTS for a in node.names):
                return f"import from {module}"
    return None


def scan_source(
    source: str, filename: str = "<planted>", package: str = "oeapp.models"
) -> list[str]:
    """
    Return one ``file:line: reason`` string per forbidden transaction construct.

    Only direct syntax is matched: an attribute call such as
    ``session.commit()``, the string ``"COMMIT"``, a parameter named
    ``commit`` and imports of ``oeapp.services`` (absolute or relative,
    resolved against ``package``). Indirection through ``getattr`` or
    ``functools.partial`` is not matched.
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
        elif reason := _import_violation(node, package):
            violations.append(f"{where}: {reason}")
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
        "from ..services.x import Y\n",
        "from .. import services\n",
        "from oeapp import services\n",
        "import oeapp.services\n",
        "import oeapp.services as s\n",
        "import oeapp.services.migration\n",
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
    assert scan_source("from ..services.logs import get_logger\n") == []
    assert scan_source("from ..services import glossary\n") == []
    assert scan_source("from .mixins import SaveDeleteMixin\n") == []


def _db_session_fixture_names() -> set[str]:
    """Return ``db_session`` plus conftest fixtures that transitively use it."""
    tree = ast.parse((REPO / "tests" / "conftest.py").read_text())
    deps = {
        n.name: {a.arg for a in n.args.args}
        for n in ast.walk(tree)
        if isinstance(n, ast.FunctionDef)
    }
    names = {"db_session"}
    while grown := {f for f, d in deps.items() if d & names} - names:
        names |= grown
    return names


def uses_db_session(source: str, fixture_names: set[str]) -> bool:
    """Return True if the test source requests a fixture that uses db_session."""
    words = {n.arg for n in ast.walk(ast.parse(source)) if isinstance(n, ast.arg)} | {
        d.id
        for n in ast.walk(ast.parse(source))
        if isinstance(n, ast.Name)
        for d in [n]
    }
    return bool(words & fixture_names) or "db_session" in source


def test_detector_follows_transitive_db_session_fixtures() -> None:
    """A test using only a fixture that wraps db_session still counts."""
    names = {"db_session", "sample_project"}
    assert uses_db_session("def test_a(sample_project):\n    pass\n", names)
    assert uses_db_session("def test_a(db_session):\n    pass\n", names)
    assert not uses_db_session("def test_a(tmp_path):\n    pass\n", names)
    assert "sample_project" in _db_session_fixture_names()
    assert "command_setup" in _db_session_fixture_names()


def test_every_ui_unit_of_work_test_module_is_classified() -> None:
    """db_session test modules importing commands/services/dialogs are classified."""
    overlap = UOW_GUARDED_MODULES & UOW_EXEMPT_MODULES
    assert not overlap, f"in both sets: {sorted(overlap)}"
    unclassified = []
    fixture_names = _db_session_fixture_names()
    for path in sorted((REPO / "tests").glob("test_*.py")):
        if path.stem in UOW_GUARDED_MODULES | UOW_EXEMPT_MODULES:
            continue
        text = path.read_text()
        if not uses_db_session(text, fixture_names):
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
