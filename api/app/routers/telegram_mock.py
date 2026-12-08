"""Двойник Telegram Bot API для демо-режима.

Узел Telegram в n8n умеет работать с другим адресом Bot API (поле Base URL в учётке).
Укажите `http://api:8000/tg` — и все сообщения схем попадут в демо-чат CRM, а кнопки
под ними будут нажиматься из браузера. Для боевого режима верните https://api.telegram.org
и настоящий токен: схемы менять не нужно.
"""

import json
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, Depends, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..catalog import CHATS, SALES_CHAT
from ..config import get_settings
from ..db import get_session
from ..models import KV, TgMessage

router = APIRouter(prefix="/tg", tags=["Демо: Telegram Bot API"])

BOT = {"id": 6000000001, "is_bot": True, "first_name": "Маяк · заявки", "username": "mayak_leads_bot"}
# callback_query.id → message.id, чтобы answerCallbackQuery показал всплывашку под нужным сообщением
CALLBACKS: dict[str, int] = {}


def ok(result):
    return {"ok": True, "result": result}


def err(code: int, text: str):
    from fastapi.responses import JSONResponse

    return JSONResponse({"ok": False, "error_code": code, "description": text}, status_code=code)


async def read_params(request: Request) -> tuple[dict, dict]:
    """Bot API принимает параметры в query, JSON, form-urlencoded и multipart. Возвращает (поля, файлы)."""
    params: dict = dict(request.query_params)
    files: dict = {}
    ctype = request.headers.get("content-type", "")
    if "application/json" in ctype:
        body = await request.body()
        if body:
            params.update(json.loads(body))
    elif "form" in ctype:
        form = await request.form()
        for k, v in form.multi_items():
            if hasattr(v, "filename") and hasattr(v, "read"):
                files[k] = (v.filename, await v.read())
            else:
                params[k] = v
    return params, files


def as_json(v):
    if isinstance(v, str) and v.strip().startswith(("{", "[")):
        try:
            return json.loads(v)
        except ValueError:
            return v
    return v


def chat_id_of(v) -> int:
    try:
        return int(v)
    except (TypeError, ValueError):
        return SALES_CHAT  # @username каналов в демо ведут в чат продаж


def message_out(m: TgMessage) -> dict:
    chat = CHATS.get(m.chat_id, {"title": str(m.chat_id), "kind": "private"})
    out = {
        "message_id": m.id,
        "date": int(m.created_at.timestamp()),
        "chat": {"id": m.chat_id, "type": "supergroup" if chat["kind"] == "group" else "private",
                 "title": chat["title"]},
        "from": BOT,
    }
    if m.photo:
        out["photo"] = [{"file_id": m.photo, "file_unique_id": m.photo, "width": 1200, "height": 672}]
        out["caption"] = m.text
    else:
        out["text"] = m.text
    if m.reply_markup:
        out["reply_markup"] = m.reply_markup
    if m.edited_at:
        out["edit_date"] = int(m.edited_at.timestamp())
    return out


async def kv_get(s: AsyncSession, key: str, default: str = "") -> str:
    row = await s.get(KV, key)
    return row.value if row else default


async def kv_set(s: AsyncSession, key: str, value: str) -> None:
    row = await s.get(KV, key)
    if row:
        row.value = value
    else:
        s.add(KV(key=key, value=value))
    await s.commit()


@router.api_route("/bot{token}/{method}", methods=["GET", "POST"])
async def bot_api(token: str, method: str, request: Request, s: AsyncSession = Depends(get_session)):
    if not token or ":" not in token:
        return err(401, "Unauthorized")
    p, files = await read_params(request)
    m = method.lower()

    if m == "getme":
        return ok(BOT)
    if m in ("sendmessage", "sendphoto"):
        text = p.get("text") if m == "sendmessage" else p.get("caption", "")
        photo = ""
        if m == "sendphoto":
            if "photo" in files:
                fname, content = files["photo"]
                ext = Path(fname or "photo.png").suffix or ".png"
                photo = f"tg_{uuid.uuid4().hex[:12]}{ext}"
                d = Path(get_settings().data_dir) / "tg"
                d.mkdir(parents=True, exist_ok=True)
                (d / photo).write_bytes(content)
            else:
                photo = str(p.get("photo", ""))
        msg = TgMessage(chat_id=chat_id_of(p.get("chat_id")), text=str(text or ""),
                        parse_mode=str(p.get("parse_mode", "")), photo=photo,
                        reply_markup=as_json(p.get("reply_markup")) or None)
        s.add(msg)
        await s.commit()
        return ok(message_out(msg))
    if m in ("editmessagetext", "editmessagecaption", "editmessagereplymarkup"):
        msg = await s.get(TgMessage, int(p.get("message_id", 0) or 0))
        if not msg:
            return err(400, "Bad Request: message to edit not found")
        if m == "editmessagetext":
            msg.text = str(p.get("text", msg.text))
            msg.parse_mode = str(p.get("parse_mode", msg.parse_mode))
        elif m == "editmessagecaption":
            msg.text = str(p.get("caption", msg.text))
        if "reply_markup" in p:
            msg.reply_markup = as_json(p["reply_markup"]) or None
        elif m != "editmessagereplymarkup":
            msg.reply_markup = None  # как в Telegram: без reply_markup кнопки пропадают
        msg.edited_at = datetime.now(timezone.utc)
        await s.commit()
        return ok(message_out(msg))
    if m == "answercallbackquery":
        mid = CALLBACKS.pop(str(p.get("callback_query_id", "")), None)
        if mid and p.get("text"):
            msg = await s.get(TgMessage, mid)
            if msg:
                msg.toast = str(p["text"])
                await s.commit()
        return ok(True)
    if m == "setwebhook":
        await kv_set(s, "tg_webhook", str(p.get("url", "")))
        await kv_set(s, "tg_secret", str(p.get("secret_token", "")))
        return ok(True)
    if m == "deletewebhook":
        await kv_set(s, "tg_webhook", "")
        return ok(True)
    if m == "getwebhookinfo":
        return ok({"url": await kv_get(s, "tg_webhook"), "has_custom_certificate": False, "pending_update_count": 0})
    if m in ("getupdates",):
        return ok([])
    if m in ("sendchataction", "deletemessage", "pinchatmessage"):
        return ok(True)
    if m == "getchat":
        cid = chat_id_of(p.get("chat_id"))
        chat = CHATS.get(cid, {"title": str(cid), "kind": "private"})
        return ok({"id": cid, "type": "supergroup" if chat["kind"] == "group" else "private", "title": chat["title"]})
    return err(400, f"Bad Request: метод {method} в демо-режиме не поддерживается")


async def press_button(s: AsyncSession, message_id: int, data: str, user: dict) -> dict:
    """Нажатие инлайн-кнопки в демо-чате: шлём callback_query на вебхук, который поставил n8n."""
    import httpx

    url = await kv_get(s, "tg_webhook")
    msg = await s.get(TgMessage, message_id)
    if not url:
        return {"ok": False, "error": "Вебхук бота не задан: включите схему «5. Кнопки менеджера» в n8n"}
    if not msg:
        return {"ok": False, "error": "Сообщение не найдено"}
    # n8n регистрирует публичный адрес (WEBHOOK_URL), а API в Docker видит n8n по внутреннему имени
    path = url.split("/webhook/", 1)[-1] if "/webhook/" in url else ""
    if path:
        url = f"{get_settings().n8n_internal_url.rstrip('/')}/webhook/{path}"
    cq_id = str(int(time.time() * 1000))
    CALLBACKS[cq_id] = msg.id
    update = {
        "update_id": int(time.time()),
        "callback_query": {
            "id": cq_id,
            "from": {**user, "is_bot": False, "language_code": "ru"},
            "message": message_out(msg),
            "chat_instance": str(msg.chat_id),
            "data": data,
        },
    }
    headers = {}
    secret = await kv_get(s, "tg_secret")
    if secret:
        headers["X-Telegram-Bot-Api-Secret-Token"] = secret
    async with httpx.AsyncClient(timeout=15) as c:
        r = await c.post(url, json=update, headers=headers)
    return {"ok": r.status_code < 300, "status": r.status_code}


async def chat_messages(s: AsyncSession, chat_id: int, limit: int = 60) -> list[TgMessage]:
    q = select(TgMessage).where(TgMessage.chat_id == chat_id).order_by(TgMessage.id.desc()).limit(limit)
    return list(reversed(list((await s.execute(q)).scalars())))
