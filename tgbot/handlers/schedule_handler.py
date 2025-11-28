"""Обработчик запросов расписания."""
from html import escape
from aiogram.types import Message
from tgbot.filters.user_type import UserTypeFilter
from tgbot.models.database_instance import db
from tgbot.misc.decorators.log_decorator import log_and_send_message
from loguru import logger


async def send_schedule(message: Message):
    """Отправляет расписание студенту из БД."""
    try:
        # Получаем группу студента
        group_name = await db.get_user_group_name(message.from_user.id)
        if not group_name:
            await log_and_send_message(
                message.answer,
                "Не удалось определить вашу группу. Обратитесь к администратору."
            )
            return
        
        # Получаем ближайшую дату расписания
        schedule_date = await db.get_nearest_schedule_date(group_name)
        
        if not schedule_date:
            await log_and_send_message(
                message.answer,
                "Расписание для вашей группы пока не загружено. Попробуйте позже или обратитесь к менеджеру для обновления."
            )
            return
        
        # Получаем расписание из БД
        schedule_data = await db.get_schedule_for_group(group_name, schedule_date)
        
        if not schedule_data:
            await log_and_send_message(
                message.answer,
                f"На {schedule_date} для группы {group_name} пар не найдено."
            )
            return
        
        # Форматируем расписание
        schedule_text = format_schedule_message(schedule_date, group_name, schedule_data)
        
        # Отправляем сообщение
        await log_and_send_message(message.answer, schedule_text, parse_mode="HTML")
        
    except Exception as e:
        logger.error(f"Ошибка при получении расписания: {e}", exc_info=True)
        await log_and_send_message(
            message.answer,
            "Произошла ошибка при получении расписания. Попробуйте позже."
        )


def format_schedule_message(date: str, group_name: str, schedule_data: list) -> str:
    """Форматирует расписание для отправки в Telegram."""
    # Форматируем дату
    try:
        from datetime import datetime
        date_obj = datetime.strptime(date, "%Y-%m-%d")
        formatted_date = date_obj.strftime("%d.%m.%Y")
    except:
        formatted_date = date
    
    message_parts = [
        f"<b>Расписание на {formatted_date}</b>",
        f"<b>Группа:</b> {escape_html(group_name)}",
        ""
    ]
    
    for para_data in schedule_data:
        if len(para_data) >= 4:
            para_num = para_data[0]
            para_time = para_data[1] if para_data[1] else ""
            para_text = para_data[2] if para_data[2] else ""
            para_url = para_data[3] if len(para_data) > 3 and para_data[3] else None
            
            # Форматируем пару
            time_part = f" ({para_time})" if para_time else ""
            para_header = f"<b>{para_num} пара{time_part}</b>"
            
            if para_url:
                # Если есть ссылка, создаем HTML ссылку
                escaped_text = escape_html(para_text)
                para_line = f"{para_header}: <a href=\"{para_url}\">{escaped_text}</a>"
            else:
                # Если ссылки нет, просто текст
                para_line = f"{para_header}: {escape_html(para_text)}"
            
            message_parts.append(para_line)
            message_parts.append("")  # Пустая строка между парами
    
    return "\n".join(message_parts)


def escape_html(text: str) -> str:
    """Экранирует HTML символы."""
    if not text:
        return ""
    return escape(str(text))


async def update_schedule_manual(message: Message):
    """Ручное обновление расписания (для менеджеров)."""
    try:
        await log_and_send_message(
            message.answer,
            "Начинаю обновление расписания... Это может занять некоторое время."
        )
        
        from tgbot.misc.schedule_updater import schedule_updater
        await schedule_updater._update_schedule()
        
        await log_and_send_message(
            message.answer,
            "Расписание успешно обновлено!"
        )
        
    except Exception as e:
        logger.error(f"Ошибка при ручном обновлении расписания: {e}")
        await log_and_send_message(
            message.answer,
            f"Ошибка при обновлении расписания: {str(e)}"
        )


def register_schedule_handler(dp):
    """Регистрирует обработчик расписания."""
    dp.register_message_handler(
        send_schedule,
        UserTypeFilter("student"),
        content_types=['text'],
        text=['Расписание']
    )
    
    # Ручное обновление для менеджеров
    dp.register_message_handler(
        update_schedule_manual,
        UserTypeFilter("manager"),
        content_types=['text'],
        text=['Обновить расписание']
    )

