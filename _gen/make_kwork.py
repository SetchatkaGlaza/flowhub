"""Слайды FlowHub для портфолио Kwork (1320x880 JPEG) и social preview для GitHub (1280x640).
Перед запуском: python _gen/shots_n8n.py и python _gen/shots_crm.py (скриншоты в _gen/raw).
  python _gen/make_kwork.py              все слайды
  python _gen/make_kwork.py 03_telegram  только перечисленные
"""
import base64
import io
import os
import sys

from PIL import Image
from playwright.sync_api import sync_playwright

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW = f'{ROOT}/_gen/raw'
OUT = f'{ROOT}/docs/kwork'
GH = f'{ROOT}/docs/github'
FONTS = f'{ROOT}/_gen/fonts'
os.makedirs(OUT, exist_ok=True)
os.makedirs(GH, exist_ok=True)

LOGO = ('<span class="logo"><svg width="26" height="26" viewBox="0 0 32 32"><path d="M5 16h7l4-8 4 16 3-8h4" '
        'stroke="#fff" stroke-width="3" fill="none" stroke-linecap="round" stroke-linejoin="round"/></svg></span>')
TESTS = '33 автотеста'


def uri(name, crop=None, maxw=2000, q=90):
    im = Image.open(f'{RAW}/{name}.png').convert('RGB')
    if crop:
        im = im.crop(crop)
    if maxw and im.width > maxw:
        im = im.resize((maxw, round(im.height * maxw / im.width)), Image.LANCZOS)
    b = io.BytesIO()
    im.save(b, 'JPEG', quality=q)
    return 'data:image/jpeg;base64,' + base64.b64encode(b.getvalue()).decode()


FF = ''.join(f"@font-face{{font-family:M;font-weight:{w};src:url(file://{FONTS}/Manrope-{n}.ttf)}}"
             for w, n in ((400, 'Regular'), (600, 'SemiBold'), (700, 'Bold'), (800, 'ExtraBold')))

CSS = FF + """
.pk{color:#ea4b71}
.big{font:800 64px/1 M;letter-spacing:-.03em}
.stat{padding:20px 22px;border-radius:18px;background:#fff;border:1px solid #e3e6f0;box-shadow:0 10px 30px rgba(30,41,90,.06)}
.dark .stat{background:rgba(255,255,255,.06);border-color:rgba(255,255,255,.14);box-shadow:none}
.stat small{display:block;font:600 14px/1.35 M;color:#64748b;margin-top:8px}.dark .stat small{color:#b7bbdc}
.flow{display:flex;align-items:center;gap:10px;flex-wrap:wrap}
.flow span{padding:9px 15px;border-radius:12px;font:800 15px M;background:#fff;border:1px solid #e3e6f0;color:#1e293b}
.dark .flow span{background:rgba(255,255,255,.08);border-color:rgba(255,255,255,.18);color:#fff}
.flow i{font-style:normal;font:800 18px M;color:#6366f1}
.dark .flow i{color:#22d3ee}

*{box-sizing:border-box;margin:0;padding:0}
body{width:1320px;height:880px;overflow:hidden;position:relative;font:500 17px/1.5 M,sans-serif;-webkit-font-smoothing:antialiased;color:#0f172a;
  background:#f6f7fc}
body.dark{color:#f5f6ff;background:#0a0b1a}
.bg{position:absolute;inset:0;background:
  radial-gradient(760px 520px at 100% -10%,rgba(79,107,246,.20),transparent 70%),
  radial-gradient(640px 460px at -8% 110%,rgba(34,211,238,.16),transparent 70%),
  radial-gradient(520px 380px at 70% 120%,rgba(168,85,247,.12),transparent 70%)}
.dark .bg{background:
  radial-gradient(820px 560px at 100% -10%,rgba(79,107,246,.45),transparent 70%),
  radial-gradient(640px 480px at -10% 110%,rgba(34,211,238,.22),transparent 70%),
  radial-gradient(560px 420px at 60% 120%,rgba(168,85,247,.30),transparent 70%)}
.brand{position:absolute;left:64px;top:52px;display:flex;align-items:center;gap:12px}
.logo{width:44px;height:44px;border-radius:12px;display:grid;place-items:center;background:linear-gradient(135deg,#6366f1,#22d3ee)}
.brand b{font:800 21px M;letter-spacing:-.01em;display:block;line-height:1.1}
.brand small{display:block;font:600 12.5px M;color:#64748b;margin-top:2px}
.dark .brand small{color:#a5a9c9}
.gt{background:linear-gradient(90deg,#22d3ee,#6366f1 55%,#ea4b71);-webkit-background-clip:text;background-clip:text;color:transparent}
.kick{font:800 13px M;letter-spacing:.16em;text-transform:uppercase;color:#4f46e5}
h1{font:800 46px/1.1 M;letter-spacing:-.025em}
.sub{font:500 19px/1.55 M;color:#475569}
.dark .sub{color:#c7cae6}
.chips{display:flex;flex-wrap:wrap;gap:10px}
.chip{padding:8px 15px;border-radius:99px;font:700 15px M;background:#fff;border:1px solid #e3e6f0;color:#1e293b;white-space:nowrap;box-shadow:0 2px 6px rgba(15,23,42,.04)}
.dark .chip{background:rgba(255,255,255,.07);border-color:rgba(255,255,255,.14);color:#eef0ff;box-shadow:none}
.win{position:absolute;border-radius:16px;overflow:hidden;background:#fff;border:1px solid #dfe3ee;
  box-shadow:0 40px 90px rgba(30,41,90,.20),0 8px 24px rgba(30,41,90,.08)}
.dark .win{border-color:rgba(255,255,255,.16);box-shadow:0 40px 100px rgba(0,0,0,.55),0 0 80px rgba(79,107,246,.25)}
.bar{height:32px;display:flex;align-items:center;gap:7px;padding:0 14px;background:#f1f3f9;border-bottom:1px solid #e3e6f0}
.bar i{width:11px;height:11px;border-radius:50%;background:#ff5f57}.bar i:nth-child(2){background:#febc2e}.bar i:nth-child(3){background:#28c840}
.bar span{margin-left:14px;padding:2px 14px;border-radius:7px;background:#fff;font:600 12px M;color:#64748b}
.win img,.card img,.phone img{display:block;width:100%}
.card{position:absolute;border-radius:16px;overflow:hidden;background:#fff;border:1px solid #dfe3ee;box-shadow:0 30px 70px rgba(30,41,90,.25)}
.dark .card{border-color:rgba(255,255,255,.25);box-shadow:0 30px 80px rgba(0,0,0,.6)}
.phone{position:absolute;border-radius:38px;overflow:hidden;border:9px solid #0f1222;background:#0f1222;box-shadow:0 30px 70px rgba(15,23,42,.35)}
.phone img{border-radius:29px}
.txt{position:absolute;left:64px}
ul.ticks{list-style:none;display:grid;gap:14px}
ul.ticks li{display:flex;gap:12px;font:600 18px/1.45 M;color:#334155}
ul.ticks li:before{content:'';flex:none;width:22px;height:22px;margin-top:2px;border-radius:7px;background:linear-gradient(135deg,#22d3ee,#6366f1 55%,#ea4b71)}
ul.ticks li b{color:#0f172a}
.dark ul.ticks li{color:#c7cae6}.dark ul.ticks li b{color:#fff}
/* макет уведомления Telegram */
.tg{position:absolute;border-radius:18px;overflow:hidden;background:#fff;box-shadow:0 30px 80px rgba(30,41,90,.30);border:1px solid #dfe3ee}
.tg .hd{display:flex;align-items:center;gap:12px;padding:14px 18px;background:#fff;border-bottom:1px solid #e8ebf2}
.tg .av{width:40px;height:40px;border-radius:50%;display:grid;place-items:center;color:#fff;font:800 16px M;background:linear-gradient(135deg,#fb923c,#ea580c)}
.tg .hd b{display:block;font:800 16px M}.tg .hd small{display:block;font:600 12.5px M;color:#64748b}
.tg .body{padding:18px 18px 22px;background:#cfe3c4;background:linear-gradient(160deg,#d6e6c8,#b9d3a9)}
.tg .msg{background:#fff;border-radius:16px 16px 16px 6px;padding:12px 14px 8px;font:500 14px/1.45 M;color:#0f172a;box-shadow:0 1px 2px rgba(0,0,0,.12)}
.tg .msg b{font-weight:800}
.tg .msg a{color:#2481cc;text-decoration:none}
.tg .tm{text-align:right;font:600 11px M;color:#94a3b8;margin-top:4px}
"""



def page(body, dark=False, w=1320, h=880):
    return (f'<!doctype html><html><head><meta charset="utf-8"><style>{CSS}body{{width:{w}px;height:{h}px}}</style></head>'
            f'<body class="{"dark" if dark else ""}"><div class="bg"></div>{body}</body></html>')


def brand(sub='автоматизация заявок на n8n'):
    return f'<div class="brand">{LOGO}<div><b>Flow<span class="gt">Hub</span></b><small>{sub}</small></div></div>'


def chips(items):
    return '<div class="chips">' + ''.join(f'<span class="chip">{c}</span>' for c in items) + '</div>'


def win(img, x, y, w, url='n8n.mayak-school.ru'):
    return (f'<div class="win" style="left:{x}px;top:{y}px;width:{w}px"><div class="bar"><i></i><i></i><i></i>'
            f'<span>{url}</span></div><img src="{img}"></div>')


def card(img, x, y, w, r=16):
    return f'<div class="card" style="left:{x}px;top:{y}px;width:{w}px;border-radius:{r}px"><img src="{img}"></div>'


FLOW = ('<div class="flow"><span>Tilda / сайт</span><i>→</i><span>AI-оценка</span><i>→</i><span>CRM</span>'
        '<i>→</i><span>Telegram</span><i>→</i><span>Таблица</span></div>')

# области на скриншотах (_gen/raw, CRM снята с масштабом 1.5)
TG_HOT = (895, 630, 1765, 1300)        # горячая карточка «в работе» в чате продаж
TG_REPORT = (895, 110, 1765, 1040)     # отчёт с графиком
TG_ALERTS = (895, 90, 1765, 560)       # алерты мониторинга
MAIL = (940, 120, 2100, 880)          # письмо о брошенной оплате
DEAL_AI = (370, 90, 2160, 820)         # сделка: AI-блок и поля
N8N_CANVAS = (240, 120, 1372, 896)     # холст n8n: только блоки схемы
S = {}

S['01_cover'] = page(brand() + f"""
  <div class="txt" style="top:150px;width:590px">
    <h1 style="font-size:50px">Автоматизация заявок на n8n</h1>
    <div style="font:800 23px M;margin:16px 0 18px" class="gt">Форма → 3 секунды → сделка в CRM и карточка в Telegram</div>
    <div class="sub" style="margin-bottom:24px">Заявки с сайта сами попадают в CRM с оценкой нейросети, менеджер берёт их в работу кнопкой, а руководитель утром получает отчёт. Всё видно схемами в n8n.</div>
    {chips(['n8n + PostgreSQL', 'AI-квалификация', 'Telegram с кнопками', 'Google Таблицы', 'amoCRM / Битрикс24'])}
  </div>
  {win(uri('n8n-exec-lead', (205, 85, 1600, 1000), 1500), 660, 120, 620, 'n8n · запуск схемы заявок')}
  {card(uri('tg-sales', TG_HOT, 1000), 880, 420, 400, 18)}
""", dark=True)

S['02_n8n'] = page(brand() + f"""
  <div class="txt" style="top:150px;width:390px"><div class="kick">Схемы в n8n</div>
    <h1 style="margin:12px 0 24px;font-size:40px">Вся логика видна и правится без программиста</h1>
    <ul class="ticks">
      <li><span><b>Приём</b>: Tilda, сайт, квиз, VK</span></li>
      <li><span><b>Дубли</b> за 30 дней</span></li>
      <li><span><b>AI-оценка</b> заявки</span></li>
      <li><span><b>Сделка</b> и карточка в Telegram</span></li>
      <li><span><b>Строка</b> в Google Таблицу</span></li>
    </ul>
    <div class="sub" style="margin-top:24px;font-size:17px">Каждый блок подписан прямо на холсте: что делает и что можно поменять.</div>
  </div>
  {win(uri('n8n-1', N8N_CANVAS, 1700), 480, 170, 780, 'n8n · 1. Заявки: сайт → AI → CRM → Telegram → таблица')}
""")

S['03_telegram'] = page(brand() + f"""
  <div class="txt" style="top:160px;width:620px">
    <div class="kick">Telegram</div>
    <h1 style="margin:12px 0 26px">Горячая заявка у менеджера через секунду</h1>
    <ul class="ticks">
      <li><span><b>Карточка</b>: оценка, курс, сумма, AI-сводка и следующий шаг</span></li>
      <li><span><b>«🙋 Беру в работу»</b> ставит менеджера в сделку, второй увидит «уже взял коллега»</span></li>
      <li><span><b>«Отказ» и «Спам»</b> закрывают сделку прямо из чата</span></li>
      <li><span><b>Дубли</b>: повторная заявка дописывается в сделку, а не плодит новую</span></li>
      <li><span>Холодные — в CRM без шума, спам — никому</span></li>
    </ul>
  </div>
  {card(uri('tg-sales', TG_HOT, 1200), 760, 150, 500, 20)}
""")

S['04_ai'] = page(brand() + f"""
  <div class="txt" style="top:140px;width:1190px"><div class="kick">AI-квалификация</div>
    <h1 style="margin:12px 0 20px">Нейросеть подсказывает, кому звонить первым</h1>
    {chips(['горячая / тёплая / холодная / спам', 'балл 0–100', 'сводка и следующий шаг', 'любая модель: GPT, DeepSeek, своя', 'телефон и e-mail в нейросеть не уходят'])}</div>
  {win(uri('deal', DEAL_AI, 1800), 64, 350, 1192, 'crm.mayak-school.ru · сделка №184')}
""")

S['05_report'] = page(brand() + f"""
  <div class="txt" style="top:160px;width:560px">
    <div class="kick">Отчёт в 09:00</div>
    <h1 style="margin:12px 0 22px">Руководитель знает цифры, не открывая CRM</h1>
    <div class="sub" style="margin-bottom:24px">Каждое утро в Telegram: заявки за вчера по оценкам и источникам, как быстро менеджеры брали их в работу, оплаты и брошенные заказы. График за неделю рисует Python.</div>
    {chips(['расписание n8n', 'FastAPI + matplotlib', 'кнопка «отправить сейчас»'])}
  </div>
  {card(uri('tg-owner', TG_REPORT, 1200), 700, 120, 560, 20)}
""")

S['06_cart_monitor'] = page(brand() + f"""
  <div class="txt" style="top:140px;width:1190px"><div class="kick">Брошенная оплата и мониторинг</div>
    <h1 style="margin:12px 0 20px">Деньги не теряются ни на оплате, ни на упавшем сайте</h1>
    {chips(['не оплатил за час — письмо и звонок менеджера', 'сайт и SSL каждые 5 минут', 'алерт только при смене статуса', 'ошибки схем — в тех. чат'])}</div>
  {win(uri('mail', MAIL, 1600), 64, 350, 700, 'Почта · письмо клиенту')}
  {card(uri('tg-alerts', TG_ALERTS, 1000), 800, 330, 456, 18)}
""")

S['07_crm'] = page(brand() + f"""
  <div class="txt" style="top:140px;width:1190px"><div class="kick">CRM</div>
    <h1 style="margin:12px 0 20px">Своя мини-CRM или ваша amoCRM / Битрикс24</h1>
    {chips(['воронка с этапами', 'история и UTM в сделке', 'ссылка на запуск в n8n', 'готовые схемы для amoCRM и Битрикс24'])}</div>
  {win(uri('crm', (0, 0, 2160, 1350), 1600), 64, 350, 700, 'crm.mayak-school.ru · сделки')}
  {win(uri('n8n-1b', N8N_CANVAS, 1400), 700, 450, 556, 'n8n · вариант для Битрикс24')}
""")

FEAT = [
    ('Приём заявок', 'Tilda, свой сайт, квиз, лид-формы VK. Телефон в одном формате, дубли за 30 дней'),
    ('AI-оценка', 'Горячая, тёплая, холодная, спам, сводка и следующий шаг. Любой OpenAI-совместимый API'),
    ('CRM', 'Своя мини-CRM в комплекте или amoCRM, Битрикс24. Сделка за 0,2–1,5 с после формы'),
    ('Telegram', 'Карточки с кнопками, отчёт с графиком в 09:00, алерты мониторинга и ошибок'),
    ('Оплаты и сайт', 'Напоминание о неоплаченном заказе, проверка сайта и SSL каждые 5 минут'),
    ('Запуск', f'docker compose up: n8n, PostgreSQL, API. Демо без ключей, {TESTS}, CI'),
]
cards = ''.join(f"""<div style="padding:28px 26px 30px;border-radius:20px;background:#fff;border:1px solid #e3e6f0;box-shadow:0 10px 30px rgba(30,41,90,.06)">
  <div style="width:34px;height:34px;border-radius:10px;display:grid;place-items:center;background:#eef0ff;color:#4f46e5;font:800 15px M">{i + 1}</div>
  <div style="font:800 21px M;margin:16px 0 8px">{t}</div>
  <div style="font:500 16.5px/1.5 M;color:#475569">{d}</div></div>""" for i, (t, d) in enumerate(FEAT))
S['08_features'] = page(brand() + f"""
  <div class="txt" style="top:140px;right:64px">
    <div class="kick">Что вы получаете</div>
    <h1 style="margin:12px 0 28px">Автоматизация под ключ на вашем сервере</h1>
    <div style="display:grid;grid-template-columns:repeat(3,1fr);gap:18px">{cards}</div>
    <div style="margin-top:28px">{chips(['n8n', 'PostgreSQL', 'Python + FastAPI', 'Docker', 'OpenAI API', 'Telegram Bot API', 'Google Sheets', 'amoCRM', 'Битрикс24'])}</div>
  </div>
""")

SOCIAL = page(brand() + f"""
  <div class="txt" style="top:150px;width:560px">
    <h1 style="font-size:46px">Заявки с сайта → AI → CRM → Telegram</h1>
    <div style="font:800 22px M;margin:14px 0 22px" class="gt">Готовые схемы n8n + сервис на Python</div>
    {chips(['n8n', 'FastAPI', 'PostgreSQL', 'Docker', 'Telegram'])}
  </div>
  {win(uri('n8n-exec-lead', (205, 85, 1600, 1000), 1400), 650, 90, 590, 'n8n · запуск схемы заявок')}
  {card(uri('tg-sales', TG_HOT, 900), 910, 290, 330, 16)}
""", dark=True, w=1280, h=640)


def main():
    only = set(sys.argv[1:])
    with sync_playwright() as p:
        b = p.chromium.launch(args=['--disable-gpu', '--disable-dev-shm-usage'])
        jobs = [(n, h, 1320, 880, f'{OUT}/{n}.jpg') for n, h in S.items()]
        jobs.append(('social', SOCIAL, 1280, 640, f'{GH}/social-preview.jpg'))
        for name, html_, w, h, out in jobs:
            if only and name not in only:
                continue
            pg = b.new_page(viewport={'width': w, 'height': h}, device_scale_factor=1)
            f = f'/tmp/flowhub_slide_{name}.html'
            open(f, 'w').write(html_)
            pg.goto('file://' + f)
            pg.evaluate('document.fonts.ready')
            pg.wait_for_timeout(300)
            pg.screenshot(path=out, type='jpeg', quality=92)
            pg.close()
            print('ok', name)
        b.close()


if __name__ == '__main__':
    main()
