"""Optional Telegram bot: notifications and three buttons (draft, send, dismiss).

The bot token is part of every request URL, so URLs and raw errors never go into the log.
"""
import json
import re
import threading
import urllib.error
import urllib.parse
import urllib.request

from . import USER_AGENT


def configured(store) -> bool:
    return bool(store.get("telegram.token") and store.get("telegram.chat_id"))


def call(store, method: str, payload: dict, timeout: int = 35, opener=urllib.request.urlopen) -> dict:
    base = store.get("telegram.api_url").rstrip("/")
    if urllib.parse.urlparse(base).scheme != "https":
        raise ValueError("Telegram API URL must use https")
    token = store.get("telegram.token")
    if not re.fullmatch(r"\d+:[A-Za-z0-9_-]+", token):
        raise ValueError("Telegram: Bot-Token hat nicht die Form 123456:ABC…")
    req = urllib.request.Request(f"{base}/bot{token}/{method}",
                                 json.dumps(payload).encode(),
                                 {"Content-Type": "application/json", "User-Agent": USER_AGENT})
    try:
        with opener(req, timeout=timeout) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"Telegram: HTTP {e.code}") from None
    except Exception as e:  # noqa: BLE001 - library errors quote the URL, which contains the token
        raise RuntimeError(f"Telegram: {type(e).__name__}") from None


def notify(store, text: str, buttons: list | None = None, **kw) -> bool:
    """buttons: list of (label, callback data). Returns False instead of raising: a missed message must not stop a run."""
    if not configured(store):
        return False
    payload = {"chat_id": store.get("telegram.chat_id"), "text": text[:3900], "disable_web_page_preview": True}
    if buttons:
        payload["reply_markup"] = {"inline_keyboard": [[{"text": label, "callback_data": data} for label, data in buttons]]}
    try:
        call(store, "sendMessage", payload, **kw)
        return True
    except (RuntimeError, ValueError) as e:
        store.log(str(e), "error")
        return False


def handle(store, update: dict, actions: dict, **kw) -> str:
    """Process one update. Only the configured chat may trigger actions. Returns what happened (for tests/log)."""
    cb = update.get("callback_query")
    if not cb:
        return "ignored"
    chat = str(((cb.get("message") or {}).get("chat") or {}).get("id", ""))
    if chat != str(store.get("telegram.chat_id")):
        return "foreign chat"
    name, _, arg = str(cb.get("data", "")).partition(":")
    if name not in actions or not arg.isdigit():
        return "unknown"
    try:
        answer = actions[name](int(arg))
    except Exception as e:  # noqa: BLE001 - report to the chat instead of killing the poll loop
        answer = f"Fehler: {str(e)[:150]}"
    try:
        call(store, "answerCallbackQuery", {"callback_query_id": cb.get("id")}, **kw)
    except (RuntimeError, ValueError):
        pass
    notify(store, answer, **kw)
    return answer


def poll_forever(store, actions: dict, stop: threading.Event) -> None:
    offset = 0
    while not stop.is_set():
        if not configured(store):
            stop.wait(30)
            continue
        try:
            data = call(store, "getUpdates", {"offset": offset, "timeout": 25, "allowed_updates": ["callback_query"]})
            for update in data.get("result", []):
                offset = max(offset, int(update.get("update_id", 0)) + 1)
                handle(store, update, actions)
        except Exception:  # noqa: BLE001 - the thread has to survive bad answers; no traceback because of the token
            stop.wait(30)
