"""API, в которое ходит n8n: сделки, дубли, заказы, отчёт, таблица, двойники Telegram и LLM."""

import json

import pytest

pytestmark = pytest.mark.asyncio

LEAD = {
    "name": "Ирина Котова", "phone": "+79112223344", "email": "irina@example.ru", "course": "Аналитик данных",
    "message": "Хочу оплатить", "source": "tilda", "temperature": "hot", "score": 87,
    "summary": "Готова оплатить", "next_step": "Позвонить", "reasons": ["есть телефон"],
    "n8n_execution": "wf1/42",
}


async def test_api_key_required(client):
    r = await client.get("/api/deals/find", params={"phone": "+79112223344"})
    assert r.status_code == 401


async def test_create_hot_deal_goes_to_qualified(client, key):
    r = await client.post("/api/deals", json=LEAD, headers=key)
    assert r.status_code == 201
    body = r.json()
    assert body["duplicate"] is False
    d = body["deal"]
    assert d["stage"] == "qualified"
    assert d["amount"] == 79900  # цена курса из каталога
    assert d["n8n_execution"] == "wf1/42"


async def test_spam_goes_to_lost(client, key):
    r = await client.post("/api/deals", json={**LEAD, "phone": "+79990000000", "email": "", "temperature": "spam"},
                          headers=key)
    assert r.json()["deal"]["stage"] == "lost"


async def test_duplicate_by_phone_merges(client, key):
    first = (await client.post("/api/deals", json=LEAD, headers=key)).json()
    r = await client.post("/api/deals", json={"name": "Ирина", "phone": "8 911 222-33-44", "message": "ещё вопрос"},
                          headers=key)
    body = r.json()
    assert body["duplicate"] is True
    assert body["id"] == first["id"]
    found = (await client.get("/api/deals/find", params={"email": "IRINA@example.ru"}, headers=key)).json()
    assert found["found"] and found["deal"]["id"] == first["id"]


async def test_patch_take_deal(client, key):
    did = (await client.post("/api/deals", json=LEAD, headers=key)).json()["id"]
    r = await client.patch(f"/api/deals/{did}", json={"stage": "call", "manager": "Анна Смирнова", "author": "Анна"},
                           headers=key)
    assert r.status_code == 200
    d = (await client.get(f"/api/deals/{did}", headers=key)).json()
    assert d["stage"] == "call" and d["manager"] == "Анна Смирнова"
    assert d["taken_at"]


async def test_order_idempotent_and_pay(client, key):
    order = {"external_id": "wc-501", "number": "501", "name": "Сергей Волков", "email": "v@example.ru",
             "phone": "+79217770011", "course": "Python-разработчик", "amount": 89900}
    a = (await client.post("/api/orders", json=order, headers=key)).json()
    b = (await client.post("/api/orders", json=order, headers=key)).json()
    assert a["id"] == b["id"]
    assert a["status"] == "pending" and a["pay_url"].endswith(f"/pay/{a['id']}")
    assert a["deal_id"]
    r = await client.post(f"/api/orders/{a['id']}/reminded", headers=key)
    assert r.status_code == 200
    await client.post(f"/api/orders/{a['id']}/pay", headers=key)
    o = (await client.get(f"/api/orders/{a['id']}", headers=key)).json()
    assert o["status"] == "paid" and o["reminded_at"]


async def test_daily_report_and_chart(client, key):
    await client.post("/api/deals", json=LEAD, headers=key)
    r = await client.get("/api/reports/daily", headers=key)
    assert r.status_code == 200
    rep = r.json()
    assert "caption_html" in rep and len(rep["week"]) == 7
    png = await client.get("/api/reports/daily.png", headers=key)
    assert png.headers["content-type"] == "image/png"
    assert png.content[:8] == b"\x89PNG\r\n\x1a\n"


async def test_sheet_rows(client, key):
    r = await client.post("/api/sheets/Заявки/rows", json={"Имя": "Тест", "Балл": 50}, headers=key)
    assert r.json()["appended"] == 1
    rows = (await client.get("/api/sheets/Заявки/rows", headers=key)).json()
    assert rows[-1]["Имя"] == "Тест"


async def test_telegram_twin_send_and_edit(client):
    base = "/tg/bot123:abc"
    me = (await client.post(f"{base}/getMe")).json()
    assert me["ok"] and me["result"]["is_bot"]
    sent = (await client.post(f"{base}/sendMessage", json={
        "chat_id": "-1001000000001", "text": "<b>Заявка</b>", "parse_mode": "HTML",
        "reply_markup": {"inline_keyboard": [[{"text": "Беру", "callback_data": "take:1"}]]}})).json()
    mid = sent["result"]["message_id"]
    assert sent["result"]["reply_markup"]["inline_keyboard"][0][0]["callback_data"] == "take:1"
    ed = (await client.post(f"{base}/editMessageText", json={
        "chat_id": "-1001000000001", "message_id": mid, "text": "Взята"})).json()
    assert ed["ok"] and ed["result"]["text"] == "Взята"
    wh = (await client.post(f"{base}/setWebhook", json={"url": "http://n8n/webhook/x", "secret_token": "s"})).json()
    assert wh["ok"]
    info = (await client.post(f"{base}/getWebhookInfo")).json()
    assert info["result"]["url"] == "http://n8n/webhook/x"


async def test_llm_twin_returns_qualification_json(client):
    prompt = "Заявка:\n" + json.dumps({"name": "Олег", "has_phone": True, "course": "Python-разработчик",
                                       "message": "хочу записаться, можно в рассрочку?"}, ensure_ascii=False)
    r = await client.post("/v1/chat/completions", json={
        "model": "gpt-4o-mini", "messages": [{"role": "system", "content": "Оцени заявку"},
                                             {"role": "user", "content": prompt}]})
    content = json.loads(r.json()["choices"][0]["message"]["content"])
    assert content["temperature"] == "hot"
    assert "интересуется рассрочкой" in content["reasons"]


async def test_web_requires_login(client):
    r = await client.get("/crm")
    assert r.status_code in (302, 303, 307)
    r = await client.post("/login", data={"login": "admin", "password": "admin123", "next": "/crm"})
    assert r.status_code == 303
    for page in ("/crm", "/crm/orders", "/crm/sheet", "/crm/mail", "/demo/telegram", "/crm/panel"):
        assert (await client.get(page)).status_code == 200, page


async def test_public_pages(client):
    assert (await client.get("/demo/landing")).status_code == 200
    assert (await client.get("/demo/lms")).status_code == 200
    assert (await client.get("/healthz")).json() == {"ok": True}
