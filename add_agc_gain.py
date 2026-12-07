#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
add_agc_gain.py — добавляет AGC GAIN (регулировку целевого уровня AGC).

Исправления:
  - patch_main_c: добавляет #include "agc.h" (если нет)
  - patch_settings_c: добавляет запятую после "pano" и "agc_gain"
  - patch_main_c: добавляет пункт в k_ajustes[] (после AJ_BD_ESPECTRO)
"""

import argparse
import os
import re
import shutil
import sys

FILES = {
    "agc_h": "User/agc.h",
    "agc_c": "User/agc.c",
    "settings_h": "User/settings.h",
    "settings_c": "User/settings.c",
    "main_c": "User/main.c",
}

BACKUP_SUFFIX = ".bak_agc"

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
# agc.h
# ---------------------------------------------------------------------------

def patch_agc_h(dry_run=False):
    print("\n=== agc.h ===")
    path = FILES["agc_h"]
    src = read(path)

    if "g_agc_target_mul" in src:
        print("  g_agc_target_mul уже есть — пропускаю")
        return True

    pattern = re.compile(r"(#define AGC_TARGET\s+18000\.0f\n)")
    m = pattern.search(src)
    if not m:
        print("  ОШИБКА: не найден #define AGC_TARGET")
        return False

    insert = (
        "\n/* Множитель целевого уровня AGC (0.5 .. 1.5). 1.0 = заводское значение.\n"
        " * Меняется через пункт меню AGC GAIN. */\n"
        "extern float g_agc_target_mul;\n"
    )
    src = src[:m.end(1)] + insert + src[m.end(1):]

    if dry_run:
        print("  [dry-run] Будет добавлен extern g_agc_target_mul")
        return True

    write(path, src)
    print("  extern g_agc_target_mul добавлен")
    return True

# ---------------------------------------------------------------------------
# agc.c
# ---------------------------------------------------------------------------

def patch_agc_c(dry_run=False):
    print("\n=== agc.c ===")
    path = FILES["agc_c"]
    src = read(path)

    if "g_agc_target_mul" in src:
        print("  g_agc_target_mul уже есть — пропускаю")
        return True

    pattern = re.compile(r"(float agc_bloque\()")
    m = pattern.search(src)
    if not m:
        print("  ОШИБКА: не найден agc_bloque()")
        return False

    insert = "float g_agc_target_mul = 1.0f;\n\n"
    src = src[:m.start(1)] + insert + src[m.start(1):]

    src = src.replace("ganan = AGC_TARGET * inv;",
                      "ganan = (AGC_TARGET * g_agc_target_mul) * inv;")

    if dry_run:
        print("  [dry-run] Будет добавлен g_agc_target_mul и множитель")
        return True

    write(path, src)
    print("  g_agc_target_mul добавлен, множитель в agc_bloque()")
    return True

# ---------------------------------------------------------------------------
# settings.h
# ---------------------------------------------------------------------------

def patch_settings_h(dry_run=False):
    print("\n=== settings.h ===")
    path = FILES["settings_h"]
    src = read(path)

    if "SET_X_AGC_GAIN" in src:
        print("  SET_X_AGC_GAIN уже есть — пропускаю")
        return True

    pattern = re.compile(r"(\n\s*SET_X_PANO,\s*\n)")
    m = pattern.search(src)
    if not m:
        print("  ОШИБКА: не найден SET_X_PANO")
        return False

    insert = "\n    SET_X_AGC_GAIN,     /* множитель AGC_TARGET, 50..150 (проценты) */\n"
    src = src[:m.end(1)] + insert + src[m.end(1):]

    if dry_run:
        print("  [dry-run] Будет добавлен SET_X_AGC_GAIN")
        return True

    write(path, src)
    print("  SET_X_AGC_GAIN добавлен")
    return True

# ---------------------------------------------------------------------------
# settings.c
# ---------------------------------------------------------------------------

def patch_settings_c(dry_run=False):
    print("\n=== settings.c ===")
    path = FILES["settings_c"]
    src = read(path)

    if '"agc_gain"' in src:
        print("  \"agc_gain\" уже есть — пропускаю")
        return True

    # Ищем "pano" (с запятой или без)
    pattern = re.compile(r'("pano"\s*/\* SET_X_PANO\s*\*/)(\s*\n)(\s*\}\s*;)')
    m = pattern.search(src)
    if not m:
        print("  ОШИБКА: не найден \"pano\" в k_extra_claves[]")
        return False

    # Добавляем запятую после "pano" и "agc_gain" перед };
    insert = ",\n    \"agc_gain\",         /* SET_X_AGC_GAIN   */\n"
    src = src[:m.end(1)] + insert + src[m.end(1):]

    if dry_run:
        print("  [dry-run] Будет добавлен \"agc_gain\" с запятой после \"pano\"")
        return True

    write(path, src)
    print("  \"agc_gain\" добавлен в k_extra_claves[] (с запятой)")
    return True

# ---------------------------------------------------------------------------
# main.c
# ---------------------------------------------------------------------------

def patch_main_c(dry_run=False):
    print("\n=== main.c ===")
    path = FILES["main_c"]
    src = read(path)
    changed = False

    # --- 0. #include "agc.h" ---
    if '#include "agc.h"' not in src:
        pattern = re.compile(r'(#include "demod_am.h")')
        m = pattern.search(src)
        if not m:
            print("  ОШИБКА: не найден #include \"demod_am.h\"")
            return False
        src = src[:m.end(1)] + '\n#include "agc.h"' + src[m.end(1):]
        changed = True
        print("  #include \"agc.h\" добавлен в main.c")
    else:
        print("  #include \"agc.h\" уже есть")

    # --- 1. AJ_AGC_GAIN в enum ajuste_id_t ---
    if "AJ_AGC_GAIN" not in src.split("}")[0]:
        pattern = re.compile(r"(AJ_TEMA,\s*AJ_INFO,\s*AJ_IDIOMA,\s*AJ_QTH,\s*AJ_MANDO,\s*AJ_BD_ESPECTRO,\s*AJ_PANO)(\s*\})")
        m = pattern.search(src)
        if not m:
            print("  ОШИБКА: не найден конец enum ajuste_id_t")
            return False
        src = src[:m.end(1)] + ", AJ_AGC_GAIN" + src[m.end(1):]
        changed = True
        print("  AJ_AGC_GAIN добавлен в enum ajuste_id_t")
    else:
        print("  AJ_AGC_GAIN уже есть в enum")

    # --- 2. Чтение в extras_leer() ---
    if "e->v[SET_X_AGC_GAIN]" not in src:
        pattern = re.compile(r"(e->v\[SET_X_PANO\]\s*=\s*\(int32_t\)s_pano_on;)")
        m = pattern.search(src)
        if not m:
            print("  ОШИБКА: не найден e->v[SET_X_PANO] в extras_leer()")
            return False
        insert = "\n    e->v[SET_X_AGC_GAIN]   = (int32_t)(g_agc_target_mul * 100.0f);"
        src = src[:m.end(1)] + insert + src[m.end(1):]
        changed = True
        print("  Чтение SET_X_AGC_GAIN добавлено в extras_leer()")
    else:
        print("  Чтение SET_X_AGC_GAIN уже есть")

    # --- 3. Запись в extras_aplicar() ---
    if "EX_HAY(SET_X_AGC_GAIN)" not in src:
        pattern = re.compile(r"(if\s*\(EX_HAY\(SET_X_PANO\)\)\s*\{[^}]*\})")
        m = pattern.search(src)
        if not m:
            print("  ОШИБКА: не найден блок EX_HAY(SET_X_PANO) в extras_aplicar()")
            return False
        insert = (
            "\n    if (EX_HAY(SET_X_AGC_GAIN)) {\n"
            "        g_agc_target_mul = (float)ex_rec(e->v[SET_X_AGC_GAIN], 50, 150) / 100.0f;\n"
            "    }"
        )
        src = src[:m.end(1)] + insert + src[m.end(1):]
        changed = True
        print("  Запись SET_X_AGC_GAIN добавлена в extras_aplicar()")
    else:
        print("  Запись SET_X_AGC_GAIN уже есть")

    # --- 4. case AJ_AGC_GAIN в ajuste_valor() ---
    if "case AJ_AGC_GAIN:" not in src:
        pattern = re.compile(r"(case AJ_PANO:\s*return s_pano_on \? tr\(\"Вкл\.\", 0\) : tr\(\"Выкл\.\", 0\);)")
        m = pattern.search(src)
        if not m:
            print("  ОШИБКА: не найден case AJ_PANO в ajuste_valor()")
            return False
        insert = (
            "\n    case AJ_AGC_GAIN: {\n"
            "        uint16_t pct = (uint16_t)(g_agc_target_mul * 100.0f + 0.5f);\n"
            "        aj_u2s(buf, pct);\n"
            "        uint8_t i = 0U;\n"
            "        while (buf[i] != '\\0') { i++; }\n"
            "        buf[i++] = '%'; buf[i] = '\\0';\n"
            "        return buf;\n"
            "    }"
        )
        src = src[:m.end(1)] + insert + src[m.end(1):]
        changed = True
        print("  case AJ_AGC_GAIN добавлен в ajuste_valor()")
    else:
        print("  case AJ_AGC_GAIN уже есть в ajuste_valor()")

    # --- 5. AJ_AGC_GAIN в ajuste_pasos() ---
    if "case AJ_AGC_GAIN: return 101U;" not in src:
        pattern = re.compile(r"(case AJ_IDIOMA:\s*case AJ_MANDO:\s*case AJ_PANO:)(\s*return 2U;)")
        m = pattern.search(src)
        if not m:
            print("  ОШИБКА: не найден case AJ_IDIOMA/MANDO/PANO в ajuste_pasos()")
            return False
        insert = "\n    case AJ_AGC_GAIN: return 101U;  /* 50..150 */"
        src = src[:m.end(1)] + insert + src[m.end(1):]
        changed = True
        print("  AJ_AGC_GAIN добавлен в ajuste_pasos()")
    else:
        print("  AJ_AGC_GAIN уже есть в ajuste_pasos()")

    # --- 6. case AJ_AGC_GAIN в ajuste_ciclar() ---
    if "g_agc_target_mul +=" not in src:
        pattern = re.compile(r"(case AJ_PANO:\s*\n\s*s_pano_on = s_pano_on \? 0U : 1U;.*?break;)", re.S)
        m = pattern.search(src)
        if not m:
            pattern = re.compile(r"(case AJ_TEMA:\s*tema_cambiar\(\);\s*break;)")
            m = pattern.search(src)
            if not m:
                print("  ОШИБКА: не найден case AJ_PANO или AJ_TEMA в ajuste_ciclar()")
                return False
        insert = (
            "\n    case AJ_AGC_GAIN:\n"
            "        g_agc_target_mul += 0.05f;\n"
            "        if (g_agc_target_mul > 1.5f) { g_agc_target_mul = 0.5f; }\n"
            "        settings_mark_dirty();\n"
            "        break;"
        )
        src = src[:m.end(1)] + insert + src[m.end(1):]
        changed = True
        print("  case AJ_AGC_GAIN добавлен в ajuste_ciclar()")
    else:
        print("  case AJ_AGC_GAIN уже есть в ajuste_ciclar()")

    # --- 7. Пункт в k_ajustes[] — после последнего AJ_PAG_PANTALLA ---
    if "AJ_PAG_PANTALLA, AJ_AGC_GAIN" not in src:
        pattern = re.compile(r"(\{\s*T\([^)]*\),\s*AJ_PAG_PANTALLA,\s*AJ_[A-Z_]+\s*\},)")
        matches = list(pattern.finditer(src))
        if not matches:
            print("  ОШИБКА: не найден ни один пункт AJ_PAG_PANTALLA в k_ajustes[]")
            return False
        last = matches[-1]
        insert = "\n    { T(\"AGC GAIN\", 0), AJ_PAG_PANTALLA, AJ_AGC_GAIN },"
        src = src[:last.end(1)] + insert + src[last.end(1):]
        changed = True
        print("  Пункт AGC GAIN добавлен в k_ajustes[] (после последнего AJ_PAG_PANTALLA)")
    else:
        print("  Пункт AGC GAIN уже есть в k_ajustes[]")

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
    src_h = read(FILES["settings_h"])
    src_c = read(FILES["settings_c"])
    src_m = read(FILES["main_c"])
    src_ah = read(FILES["agc_h"])
    src_ac = read(FILES["agc_c"])

    ok &= check("SET_X_AGC_GAIN" in src_h, "settings.h: SET_X_AGC_GAIN")
    ok &= check('"agc_gain"' in src_c, "settings.c: \"agc_gain\"")
    ok &= check("g_agc_target_mul" in src_ah, "agc.h: g_agc_target_mul")
    ok &= check("g_agc_target_mul" in src_ac, "agc.c: g_agc_target_mul")
    ok &= check("AJ_AGC_GAIN" in src_m, "main.c: AJ_AGC_GAIN")
    ok &= check("AJ_PAG_PANTALLA, AJ_AGC_GAIN" in src_m, "main.c: пункт в k_ajustes[]")
    ok &= check('#include "agc.h"' in src_m, "main.c: #include \"agc.h\"")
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

    if not patch_agc_h(dry_run=args.dry_run): sys.exit(1)
    if not patch_agc_c(dry_run=args.dry_run): sys.exit(1)
    if not patch_settings_h(dry_run=args.dry_run): sys.exit(1)
    if not patch_settings_c(dry_run=args.dry_run): sys.exit(1)
    if not patch_main_c(dry_run=args.dry_run): sys.exit(1)

    if not args.dry_run:
        if not verify():
            print("\nОШИБКА: проверка не прошла.")
            if input("Откатить? [y/N] ").lower() == "y":
                rollback()
            sys.exit(1)
        print("\n=== Готово ===")
        print("Соберите: make clean && make update")
        print("Откат: python3 add_agc_gain.py --rollback")
    else:
        print("\n=== [dry-run] Готово (файлы не изменены) ===")

if __name__ == "__main__":
    main()