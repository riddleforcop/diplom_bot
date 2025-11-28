"""Модуль для периодического обновления успеваемости и долгов."""
import asyncio
from datetime import datetime, time
from loguru import logger

from tgbot.misc.performance_parser import PerformanceParser


class PerformanceUpdater:
    """Класс для управления периодическим обновлением успеваемости и долгов."""
    
    def __init__(self):
        self.parser = PerformanceParser()
        self.running = False
        self.update_times = [
            time(7, 0),   # 7:00
            time(13, 0),  # 13:00
            time(19, 0),  # 19:00
        ]
    
    async def start(self):
        """Запускает фоновую задачу обновления успеваемости."""
        if self.running:
            logger.warning("Performance updater уже запущен")
            return
        
        self.running = True
        logger.info("Запущен планировщик обновления успеваемости и долгов")
        
        # Запускаем обновление сразу при старте
        asyncio.create_task(self._update_performance())
        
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
                    await self._update_performance()
                else:
                    # Если нет запланированных обновлений, ждем до следующего дня
                    await asyncio.sleep(3600)  # Проверяем каждый час
                    
            except Exception as e:
                logger.error(f"Ошибка в планировщике успеваемости: {e}")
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
    
    async def _update_performance(self):
        """Выполняет обновление успеваемости и долгов."""
        try:
            await self.parser.parse_all_groups_performance()
            
        except Exception as e:
            logger.error(f"Ошибка при обновлении успеваемости: {e}")
    
    async def stop(self):
        """Останавливает планировщик."""
        self.running = False
        logger.info("Планировщик обновления успеваемости остановлен")


# Глобальный экземпляр
performance_updater = PerformanceUpdater()

