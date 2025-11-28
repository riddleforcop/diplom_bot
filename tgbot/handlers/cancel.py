from aiogram import Dispatcher
from aiogram.dispatcher import FSMContext
import tgbot.keyboards.reply as rkb
from aiogram.types import Message, CallbackQuery
from tgbot.misc.decorators.log_decorator import log_function_call, log_and_send_message
from aiogram.dispatcher.filters import Text
from tgbot.models.database_instance import db


async def msg_cancel_all(message: Message, state: FSMContext):
    """Отменяет любое действие и открывает главное меню (сообщение)."""
    user_type = await db.get_user_type(message.from_user.id)
    if user_type == "student":
        await log_and_send_message(message.answer, "Меню студента", reply_markup=rkb.student_keyboard)
    elif user_type == "teacher":
        await log_and_send_message(message.answer, "Меню преподавателя", reply_markup=rkb.teacher_keyboard)
    elif user_type == "manager":
        await log_and_send_message(message.answer, "Меню менеджера", reply_markup=rkb.manager_keyboard)
    else:
        await log_and_send_message(message.answer, "Пожалуйста авторизируйтесь\n"
                             "Для этого воспользуйтесь командой /start", 
                             reply_markup=rkb.empty_keyboard)
    await state.finish()


async def cq_cancel_all(callaback_query: CallbackQuery, state: FSMContext):
    """Отменяет любое действие и открывает главное меню (колбек)."""
    user_type = await db.get_user_type(callaback_query.from_user.id)
    if user_type == "student":
        await log_and_send_message(callaback_query.message.answer, "Меню студента", reply_markup=rkb.student_keyboard)
    elif user_type == "teacher":
        await log_and_send_message(callaback_query.message.answer, "Меню преподавателя", reply_markup=rkb.teacher_keyboard)
    elif user_type == "manager":
        await log_and_send_message(callaback_query.message.answer, "Меню менеджера", reply_markup=rkb.manager_keyboard)
    else:
        await log_and_send_message(callaback_query.message.answer, "Пожалуйста авторизируйтесь\n"
                                             "Для этого воспользуйтесь командой /start",
                                             reply_markup=rkb.empty_keyboard)
    await state.finish()

def register_cancel(dp: Dispatcher):
    dp.register_message_handler(msg_cancel_all, Text(equals="Отмена"), state="*")
    dp.register_message_handler(msg_cancel_all, commands=['cancel'], state="*")

