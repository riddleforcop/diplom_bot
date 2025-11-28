"""Парсер успеваемости и долгов из Excel файлов."""
import io
import re
import aiohttp
from typing import List, Tuple, Optional
from openpyxl import load_workbook
from openpyxl.worksheet.worksheet import Worksheet
from loguru import logger

from tgbot.models.database_instance import db


class PerformanceParser:
    """Парсер успеваемости и долгов из Google Sheets."""

    def __init__(self):
        # Паттерн для определения плохих оценок (долгов)
        self.poor_performance_pattern = re.compile(
            r"^(н/а|незач|незачет|неуд|неудовл|неудовлетворительно|2|долг|отсутствует)$",
            re.IGNORECASE
        )

    async def parse_all_groups_performance(self) -> None:
        """Парсит успеваемость для всех групп из БД."""
        try:
            # Получаем все группы
            groups = await db.get_group_names()
            
            if not groups:
                return
            
            # Парсим каждую группу
            for group_tuple in groups:
                group_name = group_tuple[0]
                
                # Пропускаем некорректные названия групп
                if not group_name or len(group_name) < 3 or not any(c.isalnum() for c in group_name):
                    continue
                
                try:
                    await self.parse_group_performance(group_name)
                except Exception as e:
                    logger.error(f"Ошибка при парсинге успеваемости для группы {group_name}: {e}")
                    continue
            
        except Exception as e:
            logger.error(f"Ошибка при парсинге успеваемости: {e}")
            raise

    async def parse_group_performance(self, group_name: str) -> None:
        """Парсит успеваемость для одной группы."""
        try:
            # Получаем URL таблицы успеваемости
            performance_url = await db.get_performance_list_by_group_name(group_name)
            
            if not performance_url:
                return
            
            # Очищаем старые данные для группы (включая успеваемость и долги)
            await db.clear_performance_data(group_name)
            
            # Скачиваем файл
            workbook = await self._download_excel(performance_url)
            
            # Находим лист для группы (игнорируя скобки)
            sheet = self._find_sheet_by_group_name(workbook, group_name)
            
            if not sheet:
                return
            
            # Парсим данные
            await self._parse_sheet(sheet, group_name)
            
        except Exception as e:
            logger.error(f"Ошибка при парсинге успеваемости для группы {group_name}: {e}")
            raise

    async def _download_excel(self, url: str):
        """Скачивает Excel файл из Google Sheets."""
        # Извлекаем file_id из URL
        file_id_match = re.search(r'/d/([a-zA-Z0-9-_]+)', url)
        if not file_id_match:
            raise ValueError(f"Не удалось извлечь file_id из URL: {url}")
        
        file_id = file_id_match.group(1)
        download_url = f'https://drive.google.com/u/0/uc?id={file_id}&export=download'
        
        async with aiohttp.ClientSession() as session:
            async with session.get(download_url) as response:
                response.raise_for_status()
                content = await response.read()
                workbook = load_workbook(filename=io.BytesIO(content), data_only=True)
                return workbook

    def _normalize_group_name_for_search(self, name: str) -> str:
        """Нормализует название группы для поиска."""
        if not name:
            return ""
        normalized = re.sub(r'\s*\([^)]*\)\s*', '', str(name))
        normalized = ' '.join(normalized.split()).upper()
        return normalized.strip()

    def _find_sheet_by_group_name(self, workbook, group_name: str) -> Optional[Worksheet]:
        """Находит лист в workbook по названию группы, игнорируя скобки."""
        # Точное совпадение
        if group_name in workbook.sheetnames:
            return workbook[group_name]
        
        # Верхний регистр
        group_upper = group_name.upper()
        if group_upper in workbook.sheetnames:
            return workbook[group_upper]
        
        # Нормализованный поиск (без скобок)
        normalized_group = self._normalize_group_name_for_search(group_name)
        for sheet_name in workbook.sheetnames:
            normalized_sheet = self._normalize_group_name_for_search(sheet_name)
            if normalized_sheet == normalized_group:
                return workbook[sheet_name]
        
        # Без учета регистра
        group_lower = normalized_group.lower()
        for sheet_name in workbook.sheetnames:
            normalized_sheet = self._normalize_group_name_for_search(sheet_name)
            if normalized_sheet.lower() == group_lower:
                return workbook[sheet_name]
        
        return None

    async def _parse_sheet(self, sheet: Worksheet, group_name: str) -> None:
        """Парсит лист успеваемости."""
        # Находим строку с дисциплинами
        discipline_row = self._get_discipline_row(sheet)
        
        if not discipline_row:
            return
        
        # Находим студентов во второй строке (начиная с 5 столбца)
        students = self._find_students(sheet)
        
        if not students:
            return
        
        # Парсим данные для каждого студента
        for student_fio, student_col in students:
            await self._parse_student_data(sheet, group_name, student_fio, student_col, discipline_row)

    def _get_discipline_row(self, sheet: Worksheet) -> Optional[int]:
        """Находит строку с названиями дисциплин."""
        # Ищем в первых 15 строках
        for row_idx in range(1, min(16, sheet.max_row + 1)):
            row = sheet[row_idx]
            if len(row) < 2:
                continue
            
            cell_value = row[1].value  # Столбец B
            if cell_value and isinstance(cell_value, str):
                cell_lower = cell_value.lower()
                # Ищем ключевые слова
                if any(keyword in cell_lower for keyword in ['дисциплина', 'предмет', 'название', 'наименование']):
                    return row_idx
            
            # Также проверяем столбец A
            cell_a = row[0].value if len(row) > 0 else None
            if cell_a and isinstance(cell_a, str):
                cell_a_lower = str(cell_a).lower()
                if any(keyword in cell_a_lower for keyword in ['дисциплина', 'предмет', 'название', 'наименование']):
                    return row_idx
        
        # Если не нашли по ключевым словам, ищем строку, где в столбце B есть текст,
        # а в следующих строках тоже есть текст (вероятно, это строка с дисциплинами)
        for row_idx in range(1, min(11, sheet.max_row + 1)):
            cell_b = sheet.cell(row=row_idx, column=2).value
            if cell_b and isinstance(cell_b, str) and len(str(cell_b).strip()) > 3:
                # Проверяем следующую строку - там тоже должен быть текст
                next_cell_b = sheet.cell(row=row_idx + 1, column=2).value
                if next_cell_b and isinstance(next_cell_b, str) and len(str(next_cell_b).strip()) > 3:
                    # Проверяем, что это не заголовок (не содержит "курс", "группа" и т.д.)
                    cell_b_lower = str(cell_b).lower()
                    if not any(keyword in cell_b_lower for keyword in ['курс', 'группа', 'фамилия', 'имя', 'отчество']):
                        return row_idx
        
        return None

    def _find_students(self, sheet: Worksheet) -> List[Tuple[str, int]]:
        """Находит студентов используя ту же логику, что и в group_add.py."""
        students = []
        
        # Ищем "Форма аттестации" в первых 3 строках
        form_attestation_found = False
        form_attestation_col = None
        form_attestation_row = None
        
        for row in range(1, 4):  # Строки 1-3
            for col in range(1, sheet.max_column + 1):
                cell_value = sheet.cell(row=row, column=col).value
                if cell_value and isinstance(cell_value, str):
                    if "Форма аттестации" in str(cell_value):
                        form_attestation_found = True
                        form_attestation_col = col
                        form_attestation_row = row
                        break
            if form_attestation_found:
                break
        
        # Ищем "Контроль" если "Форма аттестации" не найдена
        control_found = False
        control_col = None
        control_row = None
        
        if not form_attestation_found:
            for row in range(1, sheet.max_row + 1):
                for col in range(1, sheet.max_column + 1):
                    cell_value = sheet.cell(row=row, column=col).value
                    if cell_value and isinstance(cell_value, str):
                        if "Контроль" in str(cell_value):
                            control_found = True
                            control_col = col
                            control_row = row
                            break
                if control_found:
                    break
        
        # Ищем "ФИО" если "Контроль" не найден
        fio_found = False
        fio_col = None
        fio_row = None
        
        if not form_attestation_found and not control_found:
            for row in range(1, 4):  # Строки 1-3
                for col in range(1, sheet.max_column + 1):
                    cell_value = sheet.cell(row=row, column=col).value
                    if cell_value and isinstance(cell_value, str):
                        if str(cell_value).strip().upper() == "ФИО":
                            fio_found = True
                            fio_col = col
                            fio_row = row
                            break
                if fio_found:
                    break
        
        # Определяем строку и начальный столбец для поиска студентов
        search_row = None
        start_col = 5  # По умолчанию начинаем с 5 столбца
        
        if form_attestation_found:
            # Ищем в строках 1-3 правее найденного столбца
            search_rows = [1, 2, 3]
            start_col = form_attestation_col + 1
        elif control_found:
            # Ищем в той же строке правее найденного столбца
            search_rows = [control_row]
            start_col = control_col + 1
        elif fio_found:
            # Ищем в той же строке правее найденного столбца
            search_rows = [fio_row]
            start_col = fio_col + 1
        else:
            # Fallback: ищем во второй строке начиная с 5 столбца
            search_rows = [2]
            start_col = 5
        
        # Ищем студентов в найденных строках
        for row in search_rows:
            for col in range(start_col, sheet.max_column + 1):
                cell_value = sheet.cell(row=row, column=col).value
                if cell_value and isinstance(cell_value, str):
                    cell_text = str(cell_value).strip()
                    
                    # Пропускаем заголовки и служебные поля
                    if any(keyword in cell_text.upper() for keyword in ['ЗАЧЕТ', 'ЭКЗАМЕН', 'ОТЧИСЛЕН', 'АКАДЕМ', 'ПРЕПОДАВАТЕЛЬ', 'ПРЕДМЕТ', 'ФОРМА', 'КОНТРОЛЬ']):
                        continue
                    
                    # Убираем пометки типа "(ИП)", "ИП)" и просто "ИП" из ФИО
                    cell_text = re.sub(r'\s*\([^)]*\)\s*$', '', cell_text)
                    cell_text = re.sub(r'\s*\)\s*$', '', cell_text)
                    cell_text = re.sub(r'\s+ИП\s*$', '', cell_text, flags=re.IGNORECASE)
                    
                    parts = cell_text.split()
                    # Проверяем, что это похоже на ФИО (минимум 2 слова, только буквы)
                    if len(parts) >= 2 and all(part.replace('-', '').replace('.', '').isalpha() for part in parts):
                        # Нормализуем ФИО перед сохранением
                        normalized_fio = self._normalize_fio(cell_text.strip())
                        students.append((normalized_fio, col))
        
        return students
    
    def _normalize_fio(self, fio: str) -> str:
        """Нормализует ФИО для сохранения в БД."""
        if not fio:
            return ""
        # Убираем пометки в скобках
        normalized = re.sub(r'\s*\([^)]*\)\s*', '', fio)
        normalized = re.sub(r'\s*[А-Яа-я]+\)\s*', '', normalized)
        
        # Убираем суффиксы типа "кизи", "оглы", "кызы" и т.д. (обычно в конце)
        normalized = re.sub(r'\s+(кизи|кызы|оглы|оглу|уулу|кызы|кызы)\s*$', '', normalized, flags=re.IGNORECASE)
        
        # Убираем лишние пробелы и приводим к единому формату
        normalized = ' '.join(normalized.split())
        return normalized.strip()

    async def _parse_student_data(self, sheet: Worksheet, group_name: str, 
                                  student_fio: str, student_col: int, discipline_row: int) -> None:
        """Парсит данные успеваемости для одного студента."""
        # Нормализуем ФИО перед сохранением
        normalized_fio = self._normalize_fio(student_fio)
        
        # Собираем все данные для batch insert
        performance_items = []
        debt_items = []
        
        # Проходим по строкам с дисциплинами
        for row_idx in range(discipline_row + 1, sheet.max_row + 1):
            # Получаем дисциплину из столбца B
            discipline_cell = sheet.cell(row=row_idx, column=2)
            discipline = discipline_cell.value
            
            if not discipline:
                # Проверяем, не закончились ли дисциплины (белая заливка)
                try:
                    if discipline_cell.fill.bgColor.rgb == "FFFFFFFF":
                        break
                except:
                    pass
                continue
            
            discipline = str(discipline).strip()
            
            # Получаем оценку из столбца студента
            grade_cell = sheet.cell(row=row_idx, column=student_col)
            grade_value = grade_cell.value
            
            if grade_value is None:
                continue
            
            grade = str(grade_value).strip()
            
            # Определяем, является ли это долгом
            is_debt = bool(self.poor_performance_pattern.match(grade.lower()))
            
            if is_debt:
                debt_items.append((group_name, normalized_fio, discipline))
            else:
                performance_items.append((group_name, normalized_fio, discipline, grade))
        
        # Сохраняем все данные одним batch insert
        if performance_items:
            await db.save_performance_batch(performance_items)
        if debt_items:
            await db.save_debts_batch(debt_items)

