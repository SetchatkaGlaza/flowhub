from datetime import date

from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response
from sqlalchemy.ext.asyncio import AsyncSession

from ..db import get_session
from ..deps import require_api_key
from ..services import reports

router = APIRouter(prefix="/api/reports", tags=["Отчёты"], dependencies=[Depends(require_api_key)])


@router.get("/daily")
async def daily(day: date | None = Query(None, alias="date"), s: AsyncSession = Depends(get_session)):
    """Сводка за день (по умолчанию — вчера по Москве) и готовый текст для Telegram."""
    return await reports.daily(s, day or reports.yesterday())


@router.get("/daily.png")
async def daily_png(day: date | None = Query(None, alias="date"), s: AsyncSession = Depends(get_session)):
    """График за 7 дней по этот день: заявки по «температуре» и оплаты."""
    data = await reports.daily(s, day or reports.yesterday())
    return Response(reports.chart_png(data), media_type="image/png")
