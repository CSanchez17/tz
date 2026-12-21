"""Transactional email (verify address, reset password).

With SMTP_HOST set, mails go out over SMTP with STARTTLS. Without it nothing is sent; in demo mode the mails are
kept in memory so the e2e tests can follow the links.
"""

import logging
import smtplib
from collections import deque
from email.message import EmailMessage

from app.config import settings

log = logging.getLogger(__name__)

outbox: deque[dict] = deque(maxlen=50)  # demo mode only


def send(to: str, subject: str, body: str) -> None:
    if settings.data_mode == "demo":
        outbox.append({"to": to, "subject": subject, "body": body})
    if not settings.smtp_host:
        if settings.data_mode != "demo":
            log.warning("SMTP_HOST is empty: mail '%s' was not sent", subject)
        return
    msg = EmailMessage()
    msg["From"], msg["To"], msg["Subject"] = settings.mail_from, to, subject
    msg.set_content(body)
    try:
        with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=15) as smtp:
            smtp.starttls()
            if settings.smtp_user:
                smtp.login(settings.smtp_user, settings.smtp_password)
            smtp.send_message(msg)
    except (OSError, smtplib.SMTPException):
        log.exception("mail '%s' could not be sent", subject)
