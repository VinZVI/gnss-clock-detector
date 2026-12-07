"""
Структурные тесты репозитория (Evaluator-слой).
Проверяют инварианты, которые должны выполняться всегда.

Запуск: uv run python scripts/structural_tests.py
"""

import ast
import pathlib
import re
import sys

if sys.stdout.encoding != "utf-8":
    sys.stdout.reconfigure(encoding="utf-8")

ERRORS: list[str] = []


def check(condition: bool, msg: str) -> None:
    if not condition:
        ERRORS.append(f"FAIL: {msg}")


# 1. AGENTS.md ≤ 100 строк
agents = pathlib.Path("AGENTS.md")
check(agents.exists(), "AGENTS.md не найден")
if agents.exists():
    n = len(agents.read_text(encoding="utf-8").splitlines())
    check(n <= 100, f"AGENTS.md {n} строк > 100 (Harness-правило: карта, не инструкция)")

# 2. Обязательные docs/
for doc in [
    "ARCHITECTURE.md",
    "ADR.md",
    "MODULE_MAP.md",
    "DATA_SOURCES.md",
    "ETL_PIPELINE.md",
    "API_REFERENCE.md",
]:
    check(pathlib.Path(f"docs/{doc}").exists(), f"docs/{doc} не найден")

# 3. Секреты защищены .gitignore
gitignore = pathlib.Path(".gitignore")
check(gitignore.exists(), ".gitignore не найден")
if gitignore.exists():
    gi = gitignore.read_text(encoding="utf-8")
    for secret in [".env", "db.sqlite3", ".token_cache"]:
        check(secret in gi, f"{secret} не защищён .gitignore")

# 4. Каждый модуль имеет docstring
src = pathlib.Path("src/gnss_clock")
if src.exists():
    for py in sorted(src.glob("*.py")):
        if py.name.startswith("_"):
            continue
        try:
            tree = ast.parse(py.read_text(encoding="utf-8"))
            has_doc = bool(
                tree.body
                and isinstance(tree.body[0], ast.Expr)
                and isinstance(tree.body[0].value, ast.Constant)
            )
            check(has_doc, f"{py.name}: нет docstring на уровне модуля")
        except SyntaxError:
            check(False, f"{py.name}: SyntaxError")

# 5. pyproject.toml содержит версию
pp = pathlib.Path("pyproject.toml")
check(pp.exists(), "pyproject.toml не найден")
if pp.exists():
    vm = re.search(r'version\s*=\s*"(\d+\.\d+\.\d+)"', pp.read_text(encoding="utf-8"))
    check(vm is not None, "Версия не найдена в pyproject.toml")

# 6. Обязательные артефакты v2.0 (Supabase RLS + GitHub Pages UI)
check(pathlib.Path("sql/supabase_rls.sql").exists(), "sql/supabase_rls.sql не найден")
check(pathlib.Path("web/index.html").exists(), "web/index.html не найден")
check(pathlib.Path("web/satellite.html").exists(), "web/satellite.html не найден")

print()
if ERRORS:
    for err in ERRORS:
        print(err)
    print(f"\n{len(ERRORS)} ошибок")
    sys.exit(1)
else:
    print("✓ Структурные тесты OK (0 ошибок)")
