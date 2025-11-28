"""Парсер расписания из Excel файла."""
import io
import re
import aiohttp
from datetime import datetime
from typing import List, Tuple, Optional
from openpyxl import load_workbook
from openpyxl.cell.cell import Cell
from loguru import logger

from tgbot.models.database_instance import db


class ScheduleParser:
    """Парсер расписания из Google Sheets."""

    def __init__(self):
        self.para_pattern = re.compile(r'^(\d+)\s+пара\s*\(([\d\.:]+-[\d\.:]+)\)', re.IGNORECASE)

    async def parse_schedule_from_url(self, url: str) -> None:
        """Парсит расписание из Google Sheets URL и сохраняет в БД."""
        try:
            # Очищаем старое расписание
            await db.clear_schedule_data()
            
            # Скачиваем файл
            workbook = await self._download_excel(url)
            
            # Парсим все листы
            for sheet_name in workbook.sheetnames:
                try:
                    # Пытаемся распарсить дату из названия листа
                    date = self._parse_sheet_date(sheet_name)
                    if not date:
                        continue
                    
                    sheet = workbook[sheet_name]
                    await self._parse_sheet(sheet, date)
                    
                except Exception as e:
                    logger.error(f"Ошибка при парсинге листа {sheet_name}: {e}")
                    continue
            
        except Exception as e:
            logger.error(f"Ошибка при парсинге расписания: {e}")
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
                # data_only=False чтобы сохранить формулы и гиперссылки
                workbook = load_workbook(filename=io.BytesIO(content), data_only=False)
                return workbook

    def _parse_sheet_date(self, sheet_name: str) -> Optional[str]:
        """Парсит дату из названия листа."""
        # Убираем лишние символы
        cleaned = sheet_name.strip().rstrip('г').strip()
        
        # Пробуем разные форматы
        formats = [
            "%d.%m.%Y",      # 20.09.2025
            "%d.%m.%y",      # 18.10.25 (2 цифры года)
            "%d-%m-%Y",
            "%d/%m/%Y",
            "%Y-%m-%d",
        ]
        
        for fmt in formats:
            try:
                date_obj = datetime.strptime(cleaned, fmt)
                # Если год был в формате 2 цифр, корректируем
                if fmt == "%d.%m.%y" and date_obj.year < 2000:
                    # Предполагаем, что 00-50 это 2000-2050, а 51-99 это 1951-1999
                    if date_obj.year < 50:
                        date_obj = date_obj.replace(year=date_obj.year + 2000)
                    else:
                        date_obj = date_obj.replace(year=date_obj.year + 1900)
                return date_obj.strftime("%Y-%m-%d")
            except ValueError:
                continue
        
        return None

    async def _parse_sheet(self, sheet, date: str) -> None:
        """Парсит один лист расписания."""
        # Ищем заголовки "Расписание занятий. БАКАЛАВРЫ" и "Расписание занятий. МАГИСТРЫ"
        header_rows = []
        
        for row_idx in range(1, min(100, sheet.max_row + 1)):  # Проверяем первые 100 строк
            cell_value = sheet.cell(row=row_idx, column=1).value
            if cell_value and isinstance(cell_value, str):
                if "Расписание занятий. БАКАЛАВРЫ" in cell_value:
                    header_rows.append((row_idx, "БАКАЛАВРЫ"))
                elif "Расписание занятий. МАГИСТРЫ" in cell_value:
                    header_rows.append((row_idx, "МАГИСТРЫ"))
        
        if not header_rows:
            logger.warning(f"Не найдены заголовки расписания в листе {sheet.title}")
            return
        
        # Парсим каждую секцию
        for header_row, section_type in header_rows:
            await self._parse_section(sheet, date, header_row, section_type)

    async def _parse_section(self, sheet, date: str, header_row: int, section_type: str) -> None:
        """Парсит секцию расписания (БАКАЛАВРЫ или МАГИСТРЫ)."""
        # Находим группы в строке заголовка (справа от столбца A)
        groups = []
        
        for col_idx in range(2, min(50, sheet.max_column + 1)):  # Проверяем первые 50 столбцов
            cell = sheet.cell(row=header_row, column=col_idx)
            if cell.value:
                cell_str = str(cell.value).strip()
                # Извлекаем названия групп из ячейки
                extracted_groups = self._extract_groups_from_cell(cell_str)
                for group_name in extracted_groups:
                    if group_name and len(group_name) > 2:
                        groups.append((col_idx, group_name))
        
        if not groups:
            return
        
        # Собираем все пары для всех групп перед batch insert
        all_schedule_items = []
        
        # Для каждой группы парсим расписание
        for col_idx, group_name in groups:
            group_items = await self._parse_group_schedule(sheet, date, header_row, col_idx, group_name)
            if group_items:
                all_schedule_items.extend(group_items)
        
        # Сохраняем все пары одним большим batch insert
        if all_schedule_items:
            try:
                await db.save_schedule_batch(all_schedule_items)
            except Exception as e:
                logger.error(f"Ошибка при сохранении пар для даты {date}: {e}")

    def _extract_groups_from_cell(self, cell_value: str) -> List[str]:
        """Извлекает названия групп из ячейки."""
        if not cell_value:
            return []
        
        # Убираем пометки о курсе в скобках
        cell_str = re.sub(r'\s*\(\d+\s*курс\)\s*', '', str(cell_value))
        
        # Разделяем по запятым
        groups = [g.strip() for g in cell_str.split(',')]
        
        # Фильтруем пустые и слишком короткие
        groups = [g for g in groups if len(g) > 2]
        
        return groups

    async def _parse_group_schedule(self, sheet, date: str, header_row: int, 
                                   group_col: int, group_name: str) -> list:
        """Парсит расписание для конкретной группы. Возвращает список пар."""
        # Ищем пары начиная со следующей строки после заголовка
        start_row = header_row + 1
        schedule_items = []  # Собираем все пары для batch insert
        
        for row_idx in range(start_row, min(start_row + 20, sheet.max_row + 1)):
            # Проверяем столбец A - там должно быть время пары
            time_cell = sheet.cell(row=row_idx, column=1)
            time_value = time_cell.value
            
            if not time_value:
                # Если в столбце A пусто, значит расписание закончилось
                break
            
            time_str = str(time_value).strip()
            
            # Проверяем, является ли это строкой с номером пары
            match = self.para_pattern.match(time_str)
            if not match:
                # Если это не пара, но есть значение - пропускаем
                continue
            
            para_num = int(match.group(1))
            para_time = match.group(2)
            
            # Получаем текст пары из столбца группы
            para_cell = sheet.cell(row=row_idx, column=group_col)
            para_text = para_cell.value
            
            if not para_text or (isinstance(para_text, str) and not para_text.strip()):
                # Если пары нет, пропускаем
                continue
            
            para_text = str(para_text).strip()
            
            # Извлекаем ссылку из ячейки
            para_url = self._extract_hyperlink(para_cell)
            
            # Собираем данные для batch insert
            schedule_items.append((
                date,
                group_name,
                para_num,
                para_time,
                para_text,
                para_url
            ))
        
        return schedule_items

    def _extract_hyperlink(self, cell: Cell) -> Optional[str]:
        """Извлекает гиперссылку из ячейки."""
        try:
            if hasattr(cell, 'hyperlink') and cell.hyperlink:
                url = cell.hyperlink.target
                if url:
                    return str(url)
        except Exception:
            pass
        return None

