"""Демо-данные школы «Маяк»: правдоподобные заявки и история за две недели."""

import random
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..catalog import COURSES, MANAGERS
from ..config import get_settings
from ..models import Deal, Event, Order, SheetRow
from .phones import pretty_phone
from .qualify import qualify

FIRST = ["Анна", "Мария", "Екатерина", "Ольга", "Дарья", "Елена", "Полина", "Алина", "Ксения", "Виктория",
         "Дмитрий", "Алексей", "Иван", "Сергей", "Максим", "Артём", "Никита", "Павел", "Роман", "Кирилл"]
LAST_M = ["Иванов", "Смирнов", "Кузнецов", "Попов", "Волков", "Соколов", "Лебедев", "Козлов", "Новиков", "Морозов",
          "Орлов", "Зайцев", "Павлов", "Семёнов", "Голубев"]

MESSAGES = {
    "hot": [
        "Хочу записаться на ближайший поток, можно в рассрочку?",
        "Готов оплатить сегодня, пришлите ссылку на оплату",
        "Когда старт ближайшего потока? Хочу начать как можно скорее",
        "Выставьте счёт от компании, хотим обучить 3 сотрудников",
        "Запишите меня, пожалуйста. Есть ли налоговый вычет?",
        "Хочу купить курс, интересует оплата частями",
    ],
    "warm": [
        "Сколько стоит курс и какая программа?",
        "Помогаете с трудоустройством после обучения?",
        "Подойдёт ли курс, если я с нуля, без опыта?",
        "Хочу пробный урок, чтобы понять формат",
        "Какие проекты будут в портфолио после курса?",
        "",
    ],
    "cold": [
        "Пока просто узнаю, на будущее",
        "Думаю начать через полгода, пока присматриваюсь",
        "Дорого, есть скидки больше?",
        "Пока думаю, пришлите что-нибудь почитать",
    ],
    "spam": [
        "SEO продвижение вашего сайта, увеличим продажи в 3 раза: www.seo-top.example",
        "Заработок от 5000 в день без вложений https://example.com",
    ],
}
SOURCES = [("tilda", 45), ("site", 25), ("quiz", 20), ("vk", 10)]
UTM = {
    "tilda": [("yandex", "cpc", "python_poisk"), ("yandex", "cpc", "analyst_poisk"), ("vk", "cpc", "ux_lookalike")],
    "site": [("", "", ""), ("email", "email", "dec_digest"), ("yandex", "retargeting", "brosili_kurs")],
    "quiz": [("vk", "cpc", "quiz_profession"), ("telegram", "cpc", "tg_ads_quiz")],
    "vk": [("vk", "social", "lead_form")],
}
FORMS = {"tilda": "Заявка на курс (Tilda)", "site": "Форма на сайте", "quiz": "Квиз «Какая профессия вам подходит»",
         "vk": "Лид-форма ВКонтакте"}


def _weighted(rnd: random.Random, pairs):
    total = sum(w for _, w in pairs)
    x = rnd.uniform(0, total)
    for v, w in pairs:
        x -= w
        if x <= 0:
            return v
    return pairs[-1][0]


def random_lead(rnd: random.Random | None = None, kind: str | None = None, n: int | None = None) -> dict:
    """Заявка в «сыром» виде, как её присылает форма."""
    rnd = rnd or random.Random()
    kind = kind or _weighted(rnd, [("hot", 28), ("warm", 45), ("cold", 22), ("spam", 5)])
    first = rnd.choice(FIRST)
    female = first[-1] in "аяи" and first not in ("Никита",)
    last = rnd.choice(LAST_M) + ("а" if female else "")
    n = n if n is not None else rnd.randint(0, 9_999_999)
    phone = f"+79{(n * 7919 + 1_000_003) % 1_000_000_000:09d}"
    course = rnd.choice(COURSES)
    source = _weighted(rnd, SOURCES)
    utm = rnd.choice(UTM[source])
    tg = f"@{first.lower()}_{n % 1000}" if rnd.random() < 0.35 else ""
    translit = {"а": "a", "е": "e", "и": "i", "о": "o", "у": "u", "я": "ya", "ю": "yu", "ё": "e", "ы": "y", "э": "e",
                "р": "r", "т": "t", "н": "n", "с": "s", "к": "k", "л": "l", "м": "m", "в": "v", "д": "d", "п": "p",
                "г": "g", "з": "z", "б": "b", "ш": "sh", "ч": "ch", "ж": "zh", "х": "h", "ф": "f", "й": "y", "ц": "c",
                "щ": "sch", "ь": "", "ъ": ""}
    email_name = "".join(translit.get(ch, ch) for ch in first.lower())
    return {
        "name": f"{first} {last}" if rnd.random() < 0.6 else first,
        "phone": pretty_phone(phone) if rnd.random() < 0.8 else "",
        "email": f"{email_name}.{n % 10000}@example.ru" if rnd.random() < 0.7 else "",
        "telegram": tg,
        "course": course["title"],
        "message": rnd.choice(MESSAGES[kind]),
        "source": source,
        "form": FORMS[source],
        "utm_source": utm[0],
        "utm_medium": utm[1],
        "utm_campaign": utm[2],
    }


async def seed_history(s: AsyncSession, days: int = 14, seed: int = 42) -> int:
    """Заполнить пустую базу историей: заявки, этапы, оплаты, строки таблицы. Возвращает число сделок."""
    if (await s.execute(select(func.count(Deal.id)))).scalar_one():
        return 0
    rnd = random.Random(seed)
    tz = get_settings().tz
    today = datetime.now(tz).replace(hour=0, minute=0, second=0, microsecond=0)
    nowt = datetime.now(timezone.utc)
    count = 0
    for back in range(days, -1, -1):
        day = today - timedelta(days=back)
        per_day = rnd.randint(7, 13) + (3 if day.weekday() in (0, 1) else 0) - (3 if day.weekday() == 6 else 0)
        for _ in range(per_day):
            created = day + timedelta(minutes=rnd.randint(8 * 60, 23 * 60))
            if created.astimezone(timezone.utc) > nowt - timedelta(minutes=40):
                continue
            count += 1
            raw = random_lead(rnd, n=count * 131 + 17)
            q = qualify(raw)
            course = next(c for c in COURSES if c["title"] == raw["course"])
            d = Deal(
                created_at=created, name=raw["name"],
                phone=("+7" + "".join(ch for ch in raw["phone"] if ch.isdigit())[1:]) if raw["phone"] else "",
                email=raw["email"], telegram=raw["telegram"], course=raw["course"], message=raw["message"],
                source=raw["source"], form=raw["form"], utm_source=raw["utm_source"], utm_medium=raw["utm_medium"],
                utm_campaign=raw["utm_campaign"], temperature=q["temperature"], score=q["score"],
                summary=q["summary"], next_step=q["next_step"], reasons=q["reasons"],
                ai_model="демо-модель на правилах", amount=course["price"],
                stage="lost" if q["temperature"] == "spam" else "new",
            )
            s.add(d)
            await s.flush()
            s.add(Event(deal_id=d.id, at=created, kind="created", text=f"Заявка: {raw['form']}"))
            s.add(Event(deal_id=d.id, at=created + timedelta(seconds=3), kind="ai",
                        text=f"AI: {q['summary']} Следующий шаг: {q['next_step']}"))
            s.add(SheetRow(sheet="Заявки", created_at=created, values=sheet_row(d)))
            if q["temperature"] == "spam":
                continue
            age_h = (nowt - created.astimezone(timezone.utc)).total_seconds() / 3600
            if q["temperature"] == "cold" and rnd.random() < 0.6:
                continue
            m = rnd.choice(MANAGERS)
            react = rnd.randint(2, 9) if q["temperature"] == "hot" else rnd.randint(6, 35)
            if age_h * 60 < react:
                continue
            d.taken_at = created + timedelta(minutes=react)
            d.manager = f"{m['first_name']} {m['last_name']}"
            d.stage = "call"
            s.add(Event(deal_id=d.id, at=d.taken_at, kind="stage", author=m["first_name"],
                        text="Взял(а) в работу из Telegram"))
            p_paid = {"hot": 0.55, "warm": 0.2, "cold": 0.04}[q["temperature"]]
            if age_h > 6 and rnd.random() < p_paid + 0.15:
                ordered = d.taken_at + timedelta(minutes=rnd.randint(20, 300))
                o = Order(external_id=f"wc-{5000 + count}", deal_id=d.id, name=d.name, email=d.email, phone=d.phone,
                          course=d.course, amount=d.amount, created_at=ordered, status="pending")
                s.add(o)
                await s.flush()
                o.number = f"M-{1000 + o.id}"
                d.stage = "invoice"
                s.add(Event(deal_id=d.id, at=ordered, kind="order",
                            text=f"Заказ {o.number}: {o.course}, {o.amount:,} ₽".replace(",", " ")))
                if rnd.random() < p_paid / (p_paid + 0.15):
                    o.status, o.paid_at = "paid", ordered + timedelta(minutes=rnd.randint(3, 180))
                    if o.paid_at.astimezone(timezone.utc) < nowt:
                        d.stage = "paid"
                        s.add(Event(deal_id=d.id, at=o.paid_at, kind="payment", author="Касса",
                                    text=f"Оплата {o.amount:,} ₽ по заказу {o.number}".replace(",", " ")))
                    else:
                        o.status, o.paid_at = "pending", None
                else:
                    o.reminded_at = ordered + timedelta(hours=1)
                    s.add(Event(deal_id=d.id, at=o.reminded_at, kind="email",
                                text=f"Напоминание об оплате заказа {o.number} отправлено"))
            elif age_h > 30 and rnd.random() < 0.25:
                d.stage = "lost"
                s.add(Event(deal_id=d.id, at=d.taken_at + timedelta(hours=rnd.randint(2, 26)), kind="stage",
                            author=m["first_name"], text="Отказ: выбрал другую школу"))
    await s.commit()
    return count


TEMP_RU = {"hot": "🔥 горячая", "warm": "тёплая", "cold": "холодная", "spam": "спам"}


def sheet_row(d: Deal) -> dict:
    """Строка в таблице «Заявки» (те же колонки пишет n8n)."""
    tz = get_settings().tz
    return {
        "Дата": d.created_at.astimezone(tz).strftime("%d.%m.%Y %H:%M"),
        "Сделка": d.id,
        "Имя": d.name,
        "Телефон": pretty_phone(d.phone),
        "E-mail": d.email,
        "Курс": d.course,
        "Источник": d.source,
        "UTM": "/".join(x for x in (d.utm_source, d.utm_medium, d.utm_campaign) if x),
        "Оценка": TEMP_RU.get(d.temperature, d.temperature),
        "Балл": d.score,
        "Резюме AI": d.summary,
    }
