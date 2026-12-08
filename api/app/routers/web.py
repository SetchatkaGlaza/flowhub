"""Веб-интерфейс мини-CRM: воронка, карточка сделки, заказы, демо-таблица, почта, Telegram, пульт."""

import hmac
from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from ..catalog import CHATS, MANAGERS, SALES_CHAT
from ..config import get_settings
from ..db import get_session
from ..deps import is_logged_in
from ..models import STAGE_TITLES, STAGES, TEMPERATURES, Deal, Email, Event, Order, SheetRow, TgMessage
from ..services.phones import pretty_phone

BASE = Path(__file__).resolve().parent.parent / "web"
templates = Jinja2Templates(directory=str(BASE / "templates"))
router = APIRouter(include_in_schema=False)

MONTHS_SHORT = ["янв", "фев", "мар", "апр", "мая", "июн", "июл", "авг", "сен", "окт", "ноя", "дек"]


def local(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(get_settings().tz)


def fmt_dt(dt: datetime | None) -> str:
    d = local(dt)
    if not d:
        return ""
    today = datetime.now(get_settings().tz).date()
    if d.date() == today:
        return f"сегодня, {d:%H:%M}"
    if d.date() == today - timedelta(days=1):
        return f"вчера, {d:%H:%M}"
    return f"{d.day} {MONTHS_SHORT[d.month - 1]}, {d:%H:%M}"


def ago(dt: datetime | None) -> str:
    d = local(dt)
    if not d:
        return ""
    sec = (datetime.now(timezone.utc) - d).total_seconds()
    if sec < 60:
        return "только что"
    if sec < 3600:
        return f"{int(sec // 60)} мин назад"
    if sec < 86400:
        return f"{int(sec // 3600)} ч назад"
    return fmt_dt(dt)


def money(v: int | None) -> str:
    return f"{(v or 0):,}".replace(",", " ") + " ₽"


def tg_html(text: str) -> str:
    """Telegram HTML → безопасный HTML для показа: оставляем только теги, которые разрешает Telegram."""
    import re
    from markupsafe import escape

    allowed = {"b", "strong", "i", "em", "u", "s", "code", "pre", "a", "blockquote"}
    out = str(escape(text or ""))

    def back(m):
        tag = m.group(2).lower()
        if tag not in allowed:
            return m.group(0)
        if tag == "a" and not m.group(1):
            href = re.search(r'href=&#34;(.*?)&#34;|href=&quot;(.*?)&quot;', m.group(3) or "")
            url = (href.group(1) or href.group(2)) if href else "#"
            return f'<a href="{url}" target="_blank" rel="noopener">'
        return f"<{m.group(1)}{tag}>"

    out = re.sub(r"&lt;(/?)([a-zA-Z]+)((?:\s[^&]*?(?:&#34;|&quot;)[^&]*?(?:&#34;|&quot;))*)\s*&gt;", back, out)
    return out.replace("\n", "<br>")


templates.env.filters.update(fmt_dt=fmt_dt, ago=ago, money=money, phone=pretty_phone, tg_html=tg_html)
templates.env.globals.update(
    STAGES=STAGES, STAGE_TITLES=STAGE_TITLES, TEMPERATURES=TEMPERATURES, CHATS=CHATS,
    SOURCES={"tilda": "Tilda", "site": "сайт", "quiz": "квиз", "vk": "ВКонтакте", "order": "заказ на сайте"},
    settings=get_settings, MANAGERS=MANAGERS,
)


def guard(request: Request):
    if not is_logged_in(request):
        raise HTTPException(status_code=303, headers={"Location": f"/login?next={request.url.path}"})


@router.get("/", response_class=HTMLResponse)
async def root(request: Request):
    return RedirectResponse("/crm" if is_logged_in(request) else "/login", status_code=303)


@router.get("/login", response_class=HTMLResponse)
async def login_page(request: Request, next: str = "/crm"):
    return templates.TemplateResponse(request, "login.html", {"next": next, "error": ""})


@router.post("/login")
async def login(request: Request, login: str = Form(""), password: str = Form(""), next: str = Form("/crm")):
    st = get_settings()
    if hmac.compare_digest(login.encode(), st.admin_login.encode()) and hmac.compare_digest(
        password.encode(), st.admin_password.encode()
    ):
        request.session["user"] = st.admin_login
        return RedirectResponse(next if next.startswith("/") else "/crm", status_code=303)
    return templates.TemplateResponse(request, "login.html", {"next": next, "error": "Неверный логин или пароль"},
                                      status_code=401)


@router.get("/logout")
async def logout(request: Request):
    request.session.clear()
    return RedirectResponse("/login", status_code=303)


@router.get("/crm", response_class=HTMLResponse, dependencies=[Depends(guard)])
async def crm(request: Request, s: AsyncSession = Depends(get_session), q: str = "", temp: str = ""):
    since = datetime.now(timezone.utc) - timedelta(days=14)
    query = select(Deal).where(Deal.created_at >= since).order_by(Deal.created_at.desc())
    if temp:
        query = query.where(Deal.temperature == temp)
    if q:
        like = f"%{q}%"
        query = query.where((Deal.name.ilike(like)) | (Deal.phone.ilike(like)) | (Deal.email.ilike(like)))
    deals = list((await s.execute(query)).scalars())
    columns = {k: [] for k, _ in STAGES}
    for d in deals:
        columns.setdefault(d.stage, []).append(d)
    totals = {k: sum(d.amount for d in v) for k, v in columns.items()}
    tz = get_settings().tz
    today_start = datetime.now(tz).replace(hour=0, minute=0, second=0, microsecond=0)
    stats = {
        "today": sum(1 for d in deals if d.created_at >= today_start and d.temperature != "spam"),
        "hot": sum(1 for d in deals if d.temperature == "hot" and d.stage in ("new", "qualified")),
        "paid_week": sum(d.amount for d in deals if d.stage == "paid"
                         and d.created_at >= datetime.now(timezone.utc) - timedelta(days=7)),
        "total": len(deals),
    }
    return templates.TemplateResponse(request, "crm.html", {
        "columns": columns, "totals": totals, "stats": stats, "q": q, "temp": temp, "nav": "crm"})


@router.get("/crm/deals/{deal_id}", response_class=HTMLResponse, dependencies=[Depends(guard)])
async def deal_page(deal_id: int, request: Request, s: AsyncSession = Depends(get_session)):
    d = await s.get(Deal, deal_id, options=[selectinload(Deal.events)])
    if not d:
        raise HTTPException(404, "Сделка не найдена")
    orders = list((await s.execute(select(Order).where(Order.deal_id == d.id).order_by(Order.id))).scalars())
    return templates.TemplateResponse(request, "deal.html", {"d": d, "orders": orders, "nav": "crm"})


@router.post("/crm/deals/{deal_id}/stage", dependencies=[Depends(guard)])
async def deal_stage(deal_id: int, stage: str = Form(...), s: AsyncSession = Depends(get_session)):
    d = await s.get(Deal, deal_id)
    if not d or stage not in STAGE_TITLES:
        raise HTTPException(404)
    if d.stage != stage:
        s.add(Event(deal_id=d.id, kind="stage", author="CRM",
                    text=f"Этап: {STAGE_TITLES[d.stage]} → {STAGE_TITLES[stage]}"))
        d.stage = stage
        await s.commit()
    return RedirectResponse(f"/crm/deals/{deal_id}", status_code=303)


@router.get("/crm/orders", response_class=HTMLResponse, dependencies=[Depends(guard)])
async def orders(request: Request, s: AsyncSession = Depends(get_session)):
    rows = list((await s.execute(select(Order).order_by(Order.created_at.desc()).limit(80))).scalars())
    return templates.TemplateResponse(request, "orders.html", {"orders": rows, "nav": "orders"})


@router.get("/crm/sheet", response_class=HTMLResponse, dependencies=[Depends(guard)])
async def sheet(request: Request, s: AsyncSession = Depends(get_session), name: str = "Заявки"):
    rows = list((await s.execute(
        select(SheetRow).where(SheetRow.sheet == name).order_by(SheetRow.id.desc()).limit(200))).scalars())
    rows.reverse()
    cols: list[str] = []
    for r in rows:
        for k in r.values:
            if k not in cols:
                cols.append(k)
    sheets = [x for (x,) in (await s.execute(select(SheetRow.sheet).distinct())).all()] or ["Заявки"]
    return templates.TemplateResponse(request, "sheet.html", {
        "rows": rows, "cols": cols, "name": name, "sheets": sheets, "nav": "sheet"})


@router.get("/crm/mail", response_class=HTMLResponse, dependencies=[Depends(guard)])
async def mail(request: Request, s: AsyncSession = Depends(get_session), id: int | None = None):
    rows = list((await s.execute(select(Email).order_by(Email.id.desc()).limit(50))).scalars())
    cur = next((m for m in rows if m.id == id), rows[0] if rows else None)
    return templates.TemplateResponse(request, "mail.html", {"rows": rows, "cur": cur, "nav": "mail"})


@router.get("/demo/telegram", response_class=HTMLResponse, dependencies=[Depends(guard)])
async def telegram(request: Request, s: AsyncSession = Depends(get_session), chat: int = SALES_CHAT):
    from .telegram_mock import chat_messages

    msgs = await chat_messages(s, chat)
    last = {}
    for cid in CHATS:
        m = (await s.execute(select(TgMessage).where(TgMessage.chat_id == cid).order_by(TgMessage.id.desc())
                             .limit(1))).scalar_one_or_none()
        last[cid] = m
    counts = dict((await s.execute(select(TgMessage.chat_id, func.count()).group_by(TgMessage.chat_id))).all())
    return templates.TemplateResponse(request, "telegram.html", {
        "msgs": msgs, "chat": chat, "last": last, "counts": counts, "nav": "telegram"})


@router.get("/demo/telegram/messages", dependencies=[Depends(guard)])
async def telegram_partial(request: Request, s: AsyncSession = Depends(get_session), chat: int = SALES_CHAT):
    from .telegram_mock import chat_messages

    msgs = await chat_messages(s, chat)
    return templates.TemplateResponse(request, "_tg_messages.html", {"msgs": msgs})


@router.get("/tg-files/{name}")
async def tg_file(name: str):
    p = Path(get_settings().data_dir) / "tg" / Path(name).name
    if not p.exists():
        raise HTTPException(404)
    return FileResponse(p)


@router.get("/crm/panel", response_class=HTMLResponse, dependencies=[Depends(guard)])
async def panel(request: Request, s: AsyncSession = Depends(get_session)):
    from .telegram_mock import kv_get

    import httpx

    n8n_ok = False
    try:
        async with httpx.AsyncClient(timeout=3) as c:
            n8n_ok = (await c.get(f"{get_settings().n8n_internal_url}/healthz")).status_code == 200
    except httpx.HTTPError:
        pass
    return templates.TemplateResponse(request, "panel.html", {
        "nav": "panel", "n8n_ok": n8n_ok, "lms_down": await kv_get(s, "lms_down") == "1",
        "tg_webhook": await kv_get(s, "tg_webhook")})
