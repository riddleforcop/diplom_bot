import io, re

import aiohttp

from aiogram.dispatcher import FSMContext
from aiogram.types import Message

from openpyxl import load_workbook
from openpyxl.workbook import Workbook
from openpyxl.worksheet.worksheet import Worksheet

import tgbot.keyboards.reply as rkb
from tgbot.misc.process_student import (get_learning_students_from_sheet,
                                        process_student)
from ..group_edit_form import send_group_edit_form
from tgbot.models.database_instance import db
from tgbot.misc.decorators.log_decorator import log_and_send_message

group_name_request = "<b>Введите название группы, которую хотите обновить</b>"
failure_message = "Данные не удалось обработать, попробуйте позже..."

markdown_shielding_pattern = re.compile(r"([_*\[\]()~`>#+\-=|{}.!])")

async def check_year_of_enrollment(message: Message, state: FSMContext):
    state_data = await state.get_data()
    group_name = state_data["group_name"]
    if group_name[:2] != "21" and group_name[-2:] != "21":
        await open_performance_list(message, state)
    else:
        del_msg = await log_and_send_message(message.answer,
                "Обновление списка студентов групп 21 года не доступно",
                reply_markup=rkb.manager_keyboard)
        await state.update_data(del_msg=del_msg)
        await send_group_edit_form(message, state)

async def open_performance_list(message: Message, state: FSMContext):
    del_msg = await log_and_send_message(message.answer, "Происходит обновление...\n\n"
                                   "Это может занять несколько секунд")
    await state.update_data(del_msg=del_msg)

    group_name = (await state.get_data()).get("group_name")

    file_url = ('https://drive.google.com/u/0/uc?'
                f'id={(await db.get_performance_list_by_group_name(group_name)).split("/")[-2]}'
                '&export=download')

    workbook: Workbook
    try:
        async with aiohttp.ClientSession() as session:
            async with session.get(file_url) as response:
                response.raise_for_status()
                workbook = load_workbook(
                        filename=io.BytesIO(await response.read()))
    except Exception as e:
        await log_and_send_message(message.answer, failure_message)
        print(f"Unexpected error: {e}")
    else:
        await update_students_in_database(message, state, workbook[
            (await state.get_data()).get("group_name").upper()])


import logging

async def update_students_in_database(message: Message, state: FSMContext, sheet: Worksheet):

    learning_students = get_learning_students_from_sheet(sheet)

    logging.info(f"Найдено {len(learning_students)} студентов, соответствующих критериям")

    state_data = await state.get_data()
    group_name: str = state_data["group_name"]

    match = re.search(r"\d{2}", group_name)
    year = match.group() if match else "00"

    current_students = await db.get_students_by_group_name(group_name)
    current_student_list = [[[s[0], s[1], s[2]], s[3]] for s in current_students]

    learning_set = set(tuple(student) for student in learning_students)
    current_set = {tuple(s[0]) for s in current_student_list}

    unique_learning = list(learning_set - current_set)
    unique_current = [s for s in current_student_list if tuple(s[0]) in (current_set - learning_set)]

    logging.info(f"Добавляются новые: {len(unique_learning)}")
    logging.info(f"Удаляются отсутствующие: {len(unique_current)}")

    added_students_data = ""
    deleted_students = ""

    for student in unique_learning:
        added_students_data += await process_student(student, year, group_name)

    for student in unique_current:
        await db.delete_user_by_login(student[1])
        deleted_students += (f"◦ {student[0][0]} {student[0][1]} {student[0][2]};\n")

    del_msg = state_data["del_msg"]
    await del_msg.delete()

    if added_students_data == "" and deleted_students == "":
        await log_and_send_message(message.answer, f"В группе {group_name} ничего не изменилось",
                                   reply_markup=rkb.manager_keyboard)
        await state.finish()
        return

    group_name = markdown_shielding_pattern.sub(r"\\\1", group_name)
    added_students_data = markdown_shielding_pattern.sub(r"\\\1", added_students_data)
    deleted_students = markdown_shielding_pattern.sub(r"\\\1", deleted_students)

    await log_and_send_message(message.answer, f"Группа {group_name} обновлена\n"
                                               f"*Новые студенты:* \n{added_students_data}\n"
                                               f"*Удаленные студенты:*\n{deleted_students}",
                               parse_mode="MarkdownV2",
                               reply_markup=rkb.manager_keyboard)
    await state.finish()
