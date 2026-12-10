"""Телеграм-бот @Lakeview_prezident_bot «Связь с президентом».

Сразу отвечает ученику, что сообщение принято, и записывает его в
messages.jsonl. Ответ президента отправляется отдельно командой:
    python3 bot.py reply <chat_id> <message_id> "текст ответа"
"""
import json
import os
import sys
import time
import urllib.request

TOKEN = os.environ["TELEGRAM_Lakeview_TOKEN"]
API = f"https://api.telegram.org/bot{TOKEN}/"
SITE = "https://biryukovplaton09.github.io/lakeview-otchet/"
DIR = os.path.dirname(os.path.abspath(__file__))
LOG = os.path.join(DIR, "messages.jsonl")
STATE = os.path.join(DIR, "state.json")

TEXT_START = (
    "Привет! 👋 Это бот президента ученического самоуправления "
    "Lakeview School Almaty Платона Бирюкова.\n\n"
    "Напиши сюда вопрос, идею или проблему одним сообщением. "
    "Президент прочитает его и ответит тебе прямо в этот чат.\n\n"
    "Команды:\n"
    "/site: сайт «Открытый отчёт» с идеями учеников и ответами\n"
    "/help: как пользоваться ботом"
)
TEXT_HELP = (
    "Как это работает:\n"
    "1. Ты пишешь вопрос или идею одним сообщением.\n"
    "2. Бот сразу подтверждает, что сообщение принято.\n"
    "3. Президент читает его и отвечает тебе здесь, обычно в течение 1 или 2 дней.\n\n"
    "Если вопрос важен для всей школы, ответ может появиться и на сайте, "
    "но без твоего имени и класса."
)
TEXT_SITE = "Сайт «Открытый отчёт»: идеи учеников и ответы президента\n" + SITE
TEXT_THANKS = (
    "Спасибо! Сообщение принято ✅\n\n"
    "Президент прочитает его и ответит тебе здесь, в этом чате. "
    "Обычно это занимает 1 или 2 дня."
)
TEXT_MORE = "Это сообщение тоже передал президенту 👍"
TEXT_ONLY_TEXT = "Пока я понимаю только текст. Напиши, пожалуйста, свой вопрос словами ✍️"
COOLDOWN = 120  # секунд: чтобы не отвечать длинным текстом на каждое сообщение подряд


def tg(method, **params):
    req = urllib.request.Request(
        API + method, data=json.dumps(params).encode(),
        headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=70) as r:
        return json.load(r)


def send(chat_id, text, reply_to=None):
    params = {"chat_id": chat_id, "text": text, "disable_web_page_preview": True}
    if reply_to:
        params["reply_parameters"] = {"message_id": reply_to, "allow_sending_without_reply": True}
    return tg("sendMessage", **params)


def load_state():
    try:
        with open(STATE) as f:
            return json.load(f)
    except Exception:
        return {"offset": None, "last_thanks": {}}


def save_state(st):
    tmp = STATE + ".tmp"
    with open(tmp, "w") as f:
        json.dump(st, f)
    os.replace(tmp, STATE)


def log(entry):
    with open(LOG, "a") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")


def handle(msg, st):
    chat = msg.get("chat", {})
    if chat.get("type") != "private":
        return
    chat_id = chat["id"]
    frm = msg.get("from", {})
    text = (msg.get("text") or msg.get("caption") or "").strip()
    cmd = text.split()[0].split("@")[0].lower() if text.startswith("/") else ""
    if cmd == "/start":
        send(chat_id, TEXT_START)
        return
    if cmd == "/help":
        send(chat_id, TEXT_HELP)
        return
    if cmd == "/site":
        send(chat_id, TEXT_SITE)
        return
    if not text:
        send(chat_id, TEXT_ONLY_TEXT)
        return
    log({
        "update_time": msg.get("date"),
        "chat_id": chat_id,
        "message_id": msg.get("message_id"),
        "username": frm.get("username"),
        "name": " ".join(x for x in (frm.get("first_name"), frm.get("last_name")) if x),
        "text": text[:4000],
    })
    now = time.time()
    last = st["last_thanks"].get(str(chat_id), 0)
    send(chat_id, TEXT_MORE if now - last < COOLDOWN else TEXT_THANKS)
    st["last_thanks"][str(chat_id)] = now


def run():
    for attempt in range(10):
        try:
            tg("deleteWebhook")
            tg("setMyCommands", commands=[
                {"command": "start", "description": "Начать"},
                {"command": "help", "description": "Как пользоваться ботом"},
                {"command": "site", "description": "Сайт «Открытый отчёт»"},
            ])
            break
        except Exception as e:
            print("startup failed:", e, flush=True)
            time.sleep(5)
    st = load_state()
    print("bot started", flush=True)
    while True:
        params = {"timeout": 50, "allowed_updates": ["message"]}
        if st["offset"] is not None:
            params["offset"] = st["offset"]
        try:
            res = tg("getUpdates", **params)
        except Exception as e:
            print("getUpdates failed:", e, flush=True)
            time.sleep(5)
            continue
        for upd in res.get("result", []):
            st["offset"] = upd["update_id"] + 1
            save_state(st)
            if "message" in upd:
                try:
                    handle(upd["message"], st)
                except Exception as e:
                    print("handle failed:", e, flush=True)
            save_state(st)


def reply(chat_id, message_id, text):
    res = send(int(chat_id), "Ответ президента:\n\n" + text, reply_to=int(message_id))
    print("sent" if res.get("ok") else res)


if __name__ == "__main__":
    if len(sys.argv) >= 5 and sys.argv[1] == "reply":
        reply(sys.argv[2], sys.argv[3], " ".join(sys.argv[4:]))
    else:
        run()
