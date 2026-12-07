"""
Линтер архитектурных зависимостей (Evaluator-слой).
Проверяет, что ни один модуль не импортирует из слоя выше своего
и что все модули src/gnss_clock/ зарегистрированы в LAYERS.

Запуск: uv run python scripts/check_deps.py
"""

import ast
import pathlib
import sys

if sys.stdout.encoding != "utf-8":
    sys.stdout.reconfigure(encoding="utf-8")

LAYERS = {
    "config": 1,
    "db": 2,
    "utils": 3,
    "gps_time": 3,
    "parsers": 3,
    "status_parsers": 3,
    "detector": 4,
    "analytics": 4,
    "ftp_client": 5,
    "etl": 6,
    "cli": 6,
}

errors: list[str] = []
src = pathlib.Path("src/gnss_clock")

for pyfile in sorted(src.glob("*.py")):
    module = pyfile.stem
    if module.startswith("_"):
        continue
    if module not in LAYERS:
        errors.append(
            f"ОШИБКА [{pyfile.name}]: модуль не зарегистрирован в LAYERS (scripts/check_deps.py)."
        )
        continue

    my_layer = LAYERS[module]
    try:
        tree = ast.parse(pyfile.read_text(encoding="utf-8"))
    except SyntaxError as exc:
        errors.append(f"SyntaxError в {pyfile.name}: {exc}")
        continue

    for node in ast.walk(tree):
        if not isinstance(node, (ast.Import, ast.ImportFrom)):
            continue
        mod_str = getattr(node, "module", "") or ""
        imported_names = [a.name for a in getattr(node, "names", [])]

        if "flask" in mod_str.lower() or any(n.lower() == "flask" for n in imported_names):
            errors.append(f"ОШИБКА [{pyfile.name}]: импорт Flask запрещён в v2.0.")

        for dep, dep_layer in LAYERS.items():
            if dep == module:
                continue
            if dep in mod_str.split(".") or dep in imported_names:
                if dep_layer > my_layer:
                    errors.append(
                        f"ОШИБКА [{pyfile.name}] слой={my_layer}: "
                        f"импортирует '{dep}' (слой={dep_layer}). "
                        "Нарушение правила: слой N → только слои ≤ N."
                    )

if errors:
    print("\n".join(errors))
    sys.exit(1)

print(f"✓ Зависимости OK ({len(LAYERS)} модулей, 0 нарушений)")
