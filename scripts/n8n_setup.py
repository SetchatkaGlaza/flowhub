"""Настраивает n8n «под ключ»: владелец, учётные данные, схемы, обработчик ошибок, включение.

Запускается один раз после старта n8n (в Docker это сервис `setup`), повторный запуск
безопасен: учётки и схемы обновляются по имени, история запусков сохраняется.

    python scripts/n8n_setup.py            # всё
    python scripts/n8n_setup.py --no-activate

Переменные окружения: см. .env.example (N8N_*, TELEGRAM_*, LLM_*, SMTP_*).
"""

import argparse
import json
import os
import sys
import time
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parent.parent
WORKFLOWS = ROOT / "n8n" / "workflows"
ALTERNATIVES = ROOT / "n8n" / "alternatives"  # amoCRM / Битрикс24: импортируются выключенными


def env(name: str, default: str = "") -> str:
    return os.environ.get(name, default).strip()


N8N = env("N8N_URL", "http://localhost:5678").rstrip("/")
API_FOR_N8N = env("FLOWHUB_API", "http://localhost:8000").rstrip("/")  # адрес API изнутри n8n
OWNER = {
    "email": env("N8N_OWNER_EMAIL", "admin@mayak-school.ru"),
    "password": env("N8N_OWNER_PASSWORD", "FlowHub2026"),
    "firstName": env("N8N_OWNER_FIRST_NAME", "Админ"),
    "lastName": env("N8N_OWNER_LAST_NAME", "Маяк"),
}


def credentials() -> list[dict]:
    """Демо-двойники по умолчанию; настоящие сервисы — если заданы их переменные."""
    smtp_mock_host = env("SMTP_MOCK_HOST", API_FOR_N8N.split("//")[-1].split(":")[0])
    tg_token = env("TELEGRAM_BOT_TOKEN")
    llm_key = env("LLM_API_KEY")
    smtp_host = env("SMTP_HOST")
    return [
        {"name": "FlowHub API", "type": "httpHeaderAuth",
         "data": {"name": "X-Api-Key", "value": env("API_KEY", "demo-api-key")}},
        {"name": "Telegram-бот", "type": "telegramApi",
         "data": {"accessToken": tg_token or "123456:demo-token",
                  "baseUrl": "https://api.telegram.org" if tg_token else f"{API_FOR_N8N}/tg"}},
        {"name": "Нейросеть (OpenAI-совместимый API)", "type": "openAiApi",
         "data": {"apiKey": llm_key or "demo", "url": env("LLM_BASE_URL", "https://api.openai.com/v1") if llm_key
                  else f"{API_FOR_N8N}/v1", "header": False}},
        {"name": "Почта (SMTP)", "type": "smtp",
         "data": ({"host": smtp_host, "port": int(env("SMTP_PORT", "465")), "user": env("SMTP_USER"),
                   "password": env("SMTP_PASSWORD"), "secure": env("SMTP_SECURE", "true") == "true",
                   "disableStartTls": False}
                  if smtp_host else
                  {"host": smtp_mock_host, "port": int(env("SMTP_MOCK_PORT", "2525")), "user": "demo",
                   "password": "demo", "secure": False, "disableStartTls": True})},
        {"name": "Google Таблицы", "type": "googleSheetsOAuth2Api",
         "data": {"clientId": env("GOOGLE_CLIENT_ID", "впишите-client-id"),
                  "clientSecret": env("GOOGLE_CLIENT_SECRET", "впишите-client-secret")}},
        {"name": "amoCRM", "type": "httpHeaderAuth",
         "data": {"name": "Authorization", "value": f"Bearer {env('AMO_TOKEN', 'впишите-долгосрочный-токен')}"}},
    ]


def log(msg: str) -> None:
    print(f"[n8n-setup] {msg}", flush=True)


def wait_ready(c: httpx.Client, timeout: int = 300) -> None:
    t0 = time.time()
    while time.time() - t0 < timeout:
        try:
            if c.get("/healthz").status_code == 200:
                return
        except httpx.HTTPError:
            pass
        time.sleep(2)
    sys.exit(f"n8n не ответил за {timeout} с: {N8N}")


def login(c: httpx.Client) -> None:
    s = c.get("/rest/settings").json()["data"]
    if s.get("userManagement", {}).get("showSetupOnFirstLoad"):
        r = c.post("/rest/owner/setup", json=OWNER)
        r.raise_for_status()
        log(f"создан владелец {OWNER['email']}")
    r = c.post("/rest/login", json={"emailOrLdapLoginId": OWNER["email"], "password": OWNER["password"]})
    if r.status_code != 200:
        sys.exit(f"не удалось войти в n8n как {OWNER['email']}: {r.text[:200]}")


def upsert_credentials(c: httpx.Client) -> dict[str, str]:
    existing = {x["name"]: x for x in c.get("/rest/credentials").json()["data"]}
    ids = {}
    for cred in credentials():
        if cred["name"] in existing:
            cid = existing[cred["name"]]["id"]
            r = c.patch(f"/rest/credentials/{cid}", json={**cred, "isResolvable": False})
        else:
            r = c.post("/rest/credentials", json=cred)
        if r.status_code >= 300:
            sys.exit(f"учётка «{cred['name']}»: {r.status_code} {r.text[:300]}")
        ids[cred["name"]] = r.json()["data"]["id"]
        log(f"учётка «{cred['name']}» → {ids[cred['name']]}")
    return ids


def bind_credentials(wf: dict, ids: dict[str, str]) -> dict:
    for node in wf["nodes"]:
        for ref in (node.get("credentials") or {}).values():
            if ref["name"] in ids:
                ref["id"] = ids[ref["name"]]
    return wf


def upsert_workflows(c: httpx.Client, ids: dict[str, str], activate: bool) -> dict[str, str]:
    existing = {x["name"]: x for x in c.get("/rest/workflows", params={"filter": json.dumps({"isArchived": False})})
                .json()["data"]}
    files = sorted(WORKFLOWS.glob("*.json"))
    alt_files = set(ALTERNATIVES.glob("*.json")) if env("IMPORT_ALTERNATIVES", "true") == "true" else set()
    files += sorted(alt_files)
    created: dict[str, str] = {}
    error_wf_id = None
    for f in files:
        wf = bind_credentials(json.loads(f.read_text(encoding="utf-8")), ids)
        wf.pop("tags", None)
        wf.pop("pinData", None)
        if error_wf_id and "Ошибки" not in wf["name"]:
            wf["settings"]["errorWorkflow"] = error_wf_id
        if wf["name"] in existing:
            wid = existing[wf["name"]]["id"]
            cur = c.get(f"/rest/workflows/{wid}").json()["data"]
            if cur.get("active"):
                c.post(f"/rest/workflows/{wid}/deactivate")
                cur = c.get(f"/rest/workflows/{wid}").json()["data"]
            r = c.patch(f"/rest/workflows/{wid}", json={**wf, "versionId": cur["versionId"]})
        else:
            r = c.post("/rest/workflows", json=wf)
        if r.status_code >= 300:
            sys.exit(f"схема «{wf['name']}»: {r.status_code} {r.text[:400]}")
        data = r.json()["data"]
        if f not in alt_files:
            created[wf["name"]] = data["id"]
        if "Ошибки" in wf["name"]:
            error_wf_id = data["id"]
        log(f"схема «{wf['name']}» → {data['id']}")
    if activate:
        for name, wid in created.items():
            cur = c.get(f"/rest/workflows/{wid}").json()["data"]
            r = c.post(f"/rest/workflows/{wid}/activate", json={"versionId": cur["versionId"]})
            log(f"включена «{name}»" if r.status_code < 300 else f"НЕ включена «{name}»: {r.text[:300]}")
    return created


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-activate", action="store_true")
    args = ap.parse_args()
    with httpx.Client(base_url=N8N, timeout=60) as c:
        wait_ready(c)
        login(c)
        ids = upsert_credentials(c)
        wfs = upsert_workflows(c, ids, activate=not args.no_activate)
    log(f"готово: {len(wfs)} схем. Редактор: {N8N} ({OWNER['email']})")


if __name__ == "__main__":
    main()
