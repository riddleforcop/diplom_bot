import io
import aiohttp
from datetime import datetime
from openpyxl import load_workbook
from aiogram.types import Message
from tgbot.filters.user_type import UserTypeFilter
from tgbot.models.database_instance import db
from tgbot.misc.decorators.log_decorator import log_and_send_message

failure_message = "Данные не удалось обработать, попробуйте позже..."

class ScheduleParser:
    def __init__(self):
        pass

    async def send_data_processing_notification(self, message: Message):
        """Отправляет оповещение о начале обработки данных."""
        await message.delete()
        await log_and_send_message(message.answer, "Данные обрабатываются...\nЭто может занять несколько секунд")
        await self.prepare_excel_file(message)

    async def prepare_excel_file(self, message: Message):
        """Подготавливает эксель таблицу группы для дальнейшей работы."""
        group_name = await db.get_user_group_name(message.from_user.id)
        file_url = await db.get_schedule_url()

        if not file_url:
            await log_and_send_message(message.answer, "Таблица ещё не была загружена.")
            return

        file_id = file_url.split('/')[-2]
        file_url = f'https://drive.google.com/u/0/uc?id={file_id}&export=download'
        
        try:
            async with aiohttp.ClientSession() as session:
                async with session.get(file_url) as response:
                    response.raise_for_status()
                    workbook = load_workbook(filename=io.BytesIO(await response.read()))
                    await self.find_and_process_sheet(message, group_name, workbook)
        except Exception as e:
            await log_and_send_message(message.answer, failure_message)
            print(f"Unexpected error: {e}")

    async def find_and_process_sheet(self, message: Message, group_name: str, workbook):
        "Находит ближайшую следующую дату и обрабатывает соответствующий лист."
        current_date = datetime.now()
        available_dates = []
        
        # Собираем все даты из названий листов
        for sheet_name in workbook.sheetnames:
            try:
                cleaned_name = self.clean_sheet_name(sheet_name)
                sheet_date = datetime.strptime(cleaned_name, "%d.%m.%Y")
                available_dates.append((sheet_name, sheet_date))
            except ValueError:
                continue

        if not available_dates:
            await log_and_send_message(message.answer, "В таблице не найдены листы с датами.")
            return

        # Сортируем даты и находим ближайшую
        available_dates.sort(key=lambda x: x[1])
        next_sheet = next((s for s, d in available_dates if d >= current_date), available_dates[0][0])

        try:
            sheet = workbook[next_sheet]
            found = False
            group_col = None

            # Ищем группу в разных строках заголовков
            header_rows = [2, 9]  # Строка 2 - группы 1 курса, строка 9 - старшие курсы
            schedule_start_row = 3  # По умолчанию пары начинаются с 3 строки
            
            print(f"[DEBUG] Поиск группы '{group_name}' в листе '{next_sheet}'")
            
            for header_row in header_rows:
                print(f"[DEBUG] Проверяем строку {header_row} на наличие групп")
                if header_row <= sheet.max_row:
                    for col_idx, cell in enumerate(sheet[header_row], start=1):
                        if cell.value:
                            cell_str = str(cell.value)
                            print(f"[DEBUG] Столбец {col_idx}: '{cell_str}'")
                            
                            # Используем улучшенное сравнение групп
                            if self.compare_group_names(group_name, cell_str):
                                group_col = col_idx
                                found = True
                                # Если нашли в строке 9, то пары начинаются с 10 строки
                                if header_row == 9:
                                    schedule_start_row = 10
                                print(f"[DEBUG] Найдена группа в столбце {col_idx}, строка заголовка {header_row}")
                                break
                    if found:
                        break

            if not found:
                available_groups = self._get_available_groups(sheet)
                similar_groups = self._find_similar_groups(sheet, group_name)
                
                error_message = f"❌ Группа '{group_name}' не найдена на листе '{next_sheet}'."
                
                if similar_groups:
                    error_message += f"\n\n🔍 Возможно, вы имели в виду:\n{similar_groups}"
                
                error_message += f"\n\n📋 Все доступные группы:{available_groups}"
                
                await log_and_send_message(message.answer, error_message)
                return

            # Парсим расписание (пары начинаются с определенной строки)
            schedule = []
            print(f"[DEBUG] Парсим расписание начиная со строки {schedule_start_row}, столбец {group_col}")
            
            for row_idx in range(schedule_start_row, schedule_start_row + 5):  # 5 пар
                if row_idx <= sheet.max_row:
                    time_cell = sheet.cell(row=row_idx, column=1).value  # Время из первого столбца
                    para_cell = sheet.cell(row=row_idx, column=group_col).value  # Пара из найденного столбца

                    print(f"[DEBUG] Строка {row_idx}: время='{time_cell}', пара='{para_cell}'")
                    
                    if para_cell and str(para_cell).strip():
                        time_info = f" ({time_cell})" if time_cell else ""
                        schedule.append(f"{time_info}: {para_cell}")

            if schedule:
                await log_and_send_message(
                    message.answer,
                    f"Расписание на {next_sheet} для группы {group_name}:\n\n" +
                    "\n----------------\n".join(schedule)
                )
            else:
                await log_and_send_message(
                    message.answer,
                    f"На {next_sheet} для группы {group_name} пар не найдено."
                )

        except Exception as e:
            await log_and_send_message(
                message.answer,
                f"Ошибка при обработке листа '{next_sheet}': {str(e)}"
            )
            
            if not found:
                available_groups = self._get_available_groups(sheet)
                await log_and_send_message(
                    message.answer,
                    f"Группа '{group_name}' не найдена на листе '{next_sheet}'. " +
                    f"\n\nДоступные группы на этом листе:\n{available_groups}"
                )
                
        except Exception as e:
            await log_and_send_message(
                message.answer,
                f"Ошибка при обработке листа '{next_sheet}': {str(e)}"
            )

    def clean_sheet_name(self, name):
        """Очищает название листа от лишних символов."""
        return name.strip().rstrip('г').strip()
    
    def normalize_group_name(self, name):
        """Нормализует название группы для сравнения."""
        if not name:
            return ""
        
        name = str(name).strip()
        
        # Удаляем пометки о курсе в скобках
        import re
        name = re.sub(r'\s*\(\d+\s*курс\)\s*', '', name)
        
        # Приводим к нижнему регистру и оставляем только буквы, цифры, дефисы и запятые
        name = name.lower()
        normalized = ''.join(c for c in name if c.isalnum() or c in ['-', ',', ' '])
        
        # Убираем лишние пробелы
        normalized = ' '.join(normalized.split())
        
        return normalized.strip()
    
    def extract_groups_from_cell(self, cell_value):
        """Извлекает отдельные группы из ячейки (обрабатывает составные ячейки)."""
        if not cell_value:
            return []
        
        cell_str = str(cell_value).strip()
        
        # Удаляем пометки о курсе
        import re
        cell_str = re.sub(r'\s*\(\d+\s*курс\)\s*', '', cell_str)
        
        # Разделяем по запятым
        groups = [group.strip() for group in cell_str.split(',')]
        
        # Фильтруем пустые и слишком короткие строки
        groups = [group for group in groups if len(group) > 2]
        
        return groups
    
    def compare_group_names(self, target_group, cell_value):
        """Сравнивает название целевой группы с содержимым ячейки."""
        if not target_group or not cell_value:
            return False
        
        # Извлекаем отдельные группы из ячейки
        groups_in_cell = self.extract_groups_from_cell(cell_value)
        
        print(f"[DEBUG] Сравнение группы '{target_group}' с ячейкой '{cell_value}'")
        print(f"[DEBUG] Извлеченные группы: {groups_in_cell}")
        
        # Нормализуем целевую группу
        norm_target = self.normalize_group_name(target_group)
        
        # Проверяем каждую группу в ячейке
        for group_in_cell in groups_in_cell:
            norm_cell_group = self.normalize_group_name(group_in_cell)
            
            print(f"[DEBUG] Сравнение: '{target_group}' -> '{norm_target}' с '{group_in_cell}' -> '{norm_cell_group}'")
            
            # Точное совпадение нормализованных названий
            if norm_target == norm_cell_group:
                print(f"[DEBUG] Точное совпадение с группой '{group_in_cell}'!")
                return True
            
            # Проверяем вхождение (на случай дополнительных символов)
            if norm_target in norm_cell_group or norm_cell_group in norm_target:
                print(f"[DEBUG] Найдено вхождение с группой '{group_in_cell}'!")
                return True
        
        return False
    
    def _find_similar_groups(self, sheet, target_group):
        """Находит похожие группы на листе"""
        similar = []
        target_parts = self.normalize_group_name(target_group).split()
        
        # Проверяем строки с заголовками групп (2 и 9)
        header_rows = [2, 9]
        
        for row_num in header_rows:
            if row_num <= sheet.max_row:
                for col_idx in range(1, min(21, sheet.max_column + 1)):
                    cell = sheet.cell(row=row_num, column=col_idx)
                    if cell.value and isinstance(cell.value, str):
                        # Извлекаем отдельные группы из ячейки
                        groups_in_cell = self.extract_groups_from_cell(cell.value)
                        
                        for group_in_cell in groups_in_cell:
                            # Ищем группы с похожими частями
                            if any(keyword in group_in_cell for keyword in ['Прог', 'ПИ', 'ИВТ', 'БИ', 'СПО']):
                                group_parts = self.normalize_group_name(group_in_cell).split()
                                
                                # Считаем совпадающие части
                                matches = 0
                                if len(target_parts) >= 1 and len(group_parts) >= 1:
                                    # Проверяем специальность (первая часть до дефиса)
                                    target_spec = target_parts[0].split('-')[0] if '-' in target_parts[0] else target_parts[0]
                                    group_spec = group_parts[0].split('-')[0] if '-' in group_parts[0] else group_parts[0]
                                    
                                    if target_spec in group_spec or group_spec in target_spec:
                                        matches += 2  # Специальность важнее
                                    
                                    # Проверяем год
                                    target_year = None
                                    group_year = None
                                    
                                    for part in target_parts:
                                        if any(char.isdigit() for char in part):
                                            target_year = ''.join(filter(str.isdigit, part))
                                            break
                                    
                                    for part in group_parts:
                                        if any(char.isdigit() for char in part):
                                            group_year = ''.join(filter(str.isdigit, part))
                                            break
                                    
                                    if target_year and group_year and target_year == group_year:
                                        matches += 1
                                
                                # Если есть совпадения, добавляем в похожие
                                if matches >= 1:
                                    similar.append(f"• {group_in_cell}")
        
        # Убираем дубликаты и возвращаем первые 5
        unique_similar = list(dict.fromkeys(similar))[:5]
        return "\n".join(unique_similar) if unique_similar else ""
    
    def _get_available_groups(self, sheet):
        """Возвращает форматированный список доступных групп на листе"""
        groups = []
        
        # Проверяем строки с заголовками групп (2 и 9)
        header_rows = [2, 9]
        
        for row_num in header_rows:
            if row_num <= sheet.max_row:
                print(f"[DEBUG] Ищем группы в строке {row_num}")
                row_groups = []
                
                for col_idx in range(1, min(21, sheet.max_column + 1)):  # Проверяем первые 20 столбцов
                    cell = sheet.cell(row=row_num, column=col_idx)
                    if cell.value and isinstance(cell.value, str):
                        # Извлекаем отдельные группы из ячейки
                        groups_in_cell = self.extract_groups_from_cell(cell.value)
                        
                        for group in groups_in_cell:
                            # Ищем характерные паттерны групп
                            if any(keyword in group for keyword in ['Прог', 'ПИ', 'ИВТ', 'БИ', 'СПО']):
                                row_groups.append(group)
                
                if row_groups:
                    course_info = "1 курс" if row_num == 2 else "старшие курсы"
                    groups.append(f"\n**{course_info} (строка {row_num}):**")
                    for group in row_groups:
                        groups.append(f"• {group}")
        
        return "\n".join(groups) if groups else "Не удалось определить группы (проверьте формат таблицы)"

def register_parsing_schedule_check(dp):
    parser = ScheduleParser()
    dp.register_message_handler(
        parser.send_data_processing_notification, 
        UserTypeFilter("student"),
        content_types=['text'], 
        text=['Расписание']
    )