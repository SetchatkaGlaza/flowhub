import pytest

from app.services.phones import normalize_phone
from app.services.qualify import qualify


def test_hot_lead():
    r = qualify({"name": "Ирина", "phone": "+79112223344", "course": "Аналитик данных",
                 "message": "Когда старт? Хочу оплатить сразу, нужен договор для компании"})
    assert r["temperature"] == "hot"
    assert r["score"] >= 70
    assert "обучение для компании" in r["reasons"]
    assert "Ирина" in r["summary"]


def test_warm_lead():
    r = qualify({"name": "Мария", "phone": "+79215550000", "course": "UX/UI-дизайнер",
                 "message": "Сколько стоит и есть ли трудоустройство?"})
    assert r["temperature"] == "warm"
    assert 45 <= r["score"] < 70


def test_cold_lead_without_phone():
    r = qualify({"name": "Пётр", "email": "p@mail.ru", "message": "просто посмотреть, может летом"})
    assert r["temperature"] == "cold"


def test_spam():
    r = qualify({"name": "SEO продвижение", "phone": "+79990001122",
                 "message": "Продвижение сайтов в топ, пишите https://spam.ru"})
    assert r["temperature"] == "spam"
    assert r["score"] == 0


def test_masked_contacts_count_as_present():
    """В нейросеть уходит только факт наличия телефона — оценка не должна от этого падать."""
    full = qualify({"name": "Олег", "phone": "+79211234567", "course": "Python-разработчик",
                    "message": "хочу записаться"})
    masked = qualify({"name": "Олег", "has_phone": True, "course": "Python-разработчик",
                      "message": "хочу записаться"})
    assert masked["score"] == full["score"]


@pytest.mark.parametrize("raw,expected", [
    ("8 (921) 555-12-34", "+79215551234"),
    ("+7 921 555 12 34", "+79215551234"),
    ("9215551234", "+79215551234"),
    ("79215551234", "+79215551234"),
    ("", ""),
    ("12", ""),
])
def test_normalize_phone(raw, expected):
    assert normalize_phone(raw) == expected
