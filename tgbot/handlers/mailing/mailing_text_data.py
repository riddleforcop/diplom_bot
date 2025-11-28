import re

from aiogram.dispatcher import FSMContext

std_text = "Текст не введен"
std_groups = ["Группы не выбраны"]
std_managers = ["Менеджеры не выбраны"]
std_teachers = ["Преподаватели не выбраны"]
std_date = "Дата не выбрана"
std_time = "Время не выбрано"

mailing_recorded_msg = (
    "Рассылка записана в таблицу рассылок и будет "
    "отправлена в указанное время"
)
mailing_send_msg = "Рассылка отправлена"


def create_list(data: list[str], std_data: list[str]) -> str:
    if data == std_data:
        return std_data[0] + "\n"
    return (
        re.sub(r"^(.*)$", r"◦ `\1`;", "\n".join(data), flags=re.MULTILINE)
        + "\n"
    )


async def create_date_and_time_variable(state: FSMContext):
    state_data = await state.get_data()
    date = state_data["date"]
    time = state_data["time"]
    if date == std_date and time == std_time:
        mailing_date_and_time = "Сообщение будет отправлено мгновенно"
    elif date == std_date:
        mailing_date_and_time = f"Сообщение будет отправлено сегодня в {time}"
    elif time == std_time:
        mailing_date_and_time = f"Сообщение будет отправлено {date} в 00:00"
    else:
        mailing_date_and_time = f"Сообщение будет отправлено {date} в {time}"
    return mailing_date_and_time
