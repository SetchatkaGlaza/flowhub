"""Сводка за день и график за неделю для отчёта руководителю."""

import io
import statistics
from collections import Counter
from datetime import date, datetime, time, timedelta
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..config import get_settings
from ..models import Deal, Order

FONTS = Path(__file__).resolve().parent.parent / "web" / "static" / "fonts"
MONTHS = ["января", "февраля", "марта", "апреля", "мая", "июня", "июля", "августа", "сентября",
          "октября", "ноября", "декабря"]
WEEKDAYS = ["пн", "вт", "ср", "чт", "пт", "сб", "вс"]


def rub(v: int) -> str:
    return f"{v:,}".replace(",", " ") + " ₽"


def day_bounds(d: date) -> tuple[datetime, datetime]:
    tz = get_settings().tz
    start = datetime.combine(d, time.min, tzinfo=tz)
    return start, start + timedelta(days=1)


def local_date(dt: datetime) -> date:
    return dt.astimezone(get_settings().tz).date()


def yesterday() -> date:
    return datetime.now(get_settings().tz).date() - timedelta(days=1)


def human_date(d: date) -> str:
    return f"{d.day} {MONTHS[d.month - 1]}"


async def _deals_between(s: AsyncSession, a: datetime, b: datetime) -> list[Deal]:
    q = select(Deal).where(Deal.created_at >= a, Deal.created_at < b, Deal.source != "order")
    return list((await s.execute(q)).scalars())


async def _paid_between(s: AsyncSession, a: datetime, b: datetime) -> list[Order]:
    q = select(Order).where(Order.paid_at >= a, Order.paid_at < b)
    return list((await s.execute(q)).scalars())


async def daily(s: AsyncSession, d: date) -> dict:
    a, b = day_bounds(d)
    deals = await _deals_between(s, a, b)
    prev = await _deals_between(s, a - timedelta(days=1), a)
    paid = await _paid_between(s, a, b)
    abandoned = list((await s.execute(
        select(Order).where(Order.created_at >= a, Order.created_at < b, Order.status == "pending")
    )).scalars())

    temp = Counter(x.temperature for x in deals)
    sources = Counter(x.source for x in deals if x.temperature != "spam")
    courses = Counter(x.course for x in deals if x.course and x.temperature != "spam")
    reaction = [
        (x.taken_at - x.created_at).total_seconds() / 60
        for x in deals if x.taken_at and x.temperature in ("hot", "warm")
    ]
    leads = len(deals) - temp.get("spam", 0)
    prev_leads = len([x for x in prev if x.temperature != "spam"])
    revenue = sum(o.amount for o in paid)

    week = []
    for i in range(6, -1, -1):
        day = d - timedelta(days=i)
        da, db = day_bounds(day)
        dd = await _deals_between(s, da, db)
        pp = await _paid_between(s, da, db)
        c = Counter(x.temperature for x in dd)
        week.append({"date": day.isoformat(), "hot": c["hot"], "warm": c["warm"], "cold": c["cold"],
                     "revenue": sum(o.amount for o in pp)})

    result = {
        "date": d.isoformat(),
        "date_human": human_date(d),
        "leads": leads,
        "leads_prev": prev_leads,
        "hot": temp.get("hot", 0),
        "warm": temp.get("warm", 0),
        "cold": temp.get("cold", 0),
        "spam": temp.get("spam", 0),
        "sources": dict(sources.most_common()),
        "top_course": courses.most_common(1)[0][0] if courses else "",
        "reaction_median_min": round(statistics.median(reaction)) if reaction else None,
        "paid_count": len(paid),
        "revenue": revenue,
        "abandoned": len(abandoned),
        "week": week,
        "week_leads": sum(w["hot"] + w["warm"] + w["cold"] for w in week),
        "week_revenue": sum(w["revenue"] for w in week),
        "chart_path": f"/api/reports/daily.png?date={d.isoformat()}",
    }
    result["caption_html"] = caption(result)
    return result


def caption(r: dict) -> str:
    delta = r["leads"] - r["leads_prev"]
    arrow = f"▲ +{delta}" if delta > 0 else (f"▼ {delta}" if delta < 0 else "= как накануне")
    src_titles = {"tilda": "Tilda", "site": "сайт", "quiz": "квиз", "vk": "VK"}
    src = ", ".join(f"{src_titles.get(k, k)} {v}" for k, v in r["sources"].items()) or "—"
    lines = [
        f"📊 <b>Итоги за {r['date_human']}</b>",
        "",
        f"Заявки: <b>{r['leads']}</b> ({arrow})",
        f"🔥 {r['hot']} горячих · 🙂 {r['warm']} тёплых · ❄️ {r['cold']} холодных",
        f"Источники: {src}",
    ]
    if r["top_course"]:
        lines.append(f"Чаще всего спрашивали: {r['top_course']}")
    if r["reaction_median_min"] is not None:
        lines.append(f"Менеджеры брали заявку в работу за {r['reaction_median_min']} мин (медиана)")
    lines += [
        "",
        f"💳 Оплаты: <b>{r['paid_count']}</b> на {rub(r['revenue'])}",
        f"🛒 Не оплатили заказ: {r['abandoned']}",
        f"За 7 дней: {r['week_leads']} заявок, {rub(r['week_revenue'])}",
    ]
    if r["spam"]:
        lines.append(f"🚫 Отсеяно спама: {r['spam']}")
    return "\n".join(lines)


def chart_png(r: dict) -> bytes:
    import matplotlib

    matplotlib.use("Agg")
    from matplotlib import font_manager
    import matplotlib.pyplot as plt

    for f in FONTS.glob("*.ttf"):
        font_manager.fontManager.addfont(str(f))
    plt.rcParams["font.family"] = "Manrope"

    week = r["week"]
    labels = []
    for w in week:
        d = date.fromisoformat(w["date"])
        labels.append(f"{WEEKDAYS[d.weekday()]}\n{d.day:02d}.{d.month:02d}")
    hot = [w["hot"] for w in week]
    warm = [w["warm"] for w in week]
    cold = [w["cold"] for w in week]
    revenue = [w["revenue"] / 1000 for w in week]

    fig, ax = plt.subplots(figsize=(10, 5.6), dpi=120)
    fig.patch.set_facecolor("#ffffff")
    x = range(len(week))
    ax.bar(x, hot, color="#ef4444", label="горячие", width=0.62)
    ax.bar(x, warm, bottom=hot, color="#f59e0b", label="тёплые", width=0.62)
    ax.bar(x, cold, bottom=[h + w for h, w in zip(hot, warm)], color="#93c5fd", label="холодные", width=0.62)
    for i, (h, w, c) in enumerate(zip(hot, warm, cold)):
        ax.text(i, h + w + c + 0.3, str(h + w + c), ha="center", va="bottom", fontsize=11, fontweight="bold",
                color="#1f2937")
    ax.set_xticks(list(x), labels, fontsize=10, color="#374151")
    ax.set_ylabel("заявки", color="#6b7280")
    ax.spines[["top", "right"]].set_visible(False)
    ax.spines[["left", "bottom"]].set_color("#d1d5db")
    ax.tick_params(colors="#6b7280")
    ax.set_ylim(0, max([h + w + c for h, w, c in zip(hot, warm, cold)] + [1]) * 1.25)
    ax.grid(axis="y", color="#f1f5f9")
    ax.set_axisbelow(True)

    ax2 = ax.twinx()
    ax2.plot(list(x), revenue, color="#4f46e5", marker="o", linewidth=2.6, label="оплаты, тыс. ₽")
    ax2.set_ylabel("оплаты, тыс. ₽", color="#4f46e5")
    ax2.spines[["top", "left", "bottom"]].set_visible(False)
    ax2.spines["right"].set_color("#c7d2fe")
    ax2.tick_params(colors="#4f46e5")
    ax2.set_ylim(0, max(revenue + [1]) * 1.35)

    h1, l1 = ax.get_legend_handles_labels()
    h2, l2 = ax2.get_legend_handles_labels()
    ax.legend(h1 + h2, l1 + l2, loc="upper left", ncols=4, frameon=False, fontsize=10)
    ax.set_title(f"Школа «{get_settings().school_name}»: заявки и оплаты за неделю", loc="left", fontsize=15,
                 fontweight="bold", color="#111827", pad=14)
    fig.tight_layout()
    buf = io.BytesIO()
    fig.savefig(buf, format="png")
    plt.close(fig)
    return buf.getvalue()


def local_day_of(dt: datetime) -> date:
    return local_date(dt)
