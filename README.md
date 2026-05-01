# ozon-tracker-bot
Track Ozon parcels via Telegram with `aiogram`.

## Запуск

1. Установи зависимости:

```bash
pip install -r requirements.txt
```

2. Создай `.env`:

```env
TELEGRAM_BOT_TOKEN=123456:telegram-bot-token
OZON_COOKIES=session=...; other_cookie=...

# Необязательно: бот сразу будет слать уведомления в этот чат.
# Если не указать, открой бота в Telegram и отправь /start.
TELEGRAM_CHAT_ID=123456789

# Необязательно: интервал проверки, по умолчанию 30 минут.
CHECK_INTERVAL_SECONDS=1800
```

3. Запусти бота:

```bash
python main.py
```

## Команды

- `/start` - подписаться на обновления.
- `/track <номер>` - добавить заказ для отслеживания.
- `/status` - показать текущий статус.
- `/untrack` - удалить заказ из отслеживания.
- `/stop` - остановить уведомления для текущего чата.
