import requests
import time
import re
import os
import json
from dotenv import load_dotenv

load_dotenv()

track_number = os.getenv("TRACK_NUMBER")
raw_cookies = os.getenv("OZON_COOKIES")
state_file = "state.json"

url = f"https://tracking.ozon.ru/p-api/ozon-track-bff/tracking/{track_number}"

default_last_moment = "2026-04-22T08:22:20.650512+00:00"

headers = {
    "User-Agent": "Mozilla/5.0",
    "Accept": "application/json, text/plain, */*",
    "Referer": f"https://tracking.ozon.ru/?track={track_number}",
    "x-o3-app-name": "tpl-ui-ozon-track",
    "x-o3-app-version": "release/TPLAPI-5269",
}


def parse_cookies(raw):
    cookies = {}

    for item in raw.split("; "):
        key, value = item.split("=", 1)
        cookies[key] = value

    return cookies


cookies = parse_cookies(raw_cookies)


def load_last_moment():
    if not os.path.exists(state_file):
        return default_last_moment

    with open(state_file, "r", encoding="utf-8") as file:
        state = json.load(file)

    return state.get("last_moment", default_last_moment)


def save_last_moment(last_moment):
    with open(state_file, "w", encoding="utf-8") as file:
        json.dump({"last_moment": last_moment}, file, ensure_ascii=False, indent=2)


def format_status(text):
    words = re.sub(r"(?<!^)(?=[A-Z])", " ", text)
    return words.capitalize()


def check_tracking(last_moment):
    response = requests.get(url, headers=headers, timeout=10, cookies=cookies)
    response.raise_for_status()

    data = response.json()

    last_event = data["items"][-1]

    if last_event["moment"] > last_moment:
        last_moment = last_event["moment"]
        save_last_moment(last_moment)

        print(
            "Статус посылки обновился",
            f"Новый статус: {format_status(last_event['event'])}",
            f"Дата: {last_event['moment']}",
            sep="\n",
        )

    else:
        print("Без изменений")

    return last_moment


last_moment = load_last_moment()

while True:
    try:
        last_moment = check_tracking(last_moment)
    except Exception as error:
        print("Ошибка:", error)

    time.sleep(1800)
