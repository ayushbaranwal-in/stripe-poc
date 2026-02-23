import asyncio
import logging
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

logger = logging.getLogger(__name__)


class EmailService:
    def __init__(
        self,
        host: str,
        port: int,
        user: str,
        password: str,
        notify_to: str,
    ) -> None:
        self._host = host
        self._port = port
        self._user = user
        self._password = password
        self._notify_to = notify_to
        self._enabled = bool(host and user and password and notify_to)
        if not self._enabled:
            logger.info("Email notifications disabled (SMTP not configured)")

    async def notify_subscription_event(
        self,
        event_type: str,
        subscription_id: str,
        customer_id: str,
        status: str,
    ) -> None:
        if not self._enabled:
            return
        subject = f"[Stripe] Subscription {event_type}"
        body = (
            f"Event:           {event_type}\n"
            f"Subscription ID: {subscription_id}\n"
            f"Customer ID:     {customer_id}\n"
            f"Status:          {status}\n"
        )
        await asyncio.to_thread(self._send_sync, subject, body)

    async def notify_credits_event(
        self,
        event_type: str,
        customer_id: str,
        balance: int,
    ) -> None:
        if not self._enabled:
            return
        subject = f"[Stripe] Credits {event_type}"
        body = (
            f"Event:       {event_type}\n"
            f"Customer ID: {customer_id}\n"
            f"Balance:     {balance} credits\n"
        )
        await asyncio.to_thread(self._send_sync, subject, body)

    def _send_sync(self, subject: str, body: str) -> None:
        msg = MIMEMultipart()
        msg["From"] = self._user
        msg["To"] = self._notify_to
        msg["Subject"] = subject
        msg.attach(MIMEText(body, "plain"))
        try:
            with smtplib.SMTP(self._host, self._port) as smtp:
                smtp.ehlo()
                smtp.starttls()
                smtp.login(self._user, self._password)
                smtp.send_message(msg)
            logger.info("Email sent: %s → %s", subject, self._notify_to)
        except Exception:
            logger.exception("Failed to send email notification")
