import functools
import logging
import time
import inspect
from loguru import logger

logger = logging.getLogger(__name__)

import asyncio

def log_function_call(func):
    """
    Декоратор, логирующий вызов функции: имя, аргументы, результат, ошибки, время выполнения.
    Поддерживает как асинхронные, так и синхронные функции.
    """
    is_coroutine = asyncio.iscoroutinefunction(func)

    @functools.wraps(func)
    async def async_wrapper(*args, **kwargs):
        start_time = time.time()
        func_name = func.__qualname__
        sig = inspect.signature(func)
        bound_args = sig.bind(*args, **kwargs)
        bound_args.apply_defaults()

        logger.info(f"[CALL] {func_name}() with args: {bound_args.arguments}")

        try:
            result = await func(*args, **kwargs)
            elapsed = time.time() - start_time
            logger.info(f"[RETURN] {func_name}() returned: {result!r} (elapsed: {elapsed:.3f}s)")
            return result
        except Exception as e:
            elapsed = time.time() - start_time
            logger.exception(f"[ERROR] {func_name}() raised {type(e).__name__}: {e} (elapsed: {elapsed:.3f}s)")
            raise

    @functools.wraps(func)
    def sync_wrapper(*args, **kwargs):
        start_time = time.time()
        func_name = func.__qualname__
        sig = inspect.signature(func)
        bound_args = sig.bind(*args, **kwargs)
        bound_args.apply_defaults()

        logger.info(f"[CALL] {func_name}() with args: {bound_args.arguments}")

        try:
            result = func(*args, **kwargs)
            elapsed = time.time() - start_time
            logger.info(f"[RETURN] {func_name}() returned: {result!r} (elapsed: {elapsed:.3f}s)")
            return result
        except Exception as e:
            elapsed = time.time() - start_time
            logger.exception(f"[ERROR] {func_name}() raised {type(e).__name__}: {e} (elapsed: {elapsed:.3f}s)")
            raise

    return async_wrapper if is_coroutine else sync_wrapper


async def log_and_send_message(method, *args, **kwargs):
    frame = inspect.currentframe().f_back
    info = inspect.getframeinfo(frame)
    func_name = frame.f_code.co_name
    start = time.time()
    try:
        result = await method(*args, **kwargs)
        elapsed = time.time() - start
        text = kwargs.get('text')
        if text is None and len(args) > 1:
            text = args[1]
        logger.info(
            f"{time.strftime('%Y-%m-%d %H:%M:%S')} | INFO | {info.filename}:{info.lineno} | [{func_name}] {method.__name__}() -> '{text}' (elapsed: {elapsed:.3f}s)"
        )
        return result
    except Exception as e:
        logger.exception(
            f"{time.strftime('%Y-%m-%d %H:%M:%S')} | ERROR | {info.filename}:{info.lineno} | [{func_name}] {method.__name__}() ERROR: {e}"
        )
        raise

