#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
add_pano.py — добавляет режим PANO (панорамный режим без звука).

Исправления:
  - patch_settings_c: добавляет запятую после "spec_frame_ms"
  - patch_main_c: ищет AJ_PAG_ESPECTRO (не AJ_PAG_RADIO)
  - verify: проверяет AJ_PAG_ESPECTRO, AJ_PANO
"""

import argparse
import os
import re
import shutil
import sys

FILES = {
    "settings_h": "User/settings.h",
    "settings_c": "User/settings.c",
    "main_c": "User/main.c",
}

BACKUP_SUFFIX = ".bak_pano"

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
# settings.h
# ---------------------------------------------------------------------------

def patch_settings_h(dry_run=False):
    print("\n=== settings.h ===")
    path = FILES["settings_h"]
    src = read(path)

    if "SET_X_PANO" in src:
        print("  SET_X_PANO уже есть — пропускаю")
        return True

    pattern = re.compile(r"(\n\s*SET_X_N\s*\n\s*\}\s*settings_extra_id_t\s*;)")
    m = pattern.search(src)
    if not m:
        print("  ОШИБКА: не найден SET_X_N в enum settings_extra_id_t")
        return False

    insert = (
        "\n    /*\n"
        "     * PANO - панорамный режим без звука. 0=выкл, 1=вкл.\n"
        "     * Спектр/водопад работают, аудио-усилитель выключен.\n"
        "     */\n"
        "    SET_X_PANO,"
    )
    src = src[:m.start(1)] + insert + src[m.start(1):]

    if dry_run:
        print("  [dry-run] Будет добавлен SET_X_PANO перед SET_X_N")
        return True

    write(path, src)
    print("  SET_X_PANO добавлен перед SET_X_N")
    return True

# ---------------------------------------------------------------------------
# settings.c
# ---------------------------------------------------------------------------

def patch_settings_c(dry_run=False):
    print("\n=== settings.c ===")
    path = FILES["settings_c"]
    src = read(path)

    if '"pano"' in src:
        print("  \"pano\" уже есть — пропускаю")
        return True

    # Ищем "spec_frame_ms" и добавляем запятую + "pano"
    pattern = re.compile(r'("spec_frame_ms"\s*/\* SET_X_FPS_MS\s*\*/)(\s*\n)(\s*\}\s*;)')
    m = pattern.search(src)
    if not m:
        print("  ОШИБКА: не найден \"spec_frame_ms\" в k_extra_claves[]")
        return False

    # Добавляем запятую после "spec_frame_ms" и "pano" перед };
    insert = ",\n    \"pano\",             /* SET_X_PANO       */\n"
    src = src[:m.end(1)] + insert + src[m.end(1):]

    if dry_run:
        print("  [dry-run] Будет добавлен \"pano\" с запятой после \"spec_frame_ms\"")
        return True

    write(path, src)
    print("  \"pano\" добавлен в k_extra_claves[] (с запятой)")
    return True

# ---------------------------------------------------------------------------
# main.c
# ---------------------------------------------------------------------------

def patch_main_c(dry_run=False):
    print("\n=== main.c ===")
    path = FILES["main_c"]
    src = read(path)
    changed = False

    # --- 1. Переменные s_pano_on / s_pano_saved_spk ---
    if "s_pano_on" not in src:
        pattern = re.compile(r"(static uint8_t s_speaker_pa_enabled = 1U;)")
        m = pattern.search(src)
        if not m:
            print("  ОШИБКА: не найден s_speaker_pa_enabled")
            return False
        insert = (
            "\n/* PANO: панорамный режим без звука. Спектр/водопад работают,\n"
            " * аудио-усилитель выключен. См. SET_X_PANO. */\n"
            "static uint8_t s_pano_on = 0U;\n"
            "static uint8_t s_pano_saved_spk = 1U;  /* состояние звука до PANO */"
        )
        src = src[:m.end(1)] + insert + src[m.end(1):]
        changed = True
        print("  Переменные s_pano_on / s_pano_saved_spk добавлены")
    else:
        print("  s_pano_on уже есть")

    # --- 2. AJ_PANO в enum ajuste_id_t ---
    if "AJ_PANO" not in src:
        pattern = re.compile(r"(AJ_TEMA,\s*AJ_INFO,\s*AJ_IDIOMA,\s*AJ_QTH,\s*AJ_MANDO,\s*AJ_BD_ESPECTRO)(\s*\})")
        m = pattern.search(src)
        if not m:
            print("  ОШИБКА: не найден конец enum ajuste_id_t")
            return False
        src = src[:m.end(1)] + ", AJ_PANO" + src[m.end(1):]
        changed = True
        print("  AJ_PANO добавлен в enum ajuste_id_t")
    else:
        print("  AJ_PANO уже есть")

    # --- 3. Чтение в extras_leer() ---
    if "e->v[SET_X_PANO]" not in src:
        pattern = re.compile(r"(e->v\[SET_X_AGC\]\s*=\s*\(int32_t\)demod_am_get_agc_profile\(\);)")
        m = pattern.search(src)
        if not m:
            print("  ОШИБКА: не найден e->v[SET_X_AGC] в extras_leer()")
            return False
        insert = "\n    e->v[SET_X_PANO]       = (int32_t)s_pano_on;"
        src = src[:m.end(1)] + insert + src[m.end(1):]
        changed = True
        print("  Чтение SET_X_PANO добавлено в extras_leer()")
    else:
        print("  Чтение SET_X_PANO уже есть")

    # --- 4. Запись в extras_aplicar() ---
    if "EX_HAY(SET_X_PANO)" not in src:
        pattern = re.compile(r"(if\s*\(EX_HAY\(SET_X_AGC\)\)\s*\{[^}]*\})")
        m = pattern.search(src)
        if not m:
            print("  ОШИБКА: не найден блок EX_HAY(SET_X_AGC) в extras_aplicar()")
            return False
        insert = (
            "\n    if (EX_HAY(SET_X_PANO)) {\n"
            "        s_pano_on = (uint8_t)ex_rec(e->v[SET_X_PANO], 0, 1);\n"
            "        if (s_pano_on) {\n"
            "            s_pano_saved_spk = s_speaker_pa_enabled;\n"
            "            speaker_pa_set_enabled(0);\n"
            "        } else {\n"
            "            speaker_pa_set_enabled(s_pano_saved_spk);\n"
            "        }\n"
            "    }"
        )
        src = src[:m.end(1)] + insert + src[m.end(1):]
        changed = True
        print("  Запись SET_X_PANO добавлена в extras_aplicar()")
    else:
        print("  Запись SET_X_PANO уже есть")

    # --- 5. case AJ_PANO в ajuste_valor() ---
    if "case AJ_PANO:" not in src:
        pattern = re.compile(r"(case AJ_IDIOMA:\s*return idioma_nombre\(\);)")
        m = pattern.search(src)
        if not m:
            print("  ОШИБКА: не найден case AJ_IDIOMA в ajuste_valor()")
            return False
        insert = "\n    case AJ_PANO: return s_pano_on ? tr(\"Вкл.\", 0) : tr(\"Выкл.\", 0);"
        src = src[:m.end(1)] + insert + src[m.end(1):]
        changed = True
        print("  case AJ_PANO добавлен в ajuste_valor()")
    else:
        print("  case AJ_PANO уже есть")

    # --- 6. AJ_PANO в ajuste_pasos() ---
    if "case AJ_IDIOMA: case AJ_MANDO: case AJ_PANO:" not in src:
        pattern = re.compile(r"(case AJ_IDIOMA:\s*case AJ_MANDO:)(\s*return 2U;)")
        m = pattern.search(src)
        if not m:
            print("  ОШИБКА: не найден case AJ_IDIOMA: case AJ_MANDO: в ajuste_pasos()")
            return False
        src = src[:m.end(1)] + " case AJ_PANO:" + src[m.end(1):]
        changed = True
        print("  AJ_PANO добавлен в ajuste_pasos()")
    else:
        print("  AJ_PANO уже есть в ajuste_pasos()")

    # --- 7. case AJ_PANO в ajuste_ciclar() ---
    if "s_pano_on = s_pano_on ? 0U : 1U;" not in src:
        pattern = re.compile(r"(case AJ_TEMA:\s*tema_cambiar\(\);\s*break;)")
        m = pattern.search(src)
        if not m:
            print("  ОШИБКА: не найден case AJ_TEMA в ajuste_ciclar()")
            return False
        insert = (
            "\n    case AJ_PANO:\n"
            "        s_pano_on = s_pano_on ? 0U : 1U;\n"
            "        if (s_pano_on) {\n"
            "            s_pano_saved_spk = s_speaker_pa_enabled;\n"
            "            speaker_pa_set_enabled(0);\n"
            "        } else {\n"
            "            speaker_pa_set_enabled(s_pano_saved_spk);\n"
            "        }\n"
            "        settings_mark_dirty();\n"
            "        break;"
        )
        src = src[:m.end(1)] + insert + src[m.end(1):]
        changed = True
        print("  case AJ_PANO добавлен в ajuste_ciclar()")
    else:
        print("  case AJ_PANO уже есть в ajuste_ciclar()")

    # --- 8. Пункт в k_ajustes[] — после последнего AJ_PAG_ESPECTRO ---
    if "AJ_PAG_ESPECTRO, AJ_PANO" not in src:
        # Ищем все строки с AJ_PAG_ESPECTRO
        pattern = re.compile(r"(\{\s*T\([^)]*\),\s*AJ_PAG_ESPECTRO,\s*AJ_[A-Z_]+\s*\},)")
        matches = list(pattern.finditer(src))
        if not matches:
            print("  ОШИБКА: не найден ни один пункт AJ_PAG_ESPECTRO в k_ajustes[]")
            return False
        # Берём последний
        last = matches[-1]
        insert = "\n    { T(\"PANO\", 0), AJ_PAG_ESPECTRO, AJ_PANO },"
        src = src[:last.end(1)] + insert + src[last.end(1):]
        changed = True
        print("  Пункт PANO добавлен в k_ajustes[] (после последнего AJ_PAG_ESPECTRO)")
    else:
        print("  Пункт PANO уже есть в k_ajustes[]")

    # --- 9. Выключение звука в apply_demod_mode() ---
    if "if (s_pano_on) {" not in src:
        pattern = re.compile(r"(\n\s*/\* See s_settings_ready_for_autosave's comment)")
        m = pattern.search(src)
        if not m:
            print("  ОШИБКА: не найден конец apply_demod_mode()")
            return False
        insert = (
            "\n    /* PANO: если включён — выключаем звук, но оставляем DMA и спектр. */\n"
            "    if (s_pano_on) {\n"
            "        speaker_pa_set_enabled(0);\n"
            "    }"
        )
        src = src[:m.start(1)] + insert + src[m.start(1):]
        changed = True
        print("  Выключение звука добавлено в apply_demod_mode()")
    else:
        print("  Выключение звука уже есть в apply_demod_mode()")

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

    ok &= check("SET_X_PANO" in src_h, "settings.h: SET_X_PANO")
    ok &= check('"pano"' in src_c, "settings.c: \"pano\"")
    ok &= check("AJ_PANO" in src_m, "main.c: AJ_PANO")
    ok &= check("s_pano_on" in src_m, "main.c: s_pano_on")
    ok &= check("EX_HAY(SET_X_PANO)" in src_m, "main.c: EX_HAY(SET_X_PANO)")
    ok &= check("case AJ_PANO:" in src_m, "main.c: case AJ_PANO")
    ok &= check("AJ_PAG_ESPECTRO, AJ_PANO" in src_m, "main.c: пункт в k_ajustes[]")
    return ok

# ---------------------------------------------------------------------------
# MAIN
# ---------------------------------------------------------------------------

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true", help="только показать, что будет сделано")
    ap.add_argument("--rollback", action="store_true", help="откатить из .bak_pano")
    args = ap.parse_args()

    if not os.path.exists("User/main.c"):
        print("ОШИБКА: запускать из корня репозитория (рядом с Makefile)")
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

    if not patch_settings_h(dry_run=args.dry_run):
        sys.exit(1)
    if not patch_settings_c(dry_run=args.dry_run):
        sys.exit(1)
    if not patch_main_c(dry_run=args.dry_run):
        sys.exit(1)

    if not args.dry_run:
        if not verify():
            print("\nОШИБКА: проверка не прошла. Откат?")
            if input("Откатить? [y/N] ").lower() == "y":
                rollback()
            sys.exit(1)
        print("\n=== Готово ===")
        print("Соберите: make clean && make")
        print("Откат: python3 add_pano.py --rollback")
    else:
        print("\n=== [dry-run] Готово (файлы не изменены) ===")

if __name__ == "__main__":
    main()