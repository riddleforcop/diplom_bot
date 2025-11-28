import enum
import re

from aiogram.dispatcher import FSMContext
from aiogram.types import Message

from tgbot.misc.decorators.log_decorator import log_function_call, log_and_send_message
from tgbot.misc.states import MailingsStates
from tgbot.models.database_instance import db

from .mailing_data_requests import (
    request_group_selection,
    request_manager_selection,
    request_teacher_selection,
)
from .mailing_text_data import std_groups, std_managers, std_teachers
from .manager_mailing_form import create_manager_mailing_form
from .teacher_mailing_form import create_teacher_mailing_form

pattern = {
    "date": re.compile(
        r"^(\d{1,2})" r"[\-./\\\s]" r"(\d{1,2})" r"[\-./\\\s]" r"(\d{2}|\d{4})$"
    ),
    "dateSeparator": re.compile(r"[\-./\\]"),
    "time": re.compile(r"^\d{1,2}:\d{2}(:\d{2})?$"),
    "splitByComma": re.compile(r",\s+"),
}


class TypeData(enum.Enum):
    MANAGER = 1
    TEACHER = 2
    GROUP = 3


def update_data(
    new_data: list[str],
    selected_data: list[str],
    all_data: list[str],
    type_data: TypeData,
) -> None:
    all_data_list: list[str] = []
    for data in all_data:
        if type_data != TypeData.GROUP:
            if data[2] is not None:
                all_data_list.append(f"{data[0]} {data[1]} {data[2]}")
            else:
                all_data_list.append(f"{data[0]} {data[1]}")
        else:
            all_data_list.append(data[0])

    for new_data in new_data:
        if new_data in selected_data:
            selected_data.remove(new_data)
        else:
            if new_data in all_data_list:
                if selected_data in [std_groups, std_teachers, std_managers]:
                    selected_data.clear()
                selected_data.append(new_data)


async def get_mailing_text(message: Message, state: FSMContext):
    await message.delete()
    state_data = await state.get_data()
    user_type = state_data["user_type"]
    del_msgs = state_data["del_msgs"]
    for msg in del_msgs:
        await msg.delete()
    await state.update_data(mailing_text=message.text, del_msgs=[])
    if user_type == "manager":
        await create_manager_mailing_form(message, state)
    else:
        await create_teacher_mailing_form(message, state)


# "Введите 'Подтвердить', чтобы отправить сообщение мгновенно"
async def get_mailing_date(message: Message, state: FSMContext):
    await message.delete()
    state_data = await state.get_data()
    del_msgs = state_data["del_msgs"]
    for msg in del_msgs:
        await msg.delete()

    regex_date = pattern["date"].fullmatch(message.text)
    if not regex_date:
        del_msgs = [
            await log_and_send_message(message.answer,
                text="<b>Дата введена некорректно!</b>\n\n"
                "Пожалуйста введите дату отправки в "
                "формате: <b>ДД-ММ-ГГГГ</b>.\n"
                "Пример 01-01-2021, 1-1-21, 1/1/2021, "
                "1.1.21"
            )
        ]
        await state.update_data(del_msgs=del_msgs)
    else:
        date: str
        if len(regex_date.group(3)) == 2:
            date = (
                f"{regex_date.group(1)}-{regex_date.group(2)}-"
                f"20{regex_date.group(3)}"
            )
        else:
            date = (
                f"{regex_date.group(1)}-{regex_date.group(2)}-"
                f"{regex_date.group(3)}"
            )

        await state.update_data(date=date, del_msgs=[])
        user_type = state_data["user_type"]
        if user_type == "manager":
            await create_manager_mailing_form(message, state)
        else:
            await create_teacher_mailing_form(message, state)


async def get_mailing_time(message: Message, state: FSMContext):
    state_data = await state.get_data()
    del_msgs = state_data["del_msgs"]
    for msg in del_msgs:
        await msg.delete()

    await message.delete()

    if not pattern["time"].fullmatch(message.text):
        del_msgs = [
            await log_and_send_message(message.answer,
                text="<b>Время введено некорректно!</b>\n\n"
                "Пожалуйста введите время отправки в "
                "формате: <b>ЧЧ:ММ</b>"
            )
        ]
        await state.update_data(del_msgs=del_msgs)
    else:
        await state.update_data(time=message.text, del_msgs=[])
        user_type = state_data["user_type"]

        if user_type == "manager":
            await create_manager_mailing_form(message, state)
        else:
            await create_teacher_mailing_form(message, state)


# Добавить возможность очищать группы
async def get_mailing_groups(message: Message, state: FSMContext):
    await message.delete()
    state_data = await state.get_data()
    user_type = state_data["user_type"]
    del_msgs = state_data["del_msgs"]
    for msg in del_msgs:
        await msg.delete()
    if message.text == "Подтвердить":
        await state.update_data(del_msgs=[])
        if user_type == "manager":
            await create_manager_mailing_form(message, state)
        elif user_type == "teacher":
            await create_teacher_mailing_form(message, state)
    else:
        selected_groups = state_data.get("groups")

        new_groups = pattern["splitByComma"].split(message.text)
        all_groups = await db.get_group_names()

        update_data(new_groups, selected_groups, all_groups, TypeData.GROUP)

        if len(selected_groups) == 0:
            selected_groups.append(std_groups[0])

        await state.update_data(groups=selected_groups)
        await request_group_selection(message, state)


async def get_mailing_managers(message: Message, state: FSMContext):
    await message.delete()
    state_data = await state.get_data()
    user_type = state_data.get("user_type")
    del_msgs = state_data["del_msgs"]
    for msg in del_msgs:
        await msg.delete()
    if message.text == "Подтвердить":
        await state.update_data(del_msgs=[])
        if user_type == "manager":
            await create_manager_mailing_form(message, state)
        elif user_type == "teacher":
            await create_teacher_mailing_form(message, state)
    else:
        selected_managers: list[str] = state_data.get("managers")

        new_managers: list[str] = pattern["splitByComma"].split(message.text)
        all_managers: list[str] = await db.get_users_by_type("manager")

        update_data(
            new_managers, selected_managers, all_managers, TypeData.MANAGER
        )

        if len(selected_managers) == 0:
            selected_managers.append(std_managers[0])

        await state.update_data(managers=selected_managers)
        await request_manager_selection(message, state)


async def get_mailing_teachers(message: Message, state: FSMContext):
    await message.delete()
    state_data = await state.get_data()
    user_type = state_data.get("user_type")
    del_msgs = state_data["del_msgs"]
    for msg in del_msgs:
        await msg.delete()
    if message.text == "Подтвердить":
        await state.update_data(del_msgs=[])
        if user_type == "manager":
            await create_teacher_mailing_form(message, state)
        elif user_type == "teacher":
            await create_teacher_mailing_form(message, state)
    else:
        new_teachers = pattern["splitByComma"].split(message.text)
        selected_teachers = state_data.get("teachers")

        all_teachers = await db.get_users_by_type("teacher")

        update_data(
            new_teachers, selected_teachers, all_teachers, TypeData.TEACHER
        )

        if len(selected_teachers) == 0:
            selected_teachers.append(std_teachers[0])

        await state.update_data(teachers=selected_teachers)
        await request_teacher_selection(message, state)


def register_mailing_data_processing(dp):
    dp.register_message_handler(
        get_mailing_text, state=MailingsStates.mailing_text_input_state
    )
    dp.register_message_handler(
        get_mailing_date, state=MailingsStates.date_input_state
    )
    dp.register_message_handler(
        get_mailing_time, state=MailingsStates.time_input_state
    )
    dp.register_message_handler(
        get_mailing_groups, state=MailingsStates.group_selection_state
    )
    dp.register_message_handler(
        get_mailing_managers, state=MailingsStates.manager_selection_state
    )
    dp.register_message_handler(
        get_mailing_teachers, state=MailingsStates.teacher_selection_state
    )
