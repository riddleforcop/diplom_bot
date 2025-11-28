from aiogram.dispatcher import FSMContext
from aiogram.types import Message

from .mailing_text_data import (
    create_date_and_time_variable,
    create_list,
    std_groups,
    std_managers,
    std_teachers,
)
from tgbot.misc.decorators.log_decorator import log_and_send_message


async def send_mailing_notification(message: Message, state: FSMContext):
    state_data = await state.get_data()
    date_and_time = await create_date_and_time_variable(state)
    text = state_data["mailing_text"]
    groups = state_data["groups"]
    managers = state_data["managers"]
    teachers = state_data["teachers"]
    notification_text = ""
    if (
        groups == std_groups
        and managers == std_managers
        and teachers == std_teachers
    ):
        notification_text = (
            "*Получатели не выбраны!*\n" "Создание рассылки отменено"
        )
    else:
        notification_text += f"*Текст рассылки:*\n{text}\n\n"
        if groups != std_groups:
            notification_text += (
                "*Группы получатели:*\n" f"{create_list(groups, std_groups)}\n"
            )
        if managers != std_managers:
            notification_text += (
                "*Менеджеры получатели:*\n"
                f"{create_list(managers, std_managers)}\n"
            )
        if teachers != std_teachers:
            notification_text += (
                "*Преподаватели получатели:*\n"
                f"{create_list(teachers, std_teachers)}\n"
            )
        notification_text += f"*{date_and_time}*"
    await log_and_send_message(message.answer, notification_text, parse_mode="MARKDOWN")
