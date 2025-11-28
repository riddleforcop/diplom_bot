"""Модуль для периодического обновления расписания."""
import asyncio
from datetime import datetime, time
from loguru import logger

from tgbot.models.database_instance import db
from tgbot.misc.schedule_parser import ScheduleParser


class ScheduleUpdater:
    """Класс для управления периодическим обновлением расписания."""
    
    def __init__(self):
        self.parser = ScheduleParser()
        self.running = False
        self.update_times = [
            time(6, 0),   # 6:00
            time(12, 0),  # 12:00
            time(18, 0),  # 18:00
        ]
    
    async def start(self):
        """Запускает фоновую задачу обновления расписания."""
        if self.running:
            logger.warning("Schedule updater уже запущен")
            return
        
        self.running = True
        logger.info("Запущен планировщик обновления расписания")
        
        # Запускаем обновление сразу при старте
        asyncio.create_task(self._update_schedule())
        
        # Запускаем фоновую задачу
        asyncio.create_task(self._scheduler_loop())
    
    async def _scheduler_loop(self):
        """Основной цикл планировщика."""
        while self.running:
            try:
                now = datetime.now().time()
                next_update = self._get_next_update_time(now)
                
                if next_update:
                    wait_seconds = self._time_until(next_update)
                    await asyncio.sleep(wait_seconds)
                    await self._update_schedule()
                else:
                    # Если нет запланированных обновлений, ждем до следующего дня
                    await asyncio.sleep(3600)  # Проверяем каждый час
                    
            except Exception as e:
                logger.error(f"Ошибка в планировщике расписания: {e}")
                await asyncio.sleep(3600)  # Ждем час перед повтором
    
    def _get_next_update_time(self, current_time: time) -> time:
        """Получает время следующего обновления."""
        for update_time in self.update_times:
            if update_time > current_time:
                return update_time
        # Если все обновления прошли, возвращаем первое на завтра
        return self.update_times[0]
    
    def _time_until(self, target_time: time) -> float:
        """Вычисляет количество секунд до указанного времени."""
        from datetime import timedelta
        now = datetime.now()
        target = datetime.combine(now.date(), target_time)
        
        if target < now:
            # Если время уже прошло, планируем на завтра
            target = target + timedelta(days=1)
        
        delta = target - now
        return delta.total_seconds()
    
    async def _update_schedule(self):
        """Выполняет обновление расписания."""
        try:
            schedule_url = await db.get_schedule_url()
            
            if not schedule_url or schedule_url == "" or schedule_url == "0":
                return
            
            await self.parser.parse_schedule_from_url(schedule_url)
            
        except Exception as e:
            logger.error(f"Ошибка при обновлении расписания: {e}", exc_info=True)
    
    async def stop(self):
        """Останавливает планировщик."""
        self.running = False
        logger.info("Планировщик обновления расписания остановлен")


# Глобальный экземпляр
schedule_updater = ScheduleUpdater()

