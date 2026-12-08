"""Вспомогательные эндпоинты для n8n: демо-таблица вместо Google Sheets и проверка SSL."""

import asyncio
import socket
import ssl
from datetime import datetime, timezone

from fastapi import APIRouter, Body, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..db import get_session
from ..deps import require_api_key
from ..models import SheetRow

router = APIRouter(prefix="/api", tags=["Инструменты"], dependencies=[Depends(require_api_key)])


@router.post("/sheets/{sheet}/rows", status_code=201)
async def append_rows(sheet: str, rows: dict | list[dict] = Body(...), s: AsyncSession = Depends(get_session)):
    """Добавить строку (или несколько) в демо-таблицу. Аналог «Append row» в Google Sheets."""
    items = rows if isinstance(rows, list) else [rows]
    for r in items:
        s.add(SheetRow(sheet=sheet, values=r))
    await s.commit()
    return {"sheet": sheet, "appended": len(items)}


@router.get("/sheets/{sheet}/rows")
async def list_rows(sheet: str, s: AsyncSession = Depends(get_session)):
    q = select(SheetRow).where(SheetRow.sheet == sheet).order_by(SheetRow.id)
    return [r.values for r in (await s.execute(q)).scalars()]


def _ssl_info(host: str, port: int, timeout: float) -> dict:
    ctx = ssl.create_default_context()
    with socket.create_connection((host, port), timeout=timeout) as sock:
        with ctx.wrap_socket(sock, server_hostname=host) as tls:
            cert = tls.getpeercert()
    expires = datetime.fromtimestamp(ssl.cert_time_to_seconds(cert["notAfter"]), timezone.utc)
    issuer = dict(x[0] for x in cert.get("issuer", ()))
    return {
        "valid": True,
        "expires_at": expires.isoformat(),
        "days_left": (expires - datetime.now(timezone.utc)).days,
        "issuer": issuer.get("organizationName") or issuer.get("commonName", ""),
    }


@router.get("/tools/ssl")
async def ssl_check(host: str, port: int = 443, timeout: float = 8.0):
    """Срок действия SSL-сертификата. n8n такое из коробки не умеет — поэтому здесь, на Python."""
    host = host.replace("https://", "").replace("http://", "").split("/")[0]
    try:
        info = await asyncio.to_thread(_ssl_info, host, port, timeout)
    except (OSError, ssl.SSLError, ValueError) as e:
        info = {"valid": False, "error": str(e)[:200], "days_left": None}
    return {"host": host, **info}
