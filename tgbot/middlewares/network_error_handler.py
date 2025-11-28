"""Middleware для обработки сетевых ошибок и SSL проблем."""

import asyncio
import ssl
from typing import Callable, Dict, Any, Awaitable

from aiogram import Dispatcher
from aiogram.dispatcher.middlewares import BaseMiddleware
from aiogram.types import Update
from aiogram.utils.exceptions import NetworkError
from loguru import logger


class NetworkErrorHandler(BaseMiddleware):
    """Middleware для обработки сетевых ошибок с повторными попытками."""

    def __init__(self, max_retries: int = 3, retry_delay: float = 1.0):
        super().__init__()
        self.max_retries = max_retries
        self.retry_delay = retry_delay

    async def __call__(
        self,
        handler: Callable[[Update, Dict[str, Any]], Awaitable[Any]],
        event: Update,
        data: Dict[str, Any],
    ) -> Any:
        """Обрабатывает сетевые ошибки с повторными попытками."""
        for attempt in range(self.max_retries):
            try:
                return await handler(event, data)
            except (NetworkError, ssl.SSLError, OSError) as e:
                logger.warning(
                    f"Network error in handler (attempt {attempt + 1}/{self.max_retries}): {e}"
                )
                
                if attempt < self.max_retries - 1:
                    # Exponential backoff
                    delay = self.retry_delay * (2 ** attempt)
                    logger.info(f"Retrying in {delay} seconds...")
                    await asyncio.sleep(delay)
                else:
                    logger.error(f"All retry attempts failed for handler: {e}")
                    # Не поднимаем исключение, чтобы бот продолжал работать
                    return None
            except Exception as e:
                # Для других ошибок не делаем retry
                logger.error(f"Non-network error in handler: {e}")
                raise


def register_network_error_handler(dp: Dispatcher) -> None:
    """Регистрирует middleware для обработки сетевых ошибок."""
    network_handler = NetworkErrorHandler(max_retries=3, retry_delay=1.0)
    dp.middleware.setup(network_handler)
    logger.info("Network error handler middleware registered")
