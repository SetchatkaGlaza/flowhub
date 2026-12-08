# Разработка

## Без Docker

Нужны Python 3.11+, Node.js 22+ для n8n и PostgreSQL (для API подойдёт и SQLite).

```bash
# API
cd api
python -m venv .venv && . .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
uvicorn app.main:app --reload --port 8000           # SQLite в api/data/flowhub.db
```

Переменные API (файл `api/.env` или окружение):

| Переменная | По умолчанию | Что это |
|---|---|---|
| `DATABASE_URL` | `sqlite+aiosqlite:///./data/flowhub.db` | для PostgreSQL: `postgresql+asyncpg://user:pass@host:5432/flowhub` |
| `API_KEY` | `demo-api-key` | ключ для n8n, заголовок `X-Api-Key` |
| `ADMIN_LOGIN`, `ADMIN_PASSWORD` | `admin`, `admin123` | вход в CRM |
| `SECRET_KEY` | демо-значение | подпись cookie, поменяйте |
| `PUBLIC_URL` | `http://localhost:8000` | ссылки на CRM и оплату в сообщениях |
| `N8N_URL` | `http://localhost:5678` | ссылки «открыть в n8n» |
| `N8N_INTERNAL_URL` | `http://localhost:5678` | куда API шлёт заявки с демо-сайта и нажатия демо-кнопок |
| `DEMO_MODE` | `true` | двойники Telegram (`/tg`), нейросети (`/v1`), SMTP (порт 2525) |
| `DEMO_SEED` | `true` | история за 2 недели в пустой базе |
| `DATA_DIR` | `./data` | картинки, отправленные в демо-Telegram |

```bash
# n8n
npx n8n@2.49.9 start
```

Для n8n задайте те же переменные, что в блоке `x-n8n-env` файла `docker-compose.yml`, с адресом API `FLOWHUB_API=http://localhost:8000`. Затем:

```bash
N8N_URL=http://localhost:5678 FLOWHUB_API=http://localhost:8000 SMTP_MOCK_HOST=127.0.0.1 \
  python scripts/n8n_setup.py
```

## Тесты

```bash
cd api && python -m pytest -q
```

33 теста, около 2 секунд, база — временный SQLite:

- `test_qualify.py` — демо-оценка заявок (горячие, тёплые, холодные, спам, скрытые контакты) и нормализация телефона;
- `test_api.py` — ключ API, сделки по оценкам, дубли, «Беру в работу», заказы, отчёт и график, демо-таблица, двойники Telegram и OpenAI, вход в CRM;
- `test_workflows.py` — каждая схема: имена и id узлов уникальны, связи ведут на существующие узлы, нет неподключённых узлов, учётки только известные, в JSON нет токенов и ключей.

CI (`.github/workflows/ci.yml`) дополнительно пересобирает схемы и сверяет с репозиторием, собирает Docker-образ, поднимает весь стек, выполняет `setup` и прогоняет заявку через n8n до сделки в CRM.

## API

Swagger: http://localhost:8000/docs. Методы для n8n требуют заголовок `X-Api-Key`.

| Метод | Что делает |
|---|---|
| `GET /api/deals/find?phone=&email=` | открытая сделка с этим контактом за 30 дней |
| `POST /api/deals` | новая сделка из заявки с AI-оценкой |
| `GET/PATCH /api/deals/{id}` | сделка; смена этапа и менеджера, время «взял в работу» |
| `POST /api/deals/{id}/events` | запись в историю (повторная заявка, комментарий) |
| `POST /api/orders`, `GET /api/orders/{id}` | заказ из магазина и его статус |
| `POST /api/orders/{id}/reminded`, `/pay` | отметка «напомнили», оплата |
| `GET /api/reports/daily?date=` | цифры для утреннего отчёта |
| `GET /api/reports/daily.png?date=` | график за неделю |
| `POST/GET /api/sheets/{sheet}/rows` | демо-таблица |
| `GET /api/tools/ssl?host=` | срок SSL-сертификата |

## Генератор схем

`scripts/build_workflows.py` описывает все схемы кодом: узлы, связи, заметки, раскладку. Узлы получают стабильные id (`uuid5` от имени схемы и узла), поэтому повторная сборка не меняет файлы.

```bash
python scripts/build_workflows.py
```

Порядок работы: правка в генераторе → сборка → `n8n_setup.py` → проверка в n8n → тесты → коммит вместе с JSON.

## Скриншоты и слайды

```bash
python _gen/shots_n8n.py 1                  # холст схемы «1. …» (Playwright, n8n должен работать)
python _gen/shots_n8n.py exec:<wfId>:<execId>
python _gen/shots_crm.py                    # CRM и демо-страницы
python _gen/make_kwork.py                   # слайды docs/kwork и docs/github/social-preview.jpg
```
