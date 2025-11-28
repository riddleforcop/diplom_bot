import io
import re

import aiohttp
from aiogram import Dispatcher
from aiogram.types import Message
from loguru import logger
from openpyxl import load_workbook
from openpyxl.utils import cell
from openpyxl.workbook import Workbook
from openpyxl.worksheet.worksheet import Worksheet

from tgbot.filters.user_type import UserTypeFilter
from tgbot.models.database_instance import db
from tgbot.misc.decorators.log_decorator import log_and_send_message

__all__ = ["register_performance_debts_check"]

import logging
import re

logger = logging.getLogger(__name__)

discipline_pattern = re.compile(
    r"(дисциплина|предмет|дисциплины|предметы|наименование дисциплин|наименование предметов)",
    re.IGNORECASE
)

poor_performance_pattern = re.compile(
    r"(долг|неявка|не допущен|незачтено|\?+|неудовлетворительно|-)"
)

markdown_shielding_pattern = re.compile(r"([_*\[\]()~`>#+\-=|{}.!])")


async def send_data_processing_notification(message: Message) -> None:
    """Отправляет оповещение о начале обработки данных."""
    await message.delete()
    await log_and_send_message(message.answer,
        "Данные обрабатываются...\n" "Это может занять несколько секунд"
    )
    await prepare_excel_file(message)


async def prepare_excel_file(message: Message) -> None:
    """Подготавливает эксель таблицу группы для дальнейшей работы."""
    group_name = await db.get_user_group_name(message.from_user.id)
    file_url = (
        "https://drive.google.com/u/0/uc?"
        f'id={(await db.get_performance_list_by_group_name(group_name)).split("/")[-2]}'
        "&export=download"
    )

    workbook: Workbook
    try:
        async with (
            aiohttp.ClientSession() as session,
            session.get(file_url) as response,
        ):
            response.raise_for_status()
            workbook = load_workbook(filename=io.BytesIO(await response.read()))
    except Exception as e:
        await log_and_send_message(message.answer,
            "Данные не удалось обработать, попробуйте позже..."
        )
        print(f"Unexpected error: {e}")
    else:
        await check_year_of_enrollment(message, group_name, workbook)


async def check_year_of_enrollment(
    message: Message, group_name, workbook: Workbook
) -> None:
    """Проверяет, является ли группа 19 года поступления."""
    if group_name[:2] != "19" and group_name[-2:] != "19":
        await find_student_name(message, workbook)
    else:
        await go_through_group_excel_sheets_19(message, workbook)

def normalize_student_name(name: str) -> str:
    """Нормализует ФИО студента, убирая пометки типа (ИП), лишние пробелы и приводя к единому формату."""
    if not name:
        return ""
    
    # Убираем пометки в скобках типа (ИП), (ИП), и т.д.
    import re
    # Сначала убираем правильные скобки
    normalized = re.sub(r'\s*\([^)]*\)\s*', '', name)
    # Затем убираем неправильные скобки типа "ИП)" без открывающей скобки
    normalized = re.sub(r'\s*[А-Яа-я]+\)\s*', '', normalized)
    
    # Убираем лишние пробелы
    normalized = ' '.join(normalized.split())
    
    return normalized.strip()


def compare_student_names(name1: str, name2: str) -> bool:
    """Сравнивает два ФИО студентов с нормализацией."""
    norm1 = normalize_student_name(name1)
    norm2 = normalize_student_name(name2)
    
    print(f"[DEBUG] Сравнение: '{name1}' -> '{norm1}' == '{name2}' -> '{norm2}' = {norm1 == norm2}")
    
    return norm1 == norm2


def normalize_group_name_for_search(name: str) -> str:
    """Нормализует название группы для поиска: убирает скобки и их содержимое, приводит к верхнему регистру."""
    if not name:
        return ""
    # Убираем все что в скобках (включая скобки)
    normalized = re.sub(r'\s*\([^)]*\)\s*', '', str(name))
    # Убираем лишние пробелы и приводим к верхнему регистру
    normalized = ' '.join(normalized.split()).upper()
    return normalized.strip()


def find_sheet_by_group_name(workbook: Workbook, group_name: str) -> Worksheet | None:
    """Находит лист в workbook по названию группы, игнорируя регистр, скобки и возможные вариации."""
    print(f"[DEBUG] Поиск листа для группы: '{group_name}'")
    print(f"[DEBUG] Доступные листы: {workbook.sheetnames}")
    
    # Сначала пробуем точное совпадение
    if group_name in workbook.sheetnames:
        print(f"[DEBUG] Найдено точное совпадение: '{group_name}'")
        return workbook[group_name]
    
    # Пробуем в верхнем регистре
    group_upper = group_name.upper()
    if group_upper in workbook.sheetnames:
        print(f"[DEBUG] Найдено совпадение в верхнем регистре: '{group_upper}'")
        return workbook[group_upper]
    
    # Нормализуем название группы (убираем скобки)
    normalized_group = normalize_group_name_for_search(group_name)
    print(f"[DEBUG] Нормализованное название группы: '{normalized_group}'")
    
    # Ищем по нормализованным названиям (без скобок)
    for sheet_name in workbook.sheetnames:
        normalized_sheet = normalize_group_name_for_search(sheet_name)
        if normalized_sheet == normalized_group:
            print(f"[DEBUG] Найдено совпадение (игнорируя скобки): '{sheet_name}' -> '{normalized_sheet}' для '{normalized_group}'")
            return workbook[sheet_name]
    
    # Пробуем поиск без учета регистра
    group_lower = normalized_group.lower()
    for sheet_name in workbook.sheetnames:
        normalized_sheet = normalize_group_name_for_search(sheet_name)
        if normalized_sheet.lower() == group_lower:
            print(f"[DEBUG] Найдено совпадение без учета регистра: '{sheet_name}' для '{group_name}'")
            return workbook[sheet_name]
    
    # Пробуем поиск с возможными вариациями (ПРОГ -> Прог, и т.д.)
    # Создаем список возможных вариантов названия группы
    possible_variants = [
        group_name,
        group_name.upper(),
        group_name.lower(),
        group_name.capitalize(),
        group_name.title(),
    ]
    
    # Также пробуем заменить "ПРОГ" на "Прог" и наоборот
    if "ПРОГ" in group_name.upper():
        variant1 = group_name.upper().replace("ПРОГ", "Прог")
        variant2 = group_name.upper().replace("ПРОГ", "прог")
        possible_variants.extend([variant1, variant2])
    
    if "Прог" in group_name:
        variant1 = group_name.replace("Прог", "ПРОГ")
        variant2 = group_name.replace("Прог", "прог")
        possible_variants.extend([variant1, variant2])
    
    print(f"[DEBUG] Проверяем возможные варианты: {possible_variants}")
    
    for variant in possible_variants:
        if variant in workbook.sheetnames:
            print(f"[DEBUG] Найдено совпадение по варианту: '{variant}' -> '{variant}'")
            return workbook[variant]
    
    # Если ничего не найдено, возвращаем None
    print(f"[DEBUG] Лист для группы '{group_name}' не найден")
    return None


async def find_student_name(message: Message, workbook: Workbook) -> None:
    """Находит имя студента в таблице (во второй строке по горизонтали)
    и вызывает функцию для создания сообщения с успеваемостью или долгами.
    """
    print(f"\n[DEBUG] Поиск студента для пользователя: {message.from_user.id}")
    
    student_name = await db.get_fio(message.from_user.id)
    print(f"[DEBUG] ФИО из БД: '{student_name}'")
    
    group_name = await db.get_user_group_name(message.from_user.id)
    print(f"[DEBUG] Группа из БД: '{group_name}'")
    
    sheet = find_sheet_by_group_name(workbook, group_name)
    if sheet is None:
        error_msg = f"Не удалось найти лист для группы {group_name}"
        print(f"[ERROR] {error_msg}")
        await log_and_send_message(message.answer, error_msg)
        return
    
    print(f"[DEBUG] Лист '{sheet.title}' успешно найден в workbook")

    print(f"[DEBUG] Поиск имени студента во второй строке, начиная с 5-го столбца")
    
    found_col = None
    for col in range(5, sheet.max_column + 1):
        cell_value = sheet.cell(row=2, column=col).value  # строка 2, столбец col
        if cell_value:
            is_match = compare_student_names(str(cell_value), student_name)
            print(f"[DEBUG] Ячейка (строка 2, столбец {col}): '{cell_value}' {'<- СОВПАДЕНИЕ' if is_match else ''}")
            if is_match:
                found_col = col
                break
        else:
            print(f"[DEBUG] Ячейка (строка 2, столбец {col}): '{cell_value}'")
            

    if found_col is None:
        error_msg = (
            f"Не удалось найти имя '{student_name}' во второй строке таблицы. Проверьте:\n"
            "1. Совпадает ли ФИО\n"
            "2. Правильность группы\n"
            "3. Наличие данных в таблице"
        )
        print(f"[ERROR] {error_msg}")
        await log_and_send_message(message.answer, error_msg)
        return

    print(f"[DEBUG] Найдено совпадение в столбце {found_col}")

    if message.text == "Успеваемость":
        print("[DEBUG] Запрос на успеваемость")
        await create_performance_message(message, sheet, found_col)
    elif message.text == "Долги":
        print("[DEBUG] Запрос на долги")
        await create_debt_message(message, sheet, found_col)
    else:
        error_msg = f"Неизвестная команда: '{message.text}'"
        print(f"[ERROR] {error_msg}")
        await log_and_send_message(message.answer, error_msg)

def get_discipline_row(sheet) -> int | None:
    """
    Поиск строки с названием дисциплины по заголовкам.
    """
    logger.info(f"[get_discipline_row] Начат поиск строки с названием дисциплин в листе: {sheet.title}")

    for i, row in enumerate(sheet.iter_rows(min_row=1, max_row=10), start=1):  # ограничим до 10 строк сверху
        if len(row) < 2:
            logger.debug(f"[get_discipline_row] Пропущена строка {i}: менее двух ячеек.")
            continue

        cell_value = row[1].value

        if cell_value is None:
            logger.debug(f"[get_discipline_row] Строка {i}, столбец B: пустое значение (None).")
            continue

        logger.debug(f"[get_discipline_row] Строка {i}, столбец B: значение = '{cell_value}'")

        if discipline_pattern.match(str(cell_value).lower()):
            logger.info(f"[get_discipline_row] Найдена строка дисциплин на строке {i}")
            return i

    logger.warning(f"[get_discipline_row] Не найдена строка с заголовком дисциплин на листе: {sheet.title}")
    return None

async def create_performance_message(
    message: Message, sheet: Worksheet, named_column: int
) -> None:
    """Собирает данные по успеваемости студента, вызвавшего функцию и создает
    сообщение.
    """

    performance_message = "*Ваша успеваемость:*\n"

    poor_performance = False

    discipline_row: int | None = get_discipline_row(sheet)

    if discipline_row is None:
        await log_and_send_message(message.answer,
            "Не удалось найти колонку с оценками. Сообщите "
            "об этом администратору."
        )
        logger.error(
            "It was not possible to find a column with grades in the group "
            "table: "
            f"{sheet.title}"
        )
        return

    for row in sheet.iter_rows(
        min_row=discipline_row + 1,
        max_row=sheet.max_row,
        min_col=2,
        max_col=named_column,
    ):
        discipline = row[0].value
        colored_cell = sheet.cell(row=row[0].row, column=2)
        value = row[-1].value

        if not discipline and colored_cell.fill.bgColor.rgb == "FFFFFFFF":
            break
        elif not discipline:
            continue

        if value and not poor_performance_pattern.match(value.lower()):
            discipline = markdown_shielding_pattern.sub(r"\\\1", discipline)
            value = markdown_shielding_pattern.sub(r"\\\1", value)
            performance_message += f"◦ {discipline} — *{value}*\n"
        else:
            poor_performance = True

    if performance_message == "*Ваша успеваемость:*\n" and poor_performance:
        performance_message = "*У вас есть только долги*"

    await send_performance_message(message, performance_message)


async def create_debt_message(
    message: Message, sheet: Worksheet, named_column: int
) -> None:
    """Собирает данные по долгам студента, вызвавшего функцию и создает
    сообщение.
    """

    debt_message = "*Ваши долги:*\n"

    discipline_row: int | None = get_discipline_row(sheet)

    if discipline_row is None:
        await log_and_send_message(message.answer,
            "Не удалось найти колонку с оценками. Сообщите "
            "об этом администратору."
        )
        logger.error(
            "It was not possible to find a column with grades in the group "
            "table: "
            f"{sheet.title}"
        )
        return

    for row in sheet.iter_rows(
        min_row=discipline_row,
        max_row=sheet.max_row,
        min_col=2,
        max_col=named_column,
    ):
        discipline = row[0].value
        colored_cell = sheet.cell(row=row[0].row, column=2)
        value = row[-1].value

        if not discipline and colored_cell.fill.bgColor.rgb == "FFFFFFFF":
            break
        elif not discipline:
            continue

        if value is not None and poor_performance_pattern.match(value.lower()):
            discipline = re.sub(r"([()-])", r"\\\1", discipline)
            debt_message += f"◦ {discipline}\n"

    await send_performance_message(message, debt_message)


async def go_through_group_excel_sheets_19(message: Message, workbook) -> None:
    """Проходится по листам таблицы и вызывает проверку на совпадение имени
    студента с названием листа.
    """
    for sheet in workbook.worksheets:
        sheet_title = sheet.title.strip()
        if sheet_title.endswith(".") or sheet_title.endswith(")"):
            for col in [2, 3]:
                student_name = sheet[cell.get_column_letter(col) + "1"].value
                if student_name is not None:
                    await check_student_name_19(message, sheet, student_name)
                    break
            else:
                print("Имя студента не обнаружено")
                continue


async def check_student_name_19(message: Message, sheet, student_name) -> None:
    """Проверяет, совпадает ли имя студента вызвавшего функцию с названием
    листа.
    """
    student_name_parts = student_name.split(" ")
    if len(student_name_parts[0].split("-")) == 1:
        student_name_parts[0] = student_name_parts[0].capitalize()
    else:
        arabian_last_name = student_name_parts[0].split("-")
        arabian_last_name = [part.capitalize() for part in arabian_last_name]
        student_name_parts[0] = "-".join(arabian_last_name)
    if len(student_name_parts) == 4:
        student_name_parts = [
            student_name_parts[0]
            + " "
            + student_name_parts[1][0]
            + student_name_parts[1][1:].capitalize(),
            student_name_parts[2],
            student_name_parts[3],
        ]
    user_name = await db.get_fio(message.from_user.id)
    student_name = " ".join(student_name_parts)
    if user_name == student_name:
        await find_rows_and_columns_19(message, sheet)


async def find_rows_and_columns_19(message: Message, sheet: Worksheet) -> None:
    """Находит столбцы и колонки с искомыми значениями."""
    known_cells = [(5, 3), (6, 2)]
    for row, col in known_cells:
        cell_value = sheet.cell(row=row, column=col).value
        if cell_value == "Наименование дисциплин":
            target_row = row + 1
            subject_name_col = col - 1
            mark_col = subject_name_col + 3
            if message.text == "Долги":
                await create_debt_message_19(
                    message, sheet, target_row, subject_name_col, mark_col
                )
                break
            elif message.text == "Успеваемость":
                await create_performance_message_19(
                    message, sheet, target_row, subject_name_col, mark_col
                )
                break


async def create_debt_message_19(
    message: Message,
    sheet: Worksheet,
    target_row: int,
    subject_name_col: int,
    mark_col: int,
) -> None:
    """Создает сообщение с долгами студента."""
    debt_message = "*Ваши долги:*\n"
    for row in sheet.iter_rows(min_row=target_row, values_only=True):
        if row[mark_col] is not None and row[mark_col] == "долг":
            debt_message += f"◦ {row[subject_name_col].strip()}\n"
    await send_performance_message(message, debt_message)


async def create_performance_message_19(
    message: Message,
    sheet: Worksheet,
    target_row: int,
    subject_name_col: int,
    mark_col: int,
) -> None:
    """Создает сообщение с успеваемостью студента."""
    performance_message = "*Ваша успеваемость:*\n"
    for row in sheet.iter_rows(min_row=target_row, values_only=True):
        if row[mark_col] is not None and row[mark_col] != "долг":
            performance_message += (
                f"◦ {row[subject_name_col].strip()} — "
                f"*{row[mark_col].strip()}*\n"
            )
    await send_performance_message(message, performance_message)


async def send_performance_message(message: Message, re_message: str) -> None:
    """Отправляет сообщение с успеваемостью студенту."""
    if re_message == "*Ваша успеваемость:*\n":
        re_message = "*Ваша успеваемость еще не сформирована*"
    elif re_message == "*Ваши долги:*\n":
        re_message = "*У вас нет долгов*"

    await log_and_send_message(message.answer, re_message, parse_mode="MarkdownV2")


def register_performance_debts_check(dp: Dispatcher) -> None:
    dp.register_message_handler(
        send_data_processing_notification,
        UserTypeFilter("student"),
        content_types=["text"],
        text=["Успеваемость"],
    )
    dp.register_message_handler(
        send_data_processing_notification,
        UserTypeFilter("student"),
        content_types=["text"],
        text=["Долги"],
    )
