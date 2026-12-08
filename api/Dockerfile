# FlowHub API: мини-CRM, отчёты и демо-двойники Telegram / нейросети / SMTP.
# Собирается из корня проекта: в образ попадают и схемы n8n со скриптом настройки (сервис setup).
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 \
    MPLCONFIGDIR=/tmp/matplotlib TZ=Europe/Moscow

WORKDIR /app
COPY api/requirements.txt .
RUN pip install -r requirements.txt

COPY api/app ./app
COPY scripts ./scripts
COPY n8n ./n8n

RUN useradd -m -u 1000 flowhub && mkdir -p /data && chown flowhub /data
USER flowhub
ENV DATA_DIR=/data

EXPOSE 8000 2525
HEALTHCHECK --interval=10s --timeout=3s --retries=12 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/healthz', timeout=2)"
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--forwarded-allow-ips", "*"]
