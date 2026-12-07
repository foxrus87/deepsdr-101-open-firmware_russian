#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
localize_all.py — оркестратор: русификация + PANO + AGC GAIN.

Запускает по порядку:
  1. ru_localize.py      — русификация + шрифты + заглушки STANAG/HFDL
  2. add_pano.py         — PANO
  3. add_agc_gain.py     — AGC GAIN

После каждого шага проверяет ключевые маркеры.
В конце собирает make update.

Использование:
    python3 localize_all.py --dry-run
    python3 localize_all.py
    python3 localize_all.py --no-build
"""

import argparse
import os
import re
import subprocess
import sys

SCRIPTS = [
    ("ru_localize.py", "Русификация + шрифты + заглушки STANAG/HFDL"),
    ("add_pano.py", "PANO (панорамный режим)"),
    ("add_agc_gain.py", "AGC GAIN (регулировка AGC)"),
]

CHECKS = {
    "ru_localize.py": [
        ("User/fonts_data.c", "U+0410"),
        ("User/idioma.c", "ru_localize.py"),
        ("User/stanag_modo.c", "stanag_modo_start(void) { return 0; }"),
        ("User/hfdl_modo.c", "hfdl_modo_start(void) { return 0; }"),
    ],
    "add_pano.py": [
        ("User/settings.h", "SET_X_PANO"),
        ("User/settings.c", '"pano"'),
        ("User/main.c", "s_pano_on"),
        ("User/main.c", "AJ_PANO"),
        ("User/main.c", "AJ_PAG_ESPECTRO, AJ_PANO"),
    ],
    "add_agc_gain.py": [
        ("User/agc.h", "g_agc_target_mul"),
        ("User/agc.c", "g_agc_target_mul"),
        ("User/settings.h", "SET_X_AGC_GAIN"),
        ("User/settings.c", '"agc_gain"'),
        ("User/main.c", "AJ_AGC_GAIN"),
        ("User/main.c", "AJ_PAG_PANTALLA, AJ_AGC_GAIN"),
        ("User/main.c", '#include "agc.h"'),
    ],
}

def run(cmd, check=True):
    print(f"  $ {' '.join(cmd)}")
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.stdout:
        print(r.stdout)
    if r.stderr:
        print(r.stderr, file=sys.stderr)
    if check and r.returncode != 0:
        print(f"  ОШИБКА: команда вернула код {r.returncode}")
        sys.exit(1)
    return r

def check_markers(script):
    print(f"\n=== Проверка маркеров: {script} ===")
    ok = True
    for path, marker in CHECKS.get(script, []):
        if not os.path.exists(path):
            print(f"  ОШИБКА: файл не найден: {path}")
            ok = False
            continue
        with open(path, encoding="utf-8", errors="replace") as f:
            content = f.read()
        if marker in content:
            print(f"  OK: {path} содержит '{marker}'")
        else:
            print(f"  ОШИБКА: {path} НЕ содержит '{marker}'")
            ok = False
    return ok

def check_git_clean():
    r = subprocess.run(["git", "status", "--porcelain"], capture_output=True, text=True)
    lines = [l for l in r.stdout.split("\n") if l.strip() and not l.endswith(".py")]
    if lines:
        print("ВНИМАНИЕ: рабочее дерево не чистое. Изменения будут поверх:")
        for l in lines[:10]:
            print(f"  {l}")
        print("Рекомендуется: git checkout .")
    else:
        print("Дерево чистое (кроме .py-скриптов)")

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--no-build", action="store_true")
    args = ap.parse_args()

    if not os.path.exists("User/main.c"):
        print("ОШИБКА: запускать из корня репозитория")
        sys.exit(1)

    for script, desc in SCRIPTS:
        if not os.path.exists(script):
            print(f"ОШИБКА: скрипт не найден: {script}")
            print(f"  Он нужен для: {desc}")
            sys.exit(1)
        print(f"  Найден: {script} ({desc})")

    if args.dry_run:
        print("\n=== [dry-run] План ===")
        for script, desc in SCRIPTS:
            print(f"  1. python3 {script}  # {desc}")
        print("  2. Проверка маркеров после каждого шага")
        print("  3. make clean && make update")
        print("\nФайлы НЕ изменены.")
        return

    print("\n=== Проверка дерева ===")
    check_git_clean()

    for i, (script, desc) in enumerate(SCRIPTS, 1):
        print(f"\n{'='*60}")
        print(f"ШАГ {i}/{len(SCRIPTS)}: {desc}")
        print(f"{'='*60}")

        r = run([sys.executable, script], check=False)

        if r.returncode != 0:
            print(f"\nОШИБКА: {script} вернул код {r.returncode}")
            print("Сборка остановлена. Проверьте вывод выше.")
            sys.exit(1)

        if not check_markers(script):
            print(f"\nОШИБКА: маркеры после {script} не совпадают.")
            print("Сборка остановлена.")
            sys.exit(1)

    if not args.no_build:
        print(f"\n{'='*60}")
        print("СБОРКА: make clean && make update")
        print(f"{'='*60}")
        run(["make", "clean"], check=False)
        r = run(["make", "update"], check=False)

        if r.stdout:
            for line in r.stdout.split("\n"):
                if "update.bin:" in line or "libre" in line:
                    print(f"  >>> {line.strip()}")

        if r.returncode != 0:
            print("\nОШИБКА: сборка упала.")
            sys.exit(1)

        print("\n=== ГОТОВО ===")
        print("Прошивка: update.bin")
        print("Прошейте и проверьте:")
        print("  - Меню → Язык → Русский")
        print("  - Меню → Спектр → PANO")
        print("  - Меню → Экран → AGC GAIN")
    else:
        print("\n=== ГОТОВО (без сборки) ===")
        print("Соберите вручную: make clean && make update")

if __name__ == "__main__":
    main()