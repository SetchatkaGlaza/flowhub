import hmac

from fastapi import Header, HTTPException, Request

from .config import get_settings


async def require_api_key(x_api_key: str = Header(default="")) -> None:
    """n8n обращается к CRM с заголовком X-Api-Key (учётка «Header Auth» в n8n)."""
    if not hmac.compare_digest(x_api_key.encode(), get_settings().api_key.encode()):
        raise HTTPException(401, "Неверный X-Api-Key")


def is_logged_in(request: Request) -> bool:
    return request.session.get("user") == get_settings().admin_login
