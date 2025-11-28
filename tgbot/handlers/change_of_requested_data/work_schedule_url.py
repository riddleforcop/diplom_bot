from aiogram.types import Message
from aiogram.dispatcher import FSMContext

import tgbot.keyboards.reply as rkb
from tgbot.filters.user_type import UserTypeFilter
from tgbot.misc.states import WorkScheduleURLChangeStates
from tgbot.misc.URL_validator import is_string_an_url
from tgbot.models.database_instance import db
from tgbot.misc.decorators.log_decorator import log_and_send_message


async def request_work_schedule_url(message: Message):
    await log_and_send_message(message.answer, text="Пожалуйста введите ссылку на график работы преподавателей",
                         reply_markup=rkb.url_change_cancel_keyboard)
    await WorkScheduleURLChangeStates.first()


async def change_work_schedule_url(message: Message, state: FSMContext):
    if is_string_an_url(message.text):
        await db.change_work_schedule_url(message.text)
        await log_and_send_message(message.answer, text="График работы преподавателей изменен", reply_markup=rkb.manager_keyboard)
    else:
        await log_and_send_message(message.answer, text="Ссылка введена некорректно", reply_markup=rkb.manager_keyboard)
    await state.finish()


def register_work_schedule_change(dp):
    dp.register_message_handler(request_work_schedule_url, UserTypeFilter("manager"),
                                content_types=['text'], text='Заменить график работы')
    dp.register_message_handler(change_work_schedule_url,
                                state=WorkScheduleURLChangeStates.change_work_schedule_url_state)
