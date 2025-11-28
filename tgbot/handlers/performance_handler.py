"""Обработчик запросов успеваемости и долгов."""
from html import escape
from aiogram.types import Message
from tgbot.filters.user_type import UserTypeFilter
from tgbot.models.database_instance import db
from tgbot.misc.decorators.log_decorator import log_and_send_message
from loguru import logger


async def send_performance(message: Message):
    """Отправляет успеваемость студенту из БД."""
    try:
        # Получаем ФИО и группу студента
        student_fio = await db.get_fio(message.from_user.id)
        group_name = await db.get_user_group_name(message.from_user.id)
        
        if not student_fio or not group_name:
            await log_and_send_message(
                message.answer,
                "Не удалось определить ваши данные. Обратитесь к администратору."
            )
            return
        
        # Получаем успеваемость из БД
        performance_data = await db.get_performance_for_student(group_name, student_fio)
        
        if not performance_data:
            await log_and_send_message(
                message.answer,
                "Ваша успеваемость пока не загружена. Попробуйте позже или обратитесь к менеджеру для обновления."
            )
            return
        
        # Форматируем сообщение
        performance_text = format_performance_message(performance_data)
        
        # Отправляем сообщение
        await log_and_send_message(message.answer, performance_text, parse_mode="HTML")
        
    except Exception as e:
        logger.error(f"Ошибка при получении успеваемости: {e}", exc_info=True)
        await log_and_send_message(
            message.answer,
            "Произошла ошибка при получении успеваемости. Попробуйте позже."
        )


async def send_debts(message: Message):
    """Отправляет долги студенту из БД."""
    try:
        # Получаем ФИО и группу студента
        student_fio = await db.get_fio(message.from_user.id)
        group_name = await db.get_user_group_name(message.from_user.id)
        
        if not student_fio or not group_name:
            await log_and_send_message(
                message.answer,
                "Не удалось определить ваши данные. Обратитесь к администратору."
            )
            return
        
        # Получаем долги из БД
        debts_data = await db.get_debts_for_student(group_name, student_fio)
        
        if not debts_data:
            await log_and_send_message(
                message.answer,
                "<b>У вас нет долгов!</b>"
            )
            return
        
        # Форматируем сообщение
        debts_text = format_debts_message(debts_data)
        
        # Отправляем сообщение
        await log_and_send_message(message.answer, debts_text, parse_mode="HTML")
        
    except Exception as e:
        logger.error(f"Ошибка при получении долгов: {e}", exc_info=True)
        await log_and_send_message(
            message.answer,
            "Произошла ошибка при получении долгов. Попробуйте позже."
        )


def format_performance_message(performance_data: list) -> str:
    """Форматирует успеваемость для отправки в Telegram."""
    message_parts = [
        "<b>Ваша успеваемость:</b>",
        ""
    ]
    
    has_grades = False
    
    for discipline_data in performance_data:
        if len(discipline_data) >= 2:
            discipline = discipline_data[0] if discipline_data[0] else ""
            grade = discipline_data[1] if discipline_data[1] else ""
            
            if discipline and grade:
                message_parts.append(f"◦ {escape_html(discipline)} — <b>{escape_html(grade)}</b>")
                has_grades = True
    
    if not has_grades:
        return "<b>Ваша успеваемость еще не сформирована</b>"
    
    return "\n".join(message_parts)


def format_debts_message(debts_data: list) -> str:
    """Форматирует долги для отправки в Telegram."""
    message_parts = [
        "<b>Ваши долги:</b>",
        ""
    ]
    
    for debt_data in debts_data:
        if len(debt_data) >= 1 and debt_data[0]:
            discipline = debt_data[0]
            message_parts.append(f"◦ {escape_html(discipline)}")
    
    return "\n".join(message_parts)


def escape_html(text: str) -> str:
    """Экранирует HTML символы."""
    if not text:
        return ""
    return escape(str(text))


async def update_performance_manual(message: Message):
    """Ручное обновление успеваемости (для менеджеров)."""
    try:
        await log_and_send_message(
            message.answer,
            "Начинаю обновление успеваемости и долгов... Это может занять некоторое время."
        )
        
        from tgbot.misc.performance_updater import performance_updater
        await performance_updater._update_performance()
        
        await log_and_send_message(
            message.answer,
            "Успеваемость и долги успешно обновлены!"
        )
        
    except Exception as e:
        logger.error(f"Ошибка при ручном обновлении успеваемости: {e}")
        await log_and_send_message(
            message.answer,
            f"Ошибка при обновлении успеваемости: {str(e)}"
        )


def register_performance_handler(dp):
    """Регистрирует обработчики успеваемости и долгов."""
    dp.register_message_handler(
        send_performance,
        UserTypeFilter("student"),
        content_types=['text'],
        text=['Успеваемость']
    )
    
    dp.register_message_handler(
        send_debts,
        UserTypeFilter("student"),
        content_types=['text'],
        text=['Долги']
    )
    
    # Ручное обновление для менеджеров
    dp.register_message_handler(
        update_performance_manual,
        UserTypeFilter("manager"),
        content_types=['text'],
        text=['Обновить успеваемость']
    )

