"""Демо-SMTP: ловит письма из узла «Send Email» n8n и показывает их в разделе «Почта» CRM.

В учётке SMTP в n8n укажите host `api`, порт 2525, без TLS. Для боевого режима — данные
настоящего почтового сервиса (Яндекс 360, Unisender, Mailgun…).
"""

import asyncio
import logging
from email import message_from_bytes, policy

from aiosmtpd.smtp import SMTP, AuthResult, LoginPassword

from ..db import sessionmaker
from ..models import Email

log = logging.getLogger("smtp-mock")


class Handler:
    async def handle_DATA(self, server, session, envelope):
        msg = message_from_bytes(envelope.content, policy=policy.default)
        text = html = ""
        for part in msg.walk():
            ctype = part.get_content_type()
            if ctype == "text/plain" and not text:
                text = part.get_content()
            elif ctype == "text/html" and not html:
                html = part.get_content()
        async with sessionmaker()() as s:
            s.add(Email(mail_from=str(msg.get("From", envelope.mail_from)),
                        mail_to=str(msg.get("To", ", ".join(envelope.rcpt_tos))),
                        subject=str(msg.get("Subject", "")), text=text, html=html))
            await s.commit()
        log.info("письмо для %s: %s", envelope.rcpt_tos, msg.get("Subject"))
        return "250 OK"


def _accept_any(server, session, envelope, mechanism, auth_data):
    return AuthResult(success=True)


async def start(host: str, port: int) -> asyncio.base_events.Server:
    loop = asyncio.get_running_loop()
    return await loop.create_server(
        lambda: SMTP(Handler(), authenticator=_accept_any, auth_require_tls=False, enable_SMTPUTF8=True),
        host=host, port=port,
    )


__all__ = ["start", "LoginPassword"]
