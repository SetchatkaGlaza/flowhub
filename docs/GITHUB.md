# Публикация на GitHub

Репозиторий: **github.com/SetchatkaGlaza/flowhub**. Если его ещё нет, создайте пустой: github.com → **New repository** → имя `flowhub`, **Public**, без README, .gitignore и лицензии (они уже есть в проекте) → **Create repository**.

## 1. Залить код (Git Bash)

1. Распакуйте архив `D2_flowhub.zip`, например в `C:\Projects`. Получится папка `C:\Projects\flowhub`.
2. Откройте папку `flowhub`, кликните правой кнопкой по пустому месту → **Open Git Bash here**.
3. Вставьте команды по одной (вставка в Git Bash: `Shift + Insert`):

```bash
git init
git add .
git commit -m "FlowHub: автоматизация заявок на n8n + FastAPI"
git branch -M main
git remote add origin https://github.com/SetchatkaGlaza/flowhub.git
git push -u origin main
```

Если Git попросит войти, откроется окно браузера: нажмите **Sign in with your browser** и подтвердите.

Проверка: откройте страницу репозитория, должен показаться README с картинками. Через 5–7 минут во вкладке **Actions** появится зелёная галочка: прошли тесты, схемы совпали с генератором, собрался Docker-образ, поднялся весь стек с n8n и тестовая заявка дошла до CRM.

Дальнейшие правки заливаются тремя командами:

```bash
git add .
git commit -m "что поменяли"
git push
```

## 2. Оформить страницу репозитория

**Описание и темы.** На странице репозитория справа, у блока **About**, нажмите шестерёнку и заполните:

- **Description:**
  ```text
  Автоматизация заявок на n8n: сайт / Tilda → AI-оценка → сделка в CRM → Telegram с кнопками → Google Таблица. Плюс отчёт в 09:00 с графиком, брошенная оплата, мониторинг сайта и SSL. FastAPI-сервис, PostgreSQL, Docker, варианты для amoCRM и Битрикс24.
  ```
- **Website:** если включите страницу кейса (пункт 3) — `https://setchatkaglaza.github.io/flowhub/`.
- **Topics** (вводите по одной, после каждой Enter):
  ```text
  n8n n8n-workflow automation workflow-automation fastapi python postgresql docker telegram-bot openai llm crm amocrm bitrix24 google-sheets tilda lead-management
  ```
- Галочки **Releases**, **Packages** и **Deployments** можно снять.
- **Save changes**.

**Картинка для ссылок.** **Settings** → блок **Social preview** → **Edit** → **Upload an image** → `docs/github/social-preview.jpg`.

**Закрепить в профиле.** github.com/SetchatkaGlaza → **Customize your pins** → отметьте `flowhub` → **Save pins**.

## 3. Страница кейса (GitHub Pages)

В `docs/index.html` лежит лендинг кейса со скриншотами схем n8n. Чтобы он открывался по ссылке:

**Settings** → **Pages** → **Source:** Deploy from a branch → **Branch:** `main`, папка `/docs` → **Save**. Через минуту страница будет по адресу `https://setchatkaglaza.github.io/flowhub/`.

## 4. Что не попадёт в репозиторий

`.gitignore` уже настроен: не заливаются `.env` и `api/.env` (пароли и ключи), `__pycache__`, виртуальные окружения, база SQLite `api/data/`, временные файлы тестов и рабочие скриншоты `_gen/raw`. В репозиторий кладётся образец `.env.example`.

Перед первым `git push` проверьте командой `git status`, что в списке нет `.env`.

**Попадают специально:**

- `n8n/workflows` и `n8n/alternatives` — схемы в JSON для импорта, в них нет ключей (это проверяет тест);
- `docs/screenshots`, `docs/kwork`, `docs/github` — картинки для README, лендинга и портфолио;
- `_gen/fonts` — шрифт Manrope (лицензия OFL) для слайдов.

## 5. Автотесты на GitHub (CI)

`.github/workflows/ci.yml` запускается сам при каждом `git push`:

- 33 теста API и схем на Python 3.12;
- пересборка схем генератором и сверка с JSON в репозитории;
- `docker compose config`, сборка образа API;
- запуск PostgreSQL, API и n8n, автонастройка (`setup`), заявка через вебхук n8n → проверка, что сделка появилась в CRM.

Ключи и токены для CI не нужны: работают демо-двойники. Значок статуса уже стоит в README под заголовком.

## 6. Если захотите живое демо

Нужен VPS от 2 ГБ памяти с Docker и два поддомена (CRM и n8n). Порядок — в [DEPLOY.md](DEPLOY.md).

Для публичного демо оставьте `DEMO_MODE=true` и не задавайте `TELEGRAM_BOT_TOKEN`, `LLM_API_KEY` и `SMTP_HOST`: иначе посетители смогут слать сообщения в ваш Telegram и тратить ваш баланс нейросети. Поменяйте `ADMIN_PASSWORD` и `N8N_OWNER_PASSWORD`. Сам n8n в публичном демо лучше не открывать: роль «только просмотр» есть лишь в платных версиях n8n, поэтому схемы показывайте скриншотами и страницей кейса.
