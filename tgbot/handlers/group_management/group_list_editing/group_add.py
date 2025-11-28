__all__ = ["register_group_add"]

import io
import re
import asyncio
import aiohttp
import requests

import openpyxl
from aiogram import types
from aiogram.dispatcher import FSMContext
from loguru import logger

import tgbot.keyboards.reply as rkb
from tgbot.filters.user_type import UserTypeFilter
from tgbot.misc.process_student import process_student
from tgbot.misc.states import GroupAddStates
from tgbot.models.database_instance import db
from tgbot.misc.decorators.log_decorator import log_and_send_message


def normalize_group_name_for_search(name: str) -> str:
    """Нормализует название группы для поиска: убирает скобки и их содержимое, приводит к верхнему регистру."""
    if not name:
        return ""
    # Убираем все что в скобках (включая скобки)
    normalized = re.sub(r'\s*\([^)]*\)\s*', '', str(name))
    # Убираем лишние пробелы и приводим к верхнему регистру
    normalized = ' '.join(normalized.split()).upper()
    return normalized.strip()


def find_sheet_by_group_name_ignore_brackets(workbook, group_name: str):
    """Находит название листа в workbook по названию группы, игнорируя содержимое в скобках.
    
    Возвращает строку с названием листа или None, если не найден.
    """
    # Нормализуем название группы
    normalized_group = normalize_group_name_for_search(group_name)
    logger.info(f"Нормализованное название группы: '{normalized_group}'")
    
    # Сначала пробуем точное совпадение
    if group_name in workbook.sheetnames:
        logger.info(f"Найдено точное совпадение: '{group_name}'")
        return group_name
    
    # Пробуем в верхнем регистре
    group_upper = group_name.upper()
    if group_upper in workbook.sheetnames:
        logger.info(f"Найдено совпадение в верхнем регистре: '{group_upper}'")
        return group_upper
    
    # Ищем по нормализованным названиям (без скобок)
    for sheet_name in workbook.sheetnames:
        normalized_sheet = normalize_group_name_for_search(sheet_name)
        if normalized_sheet == normalized_group:
            logger.info(f"Найдено совпадение (игнорируя скобки): '{sheet_name}' -> '{normalized_sheet}' для '{normalized_group}'")
            return sheet_name  # Возвращаем строку с названием листа
    
    # Пробуем поиск без учета регистра
    group_lower = normalized_group.lower()
    for sheet_name in workbook.sheetnames:
        normalized_sheet = normalize_group_name_for_search(sheet_name)
        if normalized_sheet.lower() == group_lower:
            logger.info(f"Найдено совпадение без учета регистра: '{sheet_name}' для '{group_name}'")
            return sheet_name  # Возвращаем строку с названием листа
    
    logger.warning(f"Лист для группы '{group_name}' не найден")
    return None

# Паттерн для экранирования Markdown символов
markdown_shielding_pattern = re.compile(r"([_*\[\]()~`>#+\-=|{}.!])")

date_of_receipt_pattern = re.compile(
    r"([а-яА-Я])+-([a-яА-Я])+-(\d{2})([\s\-а-яА-Я()]+)?"
)


async def find_students_by_new_logic(sheet, logger) -> list[list[str]]:
    """
    Ищет ФИО студентов по новому правилу:
    - Сначала ищет "Форма аттестации" в строках 1-3, затем берет ФИО правее этой ячейки в строках 1-3
    - Если "Форма аттестации" не найдена, ищет "Контроль" и берет ФИО правее этой ячейки в той же строке
    - Если "Контроль" не найден, ищет "ФИО" в строках 1-3 и берет ФИО правее этой ячейки в той же строке
    """
    learning_students: list[list[str]] = []

    logger.info("Поиск ФИО студентов по новому правилу")

    # Ищем "Форма аттестации" в первых 3 строках
    form_attestation_found = False
    form_attestation_col = None
    form_attestation_row = None

    logger.info("Ищем 'Форма аттестации' в строках 1-3")
    for row in range(1, 4):  # Строки 1-3
        for col in range(1, sheet.max_column + 1):
            cell_value = sheet.cell(row=row, column=col).value
            if cell_value and isinstance(cell_value, str):
                if "Форма аттестации" in str(cell_value):
                    logger.info(f"Найдено 'Форма аттестации' в строке {row}, столбец {col}: {cell_value}")
                    form_attestation_found = True
                    form_attestation_col = col
                    form_attestation_row = row
                    break
        if form_attestation_found:
            break

    # Ищем "Контроль" если "Форма аттестации" не найдена
    control_found = False
    control_col = None
    control_row = None

    if not form_attestation_found:
        logger.info("'Форма аттестации' не найдена. Ищем 'Контроль'")
        for row in range(1, sheet.max_row + 1):
            for col in range(1, sheet.max_column + 1):
                cell_value = sheet.cell(row=row, column=col).value
                if cell_value and isinstance(cell_value, str):
                    if "Контроль" in str(cell_value):
                        logger.info(f"Найдено 'Контроль' в строке {row}, столбец {col}: {cell_value}")
                        control_found = True
                        control_col = col
                        control_row = row
                        break
            if control_found:
                break

    # Ищем "ФИО" если "Контроль" не найден
    fio_found = False
    fio_col = None
    fio_row = None

    if not form_attestation_found and not control_found:
        logger.info("'Контроль' не найден. Ищем 'ФИО'")
        for row in range(1, 4):  # Строки 1-3
            for col in range(1, sheet.max_column + 1):
                cell_value = sheet.cell(row=row, column=col).value
                if cell_value and isinstance(cell_value, str):
                    # Ищем точное совпадение "ФИО" (без учета регистра)
                    if str(cell_value).strip().upper() == "ФИО":
                        logger.info(f"Найдено 'ФИО' в строке {row}, столбец {col}: {cell_value}")
                        fio_found = True
                        fio_col = col
                        fio_row = row
                        break
            if fio_found:
                break

    # Ищем ФИО студентов
    if form_attestation_found:
        logger.info(f"Ищем ФИО правее 'Форма аттестации' (столбец {form_attestation_col + 1}) в строках 1-3")
        # Ищем в строках 1-3 правее найденного столбца
        for row in range(1, 4):
            for col in range(form_attestation_col + 1, sheet.max_column + 1):
                cell_value = sheet.cell(row=row, column=col).value
                if cell_value and isinstance(cell_value, str):
                    # Проверяем, похоже ли на ФИО
                    cell_text = str(cell_value).strip()
                    
                    # Проверяем на отчисленных студентов
                    if any(keyword in cell_text.upper() for keyword in ['ОТЧИСЛЕН', 'АКАДЕМ']):
                        logger.info(f"Пропускаем отчисленного студента: {cell_text}")
                        continue
                    
                    # Убираем пометки типа "(ИП)", "ИП)" и просто "ИП" из ФИО
                    cell_text = re.sub(r'\s*\([^)]*\)\s*$', '', cell_text)  # Убираем (что-то)
                    cell_text = re.sub(r'\s*\)\s*$', '', cell_text)  # Убираем просто )
                    cell_text = re.sub(r'\s+ИП\s*$', '', cell_text, flags=re.IGNORECASE)  # Убираем ИП в конце
                    
                    parts = cell_text.split()
                    if len(parts) >= 2 and all(part.replace('-', '').replace('.', '').isalpha() for part in parts):
                        logger.info(f"Найден студент в строке {row}, столбец {col}: {cell_text}")
                        # Дополняем до 3 частей если нужно
                        while len(parts) < 3:
                            parts.append("")
                        # Заменяем пустые строки на None для отчества
                        if len(parts) >= 3 and not parts[2]:
                            parts[2] = None
                        learning_students.append(parts[:3])
    elif control_found:
        logger.info(f"Ищем ФИО правее 'Контроль' (столбец {control_col + 1}) в строке {control_row}")
        # Ищем в той же строке правее найденного столбца
        for col in range(control_col + 1, sheet.max_column + 1):
            cell_value = sheet.cell(row=control_row, column=col).value
            if cell_value and isinstance(cell_value, str):
                # Проверяем, похоже ли на ФИО
                cell_text = str(cell_value).strip()
                
                # Проверяем на отчисленных студентов
                if any(keyword in cell_text.upper() for keyword in ['ОТЧИСЛЕН', 'АКАДЕМ']):
                    logger.info(f"Пропускаем отчисленного студента: {cell_text}")
                    continue
                
                # Убираем пометки типа "(ИП)", "ИП)" и просто "ИП" из ФИО
                cell_text = re.sub(r'\s*\([^)]*\)\s*$', '', cell_text)  # Убираем (что-то)
                cell_text = re.sub(r'\s*\)\s*$', '', cell_text)  # Убираем просто )
                cell_text = re.sub(r'\s+ИП\s*$', '', cell_text, flags=re.IGNORECASE)  # Убираем ИП в конце
                
                parts = cell_text.split()
                if len(parts) >= 2 and all(part.replace('-', '').replace('.', '').isalpha() for part in parts):
                    logger.info(f"Найден студент в строке {control_row}, столбец {col}: {cell_text}")
                    # Дополняем до 3 частей если нужно
                    while len(parts) < 3:
                        parts.append("")
                    # Заменяем пустые строки на None для отчества
                    if len(parts) >= 3 and not parts[2]:
                        parts[2] = None
                    learning_students.append(parts[:3])
    elif fio_found:
        logger.info(f"Ищем ФИО правее 'ФИО' (столбец {fio_col + 1}) в строке {fio_row}")
        # Ищем в той же строке правее найденного столбца
        for col in range(fio_col + 1, sheet.max_column + 1):
            cell_value = sheet.cell(row=fio_row, column=col).value
            if cell_value and isinstance(cell_value, str):
                # Проверяем, похоже ли на ФИО
                cell_text = str(cell_value).strip()
                
                # Пропускаем заголовки и служебные поля
                if any(keyword in cell_text.upper() for keyword in ['ЗАЧЕТ', 'ЭКЗАМЕН', 'ОТЧИСЛЕН', 'АКАДЕМ', 'ПРЕПОДАВАТЕЛЬ', 'ПРЕДМЕТ']):
                    logger.info(f"Пропускаем служебное поле: {cell_text}")
                    continue
                
                # Проверяем на отчисленных студентов
                if any(keyword in cell_text.upper() for keyword in ['ОТЧИСЛЕН', 'АКАДЕМ']):
                    logger.info(f"Пропускаем отчисленного студента: {cell_text}")
                    continue
                
                # Убираем пометки типа "(ИП)", "ИП)" и просто "ИП" из ФИО
                cell_text = re.sub(r'\s*\([^)]*\)\s*$', '', cell_text)  # Убираем (что-то)
                cell_text = re.sub(r'\s*\)\s*$', '', cell_text)  # Убираем просто )
                cell_text = re.sub(r'\s+ИП\s*$', '', cell_text, flags=re.IGNORECASE)  # Убираем ИП в конце
                
                parts = cell_text.split()
                if len(parts) >= 2 and all(part.replace('-', '').replace('.', '').isalpha() for part in parts):
                    logger.info(f"Найден студент в строке {fio_row}, столбец {col}: {cell_text}")
                    # Дополняем до 3 частей если нужно
                    while len(parts) < 3:
                        parts.append("")
                    # Заменяем пустые строки на None для отчества
                    if len(parts) >= 3 and not parts[2]:
                        parts[2] = None
                    learning_students.append(parts[:3])
    else:
        logger.warning("Не найдено ни 'Форма аттестации', ни 'Контроль', ни 'ФИО'. Используем старую логику")
        # Fallback к старой логике если ничего не найдено
        fio_row = None
        for row in range(1, min(6, sheet.max_row + 1)):
            logger.info(f"Проверяем строку {row} на наличие ФИО:")
            fio_count = 0
            for col in range(5, min(15, sheet.max_column + 1)):  # Проверяем первые 10 столбцов
                cell = sheet.cell(row=row, column=col)
                if cell.value and isinstance(cell.value, str):
                    parts = str(cell.value).strip().split()
                    if len(parts) >= 2 and all(part.replace('-', '').replace('.', '').isalpha() for part in parts):
                        fio_count += 1
                        logger.info(f"  Столбец {col}: {cell.value} (возможно ФИО)")
            logger.info(f"  Строка {row}: найдено {fio_count} возможных ФИО")
            if fio_count >= 3:  # Если найдено 3+ ФИО, считаем это строкой с именами
                fio_row = row
                logger.info(f"  Строка {row} выбрана как строка с ФИО студентов")
                break
        
        if fio_row is not None:
            logger.info(f"Fallback: обрабатываем столбцы с 5 по {sheet.max_column}, строка ФИО: {fio_row}")
            for column in range(5, sheet.max_column + 1):
                logger.info(f"Обрабатываем столбец {column}")
                fio_cell = sheet.cell(row=fio_row, column=column)
                
                if fio_cell.value is not None:
                    cell_text = str(fio_cell.value).strip()
                    
                    # Проверяем на отчисленных студентов
                    if any(keyword in cell_text.upper() for keyword in ['ОТЧИСЛЕН', 'АКАДЕМ']):
                        logger.info(f"Пропускаем отчисленного студента: {cell_text}")
                        continue
                    
                    # Убираем пометки типа "(ИП)", "ИП)" и просто "ИП" из ФИО
                    cell_text = re.sub(r'\s*\([^)]*\)\s*$', '', cell_text)  # Убираем (что-то)
                    cell_text = re.sub(r'\s*\)\s*$', '', cell_text)  # Убираем просто )
                    cell_text = re.sub(r'\s+ИП\s*$', '', cell_text, flags=re.IGNORECASE)  # Убираем ИП в конце
                    
                    fio_parts = cell_text.split(" ")
                    # Фильтруем некорректные записи
                    if (len(fio_parts) >= 2 and 
                        fio_parts[0] and fio_parts[1]):
                        # Дополняем до 3 частей если нужно
                        while len(fio_parts) < 3:
                            fio_parts.append("")
                        # Заменяем пустые строки на None для отчества
                        if len(fio_parts) >= 3 and not fio_parts[2]:
                            fio_parts[2] = None
                        learning_students.append(fio_parts[:3])
                        logger.info(f"Добавлен студент: {fio_parts[:3]}")

    logger.info(f"Найдено студентов: {len(learning_students)}")
    return learning_students


async def start_adding_group(message: types.Message, state: FSMContext) -> None:
    await log_and_send_message(message.answer,
        text="*Введите название группы*",
        reply_markup=rkb.group_name_cancel_keyboard,
        parse_mode="MarkdownV2",
    )
    await state.set_state(GroupAddStates.get_group_name_state)


async def check_group_name(message: types.Message, state: FSMContext) -> None:
    new_group_name = message.text
    group_name_list = await db.get_group_names()
    if any(group[0] == new_group_name for group in group_name_list):
        await log_and_send_message(message.answer,
            text="<b>Группа с таким названием уже существует!</b>"
            "\n\n"
            "<b>Введите название группы</b>",
        )
    else:
        await state.update_data(new_group_name=new_group_name)
        await log_and_send_message(message.answer,
            text=f"<b>Название группы:</b> {new_group_name}"
            "\n\n<b>Введите адрес таблицы успеваемости, "
            "которую хотите добавить</b>",
        )
        await GroupAddStates.get_group_address_state.set()


async def check_link_address(message: types.Message, state: FSMContext) -> None:
    new_link = message.text
    await state.update_data(new_link=new_link)
    await add_group_to_database(message, state)


async def add_group_to_database(
    message: types.Message, state: FSMContext
) -> None:
    data = await state.get_data()
    new_link = data.get("new_link")
    new_group_name = data.get("new_group_name")
    await db.add_group(new_group_name, new_link)
    await log_and_send_message(message.answer,
        text="<b>Ссылка успешно добавлена</b>", reply_markup=rkb.empty_keyboard
    )
    await log_and_send_message(message.answer,
        text="<b>Происходит добавление студентов в базу данных...</b>",
        reply_markup=rkb.manager_keyboard,
    )
    await add_students_to_database(message, state)
    await state.finish()

import logging
async def add_students_to_database(
    message: types.Message, state: FSMContext
) -> None:
    data = await state.get_data()
    logger.info(f"Начинаем добавление студентов для группы: {data.get('new_group_name')}")
    new_group_name: str = data.get("new_group_name")
    
    logger.info(f"Формируем URL для загрузки файла из Google Drive")
    file_url = (
        "https://drive.google.com/u/0/uc?"
        f'id={data.get("new_link").split("/")[-2]}'
        "&export=download"
    )
    logger.info(f"URL файла: {file_url}")
    
    success_flag = False  # Флаг для отслеживания успешного выполнения
    
    try:
        logger.info("Загружаем файл из Google Drive...")
        timeout = aiohttp.ClientTimeout(total=120)  # Увеличиваем таймаут до 120 секунд
        
        # Настройки SSL для более стабильного соединения
        import ssl
        ssl_context = ssl.create_default_context()
        ssl_context.check_hostname = False
        ssl_context.verify_mode = ssl.CERT_NONE
        
        connector = aiohttp.TCPConnector(
            ssl=ssl_context,
            limit=100,
            limit_per_host=30,
            ttl_dns_cache=300,
            use_dns_cache=True,
        )
        
        headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36'
        }
        
        # Retry логика для загрузки файла
        max_retries = 3
        for attempt in range(max_retries):
            try:
                logger.info(f"Попытка загрузки {attempt + 1}/{max_retries}")
                async with aiohttp.ClientSession(timeout=timeout, connector=connector) as session:
                    async with session.get(file_url, headers=headers) as response:
                        response.raise_for_status()
                        file_content = await response.read()
                        logger.info(f"Файл загружен, размер: {len(file_content)} байт")
                        break
            except (aiohttp.ClientError, asyncio.TimeoutError) as e:
                if attempt == max_retries - 1:
                    raise e
                logger.warning(f"Попытка {attempt + 1} неудачна: {e}. Повторяем через 2 секунды...")
                await asyncio.sleep(2)
        
        logger.info("Открываем Excel файл...")
        wb = openpyxl.load_workbook(filename=io.BytesIO(file_content))
        logger.info(f"Excel файл открыт, листы: {wb.sheetnames}")
        
        logger.info(f"Ищем лист для группы: {new_group_name}")
        
        # Ищем лист, игнорируя содержимое в скобках
        found_sheet = find_sheet_by_group_name_ignore_brackets(wb, new_group_name)
        
        if found_sheet is None:
            logger.error(f"Лист для группы '{new_group_name}' не найден! Доступные листы: {wb.sheetnames}")
            await log_and_send_message(message.answer,
                f"<b>Ошибка:</b> Лист для группы '{new_group_name}' не найден в файле!\n"
                f"Доступные листы: {', '.join(wb.sheetnames)}",
                reply_markup=rkb.manager_keyboard
            )
            return
            
        sheet = wb[found_sheet]
        logger.info(f"Найден лист: {found_sheet}")
        logger.info(f"Лист '{found_sheet}' найден, размер: {sheet.max_row}x{sheet.max_column}")

        # Детальная диагностика структуры файла
        logger.info("=== ДИАГНОСТИКА СТРУКТУРЫ ФАЙЛА ===")
        for row in range(1, min(6, sheet.max_row + 1)):
            logger.info(f"Строка {row}:")
            for col in range(1, min(11, sheet.max_column + 1)):
                cell = sheet.cell(row=row, column=col)
                if cell.value is not None:
                    logger.info(f"  {cell.coordinate}: {str(cell.value)[:50]}")
        logger.info("=== КОНЕЦ ДИАГНОСТИКИ ===")

        fios: list[list[str]] = []

        logger.info(f"Проверяем первую ячейку: {sheet.cell(row=1, column=1).value}")
        
        start_row = 1

        # Sometimes the table starts with the 2nd line
        if len(str(sheet.cell(row=1, column=1).value or "")) > 70:
            logger.info("Первая строка содержит длинный текст, начинаем со второй строки")
            start_row = 2
            logger.info(f"Начинаем с строки: {start_row}")

        # Используем новую логику поиска ФИО студентов
        fios = await find_students_by_new_logic(sheet, logger)
        
        if not fios:
            logger.error("Не удалось найти ФИО студентов!")
            await log_and_send_message(message.answer,
                "<b>Ошибка:</b> Не удалось найти ФИО студентов в файле!",
                reply_markup=rkb.manager_keyboard
            )
            return

        logger.info(f"Найдено студентов: {len(fios)}")
        
        students_data = ""
        year_match = date_of_receipt_pattern.match(new_group_name)
        year: str = year_match.group(3) if year_match else "XX"
        logger.info(f"Год поступления: {year}")

        logger.info("Начинаем обработку каждого студента...")
        for i, fio in enumerate(fios):
            logger.info(f"Обрабатываем студента {i+1}/{len(fios)}: {fio}")
            try:
                student_data = await process_student(fio, year, new_group_name)
                students_data += student_data
                logger.info(f"Студент {i+1} успешно обработан")
            except Exception as e:
                logger.error(f"Ошибка при обработке студента {fio}: {e}")
                continue

        logger.info("Все студенты обработаны, отправляем результат...")
        
        # Экранируем специальные символы для MarkdownV2
        escaped_students_data = markdown_shielding_pattern.sub(r"\\\1", students_data)
        
        # Отправляем сообщение с результатом
        message_sent = False
        
        # Сначала пробуем отправить с MarkdownV2 форматированием
        try:
            await log_and_send_message(message.answer,
                "Студенты успешно добавлены\\!\n"
                "*Данные студентов\\:*"
                f"\n{escaped_students_data}\n\n",
                reply_markup=rkb.manager_keyboard,
                parse_mode="MarkdownV2",
            )
            logger.info("Сообщение успешно отправлено с MarkdownV2 форматированием")
            message_sent = True
        except Exception as send_error:
            logger.error(f"Ошибка при отправке сообщения с MarkdownV2: {send_error}")
            # Проверяем, не является ли это SSL ошибкой, которая может означать успешную отправку
            if "SSL" in str(send_error) or "record layer failure" in str(send_error):
                logger.warning("SSL ошибка, но сообщение могло быть отправлено. Пропускаем fallback.")
                message_sent = True
            else:
                # Пробуем отправить простое сообщение без форматирования
                try:
                    await message.answer(
                        f"Студенты успешно добавлены!\n\n"
                        f"Данные студентов:\n{students_data}",
                        reply_markup=rkb.manager_keyboard
                    )
                    logger.info("Сообщение успешно отправлено без форматирования")
                    message_sent = True
                except Exception as simple_send_error:
                    logger.error(f"Ошибка при отправке простого сообщения: {simple_send_error}")
                    # Последняя попытка - только уведомление
                    try:
                        await message.answer(
                            "Студенты успешно добавлены в базу данных!",
                            reply_markup=rkb.manager_keyboard
                        )
                        logger.info("Сообщение успешно отправлено (только уведомление)")
                        message_sent = True
                    except Exception as final_error:
                        logger.error(f"Критическая ошибка отправки: {final_error}")
        
        if not message_sent:
            logger.error("Не удалось отправить ни одного сообщения с результатом")
        
        success_flag = True  # Устанавливаем флаг успеха
        logger.info("Основная логика успешно завершена")
        
    except aiohttp.ClientError as e:
        if success_flag:
            logger.info("Основная логика уже успешно завершена, пропускаем fallback")
            return
        logger.error(f"Ошибка aiohttp при загрузке файла: {e}. Пробуем requests...")
        try:
            # Fallback с requests
            logger.info("Пробуем загрузить файл через requests...")
            response = requests.get(file_url, timeout=60, verify=False)
            response.raise_for_status()
            file_content = response.content
            logger.info(f"Файл загружен через requests, размер: {len(file_content)} байт")
            
            # Продолжаем обработку
            logger.info("Открываем Excel файл...")
            wb = openpyxl.load_workbook(filename=io.BytesIO(file_content))
            logger.info(f"Excel файл открыт, листы: {wb.sheetnames}")
            
            # Ищем лист, игнорируя содержимое в скобках
            logger.info(f"Ищем лист для группы: {new_group_name}")
            found_sheet = find_sheet_by_group_name_ignore_brackets(wb, new_group_name)
            
            if found_sheet is None:
                logger.error(f"Лист для группы '{new_group_name}' не найден! Доступные листы: {wb.sheetnames}")
                await log_and_send_message(message.answer,
                    f"<b>Ошибка:</b> Лист для группы '{new_group_name}' не найден в файле!\n"
                    f"Доступные листы: {', '.join(wb.sheetnames)}",
                    reply_markup=rkb.manager_keyboard
                )
                return
                
            sheet = wb[found_sheet]
            logger.info(f"Найден лист: {found_sheet}")
            logger.info(f"Лист '{found_sheet}' найден, размер: {sheet.max_row}x{sheet.max_column}")

            # Детальная диагностика структуры файла
            logger.info("=== ДИАГНОСТИКА СТРУКТУРЫ ФАЙЛА ===")
            for row in range(1, min(6, sheet.max_row + 1)):
                logger.info(f"Строка {row}:")
                for col in range(1, min(11, sheet.max_column + 1)):
                    cell = sheet.cell(row=row, column=col)
                    if cell.value is not None:
                        logger.info(f"  {cell.coordinate}: {str(cell.value)[:50]}")
            logger.info("=== КОНЕЦ ДИАГНОСТИКИ ===")

            fios: list[list[str]] = []

            logger.info(f"Проверяем первую ячейку: {sheet.cell(row=1, column=1).value}")
            
            start_row = 1

            # Sometimes the table starts with the 2nd line
            if len(str(sheet.cell(row=1, column=1).value or "")) > 70:
                logger.info("Первая строка содержит длинный текст, начинаем со второй строки")
                start_row = 2
                logger.info(f"Начинаем с строки: {start_row}")

            # Используем новую логику поиска ФИО студентов
            fios = await find_students_by_new_logic(sheet, logger)
            
            if not fios:
                logger.error("Не удалось найти ФИО студентов!")
                await log_and_send_message(message.answer,
                    "<b>Ошибка:</b> Не удалось найти ФИО студентов в файле!",
                    reply_markup=rkb.manager_keyboard
                )
                return

            logger.info(f"Найдено студентов: {len(fios)}")
            
            students_data = ""
            year_match = date_of_receipt_pattern.match(new_group_name)
            year: str = year_match.group(3) if year_match else "XX"
            logger.info(f"Год поступления: {year}")

            logger.info("Начинаем обработку каждого студента...")
            for i, fio in enumerate(fios):
                try:
                    logger.info(f"Обрабатываем студента {i+1}/{len(fios)}: {fio}")
                    students_data += await process_student(fio, year, new_group_name)
                    logger.info(f"Студент {i+1} успешно обработан")
                except Exception as e:
                    logger.error(f"Ошибка при обработке студента {fio}: {e}")
                    continue

            logger.info("Все студенты обработаны через fallback (requests)")
            success_flag = True  # Устанавливаем флаг успеха для fallback
            # Fallback не отправляет сообщения - это делает основная логика
            
        except Exception as fallback_error:
            logger.error(f"Ошибка и в requests: {fallback_error}")
            await log_and_send_message(message.answer,
                "<b>Ошибка при загрузке файла из Google Drive:</b>\n"
                "Проблема с сетевым соединением. Попробуйте позже или проверьте ссылку на файл.",
                reply_markup=rkb.manager_keyboard
            )
    except Exception as e:
        logger.error(f"Ошибка при добавлении студентов: {e}")
        # Экранируем HTML символы в сообщении об ошибке
        error_msg = str(e).replace("<", "&lt;").replace(">", "&gt;")
        await log_and_send_message(message.answer,
            f"<b>Ошибка при добавлении студентов:</b>\n<code>{error_msg}</code>",
            reply_markup=rkb.manager_keyboard
        )
    
    await state.finish()


def register_group_add(dp) -> None:
    dp.register_message_handler(
        start_adding_group,
        UserTypeFilter("manager"),
        content_types=["text"],
        text="Добавить группу",
    )
    dp.register_message_handler(
        check_group_name, state=GroupAddStates.get_group_name_state
    )
    dp.register_message_handler(
        check_link_address, state=GroupAddStates.get_group_address_state
    )
