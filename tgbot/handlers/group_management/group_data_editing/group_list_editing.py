from tgbot.misc.decorators.log_decorator import log_and_send_message

# ... existing code ...
# Найти все вызовы message.answer и заменить на log_and_send_message(message.answer, ...) 