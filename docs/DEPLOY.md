# Запуск на сервере

## Сервер

VPS с 2 ГБ памяти и 20 ГБ диска: n8n занимает около 500 МБ, PostgreSQL и API — ещё 300 МБ. Подойдёт любой хостинг с Ubuntu 22.04/24.04 и Docker.

```bash
curl -fsSL https://get.docker.com | sh
git clone https://github.com/SetchatkaGlaza/flowhub.git /opt/flowhub
cd /opt/flowhub
cp .env.example .env
nano .env
```

В `.env` обязательно поменяйте:

```ini
N8N_ENCRYPTION_KEY=...   # openssl rand -hex 24 — сохраните, без него учётки n8n не расшифровать
SECRET_KEY=...           # openssl rand -hex 32
POSTGRES_PASSWORD=...
ADMIN_PASSWORD=...
N8N_OWNER_PASSWORD=...
API_KEY=...              # openssl rand -hex 16
```

## Домены и HTTPS

Нужны два поддомена с A-записью на IP сервера, например `crm.mayak-school.ru` и `n8n.mayak-school.ru`. Проще всего поставить перед контейнерами Caddy — он сам получит сертификаты Let's Encrypt.

`/etc/caddy/Caddyfile`:

```
crm.mayak-school.ru {
    reverse_proxy 127.0.0.1:8000
}

n8n.mayak-school.ru {
    reverse_proxy 127.0.0.1:5678
}
```

```bash
apt install -y caddy && systemctl reload caddy
```

В `.env`:

```ini
PUBLIC_URL=https://crm.mayak-school.ru
N8N_PUBLIC_URL=https://n8n.mayak-school.ru
N8N_WEBHOOK_URL=https://n8n.mayak-school.ru/
N8N_HOST=n8n.mayak-school.ru
N8N_PROTOCOL=https
N8N_SECURE_COOKIE=true
```

Чтобы порты 8000 и 5678 не были видны снаружи, откройте в файрволе только 22, 80 и 443 (`ufw allow 22,80,443/tcp && ufw enable`). Docker публикует порты в обход ufw, поэтому в `docker-compose.yml` можно также заменить `"8000:8000"` на `"127.0.0.1:8000:8000"` и так же для 5678.

## Запуск

```bash
docker compose up -d
docker compose logs -f setup     # «готово: 6 схем»
```

Для боевого режима без демо-данных: `DEMO_MODE=false`, `DEMO_SEED=false`, плюс ключи Telegram, нейросети и почты (см. [INTEGRATIONS.md](INTEGRATIONS.md)). Сделать это лучше до первого запуска: история демо-сделок создаётся один раз в пустой базе.

## Резервные копии

Всё состояние — в PostgreSQL (базы `n8n` и `flowhub`) и в `N8N_ENCRYPTION_KEY`.

```bash
# каждую ночь в 03:00, хранить 14 дней
cat > /etc/cron.d/flowhub-backup <<'EOF'
0 3 * * * root cd /opt/flowhub && mkdir -p backups && docker compose exec -T postgres pg_dumpall -U flowhub | gzip > backups/$(date +\%F).sql.gz && find backups -name '*.sql.gz' -mtime +14 -delete
EOF
```

Восстановление: `gunzip -c backups/2026-12-01.sql.gz | docker compose exec -T postgres psql -U flowhub -d postgres`.

Схемы дополнительно можно выгружать в git: `docker compose exec n8n n8n export:workflow --all --output=/home/node/.n8n/export.json`.

## Обновление

**n8n:** поменяйте `N8N_VERSION` в `.env` и выполните `docker compose pull n8n && docker compose up -d n8n`. Перед обновлением на мажорную версию сделайте резервную копию и прочитайте заметки о выпуске n8n.

**FlowHub:** `git pull && docker compose build api && docker compose up -d && docker compose run --rm setup`. Внимание: `setup` перезаписывает схемы с теми же именами версиями из репозитория. Если заказчик правил схему в редакторе — сначала выгрузите её или переименуйте.

## Если что-то не работает

| Признак | Что проверить |
|---|---|
| `setup` пишет «n8n не ответил» | `docker compose logs n8n`; при первом запуске миграции базы идут до минуты |
| Заявка с Tilda не приходит | n8n → схема 1 → Executions. Нет запусков — проверьте адрес вебхука и что схема включена (Published) |
| Кнопки в Telegram не реагируют | `N8N_WEBHOOK_URL` должен быть HTTPS; выключите и включите схему 5 |
| Ошибка «Credentials could not be decrypted» | `N8N_ENCRYPTION_KEY` поменялся после первого запуска; верните старый |
| Отчёт не пришёл в 09:00 | `TZ` в `.env`; схема 2 включена; в Executions видна ошибка |

Все ошибки схем приходят в чат «Тех. алерты» (схема 0).
