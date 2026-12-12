#!/usr/bin/env python3
"""
Мистическая Академия — TG-напоминания, one-shot версия для GitHub Actions.
Запускается по крону: обрабатывает команды бота и шлёт вечернее напоминание
о практике в 20:00 по Москве (не чаще одного раза в сутки).
Состояние живёт в tg_state.json; workflow коммитит его обратно в репозиторий.
"""
import json, os, sys, re, time, urllib.request, urllib.parse
from datetime import datetime
from zoneinfo import ZoneInfo

STATE_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "tg_state.json")
MSK = ZoneInfo("Europe/Moscow")
REMIND_HOUR = 20  # во сколько будить (МСК)

MESSAGES = [
    "\U0001F989 Муна тихо спрашивает: практика сегодня была? 2 минуты — и кокон ближе к линьке.",
    "\u2726 Академия на связи. Даже одна практика держит серию: дыхание 4\u20137\u20138, 2 минуты.",
    "\u262F Кокон ждёт. Один честный шаг сегодня меняет траекторию недели.",
]

def token():
    t = os.environ.get("TG_TOKEN", "").strip()
    if t:
        return t
    p = os.path.join(os.path.dirname(os.path.abspath(__file__)), "tg_token.txt")
    if os.path.exists(p):
        return open(p).read().strip()
    sys.exit("Нет TG_TOKEN (секрет workflow) и tg_token.txt")

def api(method, **params):
    url = "https://api.telegram.org/bot{}/{}".format(token(), method)
    req = urllib.request.Request(url, data=urllib.parse.urlencode(params).encode())
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            return json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        body = e.read().decode(errors="replace")[:200]
        print("TG HTTP {} on {}: {}".format(e.code, method, body))
        raise
    except Exception as e:
        print("TG conn error on {}: {}".format(method, e))
        raise

def load_state():
    try:
        with open(STATE_FILE, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {"chats": {}, "optout": [], "last_sent": "", "offset": 0}

def main():
    t = token()
    print("token fp: {}...{} len={}".format(t[:12], t[-6:], len(t)))
    state = load_state()
    # 1) забираем и обрабатываем новые сообщения
    try:
        upd = api("getUpdates", offset=state.get("offset", 0), timeout=0, allowed_updates=["message"])
        for u in upd.get("result", []):
            state["offset"] = max(state.get("offset", 0), u["update_id"] + 1)
            m = u.get("message")
            if not m or "text" not in m:
                continue
            cid = str(m["chat"]["id"])
            txt = m["text"].strip().lower()
            state["chats"][cid] = m["chat"].get("username") or m["chat"].get("first_name") or cid
            if txt.startswith("/start"):
                state["optout"] = [c for c in state["optout"] if c != cid]
                api("sendMessage", chat_id=cid,
                    text="\U0001F989 Муна на связи. Каждый вечер в 20:00 буду тихо напоминать о практике. \u00AB/stop\u00BB — тишина, \u00AB/wake\u00BB — вернуть.")
            elif txt.startswith("/stop"):
                if cid not in state["optout"]:
                    state["optout"].append(cid)
                api("sendMessage", chat_id=cid, text="\u262F Кокон закутался. Напоминания молчат до \u00AB/wake\u00BB.")
            elif txt.startswith("/wake"):
                state["optout"] = [c for c in state["optout"] if c != cid]
                api("sendMessage", chat_id=cid, text="\u2726 С возвращением. Вечерний ритуал снова на месте.")
            else:
                # Роща online: код-пакет из приложения → общий store (tg_state.json)
                body = m["text"].strip()
                if re.match(r"^[A-Za-z0-9+/]{24,}={0,2}$", body):
                    g = state.setdefault("grove", {})
                    g[str(cid)] = {"code": body[:400], "t": int(time.time())}
                    api("sendMessage", chat_id=cid,
                        text="\U0001F332 Код рощи принят. Открой Рощу в Академии и нажми «Обновить» — и ты там.")
    except Exception as e:
        print("getUpdates/send error:", e)
    # 2) вечернее напоминание (один раз в сутки, после 20:00 МСК)
    now = datetime.now(MSK)
    today = now.date().isoformat()
    if now.hour >= REMIND_HOUR and state.get("last_sent") != today and state.get("chats"):
        msg = MESSAGES[now.timetuple().tm_yday % len(MESSAGES)]
        for cid in state["chats"]:
            if cid in state.get("optout", []):
                continue
            try:
                api("sendMessage", chat_id=cid, text=msg)
                print("sent ->", cid)
            except Exception as e:
                print("send error", cid, e)
        state["last_sent"] = today
    with open(STATE_FILE, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=1)
    print("state:", json.dumps(state, ensure_ascii=False)[:200])

if __name__ == "__main__":
    main()
