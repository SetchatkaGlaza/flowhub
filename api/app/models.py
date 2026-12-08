from datetime import datetime, timezone

from sqlalchemy import JSON, BigInteger, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base


def now() -> datetime:
    return datetime.now(timezone.utc)


STAGES = [
    ("new", "Новая"),
    ("qualified", "Квалифицирована"),
    ("call", "В работе"),
    ("invoice", "Ждёт оплату"),
    ("paid", "Оплачено"),
    ("lost", "Отказ"),
]
STAGE_TITLES = dict(STAGES)
TEMPERATURES = {"hot": "Горячая", "warm": "Тёплая", "cold": "Холодная", "spam": "Спам"}


class Deal(Base):
    __tablename__ = "deals"

    id: Mapped[int] = mapped_column(primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, onupdate=now)

    name: Mapped[str] = mapped_column(String(200), default="")
    phone: Mapped[str] = mapped_column(String(32), default="", index=True)
    email: Mapped[str] = mapped_column(String(200), default="", index=True)
    telegram: Mapped[str] = mapped_column(String(100), default="")
    course: Mapped[str] = mapped_column(String(100), default="")
    message: Mapped[str] = mapped_column(Text, default="")

    source: Mapped[str] = mapped_column(String(50), default="site")  # tilda / site / quiz / vk / order
    form: Mapped[str] = mapped_column(String(100), default="")
    utm_source: Mapped[str] = mapped_column(String(100), default="")
    utm_medium: Mapped[str] = mapped_column(String(100), default="")
    utm_campaign: Mapped[str] = mapped_column(String(200), default="")

    # результат AI-квалификации
    temperature: Mapped[str] = mapped_column(String(10), default="warm")
    score: Mapped[int] = mapped_column(Integer, default=0)
    summary: Mapped[str] = mapped_column(Text, default="")
    next_step: Mapped[str] = mapped_column(Text, default="")
    reasons: Mapped[list] = mapped_column(JSON, default=list)
    ai_model: Mapped[str] = mapped_column(String(100), default="")

    stage: Mapped[str] = mapped_column(String(20), default="new", index=True)
    amount: Mapped[int] = mapped_column(Integer, default=0)
    manager: Mapped[str] = mapped_column(String(100), default="")
    taken_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    repeat_count: Mapped[int] = mapped_column(Integer, default=0)
    n8n_execution: Mapped[str] = mapped_column(String(50), default="")

    events: Mapped[list["Event"]] = relationship(
        back_populates="deal", order_by="Event.at", cascade="all, delete-orphan"
    )


class Event(Base):
    """Лента сделки: создана, повторная заявка, смена этапа, письмо, сообщение в Telegram…"""

    __tablename__ = "events"

    id: Mapped[int] = mapped_column(primary_key=True)
    deal_id: Mapped[int] = mapped_column(ForeignKey("deals.id", ondelete="CASCADE"), index=True)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    kind: Mapped[str] = mapped_column(String(20), default="note")
    text: Mapped[str] = mapped_column(Text, default="")
    author: Mapped[str] = mapped_column(String(100), default="n8n")

    deal: Mapped[Deal] = relationship(back_populates="events")


class Order(Base):
    """Заказ курса. В демо CRM играет роль магазина (WooCommerce / GetCourse)."""

    __tablename__ = "orders"

    id: Mapped[int] = mapped_column(primary_key=True)
    external_id: Mapped[str] = mapped_column(String(50), default="", index=True)
    number: Mapped[str] = mapped_column(String(50), default="")
    deal_id: Mapped[int | None] = mapped_column(ForeignKey("deals.id", ondelete="SET NULL"), nullable=True)
    name: Mapped[str] = mapped_column(String(200), default="")
    email: Mapped[str] = mapped_column(String(200), default="")
    phone: Mapped[str] = mapped_column(String(32), default="")
    course: Mapped[str] = mapped_column(String(100), default="")
    amount: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[str] = mapped_column(String(20), default="pending")  # pending / paid / cancelled
    pay_url: Mapped[str] = mapped_column(String(300), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, index=True)
    paid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    reminded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class TgMessage(Base):
    """Сообщения демо-двойника Telegram Bot API."""

    __tablename__ = "tg_messages"

    id: Mapped[int] = mapped_column(primary_key=True)
    chat_id: Mapped[int] = mapped_column(BigInteger, index=True)
    text: Mapped[str] = mapped_column(Text, default="")
    parse_mode: Mapped[str] = mapped_column(String(20), default="")
    photo: Mapped[str] = mapped_column(String(200), default="")
    reply_markup: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    toast: Mapped[str] = mapped_column(String(200), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    edited_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class SheetRow(Base):
    """Демо-таблица вместо Google Sheets."""

    __tablename__ = "sheet_rows"

    id: Mapped[int] = mapped_column(primary_key=True)
    sheet: Mapped[str] = mapped_column(String(100), default="Заявки", index=True)
    values: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class Email(Base):
    """Письма, пойманные демо-SMTP."""

    __tablename__ = "emails"

    id: Mapped[int] = mapped_column(primary_key=True)
    mail_from: Mapped[str] = mapped_column(String(200), default="")
    mail_to: Mapped[str] = mapped_column(String(500), default="")
    subject: Mapped[str] = mapped_column(String(500), default="")
    text: Mapped[str] = mapped_column(Text, default="")
    html: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class KV(Base):
    """Мелкие настройки: вебхук Telegram-бота, «упал ли» демо-сайт и т. п."""

    __tablename__ = "kv"

    key: Mapped[str] = mapped_column(String(100), primary_key=True)
    value: Mapped[str] = mapped_column(Text, default="")
