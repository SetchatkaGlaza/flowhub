"""Квалификация заявки по правилам.

Работает как демо-«нейросеть»: двойник OpenAI API (`/v1/chat/completions`) отвечает
результатом этой функции, поэтому схема в n8n одна и та же — с настоящей моделью и без неё.
Те же правила можно использовать как запасной вариант, если нейросеть недоступна.
"""

import re

from ..catalog import find_course

SPAM = re.compile(
    r"(https?://|www\.|seo[- ]?продвиж|раскрутк|криптовалют|казино|ставки на спорт|заработок от|"
    r"инвестиц\w* под|рассылк\w* по базе|увеличим продажи)",
    re.I,
)

HOT = [
    (r"оплат|купить|куплю|выставьте сч[её]т|сч[её]т на оплату", "спрашивает, как оплатить", 22),
    (r"записат|запишите|хочу на поток|забронир", "хочет записаться", 18),
    (r"когда (ближайш|старт|начал)|ближайш\w* поток|старт потока", "спрашивает про ближайший старт", 12),
    (r"рассрочк|частями|долями|кредит", "интересуется рассрочкой", 10),
    (r"сегодня|на этой неделе|срочно|как можно скорее", "хочет начать быстро", 10),
    (r"от компании|для компании|договор|юрлиц|юр\. ?лиц|сотрудник|для команды|корпоратив", "обучение для компании", 20),
    (r"налогов\w* вычет", "спрашивает про налоговый вычет", 6),
]
WARM = [
    (r"сколько стоит|цена|стоимост|прайс", "спрашивает цену", 6),
    (r"программ|чему науч|какие модули|проект\w* в портфолио", "интересуется программой", 6),
    (r"трудоустр|работ\w* после|стажировк", "важно трудоустройство", 6),
    (r"пробн|бесплатн\w* урок|демо-урок", "хочет пробный урок", 4),
    (r"подойд[её]т ли|с нуля|без опыта|получится ли", "сомневается, подойдёт ли", 2),
]
COLD = [
    (r"просто узна|на будущее|пока думаю|пока присматрива", "пока просто узнаёт", -18),
    (r"через (полгода|год|пару месяцев)|осенью|летом|не сейчас", "планирует нескоро", -15),
    (r"дорого|нет денег|скидк\w* больше", "считает дорогим", -10),
    (r"бесплатно\b|только бесплатн", "ищет бесплатное", -12),
]


def _digits(phone: str) -> str:
    return re.sub(r"\D", "", phone or "")


def qualify(lead: dict) -> dict:
    """lead: name, phone, email, telegram, course, message, source, utm_medium…

    Возвращает temperature (hot/warm/cold/spam), score 0–100, summary, next_step, reasons.
    """
    name = (lead.get("name") or "").strip() or "Клиент"
    msg = (lead.get("message") or "").strip()
    text = f"{msg} {lead.get('comment') or ''}".lower()
    course = find_course(lead.get("course"))

    if SPAM.search(text) or (name and SPAM.search(name)):
        return {
            "temperature": "spam",
            "score": 0,
            "summary": "Похоже на рекламу или спам: в тексте ссылки или предложение услуг.",
            "next_step": "Не обрабатывать, сделку закрыть как спам.",
            "reasons": ["ссылки или реклама в тексте"],
        }

    score = 30
    reasons: list[str] = []
    # has_phone/has_email — когда контакты не передают в нейросеть (персональные данные)
    phone_ok = len(_digits(str(lead.get("phone") or ""))) >= 10 or lead.get("has_phone") is True
    if phone_ok:
        score += 15
        reasons.append("есть телефон")
    if lead.get("email") or lead.get("has_email") is True:
        score += 4
    if lead.get("telegram"):
        score += 4
        reasons.append("оставил Telegram")
    if course:
        score += 8
        reasons.append(f"выбран курс «{course['title']}»")

    signals: list[str] = []
    for table in (HOT, WARM, COLD):
        for pattern, label, weight in table:
            if re.search(pattern, text):
                score += weight
                signals.append(label)
                reasons.append(label)

    medium = (lead.get("utm_medium") or "").lower()
    if medium in ("retargeting", "email", "remarketing"):
        score += 8
        reasons.append("вернулся после рассылки или ретаргетинга")
    if lead.get("source") == "quiz":
        score += 5
        reasons.append("прошёл квиз до конца")
    if not phone_ok and not lead.get("telegram"):
        score -= 15
        reasons.append("нет телефона и Telegram — связаться можно только письмом")

    score = max(0, min(100, score))
    temperature = "hot" if score >= 70 else "warm" if score >= 45 else "cold"

    what = f"на курс «{course['title']}»" if course else "на обучение, курс не выбран"
    summary = f"{name} хочет {what}"
    if signals:
        summary += ": " + ", ".join(dict.fromkeys(signals))
    summary += "."

    start = f" в поток {course['start']}" if course else ""
    if temperature == "hot":
        next_step = f"Позвонить в течение 15 минут и забронировать место{start}."
        if "интересуется рассрочкой" in signals:
            next_step += " Сразу предложить рассрочку на 12 месяцев."
        if "обучение для компании" in signals:
            next_step = "Позвонить сегодня, уточнить число сотрудников и отправить договор для юрлица."
    elif temperature == "warm":
        next_step = "Отправить программу курса и пригласить на бесплатный урок, перезвонить завтра."
    else:
        next_step = "Добавить в рассылку с полезными материалами, напомнить о себе через 2 недели."

    return {
        "temperature": temperature,
        "score": score,
        "summary": summary,
        "next_step": next_step,
        "reasons": list(dict.fromkeys(reasons)),
    }
