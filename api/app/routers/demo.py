"""Демо-окружение: лендинг школы (источник заявок), страница оплаты, «платформа уроков»
для мониторинга и пульт, который запускает схемы n8n по кнопке."""

import random
import time
from datetime import datetime, timezone

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from ..catalog import COURSES, MANAGERS, find_course
from ..config import get_settings
from ..db import get_session
from ..deps import is_logged_in
from ..models import Order
from ..services.demo_data import random_lead
from .crm import pay_order
from .telegram_mock import kv_get, kv_set, press_button
from .web import templates

router = APIRouter(tags=["Демо"])


class LeadForm(BaseModel):
    name: str = ""
    phone: str = ""
    email: str = ""
    telegram: str = ""
    course: str = ""
    comment: str = ""
    utm_source: str = ""
    utm_medium: str = ""
    utm_campaign: str = ""


def tilda_payload(f: LeadForm | dict, formid: str = "form612000001") -> dict:
    """Поля в том виде, в каком их шлёт вебхук Tilda (application/x-www-form-urlencoded)."""
    d = f if isinstance(f, dict) else f.model_dump()
    return {
        "Name": d.get("name", ""),
        "Phone": d.get("phone", ""),
        "Email": d.get("email", ""),
        "Telegram": d.get("telegram", ""),
        "Course": d.get("course", ""),
        "Comment": d.get("comment") or d.get("message", ""),
        "utm_source": d.get("utm_source", ""),
        "utm_medium": d.get("utm_medium", ""),
        "utm_campaign": d.get("utm_campaign", ""),
        "formid": formid,
        "formname": "Заявка на курс",
        "tranid": f"{random.randint(1000000, 9999999)}:{random.randint(1000000, 9999999)}",
    }


async def send_to_n8n(path: str, *, data: dict | None = None, json: dict | None = None,
                      method: str = "POST") -> tuple[int, dict, int]:
    url = f"{get_settings().n8n_internal_url.rstrip('/')}/webhook/{path}"
    t0 = time.perf_counter()
    try:
        async with httpx.AsyncClient(timeout=30) as c:
            r = await c.request(method, url, data=data, json=json)
        ms = round((time.perf_counter() - t0) * 1000)
        try:
            body = r.json()
        except ValueError:
            body = {"text": r.text[:300]}
        return r.status_code, body if isinstance(body, dict) else {"data": body}, ms
    except httpx.HTTPError as e:
        return 502, {"error": f"n8n недоступен: {e.__class__.__name__}"}, 0


# ---------- публичные страницы ----------


@router.get("/demo/landing", response_class=HTMLResponse)
async def landing(request: Request):
    return templates.TemplateResponse(request, "landing.html", {"courses": COURSES})


@router.post("/demo/submit")
async def submit(form: LeadForm):
    """Форма лендинга → вебхук n8n в формате Tilda. Так же работает и настоящая Tilda."""
    code, body, ms = await send_to_n8n("lead", data=tilda_payload(form))
    return JSONResponse({"ok": code < 300, "status": code, "ms": ms, **body}, status_code=200 if code < 500 else 502)


class BuyForm(BaseModel):
    name: str
    email: str = ""
    phone: str = ""
    course: str


def woo_order(f: BuyForm | dict, order_id: int | None = None) -> dict:
    """Заказ в формате вебхука WooCommerce «Order created»."""
    d = f if isinstance(f, dict) else f.model_dump()
    course = find_course(d["course"]) or COURSES[0]
    oid = order_id or random.randint(5000, 99999)
    first, _, last = d.get("name", "").partition(" ")
    return {
        "id": oid,
        "number": str(oid),
        "status": "pending",
        "currency": "RUB",
        "total": f"{course['price']}.00",
        "date_created": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S"),
        "billing": {"first_name": first, "last_name": last, "email": d.get("email", ""), "phone": d.get("phone", "")},
        "line_items": [{"id": 1, "name": course["title"], "sku": course["slug"], "quantity": 1,
                        "total": f"{course['price']}.00"}],
        "payment_method_title": "Банковская карта",
    }


@router.post("/demo/buy")
async def buy(form: BuyForm):
    code, body, ms = await send_to_n8n("order", json=woo_order(form))
    return JSONResponse({"ok": code < 300, "status": code, "ms": ms, **body})


@router.get("/pay/{order_id}", response_class=HTMLResponse)
async def pay_page(order_id: int, request: Request, s: AsyncSession = Depends(get_session)):
    o = await s.get(Order, order_id)
    if not o:
        raise HTTPException(404, "Заказ не найден")
    return templates.TemplateResponse(request, "pay.html", {"o": o})


@router.post("/pay/{order_id}")
async def pay_do(order_id: int, s: AsyncSession = Depends(get_session)):
    o = await s.get(Order, order_id)
    if not o:
        raise HTTPException(404, "Заказ не найден")
    await pay_order(s, o)
    return RedirectResponse(f"/pay/{order_id}", status_code=303)


@router.get("/demo/lms", response_class=HTMLResponse)
async def lms(request: Request, s: AsyncSession = Depends(get_session)):
    """«Платформа уроков»: её проверяет схема мониторинга. На пульте её можно «уронить»."""
    down = await kv_get(s, "lms_down") == "1"
    return templates.TemplateResponse(request, "lms.html", {"down": down}, status_code=503 if down else 200)


# ---------- пульт (только после входа) ----------


def need_login(request: Request) -> None:
    if not is_logged_in(request):
        raise HTTPException(401, "Нужно войти")


@router.post("/demo/panel/lead")
async def panel_lead(request: Request, kind: str | None = None):
    need_login(request)
    raw = random_lead(kind=kind)
    raw["comment"] = raw.pop("message")
    code, body, ms = await send_to_n8n("lead", data=tilda_payload(raw))
    return {"ok": code < 300, "status": code, "ms": ms, "lead": raw, **body}


@router.post("/demo/panel/order")
async def panel_order(request: Request):
    need_login(request)
    raw = random_lead(kind="hot")
    code, body, ms = await send_to_n8n("order", json=woo_order(
        {"name": raw["name"], "email": raw["email"] or "student@example.ru", "phone": raw["phone"],
         "course": raw["course"]}))
    return {"ok": code < 300, "status": code, "ms": ms, **body}


@router.post("/demo/panel/lms")
async def panel_lms(request: Request, s: AsyncSession = Depends(get_session)):
    need_login(request)
    down = await kv_get(s, "lms_down") == "1"
    await kv_set(s, "lms_down", "0" if down else "1")
    return {"down": not down}


@router.post("/demo/panel/run/{what}")
async def panel_run(what: str, request: Request):
    """Запустить схему вне расписания: отчёт или проверку сайтов."""
    need_login(request)
    if what not in ("report-now", "monitor-now"):
        raise HTTPException(404)
    code, body, ms = await send_to_n8n(what, method="POST", json={})
    return {"ok": code < 300, "status": code, "ms": ms, **body}


class Press(BaseModel):
    message_id: int
    data: str
    manager: int = 0


@router.post("/demo/telegram/press")
async def tg_press(p: Press, request: Request, s: AsyncSession = Depends(get_session)):
    need_login(request)
    user = MANAGERS[p.manager % len(MANAGERS)]
    return await press_button(s, p.message_id, p.data, user)
