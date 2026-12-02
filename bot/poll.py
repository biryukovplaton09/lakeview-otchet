"""Телеграм-бот «Обращение к Президенту».

Запускается в GitHub Actions. Забирает новые сообщения боту и отправляет
каждое в Google Форму «Обращение к Президенту», чтобы оно попало в ту же
таблицу, что и вопросы с сайта. Отвечающему отправляется подтверждение.
"""
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request

TOKEN = os.environ["TG_TOKEN"]
API = f"https://api.telegram.org/bot{TOKEN}/"
FORM = "https://docs.google.com/forms/d/e/1FAIpQLSf8IF-vu-NSQ50XLz9dJ-RuscZHhS7TW9gipp_DTkRrV3_APQ/"
SITE = "https://biryukovplaton09.github.io/lakeview-otchet/"
RUN_SECONDS = int(os.environ.get("RUN_SECONDS", "280"))

TEXT_START = (
    "Привет! Это бот Платона Бирюкова, кандидата в Президенты ученического самоуправления Lakeview.\n\n"
    "Напиши сюда свой вопрос или идею для школы одним сообщением. "
    "На каждое сообщение будет ответ в течение 7 дней на сайте «Открытый отчёт»:\n" + SITE + "\n\n"
    "На сайте публикуются только вопрос и ответ, без твоего имени."
)
TEXT_THANKS = "Спасибо! Сообщение получено. Ответ появится на сайте «Открытый отчёт» в течение 7 дней:\n" + SITE
TEXT_ONLY_TEXT = "Пока я понимаю только текст. Напиши, пожалуйста, вопрос словами."
TEXT_FAIL = "Не получилось сохранить сообщение. Попробуй ещё раз чуть позже или напиши через сайт:\n" + SITE


def tg(method, **params):
    data = json.dumps(params).encode()
    req = urllib.request.Request(API + method, data=data, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=70) as r:
        return json.load(r)


def send(chat_id, text):
    try:
        tg("sendMessage", chat_id=chat_id, text=text, disable_web_page_preview=True)
    except Exception as e:  # ответ не критичен
        print("sendMessage failed:", e)


def form_fields():
    html = urllib.request.urlopen(FORM + "viewform", timeout=30).read().decode()
    m = re.search(r"FB_PUBLIC_LOAD_DATA_ = (.*?);</script>", html, re.S)
    data = json.loads(m.group(1))
    fields = {}
    for item in data[1][1]:
        title = (item[1] or "").lower()
        entry = item[4][0][0]
        for key in ("имя", "класс", "вопрос"):
            if key in title:
                fields[key] = f"entry.{entry}"
    fbzx = re.search(r'name="fbzx" value="([^"]+)"', html)
    missing = {"имя", "класс", "вопрос"} - fields.keys()
    if missing:
        raise RuntimeError(f"В форме не найдены поля: {missing}")
    return fields, (fbzx.group(1) if fbzx else None)


def submit(fields, fbzx, name, cls, text):
    payload = {fields["имя"]: name, fields["класс"]: cls, fields["вопрос"]: text, "fvv": "1", "pageHistory": "0"}
    if fbzx:
        payload["fbzx"] = fbzx
    req = urllib.request.Request(FORM + "formResponse", data=urllib.parse.urlencode(payload).encode())
    with urllib.request.urlopen(req, timeout=30) as r:
        if r.status != 200:
            raise RuntimeError(f"formResponse status {r.status}")


def handle(msg, fields, fbzx):
    if msg.get("chat", {}).get("type") != "private":
        return
    chat_id = msg["chat"]["id"]
    text = (msg.get("text") or "").strip()
    if not text:
        send(chat_id, TEXT_ONLY_TEXT)
        return
    if text.startswith("/start") or text.startswith("/help"):
        send(chat_id, TEXT_START)
        return
    frm = msg.get("from", {})
    name = " ".join(x for x in (frm.get("first_name"), frm.get("last_name")) if x) or "Без имени"
    if frm.get("username"):
        name += f" (@{frm['username']})"
    try:
        submit(fields, fbzx, name, "Telegram", text[:2000])
    except Exception as e:
        print("submit failed:", e)
        send(chat_id, TEXT_FAIL)
        return
    print("saved message from chat", chat_id)
    send(chat_id, TEXT_THANKS)


def main():
    # Бот работает через getUpdates, вебхук должен быть выключен.
    tg("deleteWebhook")
    fields, fbzx = form_fields()
    deadline = time.time() + RUN_SECONDS
    offset = None
    while time.time() < deadline:
        wait = max(1, min(50, int(deadline - time.time())))
        params = {"timeout": wait, "allowed_updates": ["message"]}
        if offset is not None:
            params["offset"] = offset
        res = tg("getUpdates", **params)
        for upd in res.get("result", []):
            offset = upd["update_id"] + 1
            if "message" in upd:
                handle(upd["message"], fields, fbzx)
    if offset is not None:
        tg("getUpdates", offset=offset, timeout=0)  # подтвердить обработанные


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        print("error:", e)
        sys.exit(1)
