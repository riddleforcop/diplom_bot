import io
import aiohttp
import asyncio
import re
from openpyxl import load_workbook
from openpyxl.utils import cell
from aiogram.types import Message
from tgbot.filters.user_type import UserTypeFilter
from tgbot.models.database_instance import db
from tgbot.misc.decorators.log_decorator import log_and_send_message

failure_message = "Данные не удалось обработать, попробуйте позже..."

# Удалять это!
async def send_data_processing_notification(message: Message):
    """Отправляет оповещение о начале обработки данных."""
    await message.delete()
    await log_and_send_message(message.answer, "Данные обрабатываются...\n"
                         "Это может занять несколько секунд")
    await prepare_excel_file(message)

async def prepare_excel_file(message: Message):
    """Подготавливает эксель таблицу группы для дальнейшей работы."""
    teacher_sname = await db.get_user_ln(message.from_user.id)
    teacher_fname = await db.get_user_fn(message.from_user.id)
    teacher_mname = await db.get_user_mn(message.from_user.id)
    teacher_name = teacher_sname[0] + " " + teacher_fname[0] + " " + teacher_mname[0]
    # await message.answer(teacher_name)
    file_url = await db.get_schedule_url()

    if not file_url:
        await log_and_send_message(message.answer, "Таблица ещё не была загружена.")
        return

    file_id = file_url.split('/')[-2]
    file_url = f'https://drive.google.com/u/0/uc?id={file_id}&export=download'
    failure_flag = 0
    try:
        async with aiohttp.ClientSession() as session:
            async with session.get(file_url) as response:
                response.raise_for_status()
                workbook = load_workbook(filename=io.BytesIO(await response.read()))
    except Exception as e:
        await log_and_send_message(message.answer, failure_message)
        print(f"Unexpected error: {e}")
        failure_flag = 1
    if not failure_flag:
        await find_and_process_sheet(message, teacher_name, workbook)

async def find_and_process_sheet(message: Message, teacher_name: str, workbook):
    """Находит и обрабатывает определенный лист в эксель таблице."""
    sheet_name_to_find = "22.02.2025"  # Замените на имя листа, который вы ищете

    try:
        sheet = workbook[sheet_name_to_find]
        await find_teacher_schedule(message, teacher_name, sheet)  # Замените "ФИО преподавателя" на имя вашего учителя

    except KeyError:
        await log_and_send_message(message.answer, f"Лист с именем '{sheet_name_to_find}' не найден в таблице.")

async def find_teacher_schedule(message: Message, teacher_name: str, sheet):
    """Находит расписание для конкретного учителя на листе в эксель таблице."""
    try:
        schedule_by_lesson = {}  # Словарь для хранения расписания по номеру пары

        # Перебираем все ячейки на листе
        for row in sheet.iter_rows(min_row=1, max_row=sheet.max_row, min_col=1, max_col=sheet.max_column):
            for cell in row:
                # Проверяем, содержит ли ячейка учителя в названии предмета
                subject_name = cell.value
                if subject_name and teacher_name.lower() in subject_name.lower():
                    # Извлекаем номер пары из ячейки
                    lesson_number = str(sheet.cell(row=cell.row, column=1).value)
                    lesson_number_match = re.search(r'\d+', lesson_number)
                    if lesson_number_match:
                        lesson_number = int(lesson_number_match.group())
                    else:
                        # Обработка ситуации, если число не найдено
                        lesson_number = 0

                    # Извлекаем информацию о группе
                    group_cell = sheet.cell(row=cell.row - lesson_number, column=cell.column)
                    group_name = group_cell.value

                    # Добавляем информацию в словарь
                    if lesson_number not in schedule_by_lesson:
                        schedule_by_lesson[lesson_number] = []

                    if group_name:
                        schedule_by_lesson[lesson_number].append(
                            f"Предмет '{subject_name}', группа {group_name}")

        # Выводим информацию
        for lesson_number, schedule in schedule_by_lesson.items():
            if schedule:
                await log_and_send_message(message.answer, f"{lesson_number} пара:\n" + "\n".join(schedule))
            else:
                await log_and_send_message(message.answer, f"{lesson_number} пара:\nНет пар")
    except Exception as e:
        await log_and_send_message(message.answer, f"Произошла ошибка при поиске расписания: {e}")


def register_parsing_schedule_teacher_check(dp):
    dp.register_message_handler(send_data_processing_notification, UserTypeFilter("teacher"),
                                content_types=['text'], text=['Расписание'])