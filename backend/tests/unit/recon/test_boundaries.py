import ast
from pathlib import Path

import app.recon

FORBIDDEN = {
    "sqlalchemy",
    "fastapi",
    "httpx",
    "httpx2",
    "asyncpg",
    "openpyxl",
    "app.db",
    "app.api",
    "app.auth",
}


def _imports(path: Path) -> set[str]:
    names: set[str] = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            names.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            names.add(node.module)
    return names


def test_recon_has_no_db_http_or_excel_imports() -> None:
    package = Path(app.recon.__file__).parent
    found = {
        f"{path.name}: {name}"
        for path in package.rglob("*.py")
        for name in _imports(path)
        if any(name == bad or name.startswith(bad + ".") for bad in FORBIDDEN)
    }
    assert found == set()
