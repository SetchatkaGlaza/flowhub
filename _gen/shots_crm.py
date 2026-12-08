"""Скриншоты CRM и демо-страниц FlowHub. API должен работать на BASE (по умолчанию :8000).

    python _gen/shots_crm.py              # все
    python _gen/shots_crm.py crm deal     # выбранные
"""
import os
import sys

from playwright.sync_api import sync_playwright

BASE = os.environ.get("BASE", "http://127.0.0.1:8000")
OUT = os.environ.get("OUT", "/var/tmp/fhshots/raw")
DEAL = os.environ.get("DEAL", "184")
os.makedirs(OUT, exist_ok=True)
ONLY = set(sys.argv[1:])

SHOTS = [
    # имя, путь, ширина, высота, полная страница
    ("crm", "/crm", 1440, 900, False),
    ("deal", f"/crm/deals/{DEAL}", 1440, 900, False),
    ("tg-sales", "/demo/telegram?chat=-1001000000001", 1440, 900, False),
    ("tg-owner", "/demo/telegram?chat=-1001000000002", 1440, 900, False),
    ("tg-alerts", "/demo/telegram?chat=-1001000000003", 1440, 900, False),
    ("sheet", "/crm/sheet", 1440, 900, False),
    ("orders", "/crm/orders", 1440, 900, False),
    ("mail", "/crm/mail", 1440, 900, False),
    ("panel", "/crm/panel", 1440, 900, False),
    ("landing", "/demo/landing", 1440, 900, False),
    ("crm-mobile", "/crm", 390, 844, False),
]


def main():
    with sync_playwright() as p:
        b = p.chromium.launch(args=["--disable-gpu", "--disable-dev-shm-usage", "--no-zygote"])
        for name, path, w, h, full in SHOTS:
            if ONLY and name not in ONLY:
                continue
            ctx = b.new_context(viewport={"width": w, "height": h}, device_scale_factor=2 if w < 500 else 1.5,
                                locale="ru-RU", timezone_id="Europe/Moscow")
            page = ctx.new_page()
            if not path.startswith("/demo/landing"):
                page.goto(f"{BASE}/login")
                page.fill("input[name=login]", "admin")
                page.fill("input[name=password]", "admin123")
                page.press("input[name=password]", "Enter")
                page.wait_for_load_state("networkidle")
            page.goto(f"{BASE}{path}", wait_until="networkidle")
            page.wait_for_timeout(800)
            page.screenshot(path=f"{OUT}/{name}.png", full_page=full)
            print("ok", name)
            ctx.close()
        b.close()


if __name__ == "__main__":
    main()
