"""Скриншоты холста n8n для README и слайдов. n8n должен работать (N8N_URL), схемы — импортированы.

    python _gen/shots_n8n.py                       # все схемы
    python _gen/shots_n8n.py exec:rvUKu4R9gCj9VZR1:28   # запуск схемы (зелёные галочки)
"""
import json
import os
import sys
import urllib.request

from playwright.sync_api import sync_playwright

N8N = os.environ.get("N8N_URL", "http://127.0.0.1:5678")
EMAIL = os.environ.get("N8N_OWNER_EMAIL", "admin@mayak-school.ru")
PASSWORD = os.environ.get("N8N_OWNER_PASSWORD", "FlowHub2026")
OUT = os.environ.get("OUT", "/var/tmp/fhshots/raw")
os.makedirs(OUT, exist_ok=True)
W, H = int(os.environ.get("W", 1600)), int(os.environ.get("H", 1000))


def login_cookie() -> str:
    req = urllib.request.Request(f"{N8N}/rest/login", method="POST",
                                 data=json.dumps({"emailOrLdapLoginId": EMAIL, "password": PASSWORD}).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req) as r:
        for h, v in r.headers.items():
            if h.lower() == "set-cookie" and v.startswith("n8n-auth="):
                return v.split(";")[0].split("=", 1)[1]
    raise SystemExit("нет cookie n8n-auth")


def workflows(cookie: str) -> list[dict]:
    req = urllib.request.Request(f"{N8N}/rest/workflows", headers={"Cookie": f"n8n-auth={cookie}"})
    with urllib.request.urlopen(req) as r:
        return json.load(r)["data"]


CLEAN_CSS = """
[class*="ProductionChecklist"], [data-test-id*="checklist"], [class*="checklist"] { display: none !important; }
[data-test-id="ask-assistant-floating-button"], [class*="askAssistant"] { display: none !important; }
.el-notification { display: none !important; }
"""


def shoot(page, url: str, path: str):
    page.goto(url, wait_until="domcontentloaded", timeout=90000)
    page.wait_for_selector(".vue-flow__node", timeout=60000)
    page.wait_for_timeout(1500)
    page.add_style_tag(content=CLEAN_CSS)
    page.mouse.click(W - 300, H - 160)  # клик по пустому холсту — снять фокус
    page.keyboard.press("Escape")
    page.keyboard.press("1")  # «уместить всё» (горячая клавиша n8n)
    page.wait_for_timeout(1200)
    page.screenshot(path=path)
    print("ok", path)


def main():
    cookie = login_cookie()
    only = sys.argv[1:]
    with sync_playwright() as p:
        b = p.chromium.launch(args=["--disable-gpu", "--disable-dev-shm-usage", "--no-zygote",
                                    "--renderer-process-limit=1", "--js-flags=--max-old-space-size=256"])
        ctx = b.new_context(viewport={"width": W, "height": H}, device_scale_factor=float(os.environ.get("DPR", 1)),
                            locale="ru-RU", timezone_id="Europe/Moscow")
        ctx.add_cookies([{"name": "n8n-auth", "value": cookie, "url": N8N}])
        page = ctx.new_page()
        if only and only[0].startswith("exec:"):
            for spec in only:
                _, wid, eid = spec.split(":")
                shoot(page, f"{N8N}/workflow/{wid}/executions/{eid}", f"{OUT}/n8n-exec-{wid}-{eid}.png")
        else:
            for wf in sorted(workflows(cookie), key=lambda w: w["name"]):
                key = wf["name"].split(".")[0].strip()
                if only and key not in only:
                    continue
                shoot(page, f"{N8N}/workflow/{wf['id']}", f"{OUT}/n8n-{key}.png")
        b.close()


if __name__ == "__main__":
    main()
