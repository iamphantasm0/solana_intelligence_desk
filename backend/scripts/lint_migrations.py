"""Expand-only migration linter (stdlib only).

Inspects only the body of ``upgrade()`` in every migration and fails on operations
that break the expand-only rule (no drops, renames or NOT NULL tightening), so any
image from the last few deploys keeps running against the current schema.

Usage: python scripts/lint_migrations.py [versions_dir]
"""

from __future__ import annotations

import ast
import re
import sys
from pathlib import Path

DEFAULT_DIR = Path(__file__).resolve().parent.parent / "migrations" / "versions"
DANGEROUS_SQL = re.compile(r"\b(DROP|RENAME|TRUNCATE)\b", re.IGNORECASE)


def _op_name(call: ast.Call) -> str | None:
    """Return ``name`` for a call shaped like ``op.name(...)``."""
    func = call.func
    if (
        isinstance(func, ast.Attribute)
        and isinstance(func.value, ast.Name)
        and func.value.id == "op"
    ):
        return func.attr
    return None


def _string_literals(node: ast.AST) -> list[str]:
    return [
        n.value for n in ast.walk(node) if isinstance(n, ast.Constant) and isinstance(n.value, str)
    ]


def _check_call(call: ast.Call) -> str | None:
    name = _op_name(call)
    if name is None:
        return None
    if name.startswith("drop_"):
        return f"op.{name} is not allowed in upgrade() (expand-only)"
    if name == "rename_table":
        return "op.rename_table is not allowed in upgrade() (expand-only)"
    if name == "alter_column":
        for kw in call.keywords:
            if kw.arg == "new_column_name":
                return "op.alter_column(new_column_name=...) renames a column (expand-only)"
            if (
                kw.arg == "nullable"
                and isinstance(kw.value, ast.Constant)
                and kw.value.value is False
            ):
                return "op.alter_column(nullable=False) tightens a column (expand-only)"
    if name == "execute":
        for lit in _string_literals(call):
            match = DANGEROUS_SQL.search(lit)
            if match:
                return f"op.execute SQL contains {match.group(1).upper()} (expand-only)"
    return None


def lint_file(path: Path) -> list[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    errors: list[str] = []
    for node in tree.body:
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef) and node.name == "upgrade":
            for stmt in node.body:
                for sub in ast.walk(stmt):
                    if isinstance(sub, ast.Call):
                        reason = _check_call(sub)
                        if reason:
                            errors.append(f"{path}:{sub.lineno}: {reason}")
    return errors


def main(argv: list[str]) -> int:
    versions = Path(argv[1]) if len(argv) > 1 else DEFAULT_DIR
    files = sorted(versions.glob("*.py"))
    errors: list[str] = []
    for f in files:
        errors.extend(lint_file(f))
    for e in errors:
        print(e)
    if errors:
        print(f"migration lint failed: {len(errors)} problem(s)", file=sys.stderr)
        return 1
    print(f"migration lint ok ({len(files)} file(s))")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
