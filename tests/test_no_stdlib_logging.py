"""Guard: own code must log through structlog, not stdlib getLogger."""

import ast
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent / "oeapp"
_SKIP = (_ROOT / "services" / "logs.py", _ROOT / "models" / "alembic")


def find_stdlib_getlogger(source: str, filename: str) -> list[str]:
    """Return ``file:line`` for each stdlib ``getLogger`` use in *source*."""
    tree = ast.parse(source)
    aliases: set[str] = set()
    direct: set[str] = set()
    hits: list[str] = []
    nodes = list(ast.walk(tree))
    for node in nodes:
        if isinstance(node, ast.Import):
            aliases.update(
                a.asname or "logging"
                for a in node.names
                if a.name.split(".")[0] == "logging"
            )
        elif isinstance(node, ast.ImportFrom) and node.module == "logging":
            names = [a for a in node.names if a.name == "getLogger"]
            direct.update(a.asname or a.name for a in names)
            if names:
                hits.append(f"{filename}:{node.lineno}")
    for node in nodes:
        if isinstance(node, ast.Call):
            f = node.func
            if (
                isinstance(f, ast.Attribute)
                and f.attr == "getLogger"
                and isinstance(f.value, ast.Name)
                and f.value.id in aliases
            ) or (isinstance(f, ast.Name) and f.id in direct):
                hits.append(f"{filename}:{node.lineno}")
    return sorted(set(hits))


def test_oeapp_has_no_stdlib_getlogger():
    hits: list[str] = []
    for path in sorted(_ROOT.rglob("*.py")):
        if any(path == s or s in path.parents for s in _SKIP):
            continue
        hits += find_stdlib_getlogger(path.read_text(), f"{path}")
    assert not hits, f"stdlib getLogger used: {hits}"


def test_guard_detects_violations():
    assert (
        len(find_stdlib_getlogger('import logging\nlogging.getLogger("x")\n', "a")) == 1
    )
    assert (
        len(find_stdlib_getlogger('import logging as lg\nlg.getLogger("x")\n', "a"))
        == 1
    )
    assert len(find_stdlib_getlogger("from logging import getLogger\n", "a")) == 1
    dotted = 'import logging.handlers\nlogging.getLogger("x")\n'
    assert len(find_stdlib_getlogger(dotted, "a")) == 1
    clean = "import structlog\nstructlog.get_logger('x')\n"
    assert find_stdlib_getlogger(clean, "a") == []
