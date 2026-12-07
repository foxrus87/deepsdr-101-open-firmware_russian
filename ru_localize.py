#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
ru_localize.py — русификация прошивки DeepSDR-101.

Заменяет испанский на русский в строках интерфейса, добавляет
кириллические глифы в 4 шрифта, закрепляет русский в idioma.c/h,
отключает STANAG и HFDL (заглушки) для экономии Flash.

Идемпотентен: повторный запуск не портит уже переведённое.

Использование:
    python3 ru_localize.py --report-only     # только отчёт, ничего не менять
    python3 ru_localize.py                    # боевой запуск
    python3 ru_localize.py --force-fonts      # перегенерировать шрифты с нуля
"""

import argparse
import glob
import os
import re
import subprocess
import sys

try:
    from PIL import Image, ImageDraw, ImageFont
except ImportError:
    print("ОШИБКА: нужен Pillow. Установите: pip install Pillow")
    sys.exit(1)

# ---------------------------------------------------------------------------
# КОНФИГУРАЦИЯ
# ---------------------------------------------------------------------------

FONT_CONFIGS = [
    # (имя массива, путь к TTF, размер в px, ascent, descent, line_h)
    ("font_ui_11",  "/usr/share/fonts/truetype/dejavu/DejaVuSansCondensed.ttf",      11, 11, 3, 14),
    ("font_ui_14",  "/usr/share/fonts/truetype/dejavu/DejaVuSansCondensed.ttf",      15, 14, 4, 18),
    ("font_ui_14b", "/usr/share/fonts/truetype/dejavu/DejaVuSansCondensed-Bold.ttf", 15, 14, 4, 18),
    ("font_ui_18b", "/usr/share/fonts/truetype/dejavu/DejaVuSansCondensed-Bold.ttf", 19, 18, 5, 23),
]

# Кириллические codepoint'ы: Ё, А-Я, а-я, ё (66 штук)
CYR_CHARS = [0x0401] + list(range(0x0410, 0x0430)) + list(range(0x0430, 0x0450)) + [0x0451]

# Диапазоны, которые добавляются в font_ui_11_ranges
CYR_RANGES = [
    (0x0401, 0x0401, 117),   # Ё
    (0x0410, 0x044F, 118),   # А-я
    (0x0451, 0x0451, 182),   # ё
]

# ---------------------------------------------------------------------------
# СЛОВАРЬ ПЕРЕВОДОВ (испанский -> русский)
# Взят из старого ru_patch_deepsdr.py, с сокращениями для длинных строк.
# ---------------------------------------------------------------------------

TRANSLATIONS = {
    "AGC": "АРУ", "Ancho (BW)": "Полоса", "Notch": "Режектор",
    "Silenciador": "Шумодав", "Reducción": "Шумопод.", "Blanker": "Подав.помех",
    "Ganancia": "Усиление", "AGC de RF": "АРУ ВЧ", "Atenuador": "Аттен.",
    "Paleta": "Палитра", "Estilo": "Стиль", "Traza": "Линия", "Tema": "Тема",
    "Volumen": "Громк.", "Brillo": "Яркость", "Táctil": "Тачскрин",
    "BD en espectro": "дБ на спектре", "Calibrar táctil": "Калибр.тача",
    "Escala": "Шкала", "Autoescala": "Автошкала", "Zoom": "Масштаб",
    "Suavizado": "Сглаж.", "Contorno": "Контур", "Puente": "Мост",
    "Cascada": "Водопад", "Altavoz": "Динамик", "Muestreo": "Дискр.",
    "Filtro FM": "Фильтр ЧМ", "QTH": "Локатор", "Mando": "Энкодер",
    "Idioma": "Язык", "Reposo": "Сон", "Calibrar PPM": "Калибр.PPM",
    "Información": "О системе", "Desplazamiento": "Сдвиг RTTY",
    "Baudios": "Скор.Бод", "Inversión": "Инверсия", "Tono CW": "Тон CW",
    "Velocidad CW": "Скор.CW", "Autoenganche": "Автозахват",
    "Velocidad fax": "Скор.факса", "Hora por radio": "Радиочасы",
    "Radio": "Радио", "Pantalla": "Экран", "Espectro": "Спектр",
    "Digital": "Цифра", "Equipo": "Система", "Suave": "Мягкий",
    "Normal": "Норма", "Fuerte": "Сильный", "A saco": "Макс.",
    "Sin AGC": "Без АРУ", "Lenta": "Медл.", "Media": "Средн.", "Rápida": "Быстр.",
    "Base de datos de aviones": "База самолётов",
    "ICAO24.BIN, del disco a la zona alta de la flash": "ICAO24.BIN, с диска в верхнюю flash",
    "Abriendo...": "Открытие...", "Comprobando lo copiado...": "Проверка копии...",
    "Cargada: ": "Загружено: ", " bytes. Borrada del disco.": " байт. Удалено.",
    "No se pudo": "Ошибка", "No apagues la radio hasta que termine": "Не выключайте до конца",
    "arranca": "запуск", "grabada y arranca": "записано, запуск",
    "no hay aplicacion": "нет прошивки", "sin cabecera: ahi no hay imagen": "нет заголовка",
    "cabecera con longitud imposible": "неверная длина",
    "imagen incompleta o corrompida": "образ повреждён",
    "no se lee el volumen": "не читается том", "update.bin no cabe en la flash": "update.bin не влезает",
    "la cadena del fichero no cuadra": "ошибка цепочки",
    "no se pudo borrar": "не удалось стереть", "no se pudo grabar": "не удалось записать",
    "RDS - la FM que escuches": "RDS - текущая FM", "SOCORRO": "БЕДСТВИЕ",
    "todas las estaciones": "всем судам", "individual": "индивид.", "grupo": "группа",
    "zona geografica": "геогр.район", "individual automatico": "индивид.авто",
    "formato ?": "формат ?", "rutina": "обычный", "seguridad": "безопасн.",
    "urgencia": "срочность", "categoria ?": "категория ?", "incendio o explosion": "пожар/взрыв",
    "via de agua": "пробоина", "abordaje": "столкновение", "varada": "на мели",
    "escora, peligro de zozobrar": "крен, угроза", "hundimiento": "затопление",
    "sin gobierno, a la deriva": "потеря хода, дрейф", "sin especificar": "не указано",
    "abandono del buque": "оставление судна", "pirateria o robo": "пиратство",
    "hombre al agua": "человек за бортом", "naturaleza ?": "характер ?",
    "formato dudoso": "сомнит.формат", "de  MMSI ": "от  MMSI ",
    "SOCORRO: ": "БЕДСТВИЕ: ", "categoria: ": "категория: ", "a   MMSI ": "кому MMSI ",
    "fin: acuse pedido": "конец: запрос квит.", "fin: acuse dado": "конец: квит.дана",
    "fin: sin acuse": "конец: без квит.", "comprobacion correcta, ": "проверка ОК, ",
    "COMPROBACION MAL, ": "ОШИБКА ПРОВ., ", "formateado": "отформатирован",
    "escrito, no lo reconozco": "записан, не опознан", "lo leo, no lo grabo": "читается, нет записи",
    "la prueba no cuadra": "тест не совпал", "no se ve la flash": "flash не найдена",
    "el disco es pequeño": "диск мал", "apagado": "выкл.", "sin hora": "нет времени",
    "decodificando": "декодирование", "escuchando": "приём",
    "AIS (por la frecuencia, no por la señal)": "AIS (по частоте)",
    "14 kHz de GMSK: no caben en esta ventana": "14 кГц GMSK: не влезает",
    "ponlo en AIS, que si lo decodifica": "включите AIS",
    "escuchando...": "приём...", "llevo %d s (el WSPR pide 360)": "прошло %d с (WSPR 360)",
    "No se parece a nada que conozca": "Не похоже на известный сигнал",
    "No cuadra con ninguna firma": "Нет совпадений",
    "los numeros estan medidos, la tabla no los tiene": "параметры не в таблице",
    "Sin estructura medible": "Нет структуры",
    "ni tonos, ni ritmo, ni ciclo": "нет тонов, ритма, цикла", "por el ancho: %s": "по ширине: %s",
    "(varias cuadran: la señal no las separa)": "(несколько совпадений)",
    "y a ratos: %s": "иногда: %s",
    "*** %d señales a la vez: estrecha el filtro ***": "*** %d сигналов: сузьте фильтр ***",
    "ancho %d  centro %d  pico %d%%": "ширина %d  центр %d  пик %d%%",
    "tonos %d y %d  salto %d Hz": "тоны %d и %d  сдвиг %d Гц",
    "un solo tono o fase: no es FSK de dos": "один тон: не FSK",
    "simbolo %d,%d Bd  ~%d tonos": "символ %d,%d Бод  ~%d тонов",
    "%d,%d Bd   activo %d%%": "%d,%d Бод   актив. %d%%",
    "trama %d,%02d ms  calidad %d%%": "кадр %d,%02d мс  кач-во %d%%",
    "sin trama que se repita": "нет повтор. кадра",
    "ciclo %d,%d s  ocupa %d%%": "цикл %d,%d с  занимает %d%%",
    "sin ciclo (llevo %d s; WSPR pide 360)": "нет цикла (%d с; WSPR 360)",
    "192 kHz no cabe: vuelvo a 96": "192 кГц не влезает: возврат 96",
    "Analógico": "Аналог", "Imágenes": "Картинки", "Aeronáutica": "Авиа",
    "Amplitud modulada": "Ампл.мод.", "AM síncrona": "Синхр.АМ",
    "Sólo la banda alta": "SAM верх.", "Sólo la banda baja": "SAM нижн.",
    "Banda lateral alta": "Верхн.бок.", "Banda lateral baja": "Нижн.бок.",
    "FM estrecha": "Узкая ЧМ", "FM ancha": "Широкая ЧМ", "Escáner de tramo": "Сканер",
    "Telegrafía Morse": "Телеграф CW", "Teletipo en LSB": "Телетайп LSB",
    "Teletipo en USB": "Телетайп USB", "Avisos marítimos": "Мор.сводки",
    "Mapas del tiempo": "Карты погоды", "Fotos por radio": "Фото по радио",
    "Fotos por radio (FM)": "Фото (ЧМ)", "Texto dibujado": "Текст Hell",
    "Paquete AX.25": "Пакет AX.25", "AX.25 a 9600": "AX.25 9600",
    "Paquete de HF": "КВ-пакет", "Llamada marítima": "Мор.ЦИВ",
    "Digital de HF": "КВ цифра", "Datos de aviones": "Данные авиации",
    "Balizas de HF": "КВ-маяки", "Barcos": "Суда AIS",
    "Sondeos de HF": "КВ-зонды", "Charla en fase": "Чат PSK31",
    "Teletipo digital": "Цифр.телетайп", "Módem naval OTAN": "Модем НАТО",
    "¿Qué señal es?": "Что за сигнал?", "OL": "ДВ", "OM": "СВ",
    "Horaria": "Время", "CB": "CB", "FM OIRT": "УКВ OIRT",
    "Aérea": "Авиа", "Meteo": "Метео", "Marina": "Морской", "VHF alta": "УКВ верх.",
    "Aficionados": "Радиолюб.", "Radiodifusión": "Вещание", "Utilidades": "Служебные",
    "VHF/UHF": "УКВ/ДЦВ", "Marítimo 2": "Мор.2", "Aéreo 3": "Авиа 3",
    "Aéreo 3,4": "Авиа 3,4", "Marítimo 4": "Мор.4", "Aéreo 4,7": "Авиа 4,7",
    "Aéreo 5": "Авиа 5", "Marítimo 6": "Мор.6", "Aéreo 6": "Авиа 6",
    "Marítimo 8": "Мор.8", "Aéreo 9": "Авиа 9", "Aéreo 11": "Авиа 11",
    "Marítimo 12": "Мор.12", "Aéreo 13": "Авиа 13", "Marítimo 16": "Мор.16",
    "Aéreo 17": "Авиа 17", "buscando": "поиск", "Bandas": "Диапазоны",
    "Oscura": "Тёмная", "La de siempre, con el waterfall clásico": "Привычная с водопадом",
    "Contrastada": "Контраст", "Negro real y saltos mayores, para pleno sol": "Чёрный и яркий",
    "Ámbar": "Янтарь", "Grises cálidos, sin azul: para la noche": "Тёплый серый",
    "Fría": "Холодная", "Grises azulados, para luz de día": "Голубоватый",
    "Oliva": "Олива", "Verde oliva con tinta negra, tema claro": "Олива, светлая",
    "Naranja": "Оранж", "Naranja fuerte con tinta negra, tema claro": "Оранж, светлая",
    "Fósforo": "Фосфор", "Verde fósforo sobre negro, como un terminal": "Зелёный фосфор",
    "Chemistry": "Химия", "Papel blanco con tinta negra, para pantallas flojas": "Белая",
    "Lino": "Лён", "Blanco roto cálido, tema claro": "Тёплый белый",
    "Marfil": "Слон.кость", "Crema amarillento, tema claro": "Кремовый",
    "Arena": "Песок", "Beige tostado, tema claro": "Бежевый",
    "Pergamino": "Пергамент", "Crema envejecido, tema claro": "Старый крем",
    "Niebla": "Туман", "Gris azulado muy claro, tema claro": "Светло-серый",
    "Almendra": "Миндаль", "Crema rosado, tema claro": "Розово-крем",
    "Menta": "Мята", "Verde muy claro, tema claro": "Светло-зел.",
    "Cielo": "Небо", "Azul muy claro, tema claro": "Нежно-голуб.",
    "Trigo": "Пшеница", "Dorado pálido, tema claro": "Золотистый",
    "Porcelana": "Фарфор", "Blanco azulado, tema claro": "Голубовато-бел.",
    "Func": "Функц.", "Modo": "Режим", "Paso": "Шаг", "Ruido": "Шум", "Ajustes": "Настройки",
    "activo": "вкл.", "Apagado": "Выкл.", "Medio": "Средн.",
    "9600 NECESITA 96 kHz: MIRA RATE": "9600 НУЖНО 96 кГц: СМ.ЧАСТОТУ",
    "ponte en SAM": "включите SAM", "abre el margen": "расширьте полосу",
    "sin enganche": "нет захвата", "demasiado": "слишком много",
    "Muy rápida": "Оч.быстр.", "Muy lenta": "Оч.медл.",
    "Sensible": "Чувств.", "Firme": "Жёсткий", "fijo": "фикс.",
    "Activo": "Вкл.", "Activa": "Вкл.", "Apagada": "Выкл.",
    "Sin base": "Нет базы", "Unido": "Слитно", "Suelto": "Раздельно",
    "Relleno": "Заливка", "Línea": "Линия", "Blanca": "Белая",
    "Del color": "Палитра", "Mudo": "Без звука", "en SAM": "в SAM",
    "Invertido": "Реверс", "sin poner": "не задан", "Automático": "Авто",
    "Fijo en el tono": "Фикс.по тону", "Invertida": "Инверсия", "Huso": "Пояс",
    "Buscando la señal": "Поиск сигнала",
    "puede tardar 3 o 4 minutos": "3-4 минуты",
    "Buscando en todas": "Поиск по всем",
    "* mide la fase: no se compara con las demas": "* измеряет фазу",
    "Buscando el RDS": "Поиск RDS",
    "sintoniza una emisora de FM con el mando": "настройте FM энкодером",
    "Leyendo el RDS": "Чтение RDS",
    "la hora se manda una vez por minuto": "время раз в минуту",
    "codigo": "код", "Hora recibida - sin confirmar": "Время принято",
    " recibida - hace falta otra que cuadre": " принято - нужно ещё",
    " recibidas - hace falta que dos cuadren": " принято - нужно два",
    ", descartadas ": ", отброшено ", "Hora confirmada": "Время подтверждено",
    "en hora y anclado al segundo (la norma da +/-0,1 s)": "точно, +/-0,1 с",
    "el reloj ya esta en hora": "часы идут точно", "Ganancia ": "Усиление ",
    " - pulsa el mando para sintonizar": " - нажмите энкодер",
    "gira para sintonizar - pulsa para la ganancia": "вращайте - нажмите для усил.",
    "Tren de 1 Hz": "Импульсы 1 Гц", "Tren de 10 Hz": "Импульсы 10 Гц",
    "Manipulación irregular": "Неровная манип.", "Sin pulsos": "Нет импульсов",
    "Buscando RWM": "Поиск RWM",
    "sólo manda el borde de minuto, de :10 a :30": "метка минуты, :10-:30",
    "pulsa Aplicar: pone minuto y segundo, no la hora": "нажмите Применить: минуты и секунды",
    "de marca": "метки", "Se ha perdido - reintentando": "Потерян - повтор",
    "Leyendo la trama": "Чтение кадра", "marca": "метка", "ciclo": "цикл",
    "raras": "странные", "mal": "сбой",
    "Una trama buena - confirmando con la siguiente": "Кадр верный - ждём след.",
    "un minuto mas": "ещё минуту", "Hora recibida y confirmada": "Время подтверждено",
    "pulsa Aplicar para ponerla": "нажмите Применить",
    "No guardar": "Не сохранять", "BMP 24 bits": "BMP 24 бита",
    "BMP 16 bits": "BMP 16 бит", "Guardando 000": "Сохранение 000",
    "Fallo al guardar": "Ошибка записи", "BMP gris": "Ч/Б BMP",
    "tocar para empezar": "нажмите для старта", "barriendo": "сканирование",
    "libre": "пусто",
    "tu localizador: de aquí salen el aspa de los mapas y las distancias": "ваш локатор: метка и расстояния",
    "Aplicar": "Применить", "Salir": "Выход", "otra copia en curso": "идёт копирование",
    "BD.BIN mide cero": "BD.BIN пуст", "BD.BIN no cabe arriba": "BD.BIN не влезает",
    "no mido el disco": "диск не определяется", "disco mayor: formatea": "диск велик: формат.",
    "sin zona alta en el chip": "нет верхней области",
    "Bases de datos": "Базы данных",
    "BD.BIN, del disco a la zona alta de la flash": "BD.BIN в верхнюю flash",
    "Mapa del mundo": "Карта мира", "del pendrive a la flash": "с флешки во flash",
    "Copiado, pero el directorio no cuadra": "Скопировано, каталог не сходится",
    "Copiado, pero las sumas no cuadran": "Скопировано, суммы не сошлись",
    "Cargado, pero no se pudo borrar del disco": "Загружено, не удалено",
    "Versión": "Версия", "Micro": "М/К", "Puerto serie USB": "USB COM",
    "Temp. del chip": "Темп.чипа", "Batería": "Батарея", "Reloj": "Часы",
    "Modo DFU": "Режим DFU", "Formatear disco": "Формат.диск",
    "Flash externa": "Внешн.flash", "Nº de serie": "Серийный №",
    "Sist. ficheros": "Файл.сист.", "Formato": "Формат", "Mapa": "Карта",
    "Cascada en bucle": "Кольц.водопад", "Sitio para fotos": "Место для фото",
    "Cargar datos": "Загрузить базы", "Borrar el chip": "Стереть чип",
    "Acelerador IPA": "Ускор.IPA", "DMA de pantalla": "DMA экрана",
    "Bus pantalla": "Шина экрана", "Pendiente del bus": "Фронт шины",
    "Fotograma": "Кадр", "Vuelta del bucle": "Цикл",
    "Poll de pantalla": "Опрос экрана", "Tope de fotograma": "Бюджет кадра",
    "Carga de audio": "Нагрузка аудио", "Reparto del audio": "Баланс аудио",
    "Salud del audio": "Статус аудио", "Pila": "Стек",
    "Guardados": "Сохранения", "Al arrancar": "При запуске",
    "Reinicios": "Перезагрузки", "Cuadratura I/Q": "Квадратура I/Q",
    "Mult. zona 7": "Множ.зоны 7", "Espejo I/Q": "Зеркало I/Q",
    "Armónicos": "Гармоники", "USB del pincho": "USB-флешка",
    "Calibrar voltaje": "Калибр.вольт.", "Margen SAM": "Полоса SAM",
    "Choques de banda": "Конфл.полос", "0 tics perdidos": "0 потерь тиков",
    " PERDIDOS": " ПОТЕРЯНО", "cristal KO": "кварц неиспр.",
    "en hora: nunca": "время: не задано", "en hora hace ": "уст. ",
    " rapido": " спешат", " lento": " отстают",
    "el chip no lo dice": "чип не сообщает", "no se puede leer": "не читается",
    "dir ": "кат. ", " kB seguidos": " кБ подряд",
    "toca otra vez para borrarlo": "нажмите ещё раз",
    " puntos, ": " точек, ", " trazos": " контуров", " sin sitio": " не влезло",
    "  ·  tocar: borrar": "  ·  нажать: стереть", "sin ref. ": "нет опорн. ",
    "fuera: sube": "вне: выше", "fuera: baja": "вне: ниже",
    "BORRA TODO: confirma": "СТЕРЕТЬ ВСЁ: подтв.", "no se puede": "невозможно",
    " clusters": " кластеров", "borrando · ": "стирание · ",
    "tocar: borra TODO": "нажать: стереть ВСЁ", "Tocar otra vez": "Нажмите ещё раз",
    "Reiniciar en DFU": "Перезапуск DFU", "en curso": "выполняется",
    "hecho": "готово", "tocar: BD.BIN": "нажать: BD.BIN",
    "cargada · ": "загружено · ", " frec.": " част.", "cargada": "загружено",
    "rui": "шум", "fuga ": "утечка ", "emisora a ": "станция в ",
    " k del oscilador": " кГц от гетеродина", "GD32, parado": "GD32, стоп",
    "registro de fase": "регистр фазы", " - margen ": " - запас ",
    "sin usar": "не исп.", "168..189 \\u00b7 un toque": "168..189 · 1 нажатие",
    "midiendo...": "измерение...", "A/B: sin corregir": "A/B: без корр.",
    "A/B: corrigiendo": "A/B: с корр.", "sin LO": "нет ГПД",
    "ninguno": "нет", "ahi esta el conector": "там разъём",
    "no se mueve ninguna": "нет свободных ног", "nada en 26": "пусто на 26",
    "llega al USBFS": "доходит до USBFS", "eso no es un pincho": "это не флешка",
    "las dos": "обе", "pincho dentro \\u00b7 toca": "флешка вставлена · нажать",
    "no llega": "не доходит", "el PLLSAI no engancha": "PLLSAI без захвата",
    "sin reloj": "нет тактирования", "un toque lo enciende": "нажатие включает",
    "otro toque lo engancha": "ещё нажатие подключает", "desconectado": "отключено",
    "enchufa el cable al PC": "подключите кабель к ПК", "esperando": "ожидание",
    "abierto ": "открыто ", " huecos de audio": " пропусков аудио",
    " perdidos": " потеряно", "audio 48k + CAT": "аудио 48к + CAT",
    "CAT Kenwood TS-2000": "CAT Kenwood TS-2000", "en bucle": "в кольце",
    "desplazada": "со сдвигом", " puntos al panel por linea": " пикс. на панель",
    "Paso de sintonía": "Шаг настройки", "La radio sobre sí misma": "О приёмнике",
    "Modo de SSTV": "Режим SSTV", "HFDL de noche (bajo 10 MHz)": "HFDL ночь (<10 МГц)",
    "HFDL de día (sobre 10 MHz)": "HFDL день (>10 МГц)",
    "Anterior": "Назад", "Siguiente": "Далее", "Medir": "Измерить",
    "de la emisora": "от станции", "no hay": "нет",
    "usa WWV/BPM/MSF": "исп. WWV/BPM/MSF", "ahora": "сейчас", "Auto": "Авто",
    "lo mide del ritmo": "измеряет по ритму", "o de la cabecera": "или по заголовку",
    "hecho: lee y graba": "готово: чтение/запись",
    "espera: hay faena": "подождите: идёт работа", "no hay chip": "нет чипа",
    "borrado: vuelve el de serie": "стёрто: заводск.",
    "lo dijo una emisora": "получено от станции", "elige tu ciudad": "выберите город",
    "Borrar": "Стереть", "Vaciar": "Очистить", "Volver": "Назад",
    "kHz": "кГц", "MHz": "МГц", "Poner en hora": "Установка времени",
    "En punto": "Ровно 00 с", "Frecuencia de inicio": "Нач.частота",
    "Frecuencia final": "Кон.частота", "Frecuencia": "Частота",
    "teclea y elige la unidad": "введите и выберите единицу", "Hora": "Время",
    "HHMM. En punto: el toque es el cambio de minuto": "ЧЧММ. Ровно: смена минуты",
    "Ganancia de entrada": "Усиление входа",
    "PGA del códec · sólo para este modo": "PGA кодека · только этот режим",
    "PGA del códec · sólo para FM ancha": "PGA кодека · только шир.ЧМ",
    "PGA del códec, 0 a 47,5 dB": "PGA кодека, 0-47,5 дБ",
    "Reducción de ruido": "Шумоподавление",
    "cuánto se promedia entre fotogramas": "усреднение между кадрами",
    "Desplazamiento RTTY": "Сдвиг RTTY", "Tono de CW": "Тон CW",
    "Filtro de CW: ancho": "Фильтр CW: ширина", "Filtro: corte alto": "Фильтр: верх.срез",
    "Filtro: corte bajo": "Фильтр: нижн.срез", "Cambiar a LO / HI": "Перекл. НЧ/ВЧ",
    "Escala: límite alto": "Шкала: верх.предел", "Escala: límite bajo": "Шкала: нижн.предел",
    "TRAFICO": "ТРАФИК", "pon el reloj en hora": "установите часы",
    "luego ": "потом ", "buscando palabra": "поиск слова", "ultima hace ": "последн. ",
    "Necesitas grabar un mapa": "Нужно загрузить карту",
    "Hora\\tDesvío\\tCal.\\tMensaje\\tPaís": "Время\\tСдвиг\\tКач.\\tСообщ.\\tСтрана",
    "midiendo": "измерение", "Periodo\\tSeñal\\tCalidad": "Период\\tСигнал\\tКачество",
    "Indicativo\\tTipo\\tkHz\\tCal.\\tN": "Позывной\\tТип\\tкГц\\tКач.\\tN",
    "MMSI\\tNombre\\tPosición\\tVel\\tRumbo\\tN  (canal A)": "MMSI\\tИмя\\tКоорд.\\tСкор\\tКурс\\tN  (кан.A)",
    "MMSI\\tNombre\\tPosición\\tVel\\tRumbo\\tN  (canal B)": "MMSI\\tИмя\\tКоорд.\\tСкор\\tКурс\\tN  (кан.B)",
    "Hora\\tIndicativo\\tLoc.\\tdBm\\tDesvío\\tCal.": "Время\\tПозывной\\tЛок.\\tdBm\\tСдвиг\\tКач.",
    "Frec.": "Част.", "Bytes": "Байт", "Lista": "Список",
    "OACI\\tModelo\\tVuelo\\tPosición\\t": "ICAO\\tМодель\\tРейс\\tКоорд.\\t",
    "Ultimo": "Последн.",
    "Hora\\tHz\\tdB\\tDT\\tMensaje\\tkm\\tPaís": "Время\\tГц\\tdB\\tDT\\tСообщ.\\tкм\\tСтрана",
    "Aprende": "Обучить", "NO SE GUARDA: ": "НЕ СОХРАНЕНО: ",
    "PREPARANDO SITIO ": "ПОДГОТОВКА МЕСТА ", "GUARDANDO CAPTURA": "СОХРАНЕНИЕ СКРИНА",
    "GUARDANDO OTRA FOTO": "СОХРАНЕНИЕ ФОТО", "EL FAX YA SE GUARDA SOLO": "ФАКС СОХРАНЯЕТСЯ САМ",
    "NO CABE: YA HAY 999 CAPTURAS": "НЕТ МЕСТА: 999 СНИМКОВ",
    "NO CABE: ": "НЕТ МЕСТА: ", " (756 kB seguidos)": " (756 кБ подряд)",
    "hecho: chip en blanco": "готово: чип очищен", "LA CAPTURA SE HA CORTADO": "СНИМОК ПРЕРВАН",
    "GUARDADA ": "СОХРАНЕНО ", "¿Recolocar la imagen?": "Выровнять картинку?",
    "Pon la linea donde parte la carta": "Укажите линию разрыва",
    "Recolocando...": "Выравнивание...", "Si": "Да", "No": "Нет",
    "La carta se deja como esta": "Карта оставлена как есть",
    "Ahora no se puede: se esta guardando": "Сейчас нельзя: идёт запись",
    "No se ha podido recolocar": "Не удалось выровнять",
    "No se puede leer la carta": "Не удаётся прочитать карту",
    "Carta recolocada": "Карта выровнена",
    "Cortado: la carta queda a medias": "Прервано: карта наполовину",
    "Esperando el tono de arranque": "Ожидание старт.тона",
    "Señal de fase": "Сигнал фазирования", "Recibiendo": "Приём",
    "Parado": "Остановлено", "sin sitio": "нет места", "no guarda": "не пишет",
    "listo": "готов", "Sincroniza": "Синхр.",
    "Modo no soportado, VIS ": "Неподдерж.режим, VIS ", "Buscando el modo": "Поиск режима",
    "Esperando una imagen": "Ожидание картинки", "Empezar": "Старт",
    "Esperando señal": "Ожидание сигнала", "el de serie": "встроенная",
    "del fichero": "из файла", "no es un .map": "это не .map",
    "version que no conozco": "неизвестная версия",
    "la suma no cuadra": "ошибка контрольной суммы",
    "no cabe en la RAM": "не влезает в ОЗУ",
    "el fichero no tiene trazos": "в файле нет контуров",
    "el punto no se veria": "метка не видна", "hace ": "",
    " min": " мин назад", "no hay mapa guardado": "карта не загружена",
    "grabado": "записано", "la base de datos ocupa su sitio": "база на месте",
    "no cabe en la flash": "не влезает во flash",
    "el fichero no esta en el disco": "файла нет на диске",
    "la copia fallo": "сбой копирования", "copiado, pero no cuadra": "скопировано, не сходится",
    "grabado, pero no se pudo borrar del disco": "записано, не удалено",
    "no se sabe": "неизвестно", "Cl\\xC3\\xA1sica": "Классика",
    "Fuego": "Огонь", "Grises": "Ч/Б", "Cl\\xC3\\xA1sica verde": "Классич.зел.",
    "Humo": "Дым", "Templada": "Тёплая", "Viva": "Яркая",
    "F\\xC3\\xB3sforo": "Фосфор", "se puede escribir": "доступен для записи",
    "no es un FAT12": "не FAT12", "sector no es de 512": "сектор не 512",
    "cluster que no vale": "неверный кластер",
    "no hay 2 copias FAT": "нет 2 копий FAT", "FAT demasiado grande": "FAT слишком велика",
    "la FAT se queda corta": "FAT слишком мала", "datos sin alinear": "данные не выровнены",
    "volumen mas grande que el disco": "том больше диска",
    "sin mirar": "не проверено", "no hay zona arriba": "нет верхней области",
    "no encuentro el .BIN": "файл .BIN не найден", "el .BIN mide cero": "файл .BIN пуст",
    "el .BIN está troceado": "файл .BIN фрагментирован", "el .BIN está a medias": "файл .BIN неполон",
    "origen pisa destino": "источник перекрывает цель",
    "destino no permitido": "недопустимое назначение", "no cabe, hay ": "не влезает, есть ",
    "tocar": "нажать", "el disco está lleno": "диск заполнен",
    "directorio lleno": "каталог переполнен", "la cadena no cuadra": "ошибка цепочки",
    "ya tiene 200 trozos": "уже 200 фрагментов", "el fichero es de otro": "файл чужой",
    "formato no reconocido": "неизвестный формат", "sin identificar": "не опознано",
    "Largo": "Длинный", "Corto": "Короткий",
    "esta forma de onda solo se identifica": "этот сигнал только определяется",
    "midiendo el periodo de la trama...": "измерение периода кадра...",
    "ENGANCHADO. llenando ": "ЗАХВАТ. заполнение ", "ENGANCHADO. sondeos ": "ЗАХВАТ. зонды ",
    "preambulo ": "преамбула ", " (fondo ": " (фон ", ", umbral ": ", порог ",
    "-> es ruido, aqui no hay nada": "-> шум, сигнала нет",
    "-> algo hay, no llega": "-> слабый сигнал",
    "-> deberia enganchar": "-> должен захватить",
    "mejor a ": "лучше на ", " Hz, busco +-": " Гц, поиск +-",
    "cola ": "очередь ", " ms, pierde x": " мс, потерь x",
    "tramas ": "кадры ", " (buenas ": " (верных ", ")  barridos ": ")  проходов ",
    "trama ": "кадр ", "SI hay 106,67 ms aqui": "ЕСТЬ 106,67 мс",
    "quiza, muy flojo": "возможно, слабо",
    "no hay trama, pruebe otra frec": "нет кадра, смените частоту",
    "mejor preambulo ": "лучш.преамбула ", "  mejores sondeos ": "  лучш.зонды ",
    "%  nivel ": "%  уровень ", " bps, ": " бит/с, ", "largo": "длинный",
    "corto": "короткий", ", desvio ": ", сдвиг ", " seg, cuenta ": " с, счёт ",
    "sets ": "наборы ", " tira ": " сброс ", "bloques ": "блоки ",
    ", bits ": ", биты ", "  (fin)": "  (конец)", " ms la vuelta\\t": " мс цикл\\t",
    " ms poll, ": " мс опрос, ", " dibujo": " отрисовка",
    "solo ident.": "только опред.", "busca 4415": "поиск 4415",
    "pre ": "пре ", " fin": " кон", "busca ": "поиск ", "prueba ": "проба ",
    " llena ": " заполн ", "llena ": "заполн ", "sin trama": "нет кадра",
    "Nivel": "Уровень", "Marca": "Метка", "Sintonía": "Настройка",
    "Escala mín.": "Шкала мин.", "Escala máx.": "Шкала макс.",
    "Filtro mín.": "Фильтр мин.", "Filtro máx.": "Фильтр макс.",
    "SOBRECARGA": "ПЕРЕГРУЗКА", "MUDO": "БЕЗ ЗВУКА",
    "el giro se ha descolocado": "поворот сбился",
    "el fichero se acaba antes de tiempo": "файл оборвался",
    "la cadena del fichero se rompe": "цепочка файла разорвана",

}


# Строки, которые НЕ переводятся: диапазоны, аббревиатуры, числа, служебные.
# Скрипт их пропускает и не показывает в отчёте "не найдено".
IGNORE = set()
# Пустые и служебные
IGNORE.update(["", " ", ",", " --", " -> ", " ok"])
# Цифры
IGNORE.update([str(i) for i in range(10)])
# Радиолюбительские диапазоны
IGNORE.update([f"{n} m" for n in (2200, 630, 160, 120, 90, 80, 75, 60, 49, 41, 40,
                                   31, 30, 25, 22, 20, 19, 17, 16, 15, 13, 12, 11, 10,
                                   6, 2)])
# Аббревиатуры и протоколы
IGNORE.update(["ACS", "APRS", "APRS 70", "FAX 4", "FAX 8", "FAX 14",
               "FM", "NCO", "NDB", "RDS", "RTC", "SCAN", "SRAM", "TCM",
               "NAVTEX", "NAVTEX-N", "NAVTEX-HF", "SSTV 20", "SSTV 40",
               "Flash", "GQRX", "WebSDR"])
# Названия палитр
IGNORE.update(["Inferno", "Magma", "Plasma", "Turbo", "Viridis"])
# Режимы STANAG
IGNORE.update(["S4285", "S4415", "S4481", "S4529", "S4538"])
# ---------------------------------------------------------------------------
# УТИЛИТЫ
# ---------------------------------------------------------------------------

CYR_RE = re.compile(r'[\u0400-\u04FF]')

def has_cyrillic(s):
    return bool(CYR_RE.search(s))

def run(cmd):
    return subprocess.run(cmd, shell=True, capture_output=True, text=True)

# ---------------------------------------------------------------------------
# ШАГ 0: ПРОВЕРКА
# ---------------------------------------------------------------------------

def check_consistency():
    """Проверяет, что [N] в font_ui_*.h совпадает с [N] в fonts_data.c."""
    print("=== Шаг 0: проверка согласованности ===")
    fd = open("User/fonts_data.c", encoding="utf-8").read()
    ok = True
    for name, _, _, _, _, _ in FONT_CONFIGS:
        # В fonts_data.c
        m_bm = re.search(rf"const uint8_t {name}_bitmap\[(\d+)\]", fd)
        m_gl = re.search(rf"const gfx2_glyph_t {name}_glyphs\[(\d+)\]", fd)
        if not m_bm or not m_gl:
            print(f"  ОШИБКА: не найдены массивы {name} в fonts_data.c")
            ok = False
            continue
        # В .h
        h = open(f"User/{name}.h", encoding="utf-8").read()
        h_bm = re.search(rf"{name}_bitmap\[(\d+)\]", h)
        h_gl = re.search(rf"{name}_glyphs\[(\d+)\]", h)
        if not h_bm or not h_gl:
            print(f"  ОШИБКА: не найдены объявления {name} в {name}.h")
            ok = False
            continue
        if m_bm.group(1) != h_bm.group(1) or m_gl.group(1) != h_gl.group(1):
            print(f"  ОШИБКА: {name} рассогласован: .c=[{m_bm.group(1)}/{m_gl.group(1)}], .h=[{h_bm.group(1)}/{h_gl.group(1)}]")
            ok = False
        else:
            print(f"  {name}: OK ([{m_bm.group(1)}] / [{m_gl.group(1)}])")
    return ok

# ---------------------------------------------------------------------------
# ШАГ 1: ШРИФТЫ
# ---------------------------------------------------------------------------

def render_glyph_a4(font, ch):
    """Рендерит глиф в 4bpp, как описано в gfx2_font.h."""
    bbox = font.getbbox(ch)
    if bbox is None:
        return 0, 0, 0, 0, int(round(font.getlength(ch))), b""
    x0, y0, x1, y1 = bbox
    w, h = x1 - x0, y1 - y0
    if w <= 0 or h <= 0:
        return 0, 0, 0, 0, int(round(font.getlength(ch))), b""
    img = Image.new("L", (w, h), 0)
    ImageDraw.Draw(img).text((-x0, -y0), ch, fill=255, font=font)
    pixels = img.tobytes()
    stride = (w + 1) // 2
    out = bytearray(stride * h)
    for r in range(h):
        for c in range(w):
            a4 = pixels[r * w + c] >> 4
            out[r * stride + (c >> 1)] |= a4 if (c & 1) else (a4 << 4)
    return w, h, x0, y0, int(round(font.getlength(ch))), bytes(out)

def patch_fonts(force=False, report_only=False):
    print("\n=== Шаг 1: шрифты ===")
    fd_path = "User/fonts_data.c"
    fd = open(fd_path, encoding="utf-8").read()

    if "U+0410" in fd and not force:
        print("  Кириллица уже есть в fonts_data.c — пропускаю (--force-fonts для перегенерации)")
        return True

    if report_only:
        print("  [report-only] Шрифты БУДУТ обновлены (66 глифов × 4 шрифта + 3 диапазона)")
        print("  [report-only] Оценка прироста Flash: ~10-11 КБ")
        return True

    if force:
        print("  --force-fonts: откатываю шрифты из git...")
        run("git checkout HEAD -- User/fonts_data.c User/font_ui_11.h User/font_ui_14.h User/font_ui_14b.h User/font_ui_18b.h")
        fd = open(fd_path, encoding="utf-8").read()
    print("\n=== Шаг 1: шрифты ===")
    fd_path = "User/fonts_data.c"
    fd = open(fd_path, encoding="utf-8").read()

    if "U+0410" in fd and not force:
        print("  Кириллица уже есть в fonts_data.c — пропускаю (--force-fonts для перегенерации)")
        return True

    if force:
        print("  --force-fonts: откатываю шрифты из git...")
        run("git checkout HEAD -- User/fonts_data.c User/font_ui_11.h User/font_ui_14.h User/font_ui_14b.h User/font_ui_18b.h")
        fd = open(fd_path, encoding="utf-8").read()

    for name, ttf_path, px, ascent, descent, line_h in FONT_CONFIGS:
        print(f"  {name}: рендер 66 глифов из {os.path.basename(ttf_path)} {px}px...")
        font = ImageFont.truetype(ttf_path, px)

        # Найти массивы
        m_gl = re.search(rf"(const gfx2_glyph_t {name}_glyphs\[)(\d+)(\]\s*=\s*\{{)(.*?)(\}};)", fd, re.S)
        m_bm = re.search(rf"(const uint8_t {name}_bitmap\[)(\d+)(\]\s*=\s*\{{)(.*?)(\}};)", fd, re.S)
        if not m_gl or not m_bm:
            print(f"    ОШИБКА: не найдены массивы {name}")
            return False

        old_gl = [l for l in m_gl.group(4).strip().split("\n") if l.strip()]
        old_bm = bytes([int(x, 16) for x in re.findall(r"0x[0-9A-Fa-f]{2}", m_bm.group(4))])

        # Собираем новые глифы: старые без изменений + 66 новых
        new_bm = bytearray(old_bm)
        new_gl = list(old_gl)

        for i, cp in enumerate(CYR_CHARS):
            idx = 117 + i
            ch = chr(cp)
            w, h, bx, by, adv, gdata = render_glyph_a4(font, ch)
            entry = f"    {{ {len(new_bm):6d}, {w:3d}, {h:3d}, {bx:4d}, {by:4d}, {adv:3d} }}, /* {idx}: U+{cp:04X} '{ch}' */"
            new_bm.extend(gdata)
            new_gl.append(entry)

        # Записать bitmap
        bm_lines = ["    " + ", ".join(f"0x{b:02X}" for b in new_bm[i:i + 16]) + "," for i in range(0, len(new_bm), 16)]
        fd = fd[:m_bm.start()] + f"{m_bm.group(1)}{len(new_bm)}{m_bm.group(3)}\n" + "\n".join(bm_lines) + "\n};" + fd[m_bm.end():]

        # Записать glyphs
        m_gl = re.search(rf"(const gfx2_glyph_t {name}_glyphs\[)(\d+)(\]\s*=\s*\{{)(.*?)(\}};)", fd, re.S)
        fd = fd[:m_gl.start()] + f"{m_gl.group(1)}{len(new_gl)}{m_gl.group(3)}\n" + "\n".join(new_gl) + "\n};" + fd[m_gl.end():]

        # Обновить gfx2_font_t (n_ranges)
        fd = re.sub(rf"(const gfx2_font_t {name}\s*=\s*\{{\s*{name}_bitmap,\s*{name}_glyphs,\s*font_ui_11_ranges,\s*)\d+", r"\g<1>25", fd)

        # Обновить .h
        h_path = f"User/{name}.h"
        h = open(h_path, encoding="utf-8").read()
        h = re.sub(rf"({name}_bitmap\[)\d+(\])", rf"\g<1>{len(new_bm)}\2", h)
        h = re.sub(rf"({name}_glyphs\[)\d+(\])", rf"\g<1>{len(new_gl)}\2", h)
        if name == "font_ui_11":
            h = re.sub(r"(font_ui_11_ranges\[)\d+(\])", r"\g<1>25\2", h)
        # Обновить комментарий
        h = re.sub(r"117 glyphs, \d+ bytes de bitmap",
                   f"{len(new_gl)} glyphs, {len(new_bm)} bytes de bitmap", h)
        open(h_path, "w", encoding="utf-8").write(h)

    # Добавить 3 диапазона в font_ui_11_ranges
    m_rg = re.search(r"(const gfx2_range_t font_ui_11_ranges\[)(\d+)(\]\s*=\s*\{)(.*?)(\};)", fd, re.S)
    if not m_rg:
        print("  ОШИБКА: не найден font_ui_11_ranges")
        return False
    old_rg = [l for l in m_rg.group(4).strip().split("\n") if l.strip()]
    # Проверить, что кириллических диапазонов ещё нет
    if any("0x0401" in l for l in old_rg):
        print("  Диапазоны уже добавлены")
    else:
        new_rg = old_rg + [
            "    { 0x0401, 0x0401, 117 }, /* Ё */",
            "    { 0x0410, 0x044F, 118 }, /* А-я */",
            "    { 0x0451, 0x0451, 182 }, /* ё */",
        ]
        fd = fd[:m_rg.start()] + f"{m_rg.group(1)}{len(new_rg)}{m_rg.group(3)}\n" + "\n".join(new_rg) + "\n};" + fd[m_rg.end():]

    open(fd_path, "w", encoding="utf-8").write(fd)
    print("  Шрифты обновлены.")
    return True

# ---------------------------------------------------------------------------
# ШАГ 2: СТРОКИ
# ---------------------------------------------------------------------------

def patch_strings(report_only=False):
    print("\n=== Шаг 2: строки ===")
    pattern = re.compile(
        r'(\b(?:tr|T)\s*\(\s*")((?:\\.|[^"\\])*)("\s*,\s*)"(?:\\.|[^"\\])*"(\s*\))',
        re.S
    )
    stats = {"translated": 0, "already": 0, "not_found": []}
    files = sorted(glob.glob("User/*.c"))

    for path in files:
        src = open(path, encoding="utf-8", errors="replace").read()
        orig = src

        def repl(m):
            es = m.group(2)
            if has_cyrillic(es):
                stats["already"] += 1
                return m.group(0)
            if es in IGNORE:
                stats["ignored"] = stats.get("ignored", 0) + 1
                return m.group(0)
            if es in TRANSLATIONS:
                stats["translated"] += 1
                ru = TRANSLATIONS[es]
                return m.group(1) + ru + m.group(3) + "0" + m.group(4)
            stats["not_found"].append((path, es))
            return m.group(0)

        new_src = pattern.sub(repl, src)
        if new_src != orig and not report_only:
            open(path, "w", encoding="utf-8").write(new_src)

    print(f"  Переведено: {stats['translated']}")
    print(f"  Уже было переведено: {stats['already']}")
    print(f"  Пропущено (диапазоны/аббревиатуры): {stats.get('ignored', 0)}")
    print(f"  Не найдено в словаре: {len(stats['not_found'])}")
    if stats["not_found"]:
        print("\n  --- НЕ ПЕРЕВЕДЕНО ---")
        for path, es in stats["not_found"]:
            print(f"  {path}: \"{es}\"")
        if len(stats["not_found"]) > 50:
            print(f"  ... и ещё {len(stats['not_found']) - 50}")
        print("\n  Добавьте эти строки в TRANSLATIONS и запустите снова.")
    return stats

# ---------------------------------------------------------------------------
# ШАГ 3: IDIOMA
# ---------------------------------------------------------------------------

IDIOMA_C_NEW = '''#include "idioma.h"

/* Закреплено на русском — см. ru_localize.py. */

uint8_t idioma(void)
{
    return IDIOMA_ES;
}

void idioma_pon(uint8_t v)
{
    (void)v;
}

uint8_t idioma_alterna(void)
{
    return IDIOMA_ES;
}

const char *tr(const char *es, const char *en)
{
    (void)en;
    return es;
}

const char *idioma_nombre(void)
{
    return "\\xD0\\xA0\\xD1\\x83\\xD1\\x81\\xD1\\x81\\xD0\\xBA\\xD0\\xB8\\xD0\\xB9";
}
'''

def patch_idioma():
    print("\n=== Шаг 3: idioma.c/h ===")
    c = open("User/idioma.c", encoding="utf-8").read()
    if "ru_localize.py" in c:
        print("  Уже пропатчено — пропускаю")
        return
    open("User/idioma.c", "w", encoding="utf-8").write(IDIOMA_C_NEW)
    h = open("User/idioma.h", encoding="utf-8").read()
    h = re.sub(r"#define T\(es, en\)\s*\{\s*\(es\),\s*\(en\)\s*\}",
               "#define T(es, en) { (es), 0 }", h)
    open("User/idioma.h", "w", encoding="utf-8").write(h)
    print("  idioma.c/h пропатчены (русский закреплён)")

# ---------------------------------------------------------------------------
# ШАГ 4: STANAG / HFDL
# ---------------------------------------------------------------------------

STANAG_STUB = '''#include "stanag_modo.h"
uint8_t     stanag_modo_start(void) { return 0; }
void        stanag_modo_stop(void) {}
uint8_t     stanag_modo_activo(void) { return 0; }
void        stanag_modo_mete(const float *audio, uint16_t n) { (void)audio; (void)n; }
void        stanag_modo_poll(void) {}
void        stanag_modo_forma_pon(uint8_t f) { (void)f; }
uint8_t     stanag_modo_forma(void) { return 0; }
const char *stanag_modo_forma_txt(uint8_t f) { (void)f; return "OFF"; }
void        stanag_modo_borra(void) {}
uint8_t     stanag_modo_lineas(void) { return 0; }
const char *stanag_modo_linea(uint8_t i) { (void)i; return ""; }
const char *stanag_modo_estado_txt(void) { return "OFF"; }
uint32_t    stanag_modo_medidas(void) { return 0; }
uint32_t    stanag_modo_latido(void) { return 0; }
uint16_t    stanag_modo_periodo(void) { return 0; }
uint8_t     stanag_modo_encaja(void) { return 0; }
uint8_t     stanag_modo_demod(void) { return 0; }
uint8_t     stanag_modo_4415(void) { return 0; }
void        stanag_modo_vel_pon(uint8_t v) { (void)v; }
uint8_t     stanag_modo_vel(void) { return 0; }
uint8_t     stanag_modo_vel_n(void) { return 1; }
const char *stanag_modo_vel_txt(void) { return "-"; }
void        stanag_modo_entre_pon(uint8_t largo) { (void)largo; }
uint8_t     stanag_modo_entre(void) { return 0; }
const char *stanag_modo_entre_txt(void) { return "-"; }
void        stanag_modo_llenado(uint16_t *hechos, uint16_t *hacen) { if(hechos)*hechos=0; if(hacen)*hacen=0; }
void        stanag_modo_fmt_pon(uint8_t f) { (void)f; }
uint8_t     stanag_modo_fmt(void) { return 0; }
const char *stanag_modo_fmt_txt(void) { return "-"; }
uint8_t     stanag_modo_fmt_n(void) { return 1; }
'''

HFDL_STUB = '''#include "hfdl_modo.h"
uint8_t     hfdl_modo_start(void) { return 0; }
void        hfdl_modo_stop(void) {}
uint8_t     hfdl_modo_activo(void) { return 0; }
void        hfdl_modo_mete(const float *i_in, const float *q_in, uint32_t n) { (void)i_in; (void)q_in; (void)n; }
void        hfdl_modo_simbolo(float ih, float qh, float i_sym, float q_sym) { (void)ih; (void)qh; (void)i_sym; (void)q_sym; }
uint8_t     hfdl_modo_polaridad(void) { return 0; }
uint8_t     hfdl_modo_polaridad_lista(void) { return 0; }
void        hfdl_modo_poll(void) {}
uint32_t    hfdl_modo_simbolos_datos(void) { return 0; }
void        hfdl_modo_espia(float *i_out, float *q_out, uint32_t cap) { (void)i_out; (void)q_out; (void)cap; }
uint32_t    hfdl_modo_espia_n(void) { return 0; }
uint32_t    hfdl_modo_lineas(void) { return 0; }
const char *hfdl_modo_linea(uint32_t i) { (void)i; return ""; }
const char *hfdl_modo_linea_bytes(uint32_t i) { (void)i; return ""; }
const char *hfdl_modo_linea_crc(void) { return ""; }
uint8_t     hfdl_modo_pos(uint32_t i, int32_t *lat_e4, int32_t *lon_e4) { (void)i; (void)lat_e4; (void)lon_e4; return 0; }
uint32_t    hfdl_modo_aviones(void) { return 0; }
uint8_t     hfdl_modo_ident(uint32_t i, char *out, uint8_t tope) { (void)i; if(out && tope) out[0]=0; return 0; }
uint8_t     hfdl_modo_ficha(uint32_t i, char *out, uint8_t tope) { (void)i; if(out && tope) out[0]=0; return 0; }
void        hfdl_modo_borra(void) {}
uint8_t     hfdl_modo_senal(void) { return 0; }
uint8_t     hfdl_modo_porton_forzado(void) { return 0; }
void        hfdl_modo_embudo(uint32_t *a1, uint32_t *a2, uint32_t *m1) { if(a1)*a1=0; if(a2)*a2=0; if(m1)*m1=0; }
const char *hfdl_modo_estacion(void) { return ""; }
uint32_t    hfdl_modo_no_cupo(void) { return 0; }
uint32_t    hfdl_modo_no_cupo_7(void) { return 0; }
uint32_t    hfdl_modo_pisada(void) { return 0; }
uint32_t    hfdl_modo_buenas(void) { return 0; }
uint32_t    hfdl_modo_total(void) { return 0; }
uint32_t    hfdl_modo_rechazadas(void) { return 0; }
uint32_t    hfdl_modo_pos_sin_crc(void) { return 0; }
uint32_t    hfdl_modo_d1_vistos(void) { return 0; }
uint32_t    hfdl_modo_pos_huerfanas(void) { return 0; }
uint32_t    hfdl_modo_sin_renglon(void) { return 0; }
uint32_t    hfdl_modo_sin_armar(void) { return 0; }
uint32_t    hfdl_modo_prekeys_juntos(void) { return 0; }
uint32_t    hfdl_modo_prekeys_con_rafaga(void) { return 0; }
void        hfdl_modo_edad_prekey(uint32_t *min, uint32_t *max) { if(min)*min=0; if(max)*max=0; }
uint32_t    hfdl_modo_prekeys(void) { return 0; }
float       hfdl_modo_prekey_desvio(void) { return 0.0f; }
const uint8_t *hfdl_modo_ultimo_crudo(uint32_t *n) { if(n)*n=0; return 0; }
const uint8_t *hfdl_modo_ultima_carga(uint32_t *n) { if(n)*n=0; return 0; }
float       hfdl_modo_coherencia(void) { return 0.0f; }
uint8_t     hfdl_modo_estado(void) { return 0; }
void        hfdl_modo_datos(uint32_t *ud, uint32_t *pos) { if(ud)*ud=0; if(pos)*pos=0; }
void        hfdl_modo_nivel_cambiado(void) {}
'''

def patch_stanag_hfdl():
    print("\n=== Шаг 4: STANAG / HFDL заглушки ===")
    s = open("User/stanag_modo.c", encoding="utf-8").read()
    if "stanag_modo_start(void) { return 0; }" in s and len(s) < 2000:
        print("  stanag_modo.c уже заглушка")
    else:
        open("User/stanag_modo.c", "w", encoding="utf-8").write(STANAG_STUB)
        print("  stanag_modo.c → заглушка")
    h = open("User/hfdl_modo.c", encoding="utf-8").read()
    if "hfdl_modo_start(void) { return 0; }" in h and len(h) < 5000:
        print("  hfdl_modo.c уже заглушка")
    else:
        open("User/hfdl_modo.c", "w", encoding="utf-8").write(HFDL_STUB)
        print("  hfdl_modo.c → заглушка")

# ---------------------------------------------------------------------------
# MAIN
# ---------------------------------------------------------------------------

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--report-only", action="store_true", help="только отчёт, ничего не менять")
    ap.add_argument("--force-fonts", action="store_true", help="перегенерировать шрифты с нуля")
    args = ap.parse_args()

    if not os.path.exists("User/main.c"):
        print("ОШИБКА: запускать из корня репозитория (рядом с Makefile)")
        sys.exit(1)

    if not args.report_only:
        st = run("git status --porcelain")
        if st.stdout.strip():
            print("ПРЕДУПРЕЖДЕНИЕ: рабочее дерево не чистое. Изменения будут поверх.")
            print("Рекомендуется: git stash или git checkout .")
            if input("Продолжить? [y/N] ").lower() != "y":
                sys.exit(0)

    if not check_consistency():
        print("\nОШИБКА: шрифты рассогласованы. Сначала почините .h ↔ .c.")
        sys.exit(1)

    if not patch_fonts(force=args.force_fonts, report_only=args.report_only):
        sys.exit(1)

    stats = patch_strings(report_only=args.report_only)

    if not args.report_only:
        patch_idioma()
        patch_stanag_hfdl()

    print("\n=== ИТОГ ===")
    if args.report_only:
        print("Режим --report-only: файлы не изменены.")
    else:
        print("Готово. Соберите: make clean && make")
        print("Если Flash переполнен — проверьте, что заглушки применились.")

if __name__ == "__main__":
    main()
