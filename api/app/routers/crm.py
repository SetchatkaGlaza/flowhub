"""REST API мини-CRM. Его вызывают узлы HTTP Request в n8n (заголовок X-Api-Key)."""

from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from ..catalog import find_course
from ..db import get_session
from ..deps import require_api_key
from ..models import STAGE_TITLES, Deal, Event, Order, now
from ..services.phones import normalize_phone

router = APIRouter(prefix="/api", tags=["CRM"], dependencies=[Depends(require_api_key)])

DUPLICATE_WINDOW = timedelta(days=30)


class DealIn(BaseModel):
    name: str = ""
    phone: str = ""
    email: str = ""
    telegram: str = ""
    course: str = ""
    message: str = ""
    source: str = "site"
    form: str = ""
    utm_source: str = ""
    utm_medium: str = ""
    utm_campaign: str = ""
    temperature: str = "warm"
    score: int = 0
    summary: str = ""
    next_step: str = ""
    reasons: list[str] = Field(default_factory=list)
    ai_model: str = ""
    n8n_execution: str = ""


class DealPatch(BaseModel):
    stage: str | None = None
    manager: str | None = None
    amount: int | None = None
    note: str | None = None
    author: str = "n8n"


class EventIn(BaseModel):
    kind: str = "note"
    text: str
    author: str = "n8n"


def deal_out(d: Deal) -> dict:
    return {
        "id": d.id,
        "created_at": d.created_at.isoformat(),
        "name": d.name,
        "phone": d.phone,
        "email": d.email,
        "telegram": d.telegram,
        "course": d.course,
        "message": d.message,
        "source": d.source,
        "utm_source": d.utm_source,
        "utm_medium": d.utm_medium,
        "utm_campaign": d.utm_campaign,
        "temperature": d.temperature,
        "score": d.score,
        "summary": d.summary,
        "next_step": d.next_step,
        "reasons": d.reasons or [],
        "stage": d.stage,
        "stage_title": STAGE_TITLES.get(d.stage, d.stage),
        "amount": d.amount,
        "manager": d.manager,
        "repeat_count": d.repeat_count,
        "taken_at": d.taken_at.isoformat() if d.taken_at else None,
        "form": d.form,
        "ai_model": d.ai_model,
        "n8n_execution": d.n8n_execution,
    }


async def find_duplicate(s: AsyncSession, phone: str, email: str) -> Deal | None:
    conds = []
    if phone:
        conds.append(Deal.phone == phone)
    if email:
        conds.append(Deal.email == email.lower())
    if not conds:
        return None
    since = now() - DUPLICATE_WINDOW
    q = select(Deal).where(or_(*conds), Deal.created_at >= since).order_by(Deal.created_at.desc()).limit(1)
    return (await s.execute(q)).scalar_one_or_none()


@router.get("/deals/find")
async def find_deal(phone: str = "", email: str = "", s: AsyncSession = Depends(get_session)):
    """Есть ли открытая сделка с этим телефоном или e-mail за 30 дней. n8n проверяет дубли."""
    d = await find_duplicate(s, normalize_phone(phone), email.strip().lower())
    return {"found": d is not None, "deal": deal_out(d) if d else None}


@router.post("/deals", status_code=201)
async def create_deal(data: DealIn, s: AsyncSession = Depends(get_session)):
    phone = normalize_phone(data.phone)
    email = data.email.strip().lower()
    dup = await find_duplicate(s, phone, email)
    if dup:
        dup.repeat_count += 1
        text = "Повторная заявка"
        if data.message:
            text += f": «{data.message}»"
        s.add(Event(deal_id=dup.id, kind="repeat", text=text))
        await s.commit()
        return {"id": dup.id, "duplicate": True, "deal": deal_out(dup)}

    course = find_course(data.course)
    d = Deal(
        **data.model_dump(exclude={"phone", "email", "course"}),
        phone=phone,
        email=email,
        course=course["title"] if course else data.course,
        amount=course["price"] if course else 0,
        stage="lost" if data.temperature == "spam" else ("qualified" if data.temperature == "hot" else "new"),
    )
    s.add(d)
    await s.flush()
    s.add(Event(deal_id=d.id, kind="created", text=f"Заявка с {source_title(data.source)}"))
    if data.summary:
        s.add(Event(deal_id=d.id, kind="ai", text=f"AI: {data.summary} Следующий шаг: {data.next_step}"))
    await s.commit()
    return {"id": d.id, "duplicate": False, "deal": deal_out(d)}


@router.get("/deals/{deal_id}")
async def get_deal(deal_id: int, s: AsyncSession = Depends(get_session)):
    d = await s.get(Deal, deal_id)
    if not d:
        raise HTTPException(404, "Сделка не найдена")
    return deal_out(d)


@router.patch("/deals/{deal_id}")
async def patch_deal(deal_id: int, data: DealPatch, s: AsyncSession = Depends(get_session)):
    d = await s.get(Deal, deal_id, options=[selectinload(Deal.events)])
    if not d:
        raise HTTPException(404, "Сделка не найдена")
    if data.stage and data.stage != d.stage:
        if data.stage not in STAGE_TITLES:
            raise HTTPException(422, f"Нет такого этапа: {data.stage}")
        s.add(Event(deal_id=d.id, kind="stage", author=data.author,
                    text=f"Этап: {STAGE_TITLES[d.stage]} → {STAGE_TITLES[data.stage]}"))
        d.stage = data.stage
    if data.manager is not None and data.manager != d.manager:
        d.manager = data.manager
        if d.taken_at is None:
            d.taken_at = now()
        s.add(Event(deal_id=d.id, kind="stage", author=data.author, text=f"Ответственный: {data.manager}"))
    if data.amount is not None:
        d.amount = data.amount
    if data.note:
        s.add(Event(deal_id=d.id, kind="note", author=data.author, text=data.note))
    await s.commit()
    return deal_out(d)


@router.post("/deals/{deal_id}/events", status_code=201)
async def add_event(deal_id: int, data: EventIn, s: AsyncSession = Depends(get_session)):
    if not await s.get(Deal, deal_id):
        raise HTTPException(404, "Сделка не найдена")
    e = Event(deal_id=deal_id, **data.model_dump())
    s.add(e)
    await s.commit()
    return {"id": e.id}


# ---------- заказы (брошенная оплата) ----------


class OrderIn(BaseModel):
    external_id: str = ""
    number: str = ""
    name: str = ""
    email: str = ""
    phone: str = ""
    course: str = ""
    amount: int = 0
    status: str = "pending"


def order_out(o: Order) -> dict:
    return {
        "id": o.id,
        "external_id": o.external_id,
        "number": o.number,
        "deal_id": o.deal_id,
        "name": o.name,
        "email": o.email,
        "phone": o.phone,
        "course": o.course,
        "amount": o.amount,
        "status": o.status,
        "pay_url": o.pay_url,
        "created_at": o.created_at.isoformat(),
        "paid_at": o.paid_at.isoformat() if o.paid_at else None,
        "reminded_at": o.reminded_at.isoformat() if o.reminded_at else None,
    }


@router.post("/orders", status_code=201)
async def create_order(data: OrderIn, s: AsyncSession = Depends(get_session)):
    from ..config import get_settings

    if data.external_id:
        existing = (await s.execute(select(Order).where(Order.external_id == data.external_id))).scalar_one_or_none()
        if existing:  # магазин может прислать вебхук повторно
            return order_out(existing)
    phone, email = normalize_phone(data.phone), data.email.strip().lower()
    course = find_course(data.course)
    deal = await find_duplicate(s, phone, email)
    if not deal:
        deal = Deal(name=data.name, phone=phone, email=email, source="order",
                    course=course["title"] if course else data.course, amount=data.amount,
                    temperature="hot", score=80, summary="Оформил заказ на сайте.",
                    next_step="Дождаться оплаты.", stage="invoice")
        s.add(deal)
        await s.flush()
        s.add(Event(deal_id=deal.id, kind="created", text="Заказ на сайте"))
    else:
        if deal.stage not in ("paid",):
            s.add(Event(deal_id=deal.id, kind="stage",
                        text=f"Этап: {STAGE_TITLES[deal.stage]} → {STAGE_TITLES['invoice']}"))
            deal.stage = "invoice"
    o = Order(**data.model_dump(exclude={"phone", "email", "course"}), phone=phone, email=email,
              course=course["title"] if course else data.course, deal_id=deal.id)
    s.add(o)
    await s.flush()
    o.number = o.number or f"M-{1000 + o.id}"
    o.pay_url = f"{get_settings().public_url}/pay/{o.id}"
    s.add(Event(deal_id=deal.id, kind="order", text=f"Заказ {o.number}: {o.course}, {o.amount:,} ₽".replace(",", " ")))
    await s.commit()
    return order_out(o)


@router.get("/orders/{order_id}")
async def get_order(order_id: int, s: AsyncSession = Depends(get_session)):
    o = await s.get(Order, order_id)
    if not o:
        raise HTTPException(404, "Заказ не найден")
    return order_out(o)


@router.post("/orders/{order_id}/reminded")
async def mark_reminded(order_id: int, s: AsyncSession = Depends(get_session)):
    o = await s.get(Order, order_id)
    if not o:
        raise HTTPException(404, "Заказ не найден")
    o.reminded_at = datetime.now(timezone.utc)
    if o.deal_id:
        s.add(Event(deal_id=o.deal_id, kind="email", text=f"Напоминание об оплате заказа {o.number} отправлено"))
    await s.commit()
    return order_out(o)


async def pay_order(s: AsyncSession, o: Order, author: str = "Касса") -> None:
    if o.status == "paid":
        return
    o.status = "paid"
    o.paid_at = now()
    if o.deal_id:
        d = await s.get(Deal, o.deal_id)
        if d:
            s.add(Event(deal_id=d.id, kind="payment", author=author,
                        text=f"Оплата {o.amount:,} ₽ по заказу {o.number}".replace(",", " ")))
            if d.stage != "paid":
                s.add(Event(deal_id=d.id, kind="stage", author=author,
                            text=f"Этап: {STAGE_TITLES[d.stage]} → {STAGE_TITLES['paid']}"))
            d.stage, d.amount = "paid", o.amount
    await s.commit()


@router.post("/orders/{order_id}/pay")
async def pay(order_id: int, s: AsyncSession = Depends(get_session)):
    o = await s.get(Order, order_id)
    if not o:
        raise HTTPException(404, "Заказ не найден")
    await pay_order(s, o)
    return order_out(o)


SOURCE_TITLES = {"tilda": "Tilda", "site": "сайта", "quiz": "квиза", "vk": "ВКонтакте", "order": "заказа на сайте"}


def source_title(src: str) -> str:
    return SOURCE_TITLES.get(src, src or "сайта")
