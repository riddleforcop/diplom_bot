import secrets
import re

from openpyxl.worksheet.worksheet import Worksheet

from tgbot.models.database_instance import db

from .login_generator import generate_login

import logging
from openpyxl.worksheet.worksheet import Worksheet


import logging
from openpyxl.worksheet.worksheet import Worksheet


def get_learning_students_from_sheet(sheet: Worksheet) -> list[list[str]]:
    """
    Ищет ФИО студентов по новому правилу:
    - Сначала ищет "Форма аттестации" в строках 1-3, затем берет ФИО правее этой ячейки в строках 1-3
    - Если "Форма аттестации" не найдена, ищет "Контроль" и берет ФИО правее этой ячейки в той же строке
    """
    learning_students: list[list[str]] = []

    logging.info("Поиск ФИО студентов по новому правилу")

    # Ищем "Форма аттестации" в первых 3 строках
    form_attestation_found = False
    form_attestation_col = None
    form_attestation_row = None

    logging.info("Ищем 'Форма аттестации' в строках 1-3")
    for row in range(1, 4):  # Строки 1-3
        for col in range(1, sheet.max_column + 1):
            cell_value = sheet.cell(row=row, column=col).value
            if cell_value and isinstance(cell_value, str):
                if "Форма аттестации" in str(cell_value):
                    logging.info(f"Найдено 'Форма аттестации' в строке {row}, столбец {col}: {cell_value}")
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
        logging.info("'Форма аттестации' не найдена. Ищем 'Контроль'")
        for row in range(1, sheet.max_row + 1):
            for col in range(1, sheet.max_column + 1):
                cell_value = sheet.cell(row=row, column=col).value
                if cell_value and isinstance(cell_value, str):
                    if "Контроль" in str(cell_value):
                        logging.info(f"Найдено 'Контроль' в строке {row}, столбец {col}: {cell_value}")
                        control_found = True
                        control_col = col
                        control_row = row
                        break
            if control_found:
                break

    # Ищем ФИО студентов
    if form_attestation_found:
        logging.info(f"Ищем ФИО правее 'Форма аттестации' (столбец {form_attestation_col + 1}) в строках 1-3")
        # Ищем в строках 1-3 правее найденного столбца
        for row in range(1, 4):
            for col in range(form_attestation_col + 1, sheet.max_column + 1):
                cell_value = sheet.cell(row=row, column=col).value
                if cell_value and isinstance(cell_value, str):
                    # Проверяем, похоже ли на ФИО
                    cell_text = str(cell_value).strip()
                    
                    # Проверяем на отчисленных студентов
                    if any(keyword in cell_text.upper() for keyword in ['ОТЧИСЛЕН', 'АКАДЕМ']):
                        logging.info(f"Пропускаем отчисленного студента: {cell_text}")
                        continue
                    
                    # Убираем пометки типа "(ИП)", "ИП)" и просто "ИП" из ФИО
                    cell_text = re.sub(r'\s*\([^)]*\)\s*$', '', cell_text)  # Убираем (что-то)
                    cell_text = re.sub(r'\s*\)\s*$', '', cell_text)  # Убираем просто )
                    cell_text = re.sub(r'\s+ИП\s*$', '', cell_text, flags=re.IGNORECASE)  # Убираем ИП в конце
                    
                    parts = cell_text.split()
                    if len(parts) >= 2 and all(part.replace('-', '').replace('.', '').isalpha() for part in parts):
                        logging.info(f"Найден студент в строке {row}, столбец {col}: {cell_text}")
                        # Дополняем до 3 частей если нужно
                        while len(parts) < 3:
                            parts.append("")
                        # Заменяем пустые строки на None для отчества
                        if len(parts) >= 3 and not parts[2]:
                            parts[2] = None
                        learning_students.append(parts[:3])
    elif control_found:
        logging.info(f"Ищем ФИО правее 'Контроль' (столбец {control_col + 1}) в строке {control_row}")
        # Ищем в той же строке правее найденного столбца
        for col in range(control_col + 1, sheet.max_column + 1):
            cell_value = sheet.cell(row=control_row, column=col).value
            if cell_value and isinstance(cell_value, str):
                # Проверяем, похоже ли на ФИО
                cell_text = str(cell_value).strip()
                
                # Проверяем на отчисленных студентов
                if any(keyword in cell_text.upper() for keyword in ['ОТЧИСЛЕН', 'АКАДЕМ']):
                    logging.info(f"Пропускаем отчисленного студента: {cell_text}")
                    continue
                
                # Убираем пометки типа "(ИП)", "ИП)" и просто "ИП" из ФИО
                cell_text = re.sub(r'\s*\([^)]*\)\s*$', '', cell_text)  # Убираем (что-то)
                cell_text = re.sub(r'\s*\)\s*$', '', cell_text)  # Убираем просто )
                cell_text = re.sub(r'\s+ИП\s*$', '', cell_text, flags=re.IGNORECASE)  # Убираем ИП в конце
                
                parts = cell_text.split()
                if len(parts) >= 2 and all(part.replace('-', '').replace('.', '').isalpha() for part in parts):
                    logging.info(f"Найден студент в строке {control_row}, столбец {col}: {cell_text}")
                    # Дополняем до 3 частей если нужно
                    while len(parts) < 3:
                        parts.append("")
                    # Заменяем пустые строки на None для отчества
                    if len(parts) >= 3 and not parts[2]:
                        parts[2] = None
                    learning_students.append(parts[:3])
    else:
        logging.warning("Не найдено ни 'Форма аттестации', ни 'Контроль'. Используем старую логику")
        # Fallback к старой логике если ничего не найдено
        possible_rows = [1, 2]
        best_row = 1
        max_valid = 0

        # Определим, в какой строке больше валидных ФИО
        for row in possible_rows:
            count = 0
            for col in range(5, sheet.max_column + 1):
                val = sheet.cell(row=row, column=col).value
                if isinstance(val, str) and len(val.strip().split()) >= 2:
                    count += 1
            if count > max_valid:
                best_row = row
                max_valid = count

        logging.info(f"Fallback: выбрана строка {best_row} для чтения студентов")

        for col in range(5, sheet.max_column + 1):
            cell = sheet.cell(row=best_row, column=col)
            full_name = cell.value

            if not full_name or not isinstance(full_name, str):
                logging.info(f"Пропущен столбец {col} — пусто или не строка")
                continue

            cell_text = str(full_name).strip()
            
            # Проверяем на отчисленных студентов
            if any(keyword in cell_text.upper() for keyword in ['ОТЧИСЛЕН', 'АКАДЕМ']):
                logging.info(f"Пропускаем отчисленного студента: {cell_text}")
                continue
            
            # Убираем пометки типа "(ИП)", "ИП)" и просто "ИП" из ФИО
            cell_text = re.sub(r'\s*\([^)]*\)\s*$', '', cell_text)  # Убираем (что-то)
            cell_text = re.sub(r'\s*\)\s*$', '', cell_text)  # Убираем просто )
            cell_text = re.sub(r'\s+ИП\s*$', '', cell_text, flags=re.IGNORECASE)  # Убираем ИП в конце

            parts = cell_text.split()
            while len(parts) < 3:
                parts.append("")
            
            # Заменяем пустые строки на None для отчества
            if len(parts) >= 3 and not parts[2]:
                parts[2] = None

            learning_students.append(parts[:3])
            logging.info(f"Добавлен студент из ячейки {cell.coordinate}: {parts[:3]}")

    logging.info(f"Найдено студентов: {len(learning_students)}")
    return learning_students




async def process_student(
    student: list[str] | tuple[str, ...], year: str, group_name: str
) -> str:
    logging.info(f"Обрабатываем студента: {student}, год: {year}, группа: {group_name}")
    
    # Проверяем, что это не отчисленный студент или некорректные данные
    if not student or len(student) < 2 or not student[0] or not student[1]:
        logging.warning(f"Пропускаем некорректного студента: {student}")
        return ""
    
    # Проверяем на отчисленных студентов
    student_text = ' '.join(str(name) for name in student if name)
    if any(keyword in student_text.upper() for keyword in ['ОТЧИСЛЕН', 'АКАДЕМ']):
        logging.warning(f"Пропускаем отчисленного студента: {student}")
        return ""
    
    user: list[str | None] = []
    for name in student:
        user.append(name)
    if len(user) < 3:
        user.append(None)

    logging.info(f"Генерируем логин для: {user}")
    login = await generate_login(user, year)
    logging.info(f"Сгенерированный логин: {login}")
    
    password = (secrets.choice("123456789")).join(
        secrets.choice("0123456789") for _ in range(5)
    )
    logging.info(f"Сгенерированный пароль: {password}")

    logging.info(f"Добавляем пользователя в базу данных: {list(student)}, {login}, {password}, student, {group_name}")
    try:
        await db.add_user(list(student), login, password, "student", group_name)
        logging.info(f"Пользователь {login} успешно добавлен в базу данных")
    except Exception as e:
        logging.error(f"Ошибка при добавлении пользователя {login} в базу данных: {e}")
        raise

    # Экранируем ФИО для MarkdownV2
    def escape_markdown(text):
        if not text:
            return text
        return str(text).replace('_', '\\_').replace('*', '\\*').replace('[', '\\[').replace(']', '\\]').replace('(', '\\(').replace(')', '\\)').replace('~', '\\~').replace('`', '\\`').replace('>', '\\>').replace('#', '\\#').replace('+', '\\+').replace('-', '\\-').replace('=', '\\=').replace('|', '\\|').replace('{', '\\{').replace('}', '\\}').replace('.', '\\.').replace('!', '\\!')
    
    result = (
        f"{escape_markdown(user[0])} {escape_markdown(user[1])} "
        + (f"{escape_markdown(user[2])} " if user[2] is not None else "")
        + f"`{login}` `{password}`\n"
    )
    logging.info(f"Результат обработки студента: {result.strip()}")
    return result
