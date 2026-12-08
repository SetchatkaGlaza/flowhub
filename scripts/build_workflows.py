"""Собирает JSON схем n8n в n8n/workflows/.

Схемы можно править прямо в редакторе n8n и выгружать обратно (Download), этот скрипт —
просто воспроизводимый способ получить их «с нуля» и держать в git читаемый исходник.

    python scripts/build_workflows.py
"""

import json
import uuid
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "n8n" / "workflows"
NS = uuid.UUID("6f1c2a52-6f62-4a39-9d1e-2b7a1c0f8e11")

API = "={{ $env.FLOWHUB_API }}"
CRED_API = {"httpHeaderAuth": {"id": "cred-flowhub-api", "name": "FlowHub API"}}
CRED_TG = {"telegramApi": {"id": "cred-telegram", "name": "Telegram-бот"}}
CRED_AI = {"openAiApi": {"id": "cred-openai", "name": "Нейросеть (OpenAI-совместимый API)"}}
CRED_SMTP = {"smtp": {"id": "cred-smtp", "name": "Почта (SMTP)"}}
CRED_GS = {"googleSheetsOAuth2Api": {"id": "cred-google", "name": "Google Таблицы"}}
CRED_AMO = {"httpHeaderAuth": {"id": "cred-amocrm", "name": "amoCRM"}}


def nid(wf: str, name: str) -> str:
    return str(uuid.uuid5(NS, f"{wf}/{name}"))


class WF:
    def __init__(self, key: str, name: str, tags: list[str]):
        self.key, self.name, self.tags = key, name, tags
        self.nodes: list[dict] = []
        self.conns: dict = {}

    def node(self, name, type_, version, pos, params=None, creds=None, **extra):
        n = {"parameters": params or {}, "id": nid(self.key, name), "name": name, "type": type_,
             "typeVersion": version, "position": list(pos)}
        if creds:
            n["credentials"] = creds
        n.update(extra)
        self.nodes.append(n)
        return name

    def note(self, name, pos, w, h, text, color=7):
        self.nodes.append({"parameters": {"content": text, "height": h, "width": w, "color": color},
                           "id": nid(self.key, name), "name": name, "type": "n8n-nodes-base.stickyNote",
                           "typeVersion": 1, "position": list(pos)})

    def link(self, a, b, out=0, inp=0, kind="main"):
        outs = self.conns.setdefault(a, {}).setdefault(kind, [])
        while len(outs) <= out:
            outs.append([])
        outs[out].append({"node": b, "type": kind, "index": inp})

    def replace(self, old: str, first: str, last: str | None = None, keep_position=True):
        """Заменить узел цепочкой first → … → last: входящие связи идут в first, исходящие — из last."""
        last = last or first
        node = next(n for n in self.nodes if n["name"] == old)
        self.nodes.remove(node)
        for outs in self.conns.values():
            for branches in outs.values():
                for br in branches:
                    for link in br:
                        if link["node"] == old:
                            link["node"] = first
        if old in self.conns:
            self.conns[last] = self.conns.pop(old)
        return node["position"]

    def chain(self, *names):
        for a, b in zip(names, names[1:]):
            self.link(a, b)

    def dump(self, settings=None):
        return {
            "name": self.name,
            "nodes": self.nodes,
            "connections": self.conns,
            "settings": {"executionOrder": "v1", "timezone": "Europe/Moscow", "saveManualExecutions": True,
                         "saveDataSuccessExecution": "all", **(settings or {})},
            "pinData": {},
            "meta": {"templateCredsSetupCompleted": True, "flowhubKey": self.key},
            "tags": [{"name": t} for t in self.tags],
        }


# ---------- общие узлы ----------

def webhook(wf, name, pos, path, method="POST", respond="responseNode"):
    return wf.node(name, "n8n-nodes-base.webhook", 2.1, pos,
                   {"httpMethod": method, "path": path, "responseMode": respond, "options": {}},
                   webhookId=nid(wf.key, "hook-" + path))


def code(wf, name, pos, js, each=True, **extra):
    p = {"jsCode": js.strip()}
    if each:
        p["mode"] = "runOnceForEachItem"
    return wf.node(name, "n8n-nodes-base.code", 2, pos, p, **extra)


def http(wf, name, pos, method, path, body=None, query=None, file=False, **extra):
    p = {"method": method, "url": f"={{{{ $env.FLOWHUB_API }}}}{path}",
         "authentication": "genericCredentialType", "genericAuthType": "httpHeaderAuth", "options": {}}
    if query:
        p["sendQuery"] = True
        p["queryParameters"] = {"parameters": [{"name": k, "value": v} for k, v in query.items()]}
    if body:
        p["sendBody"] = True
        p["specifyBody"] = "json"
        p["jsonBody"] = body
    if file:
        p["options"] = {"response": {"response": {"responseFormat": "file"}}}
    return wf.node(name, "n8n-nodes-base.httpRequest", 4.2, pos, p, creds=CRED_API, **extra)


def cond(left, op_type, op, right="", single=False):
    c = {"id": nid("cond", f"{left}|{op}|{right}"), "leftValue": left, "rightValue": right,
         "operator": {"type": op_type, "operation": op}}
    if single:
        c["operator"]["singleValue"] = True
    return c


def if_(wf, name, pos, *conds, combinator="and"):
    return wf.node(name, "n8n-nodes-base.if", 2.2, pos, {
        "conditions": {"options": {"caseSensitive": True, "leftValue": "", "typeValidation": "loose", "version": 2},
                       "conditions": list(conds), "combinator": combinator},
        "looseTypeValidation": True, "options": {}})


def respond(wf, name, pos, body, code_=200):
    return wf.node(name, "n8n-nodes-base.respondToWebhook", 1.4, pos, {
        "respondWith": "json", "responseBody": body, "options": {"responseCode": code_}})


def tg_send(wf, name, pos, chat, text, buttons=None, **extra):
    p = {"chatId": chat, "text": text,
         "additionalFields": {"appendAttribution": False, "parse_mode": "HTML", "disable_web_page_preview": True}}
    if buttons:
        p["replyMarkup"] = "inlineKeyboard"
        p["inlineKeyboard"] = {"rows": [{"row": {"buttons": row}} for row in buttons]}
    return wf.node(name, "n8n-nodes-base.telegram", 1.2, pos, p, creds=CRED_TG, **extra)


def btn(text, data=None, url=None):
    return {"text": text, "additionalFields": {"callback_data": data} if data else {"url": url}}


def schedule(wf, name, pos, rule):
    return wf.node(name, "n8n-nodes-base.scheduleTrigger", 1.2, pos, {"rule": {"interval": [rule]}})


CARD_JS = r"""
// Карточка заявки для чата продаж (Telegram HTML)
const esc = s => String(s ?? '').replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
const rub = n => String(n || 0).replace(/\B(?=(\d{3})+(?!\d))/g, ' ') + ' ₽';
const pretty = p => /^\+7\d{10}$/.test(p) ? `+7 ${p.slice(2,5)} ${p.slice(5,8)}-${p.slice(8,10)}-${p.slice(10)}` : p;
const SRC = { tilda: 'Tilda', site: 'сайт', quiz: 'квиз', vk: 'ВКонтакте', order: 'заказ' };
const HEAD = { hot: '🔥 <b>Горячая заявка</b>', warm: '🙂 <b>Тёплая заявка</b>', cold: '❄️ <b>Холодная заявка</b>', spam: '🚫 <b>Спам</b>' };

function card(d) {
  const utm = [d.utm_source, d.utm_medium, d.utm_campaign].filter(Boolean).join(' / ');
  return [
    `${HEAD[d.temperature] || '📥 <b>Заявка</b>'} · ${d.score}/100`,
    '',
    `👤 <b>${esc(d.name)}</b>${d.phone ? ' · ' + pretty(d.phone) : ''}`,
    (d.email || d.telegram) ? `✉️ ${esc([d.email, d.telegram].filter(Boolean).join(' · '))}` : null,
    `🎓 ${esc(d.course || 'курс не выбран')}${d.amount ? ' · ' + rub(d.amount) : ''}`,
    d.message ? `💬 «${esc(d.message)}»` : null,
    '',
    `🤖 <i>${esc(d.summary)}</i>`,
    `👉 ${esc(d.next_step)}`,
    '',
    `Источник: ${SRC[d.source] || esc(d.source)}${utm ? ' · ' + esc(utm) : ''} · сделка №${d.id}`,
  ].filter(l => l !== null).join('\n');
}
"""


# ---------- 1. Заявки ----------

def lead_machine():
    wf = WF("lead-machine", "1. Заявки: сайт → AI → CRM → Telegram → таблица", ["FlowHub", "заявки"])
    y = 300
    wf.note("Заметка: вход", (-80, 60), 1040, 740, "## 1. Приём заявки\nВебхук принимает формы **Tilda**, квиз, свой сайт, лид-формы VK.\n\n"
            "Tilda при подключении шлёт `test=test` — отвечаем `ok`.\nФорма получает ответ сразу после проверки контакта, "
            "дальше схема работает в фоне.", color=5)
    webhook(wf, "Заявка с сайта", (0, y), "lead")
    if_(wf, "Проверка от Tilda?", (220, y), cond("={{ $json.body.test }}", "string", "equals", "test"))
    respond(wf, "Ответ Tilda: ok", (440, 160), "={{ { ok: true } }}")
    code(wf, "Нормализация", (440, y + 40), r"""
// Формы присылают поля по-разному: Tilda — Name/Phone/Email, свой сайт — name/phone…
// Приводим к одному виду, телефон — к формату +79991234567.
const b = $json.body ?? $json;
const pick = (...keys) => {
  for (const k of keys) {
    const v = b[k];
    if (v !== undefined && v !== null && String(v).trim() !== '') return String(v).trim();
  }
  return '';
};
const digits = pick('Phone', 'phone', 'tel').replace(/\D/g, '');
let phone = '';
if (digits.length === 11 && /^[78]/.test(digits)) phone = '+7' + digits.slice(1);
else if (digits.length === 10 && digits[0] === '9') phone = '+7' + digits;
else if (digits.length >= 11 && digits.length <= 15) phone = '+' + digits;

const email = pick('Email', 'email').toLowerCase();
const telegram = pick('Telegram', 'telegram');
const formid = pick('formid');
return { json: {
  name: pick('Name', 'name', 'fio') || 'Без имени',
  phone, email, telegram,
  course: pick('Course', 'course', 'product'),
  message: pick('Comment', 'comment', 'message', 'Textarea'),
  source: pick('source') || (formid ? 'tilda' : 'site'),
  form: pick('formname', 'form') || 'Форма на сайте',
  utm_source: pick('utm_source'), utm_medium: pick('utm_medium'), utm_campaign: pick('utm_campaign'),
  has_contact: Boolean(phone || email || telegram),
} };
""")
    if_(wf, "Есть телефон или e-mail?", (660, y + 40), cond("={{ $json.has_contact }}", "boolean", "true", single=True))
    respond(wf, "Ответ: нет контакта", (880, y + 220),
            "={{ { ok: false, error: 'Укажите телефон, e-mail или Telegram' } }}", 422)
    respond(wf, "Ответ форме: принято", (880, y + 40), "={{ { ok: true, message: 'Заявка принята' } }}")
    wf.chain("Заявка с сайта", "Проверка от Tilda?")
    wf.link("Проверка от Tilda?", "Ответ Tilda: ok", 0)
    wf.link("Проверка от Tilda?", "Нормализация", 1)
    wf.link("Нормализация", "Есть телефон или e-mail?")
    wf.link("Есть телефон или e-mail?", "Ответ форме: принято", 0)
    wf.link("Есть телефон или e-mail?", "Ответ: нет контакта", 1)

    wf.note("Заметка: дубли", (1000, 60), 520, 740, "## 2. Дубли\nТот же телефон или e-mail за 30 дней — не новая сделка: "
            "дописываем в старую и коротко пишем менеджеру. Нейросеть не вызываем — экономим токены.", color=4)
    http(wf, "Есть сделка в CRM?", (1100, y + 40), "GET", "/api/deals/find",
         query={"phone": "={{ $json.phone }}", "email": "={{ $json.email }}"})
    if_(wf, "Повторная заявка?", (1320, y + 40), cond("={{ $json.found }}", "boolean", "true", single=True))
    http(wf, "Дописать в сделку", (1320, y + 240), "POST", "/api/deals",
         body="={{ JSON.stringify($('Нормализация').item.json) }}")
    tg_send(wf, "Менеджеру: повторная", (1320, y + 420), "={{ $env.TG_SALES_CHAT }}",
            "=↻ <b>Повторная заявка</b> · сделка №{{ $json.deal.id }}\n👤 {{ $json.deal.name }} · {{ $json.deal.stage_title }}"
            "{{ $json.deal.manager ? ' · ' + $json.deal.manager : ' · без ответственного' }}\n"
            "{{ $('Нормализация').item.json.message ? '💬 «' + $('Нормализация').item.json.message + '»' : '' }}")
    wf.chain("Ответ форме: принято", "Есть сделка в CRM?", "Повторная заявка?")
    wf.link("Повторная заявка?", "Дописать в сделку", 0)
    wf.link("Дописать в сделку", "Менеджеру: повторная")

    wf.note("Заметка: AI", (1560, 60), 620, 740, "## 3. AI-квалификация\nМодель оценивает заявку: горячая / тёплая / холодная / спам, "
            "балл, резюме и следующий шаг для менеджера.\n\nВ демо отвечает двойник на правилах. Настоящая модель "
            "(OpenAI, DeepSeek, локальная) — смена Base URL и ключа в учётке, схема та же. "
            "Если модель не ответила — заявка всё равно попадёт в CRM с оценкой «тёплая».", color=6)
    wf.node("AI-квалификация", "@n8n/n8n-nodes-langchain.chainLlm", 1.7, (1600, y + 20), {
        "promptType": "define",
        "text": "=Заявка (телефон и e-mail в нейросеть не передаём — только факт их наличия):\n"
                "{{ (l => JSON.stringify({ name: l.name.split(' ')[0], has_phone: Boolean(l.phone), "
                "has_email: Boolean(l.email), telegram: l.telegram, course: l.course, "
                "message: l.message, source: l.source, utm_medium: l.utm_medium }, null, 2))($('Нормализация').item.json) }}",
        "hasOutputParser": False,
        "messages": {"messageValues": [{"message": (
            "Ты помощник отдела продаж онлайн-школы «Маяк». Оцени заявку на обучение и ответь только JSON без пояснений:\n"
            '{"temperature": "hot|warm|cold|spam", "score": 0-100, "summary": "одно предложение для менеджера", '
            '"next_step": "что сделать менеджеру", "reasons": ["коротко, почему такая оценка"]}\n\n'
            "hot — готов купить или записаться, спрашивает про оплату, рассрочку, старт потока, обучение для компании.\n"
            "warm — интересуется программой, ценой, трудоустройством, пробным уроком.\n"
            "cold — просто узнаёт, планирует нескоро, считает дорогим.\n"
            "spam — реклама, ссылки, предложения услуг.\n\n"
            "Курсы: Python-разработчик 89 900 ₽ (старт 15 января), Аналитик данных 79 900 ₽ (22 января), "
            "UX/UI-дизайнер 69 900 ₽ (29 января), Интернет-маркетолог 49 900 ₽ (15 января), "
            "Английский для IT 24 900 ₽ (каждый понедельник). Рассрочка 0% на 12 месяцев.")}]},
    }, onError="continueRegularOutput")
    wf.node("Модель", "@n8n/n8n-nodes-langchain.lmChatOpenAi", 1.2, (1600, y + 220), {
        "model": {"__rl": True, "mode": "id", "value": "gpt-4o-mini"},
        "options": {"temperature": 0.1, "responseFormat": "json_object", "maxRetries": 1, "timeout": 30000},
    }, creds=CRED_AI)
    wf.link("Модель", "AI-квалификация", kind="ai_languageModel")
    code(wf, "Разбор ответа AI", (1880, y + 20), r"""
// Достаём JSON из ответа модели. Если модель ошиблась или не ответила — оценка по умолчанию.
const lead = $('Нормализация').item.json;
let ai = null;
try {
  // С форматом ответа json_object узел отдаёт уже разобранный объект, иначе — текст в поле text
  if ($json.temperature) ai = $json;
  else {
    const raw = String($json.text ?? '');
    ai = JSON.parse(raw.slice(raw.indexOf('{'), raw.lastIndexOf('}') + 1));
  }
} catch (e) {}
const ok = ai && ['hot', 'warm', 'cold', 'spam'].includes(ai.temperature);
return { json: {
  ...lead,
  temperature: ok ? ai.temperature : 'warm',
  score: ok ? Math.max(0, Math.min(100, Math.round(Number(ai.score) || 0))) : 50,
  summary: ok ? String(ai.summary || '') : 'Нейросеть не ответила — оценка по умолчанию, проверьте заявку.',
  next_step: ok ? String(ai.next_step || '') : 'Позвонить и уточнить запрос.',
  reasons: ok && Array.isArray(ai.reasons) ? ai.reasons.slice(0, 6).map(String) : [],
  ai_model: ok ? String(ai.model || 'LLM') : 'нет ответа модели',
  n8n_execution: `${$workflow.id}/${$execution.id}`,
} };
""")
    wf.link("Повторная заявка?", "AI-квалификация", 1)
    wf.link("AI-квалификация", "Разбор ответа AI")

    wf.note("Заметка: CRM и Telegram", (2300, 60), 940, 720, "## 4. Сделка в CRM и карточка менеджеру\nГорячие и тёплые — в чат продаж с кнопками "
            "«Беру в работу», «Отказ», «Спам» (их обрабатывает схема 5). Холодные — только в CRM и таблицу, "
            "спам — в CRM сразу в «Отказ», менеджеров не беспокоим.", color=3)
    http(wf, "Сделка в CRM", (2340, y + 20), "POST", "/api/deals", body="={{ JSON.stringify($json) }}")
    code(wf, "Карточка для менеджера", (2560, y + 20), CARD_JS + r"""
const d = $json.deal;
return { json: { deal_id: d.id, temperature: d.temperature, text: card(d),
  crm_url: d.crm_url || `${$env.FLOWHUB_PUBLIC_URL}/crm/deals/${d.id}` } };
""")
    wf.node("Оценка", "n8n-nodes-base.switch", 3.2, (2780, y + 20), {
        "rules": {"values": [
            {"conditions": {"options": {"caseSensitive": True, "leftValue": "", "typeValidation": "strict", "version": 2},
                            "conditions": [cond("={{ $json.temperature }}", "string", "equals", t)],
                            "combinator": "and"}, "renameOutput": True, "outputKey": label}
            for t, label in (("hot", "горячая"), ("warm", "тёплая"), ("cold", "холодная"), ("spam", "спам"))
        ]},
        "options": {}})
    buttons = [[btn("🙋 Беру в работу", "=take:{{ $json.deal_id }}")],
               [btn("❌ Отказ", "=lost:{{ $json.deal_id }}"), btn("🚫 Спам", "=spam:{{ $json.deal_id }}")],
               [btn("Открыть в CRM", url="={{ $json.crm_url }}")]]
    tg_send(wf, "Чат продаж: горячая", (3020, y - 160), "={{ $env.TG_SALES_CHAT }}", "={{ $json.text }}", buttons)
    tg_send(wf, "Чат продаж: тёплая", (3020, y + 20), "={{ $env.TG_SALES_CHAT }}", "={{ $json.text }}", buttons)
    wf.node("Спам: не беспокоим", "n8n-nodes-base.noOp", 1, (3020, y + 380))
    wf.chain("Разбор ответа AI", "Сделка в CRM", "Карточка для менеджера", "Оценка")
    wf.link("Оценка", "Чат продаж: горячая", 0)
    wf.link("Оценка", "Чат продаж: тёплая", 1)
    wf.link("Оценка", "Спам: не беспокоим", 3)

    wf.note("Заметка: таблица", (3280, 60), 700, 720, "## 5. Таблица\nЕсли задан `GOOGLE_SHEET_ID` — строка уходит в Google Таблицу "
            "(первая строка листа «Заявки» — заголовки). Иначе — в демо-таблицу CRM.", color=2)
    code(wf, "Строка для таблицы", (3320, y + 20), r"""
const d = $('Сделка в CRM').item.json.deal;
const TEMP = { hot: '🔥 горячая', warm: 'тёплая', cold: 'холодная', spam: 'спам' };
const p = d.phone || '';
return { json: {
  'Дата': DateTime.fromISO(d.created_at).setZone('Europe/Moscow').toFormat('dd.MM.yyyy HH:mm'),
  'Сделка': d.id,
  'Имя': d.name,
  'Телефон': /^\+7\d{10}$/.test(p) ? `+7 ${p.slice(2,5)} ${p.slice(5,8)}-${p.slice(8,10)}-${p.slice(10)}` : p,
  'E-mail': d.email,
  'Курс': d.course,
  'Источник': d.source,
  'UTM': [d.utm_source, d.utm_medium, d.utm_campaign].filter(Boolean).join('/'),
  'Оценка': TEMP[d.temperature] || d.temperature,
  'Балл': d.score,
  'Резюме AI': d.summary,
} };
""")
    if_(wf, "Google Таблица подключена?", (3540, y + 20),
        cond("={{ $env.GOOGLE_SHEET_ID }}", "string", "notEmpty", single=True))
    wf.node("Google Таблица", "n8n-nodes-base.googleSheets", 4.5, (3780, y - 120), {
        "operation": "append",
        "documentId": {"__rl": True, "mode": "id", "value": "={{ $env.GOOGLE_SHEET_ID }}"},
        "sheetName": {"__rl": True, "mode": "name", "value": "Заявки"},
        "columns": {"mappingMode": "autoMapInputData", "value": {}, "matchingColumns": [], "schema": []},
        "options": {},
    }, creds=CRED_GS)
    http(wf, "Демо-таблица", (3780, y + 120), "POST", "/api/sheets/Заявки/rows", body="={{ JSON.stringify($json) }}")
    wf.link("Чат продаж: горячая", "Строка для таблицы")
    wf.link("Чат продаж: тёплая", "Строка для таблицы")
    wf.link("Оценка", "Строка для таблицы", 2)
    wf.link("Строка для таблицы", "Google Таблица подключена?")
    wf.link("Google Таблица подключена?", "Google Таблица", 0)
    wf.link("Google Таблица подключена?", "Демо-таблица", 1)
    # вторая строка холста: CRM, Telegram и таблица под приёмом заявки — схема читается целиком на одном экране
    for n in wf.nodes:
        if n["position"][0] >= 2300:
            n["position"] = [n["position"][0] - 2380, n["position"][1] + 800]
    return wf


# ---------- 2. Отчёт ----------

def daily_report():
    wf = WF("daily-report", "2. Ежедневный отчёт руководителю в 09:00", ["FlowHub", "отчёты"])
    wf.note("Заметка", (-60, 40), 1180, 200, "## Отчёт в 09:00\nСводка за вчера: заявки по оценке и источникам, время реакции менеджеров, "
            "оплаты, брошенные заказы и график за неделю. Цифры и картинку считает API на Python (matplotlib) — "
            "n8n собирает и отправляет. Кнопка на демо-пульте запускает то же самое через вебхук.", color=5)
    schedule(wf, "Каждый день в 09:00", (0, 300), {"field": "cronExpression", "expression": "0 9 * * *"})
    webhook(wf, "Запуск с пульта", (0, 480), "report-now", respond="onReceived")
    http(wf, "Цифры за вчера", (260, 380), "GET", "/api/reports/daily")
    http(wf, "График за неделю", (500, 380), "GET", "{{ $json.chart_path }}", file=True)
    wf.node("Руководителю в Telegram", "n8n-nodes-base.telegram", 1.2, (740, 380), {
        "operation": "sendPhoto", "chatId": "={{ $env.TG_OWNER_CHAT }}", "binaryData": True,
        "binaryPropertyName": "data",
        "additionalFields": {"caption": "={{ $('Цифры за вчера').item.json.caption_html }}", "parse_mode": "HTML"},
    }, creds=CRED_TG)
    wf.link("Каждый день в 09:00", "Цифры за вчера")
    wf.link("Запуск с пульта", "Цифры за вчера")
    wf.chain("Цифры за вчера", "График за неделю", "Руководителю в Telegram")
    return wf


# ---------- 3. Брошенная оплата ----------

EMAIL_HTML = r"""=<div style="font-family:Arial,sans-serif;max-width:560px;margin:0 auto;color:#0f172a">
<div style="background:#0b1d3a;color:#fff;padding:22px 26px;border-radius:14px 14px 0 0;font-size:20px;font-weight:bold">🗼 Онлайн-школа «Маяк»</div>
<div style="border:1px solid #e2e8f0;border-top:0;padding:24px 26px;border-radius:0 0 14px 14px">
<p style="font-size:17px">{{ $json.name.split(' ')[0] || 'Здравствуйте' }}, вы оформили заказ, но не завершили оплату.</p>
<p>Место на курсе <b>«{{ $json.course }}»</b> пока за вами. Старт ближайшего потока скоро — успейте присоединиться.</p>
<p style="font-size:22px;font-weight:bold;margin:18px 0">{{ $json.amount.toLocaleString('ru-RU') }} ₽ <span style="font-size:14px;font-weight:normal;color:#64748b">или от {{ Math.round($json.amount / 12).toLocaleString('ru-RU') }} ₽ в месяц в рассрочку 0%</span></p>
<a href="{{ $json.pay_url }}" style="display:inline-block;background:#ffb020;color:#0f172a;text-decoration:none;font-weight:bold;padding:13px 26px;border-radius:10px">Завершить оплату</a>
<p style="color:#64748b;font-size:13px;margin-top:22px">Если остались вопросы — просто ответьте на это письмо, менеджер перезвонит. Заказ {{ $json.number }}.</p>
</div></div>"""


def abandoned():
    wf = WF("abandoned-order", "3. Брошенная оплата: напоминание через час", ["FlowHub", "оплаты"])
    wf.note("Заметка", (-60, 40), 1900, 200, "## Брошенная оплата\nМагазин (WooCommerce, GetCourse, Tilda) присылает «заказ создан». Ждём "
            "`CART_WAIT_MINUTES` минут (по умолчанию 60). Если оплаты нет — письмо клиенту со ссылкой на оплату и рассрочкой, "
            "отметка в CRM и сообщение менеджеру. Ожидание хранится в базе n8n: перезапуск сервера его не сбивает.", color=5)
    webhook(wf, "Заказ создан", (0, 360), "order")
    code(wf, "Заказ из WooCommerce", (220, 360), r"""
// Формат вебхука WooCommerce «Order created». Для GetCourse/Tilda поменяйте только этот узел.
const o = $json.body ?? $json;
const b = o.billing ?? {};
return { json: {
  external_id: `wc-${o.id}`,
  number: String(o.number ?? o.id ?? ''),
  name: [b.first_name, b.last_name].filter(Boolean).join(' ') || 'Покупатель',
  email: b.email ?? '',
  phone: b.phone ?? '',
  course: o.line_items?.[0]?.name ?? '',
  amount: Math.round(Number(o.total ?? 0)),
  status: o.status === 'processing' || o.status === 'completed' ? 'paid' : 'pending',
} };
""")
    http(wf, "Заказ в CRM", (440, 360), "POST", "/api/orders", body="={{ JSON.stringify($json) }}")
    respond(wf, "Ответ магазину", (660, 360), "={{ { ok: true, order_id: $json.id, number: $json.number, pay_url: $json.pay_url } }}")
    wf.node("Ждём оплату", "n8n-nodes-base.wait", 1.1, (880, 360), {
        "amount": "={{ Number($env.CART_WAIT_MINUTES) || 60 }}", "unit": "minutes"}, webhookId=nid(wf.key, "wait"))
    http(wf, "Статус заказа", (1100, 360), "GET", "/api/orders/{{ $('Заказ в CRM').item.json.id }}")
    if_(wf, "Не оплачен?", (1320, 360), cond("={{ $json.status }}", "string", "equals", "pending"))
    wf.node("Письмо клиенту", "n8n-nodes-base.emailSend", 2.1, (1560, 260), {
        "fromEmail": "Школа «Маяк» <hello@mayak-school.ru>", "toEmail": "={{ $json.email }}",
        "subject": "={{ $json.name.split(' ')[0] }}, место на курсе «{{ $json.course }}» ещё за вами",
        "emailFormat": "html", "html": EMAIL_HTML, "options": {"appendAttribution": False},
    }, creds=CRED_SMTP)
    http(wf, "Отметка в CRM", (1780, 260), "POST", "/api/orders/{{ $('Статус заказа').item.json.id }}/reminded")
    tg_send(wf, "Менеджеру: позвонить", (2000, 260), "={{ $env.TG_SALES_CHAT }}",
            "=🛒 <b>Заказ {{ $json.number }} не оплачен</b>\n👤 {{ $json.name }} · {{ $json.phone.length === 12 ? '+7 ' + $json.phone.slice(2, 5) + ' ' + $json.phone.slice(5, 8) + '-' + $json.phone.slice(8, 10) + '-' + $json.phone.slice(10) : ($json.phone || $json.email) }}\n"
            "🎓 {{ $json.course }} · {{ $json.amount.toLocaleString('ru-RU') }} ₽\n"
            "✉️ Напоминание с рассрочкой отправлено. Позвоните, пока клиент тёплый.",
            [[btn("Открыть в CRM", url="={{ $env.FLOWHUB_PUBLIC_URL }}/crm/deals/{{ $json.deal_id }}")]])
    wf.node("Оплачен — ничего не делаем", "n8n-nodes-base.noOp", 1, (1560, 480))
    wf.chain("Заказ создан", "Заказ из WooCommerce", "Заказ в CRM", "Ответ магазину", "Ждём оплату", "Статус заказа",
             "Не оплачен?")
    wf.link("Не оплачен?", "Письмо клиенту", 0)
    wf.link("Не оплачен?", "Оплачен — ничего не делаем", 1)
    wf.chain("Письмо клиенту", "Отметка в CRM", "Менеджеру: позвонить")
    return wf


# ---------- 4. Мониторинг ----------

def monitoring():
    wf = WF("site-monitor", "4. Мониторинг сайта и SSL каждые 5 минут", ["FlowHub", "мониторинг"])
    wf.note("Заметка", (-60, 20), 1640, 220, "## Мониторинг\nАдреса — в `MONITOR_URLS`, домены для SSL — в `MONITOR_SSL_HOSTS`. "
            "Алерт приходит только при смене состояния: упал → поднялся (с временем простоя), сертификат истекает "
            "меньше чем через 14 дней (раз в сутки). Срок SSL проверяет API на Python — в n8n такого узла нет.", color=5)
    schedule(wf, "Каждые 5 минут", (0, 340), {"field": "minutes", "minutesInterval": 5})
    webhook(wf, "Проверить сейчас", (0, 520), "monitor-now", respond="onReceived")
    wf.node("Старт", "n8n-nodes-base.noOp", 1, (200, 430))
    code(wf, "Сайты", (400, 330), r"""
// MONITOR_URLS: "https://site.ru|Сайт,https://lk.site.ru|Кабинет"
return String($env.MONITOR_URLS || '').split(',').map(s => s.trim()).filter(Boolean).map(s => {
  const [url, name] = s.split('|');
  return { json: { url: url.trim(), name: (name || url).trim() } };
});
""", each=False)
    wf.node("Открыть сайт", "n8n-nodes-base.httpRequest", 4.2, (620, 330), {
        "url": "={{ $json.url }}", "options": {
            "timeout": 10000, "redirect": {"redirect": {"followRedirects": True}},
            "response": {"response": {"fullResponse": True, "neverError": True, "responseFormat": "text"}}}},
        onError="continueRegularOutput")
    code(wf, "Статус сайта", (840, 330), r"""
const site = $('Сайты').item.json;
const code = Number($json.statusCode || 0);
return { json: { key: 'site:' + site.url, name: site.name, url: site.url, kind: 'site',
  ok: code >= 200 && code < 400, detail: code ? `HTTP ${code}` : ($json.error?.message || 'нет ответа') } };
""")
    code(wf, "Домены для SSL", (400, 530), r"""
return String($env.MONITOR_SSL_HOSTS || '').split(',').map(s => s.trim()).filter(Boolean)
  .map(host => ({ json: { host } }));
""", each=False)
    http(wf, "Срок SSL", (620, 530), "GET", "/api/tools/ssl", query={"host": "={{ $json.host }}"},
         onError="continueRegularOutput")
    code(wf, "Статус SSL", (840, 530), r"""
// Если сервис проверки сам недоступен — не поднимаем ложную тревогу про сертификат
const host = $('Домены для SSL').item.json.host;
if ($json.error && $json.valid === undefined) {
  return { json: { key: 'ssl:' + host, kind: 'skip', ok: true } };
}
const ok = $json.valid && $json.days_left >= 14;
return { json: { key: 'ssl:' + host, name: 'SSL ' + host, url: 'https://' + host, kind: 'ssl',
  ok, days_left: $json.days_left, detail: $json.valid ? `осталось ${$json.days_left} дн.` : ($json.error || 'ошибка') } };
""")
    wf.node("Вместе", "n8n-nodes-base.merge", 3.2, (1060, 430), {})
    code(wf, "Что изменилось?", (1260, 430), r"""
// Помним прошлое состояние между запусками (static data хранится в базе n8n)
const state = $getWorkflowStaticData('global');
const now = DateTime.now().setZone('Europe/Moscow');
const alerts = [];
for (const { json: c } of $input.all()) {
  const prev = state[c.key];
  if (c.kind === 'site') {
    if (!c.ok && (!prev || prev.ok)) {
      alerts.push(`🔴 <b>Не открывается: ${c.name}</b>\n${c.url}\nОтвет: ${c.detail} · ${now.toFormat('HH:mm')}`);
      state[c.key] = { ok: false, since: now.toISO() };
    } else if (c.ok && prev && !prev.ok) {
      const mins = Math.max(1, Math.round(now.diff(DateTime.fromISO(prev.since), 'minutes').minutes));
      alerts.push(`🟢 <b>Снова работает: ${c.name}</b>\n${c.url}\nПростой: ${mins} мин`);
      state[c.key] = { ok: true };
    } else if (!prev) {
      state[c.key] = { ok: c.ok, since: now.toISO() };
    }
  } else if (c.kind === 'ssl') {
    const today = now.toISODate();
    if (!c.ok && prev?.alerted !== today) {
      alerts.push(`⚠️ <b>${c.name}</b>: ${c.detail}\nПродлите сертификат, иначе браузеры покажут «небезопасный сайт».`);
      state[c.key] = { ok: false, alerted: today };
    } else if (c.ok) {
      state[c.key] = { ok: true };
    }
  }
}
return alerts.map(text => ({ json: { text } }));
""", each=False, alwaysOutputData=False)
    tg_send(wf, "Алерт в Telegram", (1480, 430), "={{ $env.TG_ALERTS_CHAT }}", "={{ $json.text }}")
    wf.link("Каждые 5 минут", "Старт")
    wf.link("Проверить сейчас", "Старт")
    wf.link("Старт", "Сайты")
    wf.link("Старт", "Домены для SSL")
    wf.chain("Сайты", "Открыть сайт", "Статус сайта")
    wf.chain("Домены для SSL", "Срок SSL", "Статус SSL")
    wf.link("Статус сайта", "Вместе", 0, 0)
    wf.link("Статус SSL", "Вместе", 0, 1)
    wf.chain("Вместе", "Что изменилось?", "Алерт в Telegram")
    return wf


# ---------- 5. Кнопки менеджера ----------

def buttons():
    wf = WF("manager-buttons", "5. Кнопки менеджера в Telegram → CRM", ["FlowHub", "заявки"])
    wf.note("Заметка", (-60, 40), 1900, 200, "## Кнопки под карточкой заявки\n«Беру в работу» назначает ответственного и переводит сделку в «В работе», "
            "«Отказ» и «Спам» закрывают её. Если сделку уже взял коллега — кнопка ответит «уже занята». "
            "Карточка в чате обновляется: видно, кто и когда взял заявку. Время реакции попадает в отчёт.", color=5)
    wf.node("Нажата кнопка", "n8n-nodes-base.telegramTrigger", 1.2, (0, 380),
            {"updates": ["callback_query"], "additionalFields": {}}, creds=CRED_TG, webhookId=nid(wf.key, "tg"))
    code(wf, "Что нажали", (220, 380), r"""
const cq = $json.callback_query;
const [action, id] = String(cq.data || '').split(':');
return { json: {
  action, deal_id: Number(id),
  who: [cq.from.first_name, cq.from.last_name].filter(Boolean).join(' '),
  who_short: cq.from.first_name,
  callback_id: cq.id, chat_id: cq.message.chat.id, message_id: cq.message.message_id,
} };
""")
    http(wf, "Сделка из CRM", (440, 380), "GET", "/api/deals/{{ $json.deal_id }}")
    if_(wf, "Уже взял коллега?", (660, 380),
        cond("={{ $('Что нажали').item.json.action }}", "string", "equals", "take"),
        cond("={{ $json.manager }}", "string", "notEmpty", single=True),
        cond("={{ $json.manager }}", "string", "notEquals", "={{ $('Что нажали').item.json.who }}"))
    wf.node("Ответ: уже занята", "n8n-nodes-base.telegram", 1.2, (900, 220), {
        "resource": "callback", "queryId": "={{ $('Что нажали').item.json.callback_id }}",
        "additionalFields": {"text": "=Сделку уже взял(а) {{ $json.manager }}", "show_alert": False}}, creds=CRED_TG)
    code(wf, "Что поменять", (900, 460), r"""
const b = $('Что нажали').item.json;
const patch = {
  take: { stage: 'call', manager: b.who, author: b.who_short },
  lost: { stage: 'lost', note: `Отказ — отметил(а) ${b.who} в Telegram`, author: b.who_short },
  spam: { stage: 'lost', note: `Спам — отметил(а) ${b.who} в Telegram`, author: b.who_short },
}[b.action] ?? { note: 'Неизвестная кнопка: ' + b.action, author: b.who_short };
return { json: patch };
""")
    http(wf, "Обновить сделку", (1120, 460), "PATCH", "/api/deals/{{ $('Что нажали').item.json.deal_id }}",
         body="={{ JSON.stringify($json) }}")
    code(wf, "Новая карточка", (1340, 460), CARD_JS + r"""
const b = $('Что нажали').item.json;
const time = DateTime.now().setZone('Europe/Moscow').toFormat('HH:mm');
const status = { take: `✅ <b>В работе</b> · ${esc(b.who)}, ${time}`, lost: `❌ <b>Отказ</b> · ${esc(b.who)}, ${time}`,
  spam: `🚫 <b>Спам</b> · ${esc(b.who)}, ${time}` }[b.action] || '';
const toast = { take: `Сделка №${$json.id} ваша. Позвоните клиенту!`, lost: 'Сделка закрыта: отказ', spam: 'Отмечено как спам' }[b.action] || 'Готово';
return { json: { text: card($json) + '\n\n' + status, toast, crm_url: `${$env.FLOWHUB_PUBLIC_URL}/crm/deals/${$json.id}` } };
""")
    wf.node("Всплывашка менеджеру", "n8n-nodes-base.telegram", 1.2, (1560, 460), {
        "resource": "callback", "queryId": "={{ $('Что нажали').item.json.callback_id }}",
        "additionalFields": {"text": "={{ $json.toast }}"}}, creds=CRED_TG)
    wf.node("Обновить карточку в чате", "n8n-nodes-base.telegram", 1.2, (1780, 460), {
        "resource": "message", "operation": "editMessageText", "messageType": "message",
        "chatId": "={{ $('Что нажали').item.json.chat_id }}", "messageId": "={{ $('Что нажали').item.json.message_id }}",
        "text": "={{ $('Новая карточка').item.json.text }}",
        "replyMarkup": "inlineKeyboard",
        "inlineKeyboard": {"rows": [{"row": {"buttons": [btn("Открыть в CRM", url="={{ $('Новая карточка').item.json.crm_url }}")]}}]},
        "additionalFields": {"parse_mode": "HTML", "disable_web_page_preview": True}}, creds=CRED_TG)
    wf.chain("Нажата кнопка", "Что нажали", "Сделка из CRM", "Уже взял коллега?")
    wf.link("Уже взял коллега?", "Ответ: уже занята", 0)
    wf.link("Уже взял коллега?", "Что поменять", 1)
    wf.chain("Что поменять", "Обновить сделку", "Новая карточка", "Всплывашка менеджеру", "Обновить карточку в чате")
    return wf


# ---------- 6. Ошибки ----------

def errors():
    wf = WF("errors", "0. Ошибки схем → Telegram", ["FlowHub", "мониторинг"])
    wf.note("Заметка", (-60, 40), 700, 200, "## Если схема упала\nЭта схема назначена обработчиком ошибок для всех остальных: "
            "в «Тех. алерты» приходит название схемы, узел, текст ошибки и ссылка на запуск.", color=5)
    wf.node("Ошибка в схеме", "n8n-nodes-base.errorTrigger", 1, (0, 360))
    tg_send(wf, "Алерт об ошибке", (260, 360), "={{ $env.TG_ALERTS_CHAT }}",
            "=⚠️ <b>Ошибка в схеме «{{ $json.workflow.name }}»</b>\nУзел: {{ $json.execution.lastNodeExecuted }}\n"
            "{{ ($json.execution.error.message || '').slice(0, 300).replace(/</g, '&lt;') }}",
            [[btn("Открыть запуск", url="={{ $json.execution.url }}")]])
    wf.link("Ошибка в схеме", "Алерт об ошибке")
    return wf


# ---------- 1a/1b. Та же схема заявок для amoCRM и Битрикс24 ----------

PRICES_JS = """const PRICES = { 'Python-разработчик': 89900, 'Аналитик данных': 79900, 'UX/UI-дизайнер': 69900,
  'Интернет-маркетолог': 49900, 'Английский для IT': 24900 };"""

DEAL_FROM_AI = PRICES_JS + r"""
// Приводим ответ CRM к тому же виду, что у встроенной CRM: дальше схема (карточка, таблица) не меняется
const lead = $('Разбор ответа AI').item.json;
return { json: { deal: { ...lead, id: CRM_ID, crm_url: CRM_URL, amount: PRICES[lead.course] || 0,
  created_at: DateTime.now().toISO(), stage_title: 'Новая' } } };
"""


def raw_http(wf, name, pos, method, url, body=None, query=None, creds=None, **extra):
    p = {"method": method, "url": url, "options": {}}
    if creds:
        p.update({"authentication": "genericCredentialType", "genericAuthType": "httpHeaderAuth"})
    if query:
        p["sendQuery"] = True
        p["queryParameters"] = {"parameters": [{"name": k, "value": v} for k, v in query.items()]}
    if body:
        p.update({"sendBody": True, "specifyBody": "json", "jsonBody": body})
    return wf.node(name, "n8n-nodes-base.httpRequest", 4.2, pos, p, creds=creds, **extra)


def lead_machine_amocrm():
    wf = lead_machine()
    wf.key, wf.name = "lead-machine-amocrm", "1a. Заявки → amoCRM (вариант схемы 1)"
    wf.tags = ["FlowHub", "amoCRM"]
    _rehook(wf, "lead-amocrm")
    AMO = "https://{{ $env.AMO_DOMAIN }}/api/v4"
    # поиск дубля: контакт по телефону/e-mail и его последняя сделка
    x, y = wf.replace("Есть сделка в CRM?", "amoCRM: поиск контакта", "Есть сделка в CRM?")
    raw_http(wf, "amoCRM: поиск контакта", (x, y - 120), "GET", "=" + AMO + "/contacts",
             query={"query": "={{ $json.phone || $json.email }}", "with": "leads", "limit": "1"}, creds=CRED_AMO,
             alwaysOutputData=True)
    code(wf, "Есть сделка в CRM?", (x, y + 60), r"""
// amoCRM отвечает 204 без тела, если ничего не нашлось
const c = $json._embedded?.contacts?.[0];
const leadId = c?._embedded?.leads?.[0]?.id;
return { json: { found: Boolean(leadId), deal: leadId ? { id: leadId, name: c.name, stage_title: 'в amoCRM', manager: '' } : null } };
""")
    wf.link("amoCRM: поиск контакта", "Есть сделка в CRM?")
    x, y = wf.replace("Дописать в сделку", "amoCRM: примечание")
    raw_http(wf, "amoCRM: примечание", (x, y), "POST", "=" + AMO + "/leads/{{ $json.deal.id }}/notes",
             body="={{ JSON.stringify([{ note_type: 'common', params: { text: 'Повторная заявка с сайта: ' + "
                  "($('Нормализация').item.json.message || 'без комментария') } }]) }}", creds=CRED_AMO)
    for n in wf.nodes:
        if n["name"] == "Менеджеру: повторная":
            n["parameters"]["text"] = n["parameters"]["text"].replace("$json.deal", "$('Есть сделка в CRM?').item.json.deal")
    # создание сделки с контактом одной операцией
    x, y = wf.replace("Сделка в CRM", "amoCRM: сделка + контакт", "Сделка в CRM")
    raw_http(wf, "amoCRM: сделка + контакт", (x, y - 100), "POST", "=" + AMO + "/leads/complex", creds=CRED_AMO, body=r"""={{ (l => JSON.stringify([{
  name: `${l.course || 'Заявка'} — ${l.name}`,
  pipeline_id: Number($env.AMO_PIPELINE_ID) || undefined,
  _embedded: {
    tags: [{ name: { hot: 'горячая', warm: 'тёплая', cold: 'холодная', spam: 'спам' }[l.temperature] }, { name: l.source }],
    contacts: [{ first_name: l.name, custom_fields_values: [
      ...(l.phone ? [{ field_code: 'PHONE', values: [{ value: l.phone, enum_code: 'WORK' }] }] : []),
      ...(l.email ? [{ field_code: 'EMAIL', values: [{ value: l.email, enum_code: 'WORK' }] }] : []),
    ] }],
  },
}]))($json) }}""")
    code(wf, "Сделка в CRM", (x, y + 80), DEAL_FROM_AI.replace("CRM_ID", "$json[0].id").replace(
        "CRM_URL", "`https://${$env.AMO_DOMAIN}/leads/detail/${$json[0].id}`"))
    wf.link("amoCRM: сделка + контакт", "Сделка в CRM")
    _alt_note(wf, "amoCRM", "Нужны переменные `AMO_DOMAIN` (например `school.amocrm.ru`) и, по желанию, `AMO_PIPELINE_ID`. "
              "Учётка «amoCRM» — Header Auth: `Authorization` = `Bearer <долгосрочный токен>` "
              "(amoCRM → Настройки → Интеграции → Создать интеграцию → Ключи и доступы).")
    return wf


def lead_machine_bitrix():
    wf = lead_machine()
    wf.key, wf.name = "lead-machine-bitrix24", "1b. Заявки → Битрикс24 (вариант схемы 1)"
    wf.tags = ["FlowHub", "Битрикс24"]
    _rehook(wf, "lead-bitrix24")
    B24 = "={{ $env.BITRIX_WEBHOOK.replace(/\\/$/, '') }}"
    x, y = wf.replace("Есть сделка в CRM?", "Битрикс24: поиск дубля", "Есть сделка в CRM?")
    raw_http(wf, "Битрикс24: поиск дубля", (x, y - 120), "POST", B24 + "/crm.duplicate.findbycomm.json",
             body="={{ JSON.stringify({ entity_type: 'LEAD', type: $json.phone ? 'PHONE' : 'EMAIL', "
                  "values: [$json.phone || $json.email] }) }}")
    code(wf, "Есть сделка в CRM?", (x, y + 60), r"""
const ids = $json.result?.LEAD ?? [];
const id = ids.length ? Math.max(...ids) : null;
return { json: { found: Boolean(id), deal: id ? { id, name: $('Нормализация').item.json.name, stage_title: 'в Битрикс24', manager: '' } : null } };
""")
    wf.link("Битрикс24: поиск дубля", "Есть сделка в CRM?")
    x, y = wf.replace("Дописать в сделку", "Битрикс24: комментарий")
    raw_http(wf, "Битрикс24: комментарий", (x, y), "POST", B24 + "/crm.timeline.comment.add.json",
             body="={{ JSON.stringify({ fields: { ENTITY_TYPE: 'lead', ENTITY_ID: $json.deal.id, "
                  "COMMENT: 'Повторная заявка с сайта: ' + ($('Нормализация').item.json.message || 'без комментария') } }) }}")
    for n in wf.nodes:
        if n["name"] == "Менеджеру: повторная":
            n["parameters"]["text"] = n["parameters"]["text"].replace("$json.deal", "$('Есть сделка в CRM?').item.json.deal")
    x, y = wf.replace("Сделка в CRM", "Битрикс24: новый лид", "Сделка в CRM")
    raw_http(wf, "Битрикс24: новый лид", (x, y - 100), "POST", B24 + "/crm.lead.add.json", body=r"""={{ (l => JSON.stringify({ fields: {
  TITLE: `${l.course || 'Заявка'} — ${l.name}`,
  NAME: l.name,
  SOURCE_ID: 'WEB',
  SOURCE_DESCRIPTION: l.form,
  COMMENTS: `${l.message}\n\nAI: ${l.summary}\nСледующий шаг: ${l.next_step}\nОценка: ${l.temperature}, ${l.score}/100`,
  PHONE: l.phone ? [{ VALUE: l.phone, VALUE_TYPE: 'WORK' }] : [],
  EMAIL: l.email ? [{ VALUE: l.email, VALUE_TYPE: 'WORK' }] : [],
  UTM_SOURCE: l.utm_source, UTM_MEDIUM: l.utm_medium, UTM_CAMPAIGN: l.utm_campaign,
}, params: { REGISTER_SONET_EVENT: 'Y' } }))($json) }}""")
    code(wf, "Сделка в CRM", (x, y + 80), DEAL_FROM_AI.replace("CRM_ID", "$json.result").replace(
        "CRM_URL", "`${new URL($env.BITRIX_WEBHOOK).origin}/crm/lead/details/${$json.result}/`"))
    wf.link("Битрикс24: новый лид", "Сделка в CRM")
    _alt_note(wf, "Битрикс24", "Нужна переменная `BITRIX_WEBHOOK` — адрес входящего вебхука "
              "(Битрикс24 → Разработчикам → Другое → Входящий вебхук, права «CRM»), например "
              "`https://school.bitrix24.ru/rest/1/abc123/`. Входящие вебхуки работают на платных тарифах.")
    return wf


def _rehook(wf, path):
    """Свой адрес вебхука и свои webhookId, чтобы вариант можно было включить рядом с основной схемой."""
    for n in wf.nodes:
        if "webhookId" in n:
            n["webhookId"] = nid(wf.key, n["name"])
        if n["type"] == "n8n-nodes-base.webhook":
            n["parameters"]["path"] = path
        n["id"] = nid(wf.key, "node-" + n["name"])


def _alt_note(wf, crm, text):
    for n in wf.nodes:
        if n["name"] == "Заметка: CRM и Telegram":
            n["parameters"]["content"] = (f"## 4. Сделка в {crm} и карточка менеджеру\n{text}\n\n"
                                          "Дальше всё как в основной схеме: карточка в чат продаж и строка в таблицу.")
        if n["name"] == "Заметка: дубли":
            n["parameters"]["content"] = n["parameters"]["content"].replace("в старую", f"примечанием в сделку {crm}")


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    files = {
        "00-errors.json": errors(),
        "01-lead-machine.json": lead_machine(),
        "02-daily-report.json": daily_report(),
        "03-abandoned-order.json": abandoned(),
        "04-site-monitor.json": monitoring(),
        "05-manager-buttons.json": buttons(),
    }
    alt = OUT.parent / "alternatives"
    alt.mkdir(exist_ok=True)
    for fname, wf in (("01a-lead-machine-amocrm.json", lead_machine_amocrm()),
                      ("01b-lead-machine-bitrix24.json", lead_machine_bitrix())):
        (alt / fname).write_text(json.dumps(wf.dump(), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"alternatives/{fname}")
    for fname, wf in files.items():
        (OUT / fname).write_text(json.dumps(wf.dump(), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"{fname}: {len([n for n in wf.nodes if not n['type'].endswith('stickyNote')])} узлов")


if __name__ == "__main__":
    main()
