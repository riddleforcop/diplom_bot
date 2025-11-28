"""Осуществляет все запросы к базе данных."""
import aiosqlite
import logging


logger = logging.getLogger(__name__)

class Database:
    def __init__(self, db_file):
        self.db_name = db_file

    async def create_tables(self):
        """Создает все необходимые таблицы."""
        async with aiosqlite.connect(self.db_name) as db:
            async with db.cursor() as cursor:
                # Удаляем старые таблицы с неправильной структурой (миграция)
                await cursor.execute("DROP TABLE IF EXISTS schedule_data")
                await cursor.execute("DROP TABLE IF EXISTS old_performance_data")
                await cursor.execute("DROP TABLE IF EXISTS old_debts_data")
                await db.commit()
                await cursor.execute('''CREATE TABLE IF NOT EXISTS users 
                (login TEXT PRIMARY KEY,
                telegram_id INTEGER,
                last_name TEXT,
                first_name TEXT,
                middle_name TEXT,
                password TEXT,
                user_type TEXT,
                group_name TEXT,
                FOREIGN KEY (group_name) REFERENCES groups(group_name))''')

                await cursor.execute('''CREATE TABLE IF NOT EXISTS groups 
                (group_name TEXT PRIMARY KEY,
                performance_list_url TEXT)''')

                await cursor.execute('''CREATE TABLE IF NOT EXISTS report_cards 
                (report_cards_url TEXT PRIMARY KEY)''')

                await cursor.execute('''CREATE TABLE IF NOT EXISTS retake_cards 
                (retake_cards_url TEXT PRIMARY KEY)''')

                await cursor.execute('''CREATE TABLE IF NOT EXISTS schedule 
                (schedule_url TEXT PRIMARY KEY)''')

                await cursor.execute('''CREATE TABLE IF NOT EXISTS work_schedule 
                (work_schedule_url TEXT PRIMARY KEY)''')

                await cursor.execute('''CREATE TABLE IF NOT EXISTS learning_schedule 
                                (learning_schedule_url TEXT PRIMARY KEY)''')

                await cursor.execute('''CREATE TABLE IF NOT EXISTS mailings 
                            (mailings_url TEXT PRIMARY KEY)''')
                
                await cursor.execute('''CREATE TABLE IF NOT EXISTS problem_reporting_email 
                            (email TEXT PRIMARY KEY)''')

                # Таблица дат расписания (нормализация)
                await cursor.execute('''CREATE TABLE IF NOT EXISTS schedule_dates 
                            (date_id INTEGER PRIMARY KEY AUTOINCREMENT,
                            date TEXT NOT NULL UNIQUE)''')

                # Таблица пар расписания (ссылается на дату)
                await cursor.execute('''CREATE TABLE IF NOT EXISTS schedule_lessons 
                            (id INTEGER PRIMARY KEY AUTOINCREMENT,
                            date_id INTEGER NOT NULL,
                            group_name TEXT NOT NULL,
                            para_number INTEGER NOT NULL,
                            para_time TEXT,
                            para_text TEXT,
                            para_url TEXT,
                            FOREIGN KEY (date_id) REFERENCES schedule_dates(date_id),
                            UNIQUE(date_id, group_name, para_number))''')

                # Индексы для быстрого поиска
                await cursor.execute('''CREATE INDEX IF NOT EXISTS idx_schedule_lessons_date_group 
                            ON schedule_lessons(date_id, group_name)''')
                await cursor.execute('''CREATE INDEX IF NOT EXISTS idx_schedule_lessons_group 
                            ON schedule_lessons(group_name)''')
                await cursor.execute('''CREATE INDEX IF NOT EXISTS idx_schedule_dates_date 
                            ON schedule_dates(date)''')

                # Миграция: удаляем старые таблицы со старой структурой перед созданием новых
                # Это безопасно, так как данные будут перепарсены из Excel при следующем обновлении
                await cursor.execute("DROP TABLE IF EXISTS schedule_data")
                await cursor.execute("DROP TABLE IF EXISTS performance_data")
                await cursor.execute("DROP TABLE IF EXISTS debts_data")
                await cursor.execute("DROP TABLE IF EXISTS performance_students")
                await cursor.execute("DROP TABLE IF EXISTS disciplines")
                await db.commit()
                logger.info("Выполнена миграция: удалены старые таблицы")

                # Таблица студентов для успеваемости (нормализация)
                await cursor.execute('''CREATE TABLE IF NOT EXISTS performance_students 
                            (student_id INTEGER PRIMARY KEY AUTOINCREMENT,
                            group_name TEXT NOT NULL,
                            student_fio TEXT NOT NULL,
                            UNIQUE(group_name, student_fio))''')

                # Таблица дисциплин (нормализация)
                await cursor.execute('''CREATE TABLE IF NOT EXISTS disciplines 
                            (discipline_id INTEGER PRIMARY KEY AUTOINCREMENT,
                            discipline_name TEXT NOT NULL UNIQUE)''')

                # Таблица успеваемости (ссылается на студентов и дисциплины)
                await cursor.execute('''CREATE TABLE IF NOT EXISTS performance_data 
                            (id INTEGER PRIMARY KEY AUTOINCREMENT,
                            student_id INTEGER NOT NULL,
                            discipline_id INTEGER NOT NULL,
                            grade TEXT,
                            updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
                            FOREIGN KEY (student_id) REFERENCES performance_students(student_id),
                            FOREIGN KEY (discipline_id) REFERENCES disciplines(discipline_id),
                            UNIQUE(student_id, discipline_id))''')

                # Индексы для успеваемости
                await cursor.execute('''CREATE INDEX IF NOT EXISTS idx_performance_student 
                            ON performance_data(student_id)''')
                await cursor.execute('''CREATE INDEX IF NOT EXISTS idx_performance_discipline 
                            ON performance_data(discipline_id)''')
                await cursor.execute('''CREATE INDEX IF NOT EXISTS idx_performance_students_group_fio 
                            ON performance_students(group_name, student_fio)''')

                # Таблица долгов (ссылается на студентов и дисциплины)
                await cursor.execute('''CREATE TABLE IF NOT EXISTS debts_data 
                            (id INTEGER PRIMARY KEY AUTOINCREMENT,
                            student_id INTEGER NOT NULL,
                            discipline_id INTEGER NOT NULL,
                            updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
                            FOREIGN KEY (student_id) REFERENCES performance_students(student_id),
                            FOREIGN KEY (discipline_id) REFERENCES disciplines(discipline_id),
                            UNIQUE(student_id, discipline_id))''')

                # Индексы для долгов
                await cursor.execute('''CREATE INDEX IF NOT EXISTS idx_debts_student 
                            ON debts_data(student_id)''')
                await cursor.execute('''CREATE INDEX IF NOT EXISTS idx_debts_discipline 
                            ON debts_data(discipline_id)''')

                await db.commit()

    async def get_user_type(self, telegram_id):
        async with aiosqlite.connect(self.db_name) as db:
            async with db.cursor() as cursor:
                await cursor.execute("SELECT user_type FROM users WHERE telegram_id = ?", (telegram_id,))
                result = await cursor.fetchone()
                if result is not None:
                    return result[0]
                else:
                    return None

    async def users_exist(self):
        async with aiosqlite.connect(self.db_name) as db:
            async with db.cursor() as cursor:
                await cursor.execute("SELECT COUNT(*) FROM users")
                result = await cursor.fetchone()
                if result[0] == 0:
                    return False
                else:
                    return True

    async def add_user(self, fio, login, password, user_type, group_name=None):
        logger.info(f"Добавляем пользователя в БД: login={login}, fio={fio}, group={group_name}")
        try:
            async with aiosqlite.connect(self.db_name) as db:
                async with db.cursor() as cursor:
                    logger.info(f"Выполняем INSERT запрос для пользователя {login}")
                    res = await cursor.execute(
                        "INSERT INTO 'users' (last_name, first_name, middle_name, login, password, group_name, "
                        "user_type)"
                        "VALUES (?, ?, ?, ?, ?, ?, ?)",
                        (fio[0], fio[1], fio[2], login, password, group_name, user_type))
                    logger.info(f"INSERT запрос выполнен, коммитим изменения")
                    await db.commit()
                    logger.info(f"Пользователь {login} успешно добавлен в БД")
                    return res
        except Exception as e:
            logger.error(f"Ошибка при добавлении пользователя {login} в БД: {e}")
            raise

    async def connect_telegram_id(self, telegram_id, login):
        async with aiosqlite.connect(self.db_name) as db:
            async with db.cursor() as cursor:
                result = await cursor.execute("UPDATE 'users' SET telegram_id = ? WHERE login = ?",
                                              (telegram_id, login))
                await db.commit()
                return result

    async def delete_user_id(self, telegram_id):
        new_id = None
        async with aiosqlite.connect(self.db_name) as db:
            async with db.cursor() as cursor:
                result = await cursor.execute("UPDATE 'users' SET telegram_id = ? WHERE telegram_id = ?",
                                              (new_id, telegram_id))
                await db.commit()
                return result

    async def check_auth_data(self, login, password):
        async with aiosqlite.connect(self.db_name) as db:
            async with db.cursor() as cursor:
                await cursor.execute("SELECT password FROM 'users' WHERE login = ?", (login,))
                check = await cursor.fetchone()
                if check is not None and check[0] == password:
                    result = "correct"
                else:
                    result = "incorrect"
                return result

    # Сделать норм return
    async def get_fio(self, telegram_id):
        async with aiosqlite.connect(self.db_name) as db:
            async with db.cursor() as cursor:
                await cursor.execute("SELECT last_name, first_name, middle_name FROM 'users' WHERE telegram_id = ?",
                                     (telegram_id,))
                fio = await cursor.fetchone()
                if fio[2] is None:
                    return fio[0] + " " + fio[1]
                else:
                    return fio[0] + " " + fio[1] + " " + fio[2]

    async def get_user_fn(self, telegram_id):
        async with aiosqlite.connect(self.db_name) as db:
            async with db.cursor() as cursor:
                await cursor.execute("SELECT first_name FROM 'users' WHERE telegram_id = ?", (telegram_id,))
                result = await cursor.fetchone()
                return result

    async def get_user_mn(self, telegram_id):
        async with aiosqlite.connect(self.db_name) as db:
            async with db.cursor() as cursor:
                await cursor.execute("SELECT middle_name FROM 'users' WHERE telegram_id = ?", (telegram_id,))
                result = await cursor.fetchone()
                return result

    async def get_user_ln(self, telegram_id):
        async with aiosqlite.connect(self.db_name) as db:
            async with db.cursor() as cursor:
                await cursor.execute("SELECT last_name FROM 'users' WHERE telegram_id = ?", (telegram_id,))
                result = await cursor.fetchone()
                return result

    async def get_login(self, telegram_id):
        async with aiosqlite.connect(self.db_name) as db:
            async with db.cursor() as cursor:
                await cursor.execute("SELECT login FROM 'users' WHERE telegram_id = ?", (telegram_id,))
                result = await cursor.fetchone()
                return result[0]

    async def get_report_cards_url(self):
        async with aiosqlite.connect(self.db_name) as db:
            async with db.cursor() as cursor:
                await cursor.execute("SELECT * FROM 'report_cards'")
                result = await cursor.fetchone()
                return result

    async def get_retake_cards_url(self):
        async with aiosqlite.connect(self.db_name) as db:
            async with db.cursor() as cursor:
                await cursor.execute("SELECT * FROM 'retake_cards'")
                result = await cursor.fetchone()
                return result
            
    async def get_problem_reporting_email(self):
        async with aiosqlite.connect(self.db_name) as db:
            async with db.cursor() as cursor:
                await cursor.execute("SELECT * FROM 'problem_reporting_email'")
                result = await cursor.fetchone()
                return result

    async def change_schedule_url(self, new_url):
        async with aiosqlite.connect(self.db_name) as db:
            async with db.cursor() as cursor:
                await cursor.execute("SELECT COUNT(*) FROM 'schedule'")
                count = await cursor.fetchone()
                if count[0] == 0:
                    await cursor.execute("INSERT INTO 'schedule' ('schedule_url') VALUES (?)", (new_url,))
                else:
                    await cursor.execute(f"UPDATE 'schedule' SET 'schedule_url' = ?", (new_url,))
                await db.commit()

    async def change_work_schedule_url(self, new_url):
        async with aiosqlite.connect(self.db_name) as db:
            async with db.cursor() as cursor:
                await cursor.execute("SELECT COUNT(*) FROM 'work_schedule'")
                count = await cursor.fetchone()
                if count[0] == 0:
                    await cursor.execute("INSERT INTO 'work_schedule' ('work_schedule_url') VALUES (?)", (new_url,))
                else:
                    await cursor.execute(f"UPDATE 'work_schedule' SET 'work_schedule_url' = ?", (new_url,))
                await db.commit()

    async def change_learning_schedule_url(self, new_url):
        async with aiosqlite.connect(self.db_name) as db:
            async with db.cursor() as cursor:
                await cursor.execute("SELECT COUNT(*) FROM 'learning_schedule'")
                count = await cursor.fetchone()
                if count[0] == 0:
                    await cursor.execute("INSERT INTO 'learning_schedule' ('learning_schedule_url') VALUES (?)", (new_url,))
                else:
                    await cursor.execute(f"UPDATE 'learning_schedule' SET 'learning_schedule_url' = ?", (new_url,))
                await db.commit()

    async def change_report_cards_url(self, new_url):
        async with aiosqlite.connect(self.db_name) as db:
            async with db.cursor() as cursor:
                await cursor.execute("SELECT COUNT(*) FROM 'report_cards'")
                count = await cursor.fetchone()
                if count[0] == 0:
                    await cursor.execute("INSERT INTO 'report_cards' ('report_cards_url') VALUES (?)", (new_url,))
                else:
                    await cursor.execute(f"UPDATE 'report_cards' SET 'report_cards_url' = ?", (new_url,))
                await db.commit()

    async def change_retake_cards_url(self, new_url):
        async with aiosqlite.connect(self.db_name) as db:
            async with db.cursor() as cursor:
                await cursor.execute("SELECT COUNT(*) FROM 'retake_cards'")
                count = await cursor.fetchone()
                if count[0] == 0:
                    await cursor.execute("INSERT INTO 'retake_cards' ('retake_cards_url') VALUES (?)", (new_url,))
                else:
                    await cursor.execute(f"UPDATE 'retake_cards' SET 'retake_cards_url' = ?", (new_url,))
                await db.commit()

    async def change_mailings_url(self, new_url):
        async with aiosqlite.connect(self.db_name) as db:
            async with db.cursor() as cursor:
                await cursor.execute("SELECT COUNT(*) FROM 'mailings'")
                count = await cursor.fetchone()
                if count[0] == 0:
                    await cursor.execute("INSERT INTO 'mailings' ('mailings_url') VALUES (?)", (new_url,))
                else:
                    await cursor.execute(f"UPDATE 'mailings' SET 'mailings_url' = ?", (new_url,))
                await db.commit()

    async def change_problem_reporting_email(self, new_email):
        async with aiosqlite.connect(self.db_name) as db:
            async with db.cursor() as cursor:
                await cursor.execute("SELECT COUNT(*) FROM 'problem_reporting_email'")
                count = await cursor.fetchone()
                if count[0] == 0:
                    await cursor.execute("INSERT INTO 'problem_reporting_email' ('email') VALUES (?)", (new_email,))
                else:
                    await cursor.execute(f"UPDATE 'problem_reporting_email' SET 'email' = ?", (new_email,))
                await db.commit()

    async def get_user_group_name(self, telegram_id):
        async with aiosqlite.connect(self.db_name) as db:
            async with db.cursor() as cursor:
                await cursor.execute("SELECT group_name FROM 'users' WHERE telegram_id = ?", (telegram_id,))
                result = await cursor.fetchone()
                return result[0]

    async def get_performance_list_by_group_name(self, group_name):
        async with aiosqlite.connect(self.db_name) as db:
            async with db.cursor() as cursor:
                await cursor.execute("SELECT performance_list_url FROM 'groups' WHERE group_name = ?", (group_name,))
                result = await cursor.fetchone()
                return result[0]

    async def get_schedule_url(self):
        async with aiosqlite.connect(self.db_name) as db:
            async with db.cursor() as cursor:
                await cursor.execute("SELECT COUNT(*) FROM 'schedule'")
                count = await cursor.fetchone()
                if count[0] == 0:
                    return 0
                else:
                    await cursor.execute("SELECT * FROM 'schedule'")
                    res = await cursor.fetchone()
                    return res[0]

    async def get_work_schedule_url(self):
        async with aiosqlite.connect(self.db_name) as db:
            async with db.cursor() as cursor:
                await cursor.execute("SELECT COUNT(*) FROM 'work_schedule'")
                count = await cursor.fetchone()
                if count[0] == 0:
                    return 0
                else:
                    await cursor.execute("SELECT * FROM 'work_schedule'")
                    res = await cursor.fetchone()
                    return res[0]

    async def get_learning_schedule_url(self):
        async with aiosqlite.connect(self.db_name) as db:
            async with db.cursor() as cursor:
                await cursor.execute("SELECT COUNT(*) FROM 'learning_schedule'")
                count = await cursor.fetchone()
                if count[0] == 0:
                    return 0
                else:
                    await cursor.execute("SELECT * FROM 'learning_schedule'")
                    res = await cursor.fetchone()
                    return res[0]

    async def get_mailings_url(self):
        async with aiosqlite.connect(self.db_name) as db:
            async with db.cursor() as cursor:
                await cursor.execute("SELECT COUNT(*) FROM 'mailings'")
                count = await cursor.fetchone()
                if count[0] == 0:
                    return 0
                else:
                    await cursor.execute("SELECT * FROM 'mailings'")
                    res = await cursor.fetchone()
                    return res[0]

    async def get_group_names(self):
        async with aiosqlite.connect(self.db_name) as db:
            async with db.cursor() as cursor:
                await cursor.execute("SELECT group_name FROM 'groups'")
                result = await cursor.fetchall()
                return result

    async def get_performance_urls(self):
        async with aiosqlite.connect(self.db_name) as db:
            async with db.cursor() as cursor:
                await cursor.execute("SELECT performance_list_url FROM 'groups'")
                result = await cursor.fetchall()
                return result

    async def get_group_name_by_url(self, performance_url):
        async with aiosqlite.connect(self.db_name) as db:
            async with db.cursor() as cursor:
                await cursor.execute("SELECT group_name FROM 'groups' WHERE performance_list_url = ?",
                                     (performance_url,))
                result = await cursor.fetchone()
                return result

    async def get_group_url(self, group_name):
        async with aiosqlite.connect(self.db_name) as db:
            async with db.cursor() as cursor:
                await cursor.execute("SELECT performance_list_url FROM 'groups' WHERE group_name = ?",
                                     (group_name,))
                result = await cursor.fetchone()
                return result

    async def add_group(self, group_name, performance_list_url):
        async with aiosqlite.connect(self.db_name) as db:
            async with db.cursor() as cursor:
                await cursor.execute("INSERT INTO 'groups' (group_name, performance_list_url) VALUES (?, ?)",
                                     (group_name, performance_list_url,))
                await db.commit()

    async def change_group_name(self, group_name, new_group_name):
        async with aiosqlite.connect(self.db_name) as db:
            async with db.cursor() as cursor:
                res = await cursor.execute("UPDATE 'groups' SET group_name = ? WHERE group_name = ?",
                                           (new_group_name, group_name))
                await db.commit()
                return res
            
    async def change_group_name_for_students(self, group_name, new_group_name):
        async with aiosqlite.connect(self.db_name) as db:
            async with db.cursor() as cursor:
                res = await cursor.execute("UPDATE 'users' SET group_name = ? WHERE group_name = ?",
                                           (new_group_name, group_name))
                await db.commit()
                return res
            
    async def change_performance_list_url(self, group_name, new_performance_list_url):
        async with aiosqlite.connect(self.db_name) as db:
            async with db.cursor() as cursor:
                res = await cursor.execute("UPDATE 'groups' SET performance_list_url = ? WHERE group_name = ?",
                                           (new_performance_list_url, group_name))
                await db.commit()
                return res

    async def get_user_names(self):
        async with aiosqlite.connect(self.db_name) as db:
            async with db.cursor() as cursor:
                await cursor.execute("SELECT last_name, first_name, middle_name FROM 'users'")
                result = await cursor.fetchall()
                return result

    async def get_managers(self):
        async with aiosqlite.connect(self.db_name) as db:
            async with db.cursor() as cursor:
                await cursor.execute("SELECT last_name, first_name, middle_name, login FROM 'users' WHERE "
                                     "user_type == 'manager' ORDER BY user_type")
                result = await cursor.fetchall()
                return result

    async def get_teachers(self):
        async with aiosqlite.connect(self.db_name) as db:
            async with db.cursor() as cursor:
                await cursor.execute("SELECT last_name, first_name, middle_name, login FROM 'users' WHERE "
                                     "user_type == 'teacher' ORDER BY user_type")
                result = await cursor.fetchall()
                return result

    # Переписать менее жижно
    async def get_user_id_by_name(self, user_name):
        async with aiosqlite.connect(self.db_name) as db:
            async with db.cursor() as cursor:
                if len(user_name) < 3:
                    await cursor.execute("SELECT telegram_id FROM 'users' WHERE last_name = ? AND first_name = ? AND "
                                         "middle_name IS NULL AND telegram_id IS NOT NULL", (user_name[0], user_name[1],))
                elif len(user_name) == 3:
                    if user_name[1][0] == "(":
                        await cursor.execute("SELECT telegram_id FROM 'users' WHERE last_name = ? AND first_name = ? AND "
                                            "middle_name IS NULL AND telegram_id IS NOT NULL", 
                                            (f"{user_name[0]} {user_name[1]}", user_name[2],))
                    else:
                        await cursor.execute("SELECT telegram_id FROM 'users' WHERE last_name = ? AND first_name = ? AND "
                                            "middle_name = ? AND telegram_id IS NOT NULL", 
                                            (user_name[0], user_name[1], user_name[2],))
                elif len(user_name) > 3:
                    if user_name[1][0] == "(":
                        last_name = f"{user_name[0]} {user_name[1]}"
                        first_name = ""
                        for i in range(2, len(user_name) - 1):
                            first_name += f"{user_name[i]} "
                        first_name = first_name[:-1]     
                        middle_name = user_name[-1]                                                             
                        await cursor.execute("SELECT telegram_id FROM 'users' WHERE last_name = ? AND first_name = ? AND "
                                            "middle_name = ? AND telegram_id IS NOT NULL", 
                                            (last_name, first_name, middle_name,))
                    else:
                        last_name = user_name[0]
                        first_name = ""
                        for i in range(1, len(user_name) - 1):
                            first_name += f"{user_name[i]} "
                        first_name = first_name[:-1]     
                        middle_name = user_name[-1]
                        await cursor.execute("SELECT telegram_id FROM 'users' WHERE last_name = ? AND first_name = ? AND "
                                            "middle_name = ? AND telegram_id IS NOT NULL", 
                                            (last_name, first_name, middle_name,))
                else:
                    return None
                result = await cursor.fetchone()
                return result


    async def get_login_by_name(self, name_parts):
        """Получаем login пользователя по ФИО"""
        async with aiosqlite.connect(self.db_name) as db:
            async with db.cursor() as cursor:
                if len(name_parts) == 3:
                    await cursor.execute(
                        "SELECT login FROM users WHERE last_name = ? AND first_name = ? AND middle_name = ?",
                        (name_parts[0], name_parts[1], name_parts[2])
                    )
                else:
                    await cursor.execute(
                        "SELECT login FROM users WHERE last_name = ? AND first_name = ?",
                        (name_parts[0], name_parts[1])
                    )
                result = await cursor.fetchone()
                return result[0] if result else None

    async def manager_change_password(self, login, new_password):
        """Смена пароля по логину"""
        logger.info(f"[DB] Смена пароля для login={login}")
        async with aiosqlite.connect(self.db_name) as db:
            async with db.cursor() as cursor:
                await cursor.execute(
                    "UPDATE users SET password = ? WHERE login = ?",
                    (new_password, login)
                )
                await db.commit()
                success = cursor.rowcount > 0
                if success:
                    logger.info(f"[DB] Пароль успешно изменен для login={login}")
                else:
                    logger.error(f"[DB] Не удалось изменить пароль для login={login}")
                return success

    async def change_password(self, login, new_password):
        """Смена пароля по логину"""
        logger.info(f"[DB] Смена пароля для login={login}")
        async with aiosqlite.connect(self.db_name) as db:
            async with db.cursor() as cursor:
                await cursor.execute(
                    "UPDATE users SET password = ? WHERE telegram_id = ?",
                    (new_password, login)
                )
                await db.commit()
                success = cursor.rowcount > 0
                if success:
                    logger.info(f"[DB] Пароль успешно изменен для login={login}")
                else:
                    logger.error(f"[DB] Не удалось изменить пароль для login={login}")
                return success

    async def get_students_by_group_name(self, group_name):
        async with aiosqlite.connect(self.db_name) as db:
            async with db.cursor() as cursor:
                await cursor.execute(
                    "SELECT last_name, first_name, middle_name, login FROM 'users' WHERE group_name = ?",
                    (group_name,))
                result = await cursor.fetchall()
                return result

    async def get_student_names_by_group_name(self, group_name):
        async with aiosqlite.connect(self.db_name) as db:
            async with db.cursor() as cursor:
                await cursor.execute(
                    "SELECT last_name, first_name, middle_name FROM 'users' WHERE group_name = ?",
                    (group_name,))
                result = await cursor.fetchall()
                return result

    async def get_logins(self):
        async with aiosqlite.connect(self.db_name) as db:
            async with db.cursor() as cursor:
                await cursor.execute("SELECT login FROM 'users'")
                result = await cursor.fetchall()
                return result

    async def change_login(self, telegram_id, new_login):  # Возможно не нужно ничего возвращать в этих функциях?
        async with aiosqlite.connect(self.db_name) as db:
            async with db.cursor() as cursor:
                res = await cursor.execute("UPDATE 'users' SET login = ? WHERE telegram_id = ?",
                                           (new_login, telegram_id))
                await db.commit()
                return res

    async def change_user_type(self, telegram_id, new_user_type):
        async with aiosqlite.connect(self.db_name) as db:
            async with db.cursor() as cursor:
                res = await cursor.execute("UPDATE 'users' SET user_type = ? WHERE telegram_id = ?",
                                           (new_user_type, telegram_id))
                await db.commit()
                return res

    async def get_password(self, telegram_id):
        logger.debug(f"[DB] Получение пароля для telegram_id={telegram_id}")
        async with aiosqlite.connect(self.db_name) as db:
            async with db.cursor() as cursor:
                await cursor.execute("SELECT password FROM 'users' WHERE telegram_id = ?", (telegram_id,))
                result = await cursor.fetchone()
                if result:
                    logger.debug(f"[DB] Пароль успешно получен для telegram_id={telegram_id}")
                    return result[0]
                logger.warning(f"[DB] Пользователь с telegram_id={telegram_id} не найден")
                return None

    async def delete_group(self, group_name):
        async with aiosqlite.connect(self.db_name) as db:
            async with db.cursor() as cursor:
                await cursor.execute("DELETE FROM groups WHERE group_name=?", (group_name,))
                await cursor.execute("DELETE FROM users WHERE group_name=?", (group_name,))
                await db.commit()

    async def get_employees(self):
        async with aiosqlite.connect(self.db_name) as db:
            async with db.cursor() as cursor:
                await cursor.execute("SELECT last_name, first_name, middle_name, user_type FROM 'users' WHERE "
                                     "user_type != 'student'  ORDER BY user_type")
                result = await cursor.fetchall()
                return result

    async def delete_user(self, user):
        async with aiosqlite.connect(self.db_name) as db:
            async with db.cursor() as cursor:
                await cursor.execute("DELETE FROM users WHERE last_name=? AND first_name=? AND middle_name=?",
                                     (user[0], user[1], user[2],))
                await db.commit()
        
    async def delete_user_by_login(self, login):
        async with aiosqlite.connect(self.db_name) as db:
            async with db.cursor() as cursor:
                await cursor.execute("DELETE FROM users WHERE login=?",
                                     (login,))
                await db.commit()

    async def delete_user_without_mn(self, user):
        async with aiosqlite.connect(self.db_name) as db:
            async with db.cursor() as cursor:
                await cursor.execute("DELETE FROM users WHERE last_name=? AND first_name=?", (user[0], user[1],))
                await db.commit()

    async def get_users_by_type(self, role):
        async with aiosqlite.connect(self.db_name) as db:
            async with db.cursor() as cursor:
                await cursor.execute("SELECT last_name, first_name, middle_name FROM 'users' WHERE user_type = ?",
                                     (role,))
                result = await cursor.fetchall()
                return result

    async def get_user_ids_by_group(self, group_name):
        async with aiosqlite.connect(self.db_name) as db:
            async with db.cursor() as cursor:
                await cursor.execute("SELECT telegram_id FROM 'users' WHERE group_name = ? AND "
                                     "telegram_id IS NOT NULL", (group_name,))
                result = await cursor.fetchall()
                return result

    # Методы для работы с расписанием (оптимизированная версия с нормализацией)
    async def clear_schedule_data(self):
        """Очищает все данные расписания."""
        async with aiosqlite.connect(self.db_name) as db:
            async with db.cursor() as cursor:
                await cursor.execute("DELETE FROM schedule_lessons")
                await cursor.execute("DELETE FROM schedule_dates")
                await db.commit()
                logger.info("Расписание очищено")

    async def _get_or_create_date_id(self, date: str) -> int:
        """Получает или создает ID для даты."""
        async with aiosqlite.connect(self.db_name) as db:
            async with db.cursor() as cursor:
                # Пробуем получить существующий ID
                await cursor.execute("SELECT date_id FROM schedule_dates WHERE date = ?", (date,))
                result = await cursor.fetchone()
                
                if result:
                    return result[0]
                
                # Создаем новую дату
                await cursor.execute("INSERT INTO schedule_dates (date) VALUES (?)", (date,))
                await db.commit()
                return cursor.lastrowid

    async def save_schedule_item(self, date: str, group_name: str, para_number: int, 
                                 para_time: str, para_text: str, para_url: str = None):
        """Сохраняет один элемент расписания."""
        date_id = await self._get_or_create_date_id(date)
        
        async with aiosqlite.connect(self.db_name) as db:
            async with db.cursor() as cursor:
                await cursor.execute(
                    """INSERT OR REPLACE INTO schedule_lessons 
                    (date_id, group_name, para_number, para_time, para_text, para_url)
                    VALUES (?, ?, ?, ?, ?, ?)""",
                    (date_id, group_name, para_number, para_time, para_text, para_url)
                )
                await db.commit()

    async def save_schedule_batch(self, items: list):
        """Сохраняет расписание батчами для оптимизации."""
        if not items:
            return
        
        async with aiosqlite.connect(self.db_name) as db:
            async with db.cursor() as cursor:
                # Сначала создаем все даты
                dates_map = {}
                for date, _, _, _, _, _ in items:
                    if date not in dates_map:
                        await cursor.execute("SELECT date_id FROM schedule_dates WHERE date = ?", (date,))
                        result = await cursor.fetchone()
                        if result:
                            dates_map[date] = result[0]
                        else:
                            await cursor.execute("INSERT INTO schedule_dates (date) VALUES (?)", (date,))
                            dates_map[date] = cursor.lastrowid
                
                await db.commit()
                
                # Теперь вставляем пары
                batch_items = []
                for date, group_name, para_number, para_time, para_text, para_url in items:
                    date_id = dates_map[date]
                    batch_items.append((date_id, group_name, para_number, para_time, para_text, para_url))
                
                await cursor.executemany(
                    """INSERT OR REPLACE INTO schedule_lessons 
                    (date_id, group_name, para_number, para_time, para_text, para_url)
                    VALUES (?, ?, ?, ?, ?, ?)""",
                    batch_items
                )
                await db.commit()

    async def get_schedule_for_group(self, group_name: str, date: str = None):
        """Получает расписание для группы на указанную дату или ближайшую."""
        async with aiosqlite.connect(self.db_name) as db:
            async with db.cursor() as cursor:
                if date:
                    await cursor.execute(
                        """SELECT sl.para_number, sl.para_time, sl.para_text, sl.para_url 
                        FROM schedule_lessons sl
                        JOIN schedule_dates sd ON sl.date_id = sd.date_id
                        WHERE sl.group_name = ? AND sd.date = ?
                        ORDER BY sl.para_number""",
                        (group_name, date)
                    )
                else:
                    # Получаем ближайшую дату >= текущей
                    # Используем CAST для правильного сравнения дат
                    await cursor.execute(
                        """SELECT sl.para_number, sl.para_time, sl.para_text, sl.para_url, sd.date
                        FROM schedule_lessons sl
                        JOIN schedule_dates sd ON sl.date_id = sd.date_id
                        WHERE sl.group_name = ? AND CAST(sd.date AS DATE) >= date('now')
                        ORDER BY sd.date, sl.para_number
                        LIMIT 10""",
                        (group_name,)
                    )
                result = await cursor.fetchall()
                logger.debug(f"Получено расписание для {group_name} (дата: {date}): {len(result)} пар")
                return result

    async def get_nearest_schedule_date(self, group_name: str):
        """Получает ближайшую дату расписания для группы."""
        async with aiosqlite.connect(self.db_name) as db:
            async with db.cursor() as cursor:
                # Используем CAST для правильного сравнения дат
                await cursor.execute(
                    """SELECT DISTINCT sd.date 
                    FROM schedule_dates sd
                    JOIN schedule_lessons sl ON sd.date_id = sl.date_id
                    WHERE sl.group_name = ? AND CAST(sd.date AS DATE) >= date('now')
                    ORDER BY sd.date
                    LIMIT 1""",
                    (group_name,)
                )
                result = await cursor.fetchone()
                logger.debug(f"Ближайшая дата расписания для {group_name}: {result[0] if result else None}")
                
                # Если не найдено будущих дат, ищем любую ближайшую
                if not result:
                    await cursor.execute(
                        """SELECT DISTINCT sd.date 
                        FROM schedule_dates sd
                        JOIN schedule_lessons sl ON sd.date_id = sl.date_id
                        WHERE sl.group_name = ?
                        ORDER BY sd.date DESC
                        LIMIT 1""",
                        (group_name,)
                    )
                    result = await cursor.fetchone()
                    logger.debug(f"Найдена последняя дата для {group_name}: {result[0] if result else None}")
                
                return result[0] if result else None

    # Методы для работы с успеваемостью (оптимизированная версия с нормализацией)
    async def _get_or_create_student_id(self, group_name: str, student_fio: str) -> int:
        """Получает или создает ID для студента."""
        async with aiosqlite.connect(self.db_name) as db:
            async with db.cursor() as cursor:
                await cursor.execute(
                    "SELECT student_id FROM performance_students WHERE group_name = ? AND student_fio = ?",
                    (group_name, student_fio)
                )
                result = await cursor.fetchone()
                if result:
                    return result[0]
                
                await cursor.execute(
                    "INSERT INTO performance_students (group_name, student_fio) VALUES (?, ?)",
                    (group_name, student_fio)
                )
                await db.commit()
                return cursor.lastrowid

    async def _get_or_create_discipline_id(self, discipline_name: str) -> int:
        """Получает или создает ID для дисциплины."""
        async with aiosqlite.connect(self.db_name) as db:
            async with db.cursor() as cursor:
                await cursor.execute(
                    "SELECT discipline_id FROM disciplines WHERE discipline_name = ?",
                    (discipline_name,)
                )
                result = await cursor.fetchone()
                if result:
                    return result[0]
                
                await cursor.execute(
                    "INSERT INTO disciplines (discipline_name) VALUES (?)",
                    (discipline_name,)
                )
                await db.commit()
                return cursor.lastrowid

    async def clear_performance_data(self, group_name: str = None):
        """Очищает данные успеваемости для группы или всех групп."""
        async with aiosqlite.connect(self.db_name) as db:
            async with db.cursor() as cursor:
                if group_name:
                    # Удаляем успеваемость и долги для студентов группы
                    await cursor.execute(
                        """DELETE FROM performance_data 
                        WHERE student_id IN (
                            SELECT student_id FROM performance_students WHERE group_name = ?
                        )""",
                        (group_name,)
                    )
                    await cursor.execute(
                        """DELETE FROM debts_data 
                        WHERE student_id IN (
                            SELECT student_id FROM performance_students WHERE group_name = ?
                        )""",
                        (group_name,)
                    )
                    # Удаляем студентов группы
                    await cursor.execute(
                        "DELETE FROM performance_students WHERE group_name = ?",
                        (group_name,)
                    )
                else:
                    await cursor.execute("DELETE FROM performance_data")
                    await cursor.execute("DELETE FROM debts_data")
                    await cursor.execute("DELETE FROM performance_students")
                    # Не удаляем дисциплины - они могут использоваться другими группами
                await db.commit()
                logger.info(f"Данные успеваемости очищены для группы: {group_name or 'всех групп'}")

    async def save_performance_batch(self, items: list):
        """Сохраняет успеваемость батчами для оптимизации."""
        if not items:
            return
        
        async with aiosqlite.connect(self.db_name) as db:
            async with db.cursor() as cursor:
                # Создаем студентов и дисциплины
                students_map = {}
                disciplines_map = {}
                
                for group_name, student_fio, discipline, grade in items:
                    # Нормализуем ФИО перед сохранением
                    normalized_fio = self._normalize_fio(student_fio)
                    # Студент
                    key = (group_name, normalized_fio)
                    if key not in students_map:
                        await cursor.execute(
                            "SELECT student_id FROM performance_students WHERE group_name = ? AND student_fio = ?",
                            (group_name, normalized_fio)
                        )
                        result = await cursor.fetchone()
                        if result:
                            students_map[key] = result[0]
                        else:
                            await cursor.execute(
                                "INSERT INTO performance_students (group_name, student_fio) VALUES (?, ?)",
                                (group_name, normalized_fio)
                            )
                            students_map[key] = cursor.lastrowid
                    
                    # Дисциплина
                    if discipline not in disciplines_map:
                        await cursor.execute(
                            "SELECT discipline_id FROM disciplines WHERE discipline_name = ?",
                            (discipline,)
                        )
                        result = await cursor.fetchone()
                        if result:
                            disciplines_map[discipline] = result[0]
                        else:
                            await cursor.execute(
                                "INSERT INTO disciplines (discipline_name) VALUES (?)",
                                (discipline,)
                            )
                            disciplines_map[discipline] = cursor.lastrowid
                
                await db.commit()
                
                # Вставляем успеваемость
                batch_items = []
                for group_name, student_fio, discipline, grade in items:
                    normalized_fio = self._normalize_fio(student_fio)
                    student_id = students_map[(group_name, normalized_fio)]
                    discipline_id = disciplines_map[discipline]
                    batch_items.append((student_id, discipline_id, grade))
                
                await cursor.executemany(
                    """INSERT OR REPLACE INTO performance_data 
                    (student_id, discipline_id, grade, updated_at)
                    VALUES (?, ?, ?, CURRENT_TIMESTAMP)""",
                    batch_items
                )
                await db.commit()

    async def save_debts_batch(self, items: list):
        """Сохраняет долги батчами для оптимизации."""
        if not items:
            return
        
        async with aiosqlite.connect(self.db_name) as db:
            async with db.cursor() as cursor:
                # Создаем студентов и дисциплины
                students_map = {}
                disciplines_map = {}
                
                for group_name, student_fio, discipline in items:
                    # Нормализуем ФИО перед сохранением
                    normalized_fio = self._normalize_fio(student_fio)
                    # Студент
                    key = (group_name, normalized_fio)
                    if key not in students_map:
                        await cursor.execute(
                            "SELECT student_id FROM performance_students WHERE group_name = ? AND student_fio = ?",
                            (group_name, normalized_fio)
                        )
                        result = await cursor.fetchone()
                        if result:
                            students_map[key] = result[0]
                        else:
                            await cursor.execute(
                                "INSERT INTO performance_students (group_name, student_fio) VALUES (?, ?)",
                                (group_name, normalized_fio)
                            )
                            students_map[key] = cursor.lastrowid
                    
                    # Дисциплина
                    if discipline not in disciplines_map:
                        await cursor.execute(
                            "SELECT discipline_id FROM disciplines WHERE discipline_name = ?",
                            (discipline,)
                        )
                        result = await cursor.fetchone()
                        if result:
                            disciplines_map[discipline] = result[0]
                        else:
                            await cursor.execute(
                                "INSERT INTO disciplines (discipline_name) VALUES (?)",
                                (discipline,)
                            )
                            disciplines_map[discipline] = cursor.lastrowid
                
                await db.commit()
                
                # Вставляем долги
                batch_items = []
                for group_name, student_fio, discipline in items:
                    normalized_fio = self._normalize_fio(student_fio)
                    student_id = students_map[(group_name, normalized_fio)]
                    discipline_id = disciplines_map[discipline]
                    batch_items.append((student_id, discipline_id))
                
                await cursor.executemany(
                    """INSERT OR REPLACE INTO debts_data 
                    (student_id, discipline_id, updated_at)
                    VALUES (?, ?, CURRENT_TIMESTAMP)""",
                    batch_items
                )
                await db.commit()

    def _normalize_fio(self, fio: str) -> str:
        """Нормализует ФИО для сравнения."""
        if not fio:
            return ""
        import re
        # Убираем пометки в скобках
        normalized = re.sub(r'\s*\([^)]*\)\s*', '', str(fio))
        normalized = re.sub(r'\s*[А-Яа-я]+\)\s*', '', normalized)
        
        # Убираем суффиксы типа "кизи", "оглы", "кызы" и т.д. (обычно в конце)
        normalized = re.sub(r'\s+(кизи|кызы|оглы|оглу|уулу|кызы|кызы)\s*$', '', normalized, flags=re.IGNORECASE)
        
        # Убираем лишние пробелы и приводим к единому формату
        normalized = ' '.join(normalized.split())
        return normalized.strip()

    async def get_performance_for_student(self, group_name: str, student_fio: str):
        """Получает успеваемость для студента."""
        # Нормализуем ФИО для поиска
        normalized_fio = self._normalize_fio(student_fio)
        async with aiosqlite.connect(self.db_name) as db:
            async with db.cursor() as cursor:
                # Пробуем точное совпадение
                await cursor.execute(
                    """SELECT d.discipline_name, pd.grade 
                    FROM performance_data pd
                    JOIN performance_students ps ON pd.student_id = ps.student_id
                    JOIN disciplines d ON pd.discipline_id = d.discipline_id
                    WHERE ps.group_name = ? AND ps.student_fio = ?
                    ORDER BY d.discipline_name""",
                    (group_name, student_fio)
                )
                result = await cursor.fetchall()
                
                # Если не найдено, пробуем с нормализованным ФИО
                if not result:
                    await cursor.execute(
                        """SELECT d.discipline_name, pd.grade 
                        FROM performance_data pd
                        JOIN performance_students ps ON pd.student_id = ps.student_id
                        JOIN disciplines d ON pd.discipline_id = d.discipline_id
                        WHERE ps.group_name = ? AND ps.student_fio = ?
                        ORDER BY d.discipline_name""",
                        (group_name, normalized_fio)
                    )
                    result = await cursor.fetchall()
                    
                    # Если все еще не найдено, пробуем поиск по всем студентам группы с нормализацией
                    if not result:
                        await cursor.execute(
                            """SELECT ps.student_fio 
                            FROM performance_students ps
                            WHERE ps.group_name = ?""",
                            (group_name,)
                        )
                        all_students = await cursor.fetchall()
                        
                        # Ищем похожее ФИО
                        for db_fio_tuple in all_students:
                            db_fio = db_fio_tuple[0]
                            db_normalized = self._normalize_fio(db_fio)
                            if db_normalized == normalized_fio:
                                await cursor.execute(
                                    """SELECT d.discipline_name, pd.grade 
                                    FROM performance_data pd
                                    JOIN performance_students ps ON pd.student_id = ps.student_id
                                    JOIN disciplines d ON pd.discipline_id = d.discipline_id
                                    WHERE ps.group_name = ? AND ps.student_fio = ?
                                    ORDER BY d.discipline_name""",
                                    (group_name, db_fio)
                                )
                                result = await cursor.fetchall()
                                break
                return result

    async def get_debts_for_student(self, group_name: str, student_fio: str):
        """Получает долги для студента."""
        # Нормализуем ФИО для поиска
        normalized_fio = self._normalize_fio(student_fio)
        async with aiosqlite.connect(self.db_name) as db:
            async with db.cursor() as cursor:
                # Пробуем точное совпадение
                await cursor.execute(
                    """SELECT d.discipline_name 
                    FROM debts_data dd
                    JOIN performance_students ps ON dd.student_id = ps.student_id
                    JOIN disciplines d ON dd.discipline_id = d.discipline_id
                    WHERE ps.group_name = ? AND ps.student_fio = ?
                    ORDER BY d.discipline_name""",
                    (group_name, student_fio)
                )
                result = await cursor.fetchall()
                
                # Если не найдено, пробуем с нормализованным ФИО
                if not result:
                    await cursor.execute(
                        """SELECT d.discipline_name 
                        FROM debts_data dd
                        JOIN performance_students ps ON dd.student_id = ps.student_id
                        JOIN disciplines d ON dd.discipline_id = d.discipline_id
                        WHERE ps.group_name = ? AND ps.student_fio = ?
                        ORDER BY d.discipline_name""",
                        (group_name, normalized_fio)
                    )
                    result = await cursor.fetchall()
                    
                    # Если все еще не найдено, пробуем поиск по всем студентам группы с нормализацией
                    if not result:
                        await cursor.execute(
                            """SELECT ps.student_fio 
                            FROM performance_students ps
                            WHERE ps.group_name = ?""",
                            (group_name,)
                        )
                        all_students = await cursor.fetchall()
                        
                        # Ищем похожее ФИО
                        for db_fio_tuple in all_students:
                            db_fio = db_fio_tuple[0]
                            db_normalized = self._normalize_fio(db_fio)
                            if db_normalized == normalized_fio:
                                await cursor.execute(
                                    """SELECT d.discipline_name 
                                    FROM debts_data dd
                                    JOIN performance_students ps ON dd.student_id = ps.student_id
                                    JOIN disciplines d ON dd.discipline_id = d.discipline_id
                                    WHERE ps.group_name = ? AND ps.student_fio = ?
                                    ORDER BY d.discipline_name""",
                                    (group_name, db_fio)
                                )
                                result = await cursor.fetchall()
                                break
                return result
