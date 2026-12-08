"""Настройки FlowHub API. Всё задаётся переменными окружения (см. .env.example)."""

from functools import lru_cache
from zoneinfo import ZoneInfo

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # база: в Docker — PostgreSQL, для тестов и быстрого старта — SQLite
    database_url: str = "sqlite+aiosqlite:///./data/flowhub.db"

    # ключ, с которым n8n ходит в API CRM (заголовок X-Api-Key)
    api_key: str = "demo-api-key"

    # вход в веб-интерфейс CRM
    admin_login: str = "admin"
    admin_password: str = "admin123"
    secret_key: str = "change-me-please-32-characters!!"

    # адреса: как CRM видна снаружи и где n8n
    public_url: str = "http://localhost:8000"
    n8n_url: str = "http://localhost:5678"  # для ссылок «открыть в n8n»
    n8n_internal_url: str = "http://localhost:5678"  # куда API шлёт заявки с демо-лендинга

    # демо-двойники внешних сервисов
    demo_mode: bool = True
    smtp_mock_host: str = "0.0.0.0"
    smtp_mock_port: int = 2525  # 0 — не запускать
    demo_seed: bool = True  # заполнить пустую базу историей за 2 недели

    timezone: str = "Europe/Moscow"
    school_name: str = "Маяк"

    data_dir: str = "./data"

    @property
    def tz(self) -> ZoneInfo:
        return ZoneInfo(self.timezone)


@lru_cache
def get_settings() -> Settings:
    return Settings()
