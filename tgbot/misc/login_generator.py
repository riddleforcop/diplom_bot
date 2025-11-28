import itertools
import logging

from transliterate import translit

from tgbot.models.database_instance import db


async def generate_login(fio: list[str | None], year: str) -> str:
    """Генерирует логин."""
    logging.info(f"Генерируем логин для ФИО: {fio}, год: {year}")
    
    # Проверяем, что у нас есть минимум имя и фамилия
    if not fio or len(fio) < 2 or not fio[0] or not fio[1]:
        logging.error(f"Недостаточно данных для генерации логина: {fio}")
        return f"unknown.{year}"
    
    first_name_en = translit(fio[0], "ru", reversed=True).lower()
    last_name_en = translit(fio[1], "ru", reversed=True).lower()
    logging.info(f"Транслитерация: {fio[0]} -> {first_name_en}, {fio[1]} -> {last_name_en}")
    
    # Проверяем, что транслитерация прошла успешно
    if not first_name_en or not last_name_en:
        logging.error(f"Ошибка транслитерации: {fio[0]} -> {first_name_en}, {fio[1]} -> {last_name_en}")
        return f"unknown.{year}"
    
    if fio[2] is None or not fio[2]:
        initials = first_name_en[0] + last_name_en[0]
        logging.info(f"Инициалы без отчества: {initials}")
    else:
        middle_name_en = translit(fio[2], "ru", reversed=True).lower()
        if middle_name_en:
            initials = first_name_en[0] + last_name_en[0] + middle_name_en[0]
            logging.info(f"Инициалы с отчеством: {initials} (отчество: {fio[2]} -> {middle_name_en})")
        else:
            initials = first_name_en[0] + last_name_en[0]
            logging.info(f"Ошибка транслитерации отчества, используем инициалы без отчества: {initials}")
    
    login_base: str = initials + "." + year
    logging.info(f"Базовый логин: {login_base}")

    logging.info("Получаем список существующих логинов из БД...")
    logins = await db.get_logins()
    logging.info(f"Найдено существующих логинов: {len(logins)}")
    
    for i in itertools.count(start=1):
        login = f"{login_base}.{i!s}"
        logging.info(f"Проверяем логин: {login}")
        if login not in [log[0] for log in logins]:
            logging.info(f"Логин {login} свободен, используем его")
            return login

        logins.append((login,))
        logging.info(f"Логин {login} занят, пробуем следующий")

    logging.warning(f"Не удалось найти свободный логин для базового {login_base}")
    return login_base
