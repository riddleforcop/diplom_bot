import inspect
import logging
import os
import sys
import ssl
import asyncio
from typing import Optional

from aiogram import Bot, Dispatcher
from aiogram.contrib.fsm_storage.memory import MemoryStorage
from aiogram.utils.executor import Executor
from aiogram.utils.exceptions import NetworkError
from loguru import logger

from tgbot.config import load_config
from tgbot.filters.user_type import UserTypeFilter
from tgbot.middlewares.network_error_handler import register_network_error_handler
from tgbot.handlers import (
    register_authorization,
    register_cancel,
    register_change_user_password,
    register_employee_add,
    register_employees_del,
    register_group_add,
    register_group_del,
    register_group_form_interaction,
    register_group_name_change,
    register_group_selection,
    register_learning_schedule_change,
    register_login_change,
    register_logout,
    register_mailing_data_processing,
    register_mailing_form_interaction,
    register_mailings_link_change,
    register_manager_mailing_form,
    register_menu,
    register_parsing_schedule_check,
    register_parsing_schedule_teacher_check,
    register_password_change,
    register_performance_debts_check,
    register_performance_list_change,
    register_problem_reporting_email_change,
    register_reports_change,
    register_requested_data_sending,
    register_retakes_change,
    register_role_chenge,
    register_schedule_change,
    register_student_list_interaction,
    register_teacher_mailing_form,
    register_work_schedule_change,
)
from tgbot.handlers.schedule_handler import register_schedule_handler
from tgbot.handlers.performance_handler import register_performance_handler

# from tgbot.handlers.mailing.delayed_mailing_send import check_msgs_list
from tgbot.misc.commands import set_commands
from tgbot.models.database_instance import db


async def create_bot_with_retry(token: str, max_retries: int = 3) -> Bot:
    """Создает бота с повторными попытками при SSL ошибках."""
    for attempt in range(max_retries):
        try:
            # Используем стандартный бот (aiogram 2.x не поддерживает кастомные сессии)
            logger.info(f"Creating bot (attempt {attempt + 1}/{max_retries})...")
            bot = Bot(token=token, parse_mode="HTML")
            
            # Проверяем соединение
            await bot.get_me()
            logger.info("Bot connection established successfully")
            return bot
            
        except (NetworkError, ssl.SSLError, OSError) as e:
            logger.warning(f"Connection attempt {attempt + 1} failed: {e}")
            if attempt < max_retries - 1:
                delay = 2 ** attempt  # Exponential backoff
                logger.info(f"Retrying in {delay} seconds...")
                await asyncio.sleep(delay)
            else:
                logger.error(f"All connection attempts failed after {max_retries} tries")
                raise


def register_all_middlewares(dp: Dispatcher) -> None:
    """Регистрирует все мидлвари."""
    register_network_error_handler(dp)

def register_all_filters(dp: Dispatcher) -> None:
    """Регистрирует все фильтры."""
    dp.filters_factory.bind(UserTypeFilter)


def register_all_handlers(dp: Dispatcher) -> None:
    """Регистрирует все хэндлеры."""
    register_cancel(dp)
    register_authorization(dp)
    register_logout(dp)
    register_menu(dp)
    register_schedule_change(dp)
    register_work_schedule_change(dp)
    register_learning_schedule_change(dp)
    register_mailings_link_change(dp)
    register_reports_change(dp)
    register_retakes_change(dp)
    register_problem_reporting_email_change(dp)
    # register_performance_debts_check(dp)  # Отключен - используем новый обработчик из БД
    register_group_add(dp)
    register_employee_add(dp)
    register_change_user_password(dp)
    register_group_del(dp)
    register_employees_del(dp)
    register_login_change(dp)
    register_password_change(dp)
    register_mailing_data_processing(dp)
    register_mailing_form_interaction(dp)
    register_manager_mailing_form(dp)
    register_teacher_mailing_form(dp)
    register_requested_data_sending(dp)
    register_role_chenge(dp)
    register_group_selection(dp)
    register_group_form_interaction(dp)
    register_group_name_change(dp)
    register_performance_list_change(dp)
    register_student_list_interaction(dp)
    # register_parsing_schedule_check(dp)  # Отключен - используем новый обработчик из БД
    register_parsing_schedule_teacher_check(dp)
    register_schedule_handler(dp)  # Новый обработчик расписания из БД
    register_performance_handler(dp)  # Новый обработчик успеваемости и долгов из БД


# def set_scheduled_jobs(scheduler, bot):
#     """Устанавливает запланированные события."""
#     scheduler.add_job(check_msgs_list, "interval", seconds=60, args=(bot,))


async def on_startup(dispatcher: Dispatcher) -> None:
    """Выполняется при запуске бота."""
    await db.create_tables()
    await set_commands(dispatcher.bot)
    
    # Запускаем планировщики обновления
    from tgbot.misc.schedule_updater import schedule_updater
    from tgbot.misc.performance_updater import performance_updater
    await schedule_updater.start()
    await performance_updater.start()
    
    logger.info("Bot started")


async def on_shutdown(dispatcher: Dispatcher) -> None:
    """Выполняется при завершении работы бота."""
    from tgbot.misc.schedule_updater import schedule_updater
    from tgbot.misc.performance_updater import performance_updater
    await schedule_updater.stop()
    await performance_updater.stop()
    logger.warning("Shutting down..")


class InterceptHandler(logging.Handler):
    def emit(self, record: logging.LogRecord) -> None:
        # Get corresponding Loguru level if it exists.
        try:
            level: str | int = logger.level(record.levelname).name
        except ValueError:
            level = record.levelno

        # Find caller from where originated the logged message.
        frame, depth = inspect.currentframe(), 0
        while frame:
            filename = frame.f_code.co_filename
            is_logging = filename == logging.__file__
            is_frozen = "importlib" in filename and "_bootstrap" in filename
            if depth > 0 and not (is_logging or is_frozen):
                break
            frame = frame.f_back
            depth += 1

        logger.opt(depth=depth, exception=record.exc_info).log(
            level, record.getMessage()
        )




def main() -> None:
    """Задает все необходимые переменные для работы бота и запускает его."""
    config = load_config("config.ini")

    if config.logging.file and not os.path.exists(config.logging.file):
        os.makedirs(os.path.dirname(config.logging.file), exist_ok=True)

    logger.remove()

    if config.logging.file:
        logger.add(
            sink=config.logging.file,
            level=config.logging.level,
            format=config.logging.format,
            colorize=False,
            rotation=config.logging.rotation,
            compression=config.logging.compression,
            encoding="utf-8",
        )
        logger.add(
            sink=config.logging.file.replace(".log", "_color.log"),
            level=config.logging.level,
            format=config.logging.format,
            colorize=True,
            rotation=config.logging.rotation,
            compression=config.logging.compression,
            encoding="utf-8",
        )

    if config.logging.stdout:
        logger.add(
            sink=sys.stdout,
            level=config.logging.level,
            format=config.logging.format,
            colorize=True,
            backtrace=True,
            diagnose=True,
            enqueue=True,
        )

    logger.level("INFO", color="<cyan>")

    logging.basicConfig(handlers=[InterceptHandler()], level=0, force=True)

    logger.info("Starting bot with retry mechanism")
    storage = MemoryStorage()

    # Создаем бота без retry для совместимости с executor
    try:
        bot = Bot(token=config.tg_bot.token, parse_mode="HTML")
    except Exception as e:
        logger.error(f"Failed to create bot: {e}")
        return

    dp = Dispatcher(bot, storage=storage)
    bot["config"] = config

    register_all_middlewares(dp)
    register_all_filters(dp)
    register_all_handlers(dp)

    executor = Executor(dp, skip_updates=True)
    executor.on_startup(on_startup)
    executor.on_shutdown(on_shutdown)

    try:
        executor.start_polling()
    except KeyboardInterrupt:
        logger.info("Bot stopped by user")
    except Exception as e:
        logger.error(f"Bot crashed: {e}")
        raise


if __name__ == "__main__":
    main()
