"""Демо-школа «Маяк»: курсы, менеджеры, чаты Telegram. Вымышленная компания."""

COURSES = [
    {"slug": "python", "title": "Python-разработчик", "price": 89_900, "months": 9, "start": "15 января"},
    {"slug": "analyst", "title": "Аналитик данных", "price": 79_900, "months": 7, "start": "22 января"},
    {"slug": "ux", "title": "UX/UI-дизайнер", "price": 69_900, "months": 6, "start": "29 января"},
    {"slug": "marketing", "title": "Интернет-маркетолог", "price": 49_900, "months": 4, "start": "15 января"},
    {"slug": "english", "title": "Английский для IT", "price": 24_900, "months": 3, "start": "каждый понедельник"},
]
COURSE_BY_SLUG = {c["slug"]: c for c in COURSES}
COURSE_BY_TITLE = {c["title"].lower(): c for c in COURSES}


def find_course(value: str | None) -> dict | None:
    """Курс по слагу, названию или его части: «python», «Python-разработчик», «аналитик»."""
    if not value:
        return None
    v = value.strip().lower()
    if v in COURSE_BY_SLUG:
        return COURSE_BY_SLUG[v]
    if v in COURSE_BY_TITLE:
        return COURSE_BY_TITLE[v]
    for c in COURSES:
        t = c["title"].lower()
        if v in t or t.split("-")[0].split()[0] in v:
            return c
    return None


MANAGERS = [
    {"id": 7001, "first_name": "Анна", "last_name": "Смирнова", "username": "anna_mayak"},
    {"id": 7002, "first_name": "Игорь", "last_name": "Белов", "username": "igor_mayak"},
]

# чаты демо-Telegram (в настоящем Telegram это id группы или пользователя)
CHATS = {
    -1001000000001: {"title": "Продажи «Маяк»", "kind": "group", "about": "заявки и кнопки менеджеров"},
    -1001000000002: {"title": "Руководитель", "kind": "private", "about": "ежедневный отчёт"},
    -1001000000003: {"title": "Тех. алерты", "kind": "group", "about": "мониторинг и ошибки n8n"},
}
SALES_CHAT, OWNER_CHAT, ALERTS_CHAT = list(CHATS)
