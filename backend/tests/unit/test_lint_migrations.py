import importlib.util
import sys
from pathlib import Path
from types import ModuleType

SCRIPTS = Path(__file__).resolve().parents[2] / "scripts"


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("lint_migrations", SCRIPTS / "lint_migrations.py")
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules["lint_migrations"] = mod
    spec.loader.exec_module(mod)
    return mod


lint = _load()


def _run(tmp_path: Path, upgrade: str, downgrade: str = "pass") -> list[str]:
    body = "\n".join(f"    {line}" for line in upgrade.splitlines())
    down = "\n".join(f"    {line}" for line in downgrade.splitlines())
    src = "\n".join(
        [
            "from alembic import op",
            "import sqlalchemy as sa",
            "",
            "def upgrade():",
            body,
            "",
            "def downgrade():",
            down,
            "",
        ]
    )
    f = tmp_path / "0002_x.py"
    f.write_text(src, encoding="utf-8")
    result: list[str] = lint.lint_file(f)
    return result


def test_drop_in_upgrade_fails(tmp_path: Path) -> None:
    errors = _run(tmp_path, 'op.drop_table("t")')
    assert len(errors) == 1
    assert ":5:" in errors[0] and "drop_table" in errors[0]


def test_drop_in_downgrade_allowed(tmp_path: Path) -> None:
    assert (
        _run(
            tmp_path, 'op.add_column("t", sa.Column("c", sa.Integer()))', 'op.drop_column("t", "c")'
        )
        == []
    )


def test_alter_column_not_null_fails(tmp_path: Path) -> None:
    assert _run(tmp_path, 'op.alter_column("t", "c", nullable=False)')
    assert _run(tmp_path, 'op.alter_column("t", "c", new_column_name="d")')
    assert _run(tmp_path, 'op.alter_column("t", "c", nullable=True)') == []


def test_rename_fails(tmp_path: Path) -> None:
    assert _run(tmp_path, 'op.rename_table("a", "b")')


def test_execute_drop_sql_fails(tmp_path: Path) -> None:
    assert _run(tmp_path, 'op.execute("drop table t")')
    assert _run(tmp_path, 'op.execute("TRUNCATE t")')
    assert _run(tmp_path, 'op.execute("ALTER TABLE a RENAME TO b")')
    assert _run(tmp_path, 'op.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm")') == []


def test_real_migrations_pass() -> None:
    versions = Path(__file__).resolve().parents[2] / "migrations" / "versions"
    assert list(versions.glob("*.py"))
    assert lint.main(["lint_migrations.py", str(versions)]) == 0
