import asyncio
import requests
import json
import os
import re
from datetime import datetime
from aiogram import Bot, Dispatcher, Router
from aiogram.exceptions import TelegramAPIError, TelegramForbiddenError
from aiogram.filters import Command
from aiogram.types import Message
from dotenv import load_dotenv

load_dotenv()

TRACK_NUMBER = os.getenv("TRACK_NUMBER")
OZON_COOKIES = os.getenv("OZON_COOKIES", "")
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN") or os.getenv("BOT_TOKEN")
INITIAL_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID") or os.getenv("CHAT_ID")
CHECK_INTERVAL_SECONDS = int(os.getenv("CHECK_INTERVAL_SECONDS", "1800"))

STATE_FILE = "state.json"
DEFAULT_LAST_MOMENT = "1970-01-01T00:00:00+00:00"

OZON_TRACKING_URL = (
    f"https://tracking.ozon.ru/p-api/ozon-track-bff/tracking/{TRACK_NUMBER}"
)

HEADERS = {
    "User-Agent": "Mozilla/5.0",
    "Accept": "application/json, text/plain, */*",
    "Referer": f"https://tracking.ozon.ru/?track={TRACK_NUMBER}",
    "x-o3-app-name": "tpl-ui-ozon-track",
    "x-o3-app-version": "release/TPLAPI-5269",
}

router = Router()
state_lock = asyncio.Lock()
state = None


def require_env():
    missing = []

    if not TRACK_NUMBER:
        missing.append("TRACK_NUMBER")
    if not TELEGRAM_BOT_TOKEN:
        missing.append("TELEGRAM_BOT_TOKEN")
    if not OZON_COOKIES:
        missing.append("OZON_COOKIES")

    if missing:
        raise RuntimeError(f"Нет обязательных переменных в .env: {', '.join(missing)}")


def parse_cookies(raw):
    cookies = {}

    for item in raw.split(";"):
        item = item.strip()
        if not item or "=" not in item:
            continue

        key, value = item.split("=", 1)
        cookies[key] = value

    return cookies


def load_state():
    if not os.path.exists(STATE_FILE):
        return {
            "last_moment": DEFAULT_LAST_MOMENT,
            "chat_ids": [],
        }

    with open(STATE_FILE, "r", encoding="utf-8") as file:
        loaded_state = json.load(file)

    loaded_state.setdefault("last_moment", DEFAULT_LAST_MOMENT)
    loaded_state.setdefault("chat_ids", [])

    return loaded_state


def save_state(current_state):
    with open(STATE_FILE, "w", encoding="utf-8") as file:
        json.dump(current_state, file, ensure_ascii=False, indent=2)


def add_chat_id(current_state, chat_id):
    chat_id = str(chat_id)

    if chat_id not in current_state["chat_ids"]:
        current_state["chat_ids"].append(chat_id)
        save_state(current_state)


def remove_chat_id(current_state, chat_id):
    chat_id = str(chat_id)

    if chat_id in current_state["chat_ids"]:
        current_state["chat_ids"].remove(chat_id)
        save_state(current_state)


def format_status(text):
    words = re.sub(r"(?<!^)(?=[A-Z])", " ", text)
    words = words.replace("_", " ").replace("-", " ")

    return words.capitalize()


def format_moment(moment):
    try:
        parsed = datetime.fromisoformat(moment.replace("Z", "+00:00"))
    except ValueError:
        return moment

    local_time = parsed.astimezone()

    return local_time.strftime("%d.%m.%Y %H:%M")


async def broadcast(bot, text):
    async with state_lock:
        chat_ids = list(state["chat_ids"])

    stale_chat_ids = []

    for chat_id in chat_ids:
        try:
            await bot.send_message(chat_id, text, disable_web_page_preview=True)
        except TelegramForbiddenError as error:
            print(f"Чат недоступен, удаляю chat_id={chat_id}: {error}")
            stale_chat_ids.append(chat_id)
        except TelegramAPIError as error:
            print(f"Не удалось отправить сообщение в chat_id={chat_id}: {error}")

    if stale_chat_ids:
        async with state_lock:
            for chat_id in stale_chat_ids:
                remove_chat_id(state, chat_id)


def get_tracking_events_sync():
    response = requests.get(
        OZON_TRACKING_URL,
        headers=HEADERS,
        timeout=15,
        cookies=parse_cookies(OZON_COOKIES),
    )
    response.raise_for_status()

    data = response.json()
    events = data.get("items", [])

    if not events:
        raise RuntimeError("Ozon вернул пустой список событий")

    return events


async def get_tracking_events():
    return await asyncio.to_thread(get_tracking_events_sync)


async def get_latest_event():
    events = await get_tracking_events()

    return events[-1]


def build_status_message(event, title="Статус посылки"):
    status = format_status(event.get("event", "unknown"))
    moment = format_moment(event.get("moment", ""))

    return "\n".join(
        [
            title,
            f"Трек-номер: {TRACK_NUMBER}",
            f"Статус: {status}",
            f"Дата: {moment}",
        ]
    )


async def check_tracking():
    last_event = await get_latest_event()
    current_moment = last_event.get("moment", DEFAULT_LAST_MOMENT)
    should_notify = False

    async with state_lock:
        last_moment = state.get("last_moment", DEFAULT_LAST_MOMENT)

        if current_moment > last_moment:
            state["last_moment"] = current_moment
            save_state(state)
            should_notify = True

    if not should_notify:
        return None

    message = build_status_message(last_event, "Статус посылки обновился")
    print(message)

    return message


async def tracking_worker(bot):
    while True:
        try:
            message = await check_tracking()
            if message:
                await broadcast(bot, message)
        except Exception as error:
            print("Ошибка проверки Ozon:", error)

        await asyncio.sleep(CHECK_INTERVAL_SECONDS)


@router.message(Command("start"))
async def handle_start(message: Message):
    async with state_lock:
        add_chat_id(state, message.chat.id)

    await message.answer(
        "Готов отслеживать посылку Ozon. Команда /status покажет текущий статус."
    )

    try:
        event = await get_latest_event()
        await message.answer(build_status_message(event))
    except Exception as error:
        await message.answer(f"Не удалось получить статус: {error}")


@router.message(Command("status", "check"))
async def handle_status(message: Message):
    async with state_lock:
        add_chat_id(state, message.chat.id)

    try:
        event = await get_latest_event()
        await message.answer(build_status_message(event))
    except Exception as error:
        await message.answer(f"Не удалось получить статус: {error}")


@router.message(Command("stop"))
async def handle_stop(message: Message):
    async with state_lock:
        remove_chat_id(state, message.chat.id)

    await message.answer("Отслеживание для этого чата остановлено.")


@router.message(Command("help"))
async def handle_help(message: Message):
    await message.answer(
        "\n".join(
            [
                "/start - подписаться на обновления",
                "/status - показать текущий статус",
                "/stop - остановить уведомления",
            ]
        )
    )


@router.message()
async def handle_unknown(message: Message):
    await message.answer("Неизвестная команда. Используй /help.")


async def main():
    global state

    require_env()

    bot = Bot(TELEGRAM_BOT_TOKEN)
    dispatcher = Dispatcher()
    dispatcher.include_router(router)

    state = load_state()

    if INITIAL_CHAT_ID:
        async with state_lock:
            add_chat_id(state, INITIAL_CHAT_ID)

    print("Бот запущен")
    print(f"Трек-номер: {TRACK_NUMBER}")

    await bot.delete_webhook(drop_pending_updates=True)
    asyncio.create_task(tracking_worker(bot))

    try:
        await dispatcher.start_polling(bot)
    finally:
        await bot.session.close()


if __name__ == "__main__":
    asyncio.run(main())
