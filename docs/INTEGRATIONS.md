# Подключение настоящих сервисов

Каждый сервис включается отдельно, остальные продолжают работать на демо-двойниках. Порядок одинаковый:

1. Впишите значения в `.env`.
2. Примените: `docker compose up -d` (пересоздаст n8n с новыми переменными), затем `docker compose run --rm setup` (обновит учётки n8n).
3. Отправьте тестовую заявку и откройте n8n → схема → **Executions**.

Схемы при этом не меняются: n8n берёт адреса и ключи из учёток и переменных.

## Telegram

1. В Telegram откройте @BotFather → `/newbot` → придумайте имя и адрес. Скопируйте токен вида `7123456789:AAE…`.
2. Создайте три группы (или одну на всё): «Продажи», «Руководитель», «Тех. алерты». Добавьте в них бота.
3. Узнайте `chat_id` групп: напишите в группе любое сообщение и откройте `https://api.telegram.org/bot<ТОКЕН>/getUpdates`. Ищите `"chat":{"id":-100…`.
4. В `.env`:
   ```ini
   TELEGRAM_BOT_TOKEN=7123456789:AAE...
   TG_SALES_CHAT=-1001234567890
   TG_OWNER_CHAT=-1001234567891
   TG_ALERTS_CHAT=-1001234567892
   ```
5. Для кнопок «Беру в работу» Telegram должен достучаться до n8n по HTTPS. Укажите публичный адрес: `N8N_WEBHOOK_URL=https://n8n.ваш-домен.ru/` (см. [DEPLOY.md](DEPLOY.md)). После `setup` выключите и включите схему 5, чтобы n8n заново зарегистрировал вебхук бота.

Сообщения без кнопок (отчёт, алерты) работают и без HTTPS.

## Нейросеть

Подойдёт любой сервис с OpenAI-совместимым API (`/v1/chat/completions`):

| Сервис | `LLM_BASE_URL` | Модель (узел «Модель») |
|---|---|---|
| OpenAI | `https://api.openai.com/v1` | `gpt-4o-mini` |
| DeepSeek | `https://api.deepseek.com/v1` | `deepseek-chat` |
| OpenRouter | `https://openrouter.ai/api/v1` | `openai/gpt-4o-mini` и др. |
| Свой сервер Ollama | `http://ollama:11434/v1` | `qwen2.5:7b` и др. |

```ini
LLM_API_KEY=sk-...
LLM_BASE_URL=https://api.deepseek.com/v1
```

После `setup` откройте схему 1 → узел «Модель» → поле **Model** и впишите модель сервиса. Модель должна поддерживать JSON-ответ (`response_format: json_object`); если не поддерживает, в узле «Модель» → **Options** уберите **Response Format** — разбор ответа и так достаёт JSON из текста.

Нейросеть получает имя, курс, текст заявки, источник и признаки «есть телефон / e-mail». Сам телефон и e-mail не передаются.

## Почта

```ini
SMTP_HOST=smtp.yandex.ru
SMTP_PORT=465
SMTP_USER=hello@ваш-домен.ru
SMTP_PASSWORD=пароль-приложения
SMTP_SECURE=true
```

Для Яндекс 360 и Mail.ru нужен пароль приложения, а не пароль от ящика. Адрес отправителя — в схеме 3, узел «Письмо клиенту», поле **From Email**. Текст письма — там же, поле **HTML**.

## Google Таблица

1. Создайте таблицу, назовите лист **Заявки** и впишите в первую строку заголовки:
   `Дата | Сделка | Имя | Телефон | E-mail | Курс | Источник | UTM | Оценка | Балл | Резюме AI`
2. ID таблицы — часть адреса между `/d/` и `/edit`. Впишите в `GOOGLE_SHEET_ID`.
3. В [Google Cloud Console](https://console.cloud.google.com/) создайте проект, включите **Google Sheets API** и **Google Drive API**, затем **APIs & Services → Credentials → Create credentials → OAuth client ID** (тип Web application). В **Authorized redirect URIs** добавьте `https://n8n.ваш-домен.ru/rest/oauth2-credential/callback` (или `http://localhost:5678/rest/oauth2-credential/callback` при работе на своём компьютере).
4. Впишите `GOOGLE_CLIENT_ID` и `GOOGLE_CLIENT_SECRET`, выполните `setup`.
5. В n8n откройте **Credentials → Google Таблицы → Sign in with Google** и разрешите доступ.

Пока `GOOGLE_SHEET_ID` пуст, строки пишутся в демо-таблицу CRM.

## Tilda

1. Tilda → **Настройки сайта → Формы → Webhook**.
2. Адрес: `https://n8n.ваш-домен.ru/webhook/lead`. Tilda отправит проверочный запрос `test=test`, схема ответит `ok`.
3. В форме на странице: **Контент → Получатели данных** — отметьте этот вебхук.
4. Имена полей: `Name`, `Phone`, `Email`, `Comment`, `Course` (необязательно). Скрытые поля `utm_source`, `utm_medium`, `utm_campaign` Tilda заполняет сама, если включена передача UTM.

Свой сайт, квиз или лид-форма VK шлют на тот же адрес JSON с полями `name`, `phone`, `email`, `message`, `course`, `source`.

## Магазин и оплаты (схема 3)

WooCommerce: **Настройки → Дополнительно → Webhooks → Добавить**: тема «Заказ создан», адрес `https://n8n.ваш-домен.ru/webhook/order`. Статус оплаты схема спрашивает у CRM (`GET /api/orders/{id}`); у себя отметку об оплате ставьте через `POST /api/orders/{id}/pay` или замените узел «Статус заказа» на запрос к API магазина.

Для GetCourse, Продамуса, Tilda-магазина поменяйте узел «Заказ из WooCommerce» — он переводит заказ в общий вид: номер, имя, телефон, e-mail, курс, сумма, ссылка на оплату.

## amoCRM (схема 1a)

1. amoCRM → **Настройки → Интеграции → Создать интеграцию → Внешняя интеграция**. Права: доступ к данным аккаунта. Сохраните.
2. В интеграции → вкладка **Ключи и доступы** → **Долгосрочный токен** → сгенерируйте.
3. В `.env`:
   ```ini
   AMO_DOMAIN=school.amocrm.ru
   AMO_TOKEN=eyJ0eXAiOiJKV1Qi...
   AMO_PIPELINE_ID=        # пусто — основная воронка
   ```
4. `docker compose up -d && docker compose run --rm setup`.
5. В n8n выключите схему 1, включите «1a. Заявки → amoCRM». Адрес вебхука для форм: `/webhook/lead-amocrm`.

## Битрикс24 (схема 1b)

1. Битрикс24 → **Разработчикам → Другое → Входящий вебхук**. Права: **CRM**. Скопируйте адрес вида `https://school.bitrix24.ru/rest/1/abc123def456/`.
2. В `.env`: `BITRIX_WEBHOOK=https://school.bitrix24.ru/rest/1/abc123def456/`.
3. `docker compose up -d`, в n8n выключите схему 1 и включите «1b. Заявки → Битрикс24». Адрес для форм: `/webhook/lead-bitrix24`.

Входящие вебхуки и REST API доступны на платных тарифах Битрикс24.

## Мониторинг

```ini
MONITOR_URLS=https://mayak-school.ru|Сайт,https://lk.mayak-school.ru|Личный кабинет
MONITOR_SSL_HOSTS=mayak-school.ru,lk.mayak-school.ru
```

Частота — узел «Каждые 5 минут» в схеме 4.
