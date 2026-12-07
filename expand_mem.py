#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
expand_mem.py — увеличивает MEM.CSV с 4×15 до 8×20 (160 ячеек).

Меняет:
  - User/banco.h: BANCO_N 4->8, BANCO_MEM_N 15->20
  - User/main.c: k_banco_nombres[] (добавляет 4 имени)

Использование:
    python3 expand_mem.py --dry-run
    python3 expand_mem.py
    python3 expand_mem.py --rollback
"""

import argparse
import os
import re
import shutil
import sys

FILES = {
    "banco_h": "User/banco.h",
    "main_c": "User/main.c",
}

BACKUP_SUFFIX = ".bak_mem"

def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()

def write(path, content):
    with open(path, "w", encoding="utf-8") as f:
        f.write(content)

def backup(path):
    bak = path + BACKUP_SUFFIX
    if not os.path.exists(bak):
        shutil.copy2(path, bak)
        print(f"  Бэкап: {bak}")
    else:
        print(f"  Бэкап уже есть: {bak}")

def rollback():
    print("=== Откат из бэкапа ===")
    for path in FILES.values():
        bak = path + BACKUP_SUFFIX
        if os.path.exists(bak):
            shutil.copy2(bak, path)
            print(f"  Восстановлен: {path}")
        else:
            print(f"  Нет бэкапа для: {path}")

def check(condition, message):
    if not condition:
        print(f"  ОШИБКА: {message}")
        return False
    print(f"  OK: {message}")
    return True

# ---------------------------------------------------------------------------
# banco.h
# ---------------------------------------------------------------------------

def patch_banco_h(dry_run=False):
    print("\n=== banco.h ===")
    path = FILES["banco_h"]
    src = read(path)

    # Проверяем, не применено ли уже
    if "BANCO_N       8U" in src and "BANCO_MEM_N  20U" in src:
        print("  Уже 8×20 — пропускаю")
        return True

    # Меняем BANCO_N 4U -> 8U
    src_new = re.sub(r"(#define BANCO_N\s+)4U", r"\g<1>8U", src)
    if src_new == src:
        print("  ОШИБКА: не найден '#define BANCO_N 4U'")
        return False

    # Меняем BANCO_MEM_N 15U -> 20U
    src_new2 = re.sub(r"(#define BANCO_MEM_N\s+)15U", r"\g<1>20U", src_new)
    if src_new2 == src_new:
        print("  ОШИБКА: не найден '#define BANCO_MEM_N 15U'")
        return False

    if dry_run:
        print("  [dry-run] BANCO_N: 4U -> 8U, BANCO_MEM_N: 15U -> 20U")
        return True

    write(path, src_new2)
    print("  BANCO_N: 4U -> 8U, BANCO_MEM_N: 15U -> 20U")
    return True

# ---------------------------------------------------------------------------
# main.c — k_banco_nombres[]
# ---------------------------------------------------------------------------

def patch_main_c(dry_run=False):
    print("\n=== main.c ===")
    path = FILES["main_c"]
    src = read(path)
    changed = False

    # --- 1. k_banco_nombres[] — добавить 4 имени ---
    # Ищем "static const texto_t k_banco_nombres[BANCO_N] = { ... };"
    pattern = re.compile(r"(static const texto_t k_banco_nombres\[BANCO_N\]\s*=\s*\{)(.*?)(\};)", re.S)
    m = pattern.search(src)
    if not m:
        print("  ОШИБКА: не найден k_banco_nombres[]")
        return False

    body = m.group(2)
    # Считаем текущее количество элементов (по запятым)
    items = [x.strip() for x in body.split(",") if x.strip()]
    current_count = len(items)
    print(f"  k_banco_nombres[]: текущее количество элементов = {current_count}")

    if current_count >= 8:
        print("  k_banco_nombres[] уже >= 8 — пропускаю")
    else:
        # Добавляем недостающие имена (с 5 по 8)
        needed = 8 - current_count
        # Ищем последний элемент и добавляем после него
        # Проще: заменяем "};" на ",\n    T(\"Банк N\", 0) };" для каждого
        # Но нужно понять формат. Смотрим пример:
        # T("Банк 1", 0), T("Банк 2", 0), ...
        # Берём последний элемент и добавляем после него
        insert_lines = []
        for i in range(current_count + 1, 9):
            insert_lines.append(f'    T("Банк {i}", 0)')
        insert = ",\n" + ",\n".join(insert_lines) if insert_lines else ""
        new_body = body.rstrip()
        # Убираем последнюю запятую, если есть
        if new_body.endswith(","):
            new_body = new_body[:-1]
        new_body = new_body + insert
        src = src[:m.start(2)] + new_body + src[m.end(2):]
        changed = True
        print(f"  k_banco_nombres[]: добавлено {needed} имён (Банк 5..8)")

    # --- 2. BANCO_SCANNER — уже BANCO_N - 1, станет 7 ---
    if "#define BANCO_SCANNER  (BANCO_N - 1U)" in src:
        print("  BANCO_SCANNER = BANCO_N - 1U (станет 7) — OK")
    else:
        print("  ВНИМАНИЕ: BANCO_SCANNER не найден (возможно, не критично)")

    if dry_run:
        print("  [dry-run] main.c НЕ изменён")
        return True

    if changed:
        write(path, src)
        print("  main.c обновлён")
    else:
        print("  main.c без изменений")

    return True

# ---------------------------------------------------------------------------
# ПРОВЕРКА
# ---------------------------------------------------------------------------

def verify():
    print("\n=== Проверка ===")
    ok = True
    src_h = read(FILES["banco_h"])
    src_m = read(FILES["main_c"])

    ok &= check("BANCO_N       8U" in src_h, "banco.h: BANCO_N = 8U")
    ok &= check("BANCO_MEM_N  20U" in src_h, "banco.h: BANCO_MEM_N = 20U")

    # Проверяем k_banco_nombres[]
    pattern = re.compile(r"static const texto_t k_banco_nombres\[BANCO_N\]\s*=\s*\{(.*?)\};", re.S)
    m = pattern.search(src_m)
    if m:
        items = [x.strip() for x in m.group(1).split(",") if x.strip()]
        ok &= check(len(items) >= 8, f"main.c: k_banco_nombres[] >= 8 (сейчас {len(items)})")
    else:
        ok &= check(False, "main.c: k_banco_nombres[] не найден")

    return ok

# ---------------------------------------------------------------------------
# MAIN
# ---------------------------------------------------------------------------

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--rollback", action="store_true")
    args = ap.parse_args()

    if not os.path.exists("User/main.c"):
        print("ОШИБКА: запускать из корня репозитория")
        sys.exit(1)

    if args.rollback:
        rollback()
        sys.exit(0)

    print("=== Бэкап ===")
    if not args.dry_run:
        for path in FILES.values():
            backup(path)
    else:
        print("  [dry-run] бэкап не делается")

    if not patch_banco_h(dry_run=args.dry_run): sys.exit(1)
    if not patch_main_c(dry_run=args.dry_run): sys.exit(1)

    if not args.dry_run:
        if not verify():
            print("\nОШИБКА: проверка не прошла.")
            if input("Откатить? [y/N] ").lower() == "y":
                rollback()
            sys.exit(1)
        print("\n=== Готово ===")
        print("Соберите: make clean && make update")
        print("Откат: python3 expand_mem.py --rollback")
    else:
        print("\n=== [dry-run] Готово (файлы не изменены) ===")

if __name__ == "__main__":
    main()
