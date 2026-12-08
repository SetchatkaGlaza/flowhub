import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from starlette.middleware.sessions import SessionMiddleware

from .config import get_settings
from .db import create_all, sessionmaker
from .routers import crm, demo, llm_mock, reports, telegram_mock, tools, web

log = logging.getLogger("flowhub")


@asynccontextmanager
async def lifespan(app: FastAPI):
    st = get_settings()
    await create_all()
    if st.demo_seed:
        from .services.demo_data import seed_history

        async with sessionmaker()() as s:
            n = await seed_history(s)
            if n:
                log.info("демо-история: %s сделок", n)
    smtp = None
    if st.demo_mode and st.smtp_mock_port:
        from .services import smtp_mock

        try:
            smtp = await smtp_mock.start(st.smtp_mock_host, st.smtp_mock_port)
            log.info("демо-SMTP слушает %s:%s", st.smtp_mock_host, st.smtp_mock_port)
        except OSError as e:
            log.warning("демо-SMTP не запущен: %s", e)
    yield
    if smtp:
        smtp.close()


def create_app() -> FastAPI:
    st = get_settings()
    app = FastAPI(
        title="FlowHub API",
        description="Мини-CRM и демо-двойники сервисов для автоматизации заявок на n8n",
        version="1.0.0",
        lifespan=lifespan,
    )
    app.add_middleware(SessionMiddleware, secret_key=st.secret_key, session_cookie="flowhub", max_age=14 * 86400)
    app.include_router(crm.router)
    app.include_router(reports.router)
    app.include_router(tools.router)
    if st.demo_mode:
        app.include_router(telegram_mock.router)
        app.include_router(llm_mock.router)
    app.include_router(demo.router)
    app.include_router(web.router)
    app.mount("/static", StaticFiles(directory=str(Path(__file__).parent / "web" / "static")), name="static")

    @app.get("/healthz", include_in_schema=False)
    async def healthz():
        return {"ok": True}

    return app


app = create_app()
