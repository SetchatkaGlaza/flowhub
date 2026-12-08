<div align="center">

<img src="docs/github/social-preview.jpg" alt="FlowHub: заявки с сайта → AI → CRM → Telegram на n8n" width="100%">

# FlowHub

**Автоматизация заявок на n8n: форма на сайте → AI-оценка → сделка в CRM → Telegram → таблица за 3 секунды**

Все процессы собраны в n8n наглядными схемами: владелец видит их целиком и может поменять текст сообщения или условие без программиста.<br>
Сложные расчёты (дубли, отчёты с графиками, проверка SSL) вынесены в небольшой сервис на Python.

[![CI](https://github.com/SetchatkaGlaza/flowhub/actions/workflows/ci.yml/badge.svg)](https://github.com/SetchatkaGlaza/flowhub/actions/workflows/ci.yml)
![n8n](https://img.shields.io/badge/n8n-2.49-EA4B71?logo=n8n&logoColor=white)
![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-17-4169E1?logo=postgresql&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-compose-2496ED?logo=docker&logoColor=white)
![Tests](https://img.shields.io/badge/тесты-33%20passed-2ea44f)
![License](https://img.shields.io/badge/license-MIT-blue)

[Что это](#что-это) ·
[Схемы](#схемы-n8n) ·
[Скриншоты](#скриншоты) ·
[Быстрый старт](#быстрый-старт) ·
[Подключение](#подключение-настоящих-сервисов) ·
[Как устроено](#как-устроено) ·
[Документация](#документация)

</div>

---

## Что это

Пример — онлайн-школа «Маяк» (вымышленная), которая продаёт курсы по IT-профессиям. Заявки приходят с Tilda, из квиза и лид-форм VK, а оплаты из интернет-магазина. Пока менеджер вручную переносит заявку в CRM и решает, кому звонить первым, горячий клиент уже записался в другую школу.

FlowHub делает это за секунду:

1. **Принимает заявку** с любой формы: Tilda, свой сайт, квиз, лид-формы VK. Приводит телефон к виду `+7…`, проверяет дубль за 30 дней.
2. **Оценивает её нейросетью:** горячая, тёплая, холодная или спам, балл от 0 до 100, короткая сводка «что хочет клиент» и следующий шаг для менеджера.
3. **Создаёт сделку в CRM** со всей историей, UTM-метками и ссылкой на запуск в n8n.
4. **Присылает карточку в Telegram** чату продаж с кнопками «Беру в работу», «Отказ», «Спам». Нажатие сразу меняет сделку в CRM, второй менеджер увидит «уже взял коллега».
5. **Дописывает строку в Google Таблицу** для руководителя.

Ещё четыре схемы вокруг этого: отчёт руководителю в 09:00 с графиком, письмо и напоминание менеджеру о неоплаченном заказе, мониторинг сайта и SSL раз в 5 минут, сообщение об ошибке любой схемы.

**Телефон и e-mail клиента нейросеть не получает:** только «есть телефон / есть e-mail», курс, текст заявки и UTM. Персональные данные остаются в вашей базе (152-ФЗ).

**Работает сразу после `docker compose up`, без ключей.** Внутри демо-двойники внешних сервисов, которые отвечают на те же запросы, что настоящие:

| Двойник | Где смотреть | Что заменяет |
|---|---|---|
| **Telegram Bot API** | CRM → Telegram | три чата: продажи, руководитель, тех. алерты. Кнопки под карточками работают |
| **Нейросеть** (OpenAI API) | узел «Модель» в n8n | оценка заявки по правилам, тот же формат JSON, что у GPT |
| **Почта** (SMTP) | CRM → Почта | письма, которые отправил узел Send Email |
| **Google Таблица** | CRM → Таблица | те же строки, что ушли бы в Google Sheets |

Вписали токен бота, ключ нейросети или почту в `.env`, и n8n пойдёт в настоящий сервис. Схемы при этом не меняются. Схемы для **amoCRM** и **Битрикс24** лежат рядом, если у клиента своя CRM.

<div align="center">
  <img src="docs/screenshots/n8n-run-lead.webp" alt="Схема заявок в n8n после запуска: все узлы с зелёными галочками" width="900">
</div>

## Схемы n8n

Готовые JSON в [`n8n/workflows`](n8n/workflows): импортируются автоматически (сервис `setup`) или вручную через **Import from file**.

| № | Схема | Запуск | Что делает |
|---|---|---|---|
| 1 | **Заявки: сайт → AI → CRM → Telegram → таблица** | вебхук `/webhook/lead` | 24 узла: нормализация, дубли, AI-оценка, сделка, карточка по оценке, строка в таблицу |
| 2 | **Ежедневный отчёт в 09:00** | расписание + кнопка | заявки за вчера по оценкам и источникам, время реакции менеджеров, оплаты, график за неделю |
| 3 | **Брошенная оплата** | вебхук `/webhook/order` (формат WooCommerce) | ждёт час; не оплачено — письмо клиенту с суммой в рассрочку и сообщение менеджеру |
| 4 | **Мониторинг сайта и SSL** | каждые 5 минут | «упал» и «снова работает» без повторов каждые 5 минут, предупреждение за 14 дней до конца сертификата |
| 5 | **Кнопки менеджера** | Telegram Trigger | «Беру в работу» / «Отказ» / «Спам»: обновляет сделку, перерисовывает карточку, отвечает всплывашкой |
| 0 | **Ошибки схем → Telegram** | Error Trigger | название схемы, узел, текст ошибки и ссылка на запуск в тех. чат |
| 1a | Заявки → **amoCRM** | `/webhook/lead-amocrm` | то же, что 1, но сделка и контакт через `leads/complex`, дубли — поиск контакта |
| 1b | Заявки → **Битрикс24** | `/webhook/lead-bitrix24` | лид через входящий вебхук `crm.lead.add`, дубли — `crm.duplicate.findbycomm` |

Схемы 1a и 1b импортируются выключенными. Подробно про каждый узел: [docs/WORKFLOWS.md](docs/WORKFLOWS.md).

## Скриншоты

<table>
<tr>
<td width="50%"><img src="docs/screenshots/telegram-sales.webp" alt="Карточки заявок в Telegram с кнопками"><br><sub><b>Telegram, чат продаж.</b> Горячая заявка с AI-сводкой, после «Беру в работу» карточка перерисована</sub></td>
<td width="50%"><img src="docs/screenshots/crm-deal.webp" alt="Сделка в CRM"><br><sub><b>Сделка в CRM.</b> AI-оценка, сообщение из формы, история, UTM и ссылка на запуск n8n</sub></td>
</tr>
<tr>
<td><img src="docs/screenshots/telegram-report.webp" alt="Отчёт руководителю"><br><sub><b>Отчёт в 09:00.</b> График за неделю рисует Python (matplotlib), n8n отправляет</sub></td>
<td><img src="docs/screenshots/crm-pipeline.webp" alt="Воронка сделок"><br><sub><b>Воронка.</b> Сделки создаёт n8n, менеджер двигает по этапам</sub></td>
</tr>
<tr>
<td><img src="docs/screenshots/n8n-abandoned-order.webp" alt="Схема брошенной оплаты"><br><sub><b>Брошенная оплата</b> в редакторе n8n</sub></td>
<td><img src="docs/screenshots/mail.webp" alt="Письмо о неоплаченном заказе"><br><sub><b>Письмо клиенту</b> с суммой и рассрочкой, кнопка ведёт на оплату</sub></td>
</tr>
<tr>
<td><img src="docs/screenshots/n8n-site-monitor.webp" alt="Мониторинг"><br><sub><b>Мониторинг сайта и SSL</b>: состояние хранится, алерт только при смене</sub></td>
<td><img src="docs/screenshots/telegram-alerts.webp" alt="Тех. алерты"><br><sub><b>Тех. алерты:</b> «не открывается» и «снова работает» с временем простоя</sub></td>
</tr>
<tr>
<td><img src="docs/screenshots/n8n-lead-machine-bitrix24.webp" alt="Вариант для Битрикс24"><br><sub><b>Вариант для Битрикс24:</b> те же шаги, другие узлы CRM</sub></td>
<td><img src="docs/screenshots/sheet.webp" alt="Таблица заявок"><br><sub><b>Таблица</b> — демо вместо Google Sheets</sub></td>
</tr>
</table>

Все скриншоты: [docs/screenshots](docs/screenshots).

## Быстрый старт

Нужен Docker с Compose v2 и 2 ГБ свободной памяти.

```bash
git clone https://github.com/SetchatkaGlaza/flowhub.git
cd flowhub
cp .env.example .env        # поменяйте N8N_ENCRYPTION_KEY и SECRET_KEY
docker compose up -d
docker compose logs -f setup   # дождитесь «готово: 6 схем»
```

| Что | Адрес | Вход |
|---|---|---|
| CRM, демо-Telegram, почта, таблица, пульт | http://localhost:8000 | `admin` / `admin123` |
| n8n | http://localhost:5678 | `admin@mayak-school.ru` / `FlowHub2026` |
| Сайт школы с формой | http://localhost:8000/demo/landing | — |
| API (Swagger) | http://localhost:8000/docs | заголовок `X-Api-Key` |

**Что попробовать:**

1. Оставьте заявку на сайте школы и откройте CRM → Telegram: карточка появится через секунду.
2. Нажмите «Беру в работу» — сделка в CRM перейдёт в этап «В работе» с вашим именем.
3. Отправьте ту же заявку ещё раз: новой сделки не будет, придёт «повторная заявка».
4. На пульте: «Отправить отчёт», «Создать заказ без оплаты» (для демо пауза — `CART_WAIT_MINUTES`), «Уронить платформу» и «Проверить сейчас».
5. Откройте n8n → любая схема → **Executions**: видно, какие данные прошли через каждый узел.

Без Docker (для разработки): PostgreSQL или SQLite для API, n8n отдельно — см. [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md).

## Подключение настоящих сервисов

Все ключи задаются в `.env`, после правки — `docker compose up -d && docker compose run --rm setup`. Пошагово: [docs/INTEGRATIONS.md](docs/INTEGRATIONS.md).

| Сервис | Переменные | Где взять |
|---|---|---|
| Telegram | `TELEGRAM_BOT_TOKEN`, `TG_SALES_CHAT`, `TG_OWNER_CHAT`, `TG_ALERTS_CHAT` | @BotFather; бота добавить в чаты. Для кнопок нужен HTTPS-адрес n8n в `N8N_WEBHOOK_URL` |
| Нейросеть | `LLM_API_KEY`, `LLM_BASE_URL` | любой OpenAI-совместимый API: OpenAI, DeepSeek, YandexGPT через шлюз, свой Ollama |
| Почта | `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD` | Яндекс 360, Mail.ru, Unisender Go и т.п. |
| Google Таблица | `GOOGLE_SHEET_ID`, `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET` | OAuth-клиент в Google Cloud, затем **Connect** в учётке n8n |
| Tilda | — | Настройки сайта → Формы → Webhook: `https://n8n.ваш-домен.ru/webhook/lead` |
| amoCRM | `AMO_DOMAIN`, `AMO_TOKEN`, `AMO_PIPELINE_ID` | интеграция → долгосрочный токен; включить схему 1a вместо 1 |
| Битрикс24 | `BITRIX_WEBHOOK` | входящий вебхук с правами CRM; включить схему 1b вместо 1 |

`DEMO_MODE=false` отключает двойники Telegram, нейросети и почты (тогда ключи этих сервисов обязательны), `DEMO_SEED=false` — демо-историю за 2 недели.

## Как устроено

```mermaid
flowchart LR
    T[Tilda / сайт / квиз / VK] -->|вебхук| N1
    subgraph n8n
      N1[1. Заявки] --> AI{{AI-оценка}}
      N5[5. Кнопки]
      N2[2. Отчёт 09:00]
      N3[3. Брошенная оплата]
      N4[4. Мониторинг]
      N0[0. Ошибки]
    end
    AI --> API[(FlowHub API<br>CRM · PostgreSQL)]
    N1 --> TG[Telegram]
    N1 --> GS[Google Таблица]
    TG -->|нажатие кнопки| N5 --> API
    N2 -->|цифры и график| API
    N3 --> MAIL[Почта] & TG
    N4 -->|SSL| API
    N4 & N0 --> TG
```

**Где n8n, а где Python.** В n8n то, что владелец захочет менять сам: порядок шагов, тексты сообщений, условия, расписание. В Python — то, что в узлах n8n получается громоздким и плохо тестируется: поиск дублей по нормализованному телефону, агрегаты для отчёта и график, проверка срока SSL, хранение сделок. Узлы ходят в API обычными HTTP-запросами с ключом `X-Api-Key`.

| Каталог | Что внутри |
|---|---|
| `n8n/workflows` | 6 схем в JSON, `n8n/alternatives` — варианты для amoCRM и Битрикс24 |
| `scripts/build_workflows.py` | генератор схем: одна правка — все JSON пересобраны, CI сверяет их с репозиторием |
| `scripts/n8n_setup.py` | владелец n8n, учётки, импорт, обработчик ошибок, включение. Повторный запуск безопасен |
| `api/app` | FastAPI: CRM, отчёты, инструменты, демо-двойники, веб-интерфейс на Jinja |
| `api/tests` | 33 теста: оценка заявок, API, целостность схем (связи, учётки, нет секретов) |
| `docker-compose.yml` | PostgreSQL 17 (базы `n8n` и `flowhub`), n8n, API, одноразовый `setup` |

Время: форма получает ответ за 70–190 мс, вся схема заявки проходит за 0,2–1,5 с.

## Документация

- [docs/WORKFLOWS.md](docs/WORKFLOWS.md) — каждая схема по узлам, что и где поменять
- [docs/INTEGRATIONS.md](docs/INTEGRATIONS.md) — Telegram, нейросеть, почта, Google Таблицы, Tilda, amoCRM, Битрикс24
- [docs/DEPLOY.md](docs/DEPLOY.md) — сервер, домены, HTTPS, резервные копии, обновление n8n
- [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md) — запуск без Docker, тесты, генератор схем, API
- [docs/index.html](docs/index.html) — лендинг кейса для GitHub Pages
- [docs/KWORK.md](docs/KWORK.md) и [docs/GITHUB.md](docs/GITHUB.md) — материалы для портфолио

## Лицензия

MIT. «Маяк» — вымышленная школа, все имена и телефоны в демо сгенерированы.
# flowhub
