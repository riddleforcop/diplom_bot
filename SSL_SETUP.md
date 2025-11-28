# Настройка SSL для Telegram Bot

## Проблема
Ошибка `[SSL] record layer failure` возникает из-за проблем с SSL-соединением при подключении к API Telegram.

## Решение

### 1. Переменные окружения
Создайте файл `.env` в корне проекта со следующими настройками:

```bash
# SSL Configuration for Telegram Bot
# Set to 'true' to enable SSL verification (default: false for compatibility)
SSL_VERIFY=false

# Request timeout in seconds (default: 30)
REQUEST_TIMEOUT=30

# Maximum retry attempts for network errors (default: 3)
MAX_RETRIES=3
```

### 2. Альтернативные решения

#### Решение 1: Отключение SSL проверки (рекомендуется)
```bash
export SSL_VERIFY=false
```

#### Решение 2: Использование Python вместо PyPy
PyPy может иметь проблемы с SSL. Попробуйте использовать обычный Python:
```bash
python -m pip install -r requirements.txt
python __main__.py
```

#### Решение 3: Обновление зависимостей
```bash
pip install --upgrade aiohttp aiogram
```

#### Решение 4: Настройка прокси
Если у вас проблемы с сетью, настройте прокси в `tgbot/misc/ssl_config.py`.

### 3. Мониторинг
Бот теперь автоматически:
- Повторяет попытки подключения при SSL ошибках
- Логирует все сетевые проблемы
- Использует оптимизированные SSL настройки

### 4. Логи
Проверьте логи в `log/bot.log` для диагностики проблем:
```bash
tail -f log/bot.log
```

## Дополнительные настройки

### Для Docker
Добавьте в `Dockerfile`:
```dockerfile
ENV SSL_VERIFY=false
ENV REQUEST_TIMEOUT=30
ENV MAX_RETRIES=3
```

### Для systemd
Добавьте в unit файл:
```ini
[Service]
Environment=SSL_VERIFY=false
Environment=REQUEST_TIMEOUT=30
Environment=MAX_RETRIES=3
```


