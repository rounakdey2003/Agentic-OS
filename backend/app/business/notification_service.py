from __future__ import annotations

from email.message import EmailMessage
import smtplib
import httpx
from sqlalchemy.orm import Session

from app.core.config import settings
from app.events.bus import event_bus
from app.models.ai import Notification


def send_notification(
    db: Session,
    organization_id: str,
    recipient_type: str,
    recipient_name: str,
    recipient_contact: str,
    channel: str,
    title: str,
    message: str,
    recipient_id: str | None = None,
    workflow_id: str | None = None,
) -> Notification:
    """
    Create and process a notification.
    External channels (email, webhook) are NEVER falsely reported as delivered when unconfigured.
    """
    delivery_status = "delivered"
    error_reason: str | None = None

    if channel == "email":
        if not settings.SMTP_HOST or not settings.SMTP_FROM_EMAIL:
            delivery_status = "skipped_not_configured"
            error_reason = "SMTP is not configured (set SMTP_HOST and SMTP_FROM_EMAIL to enable external email)."
        else:
            try:
                msg = EmailMessage()
                msg["Subject"] = title
                msg["From"] = settings.SMTP_FROM_EMAIL
                msg["To"] = recipient_contact
                msg.set_content(message)
                with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=5) as server:
                    if settings.SMTP_USER and settings.SMTP_PASSWORD:
                        server.starttls()
                        server.login(settings.SMTP_USER, settings.SMTP_PASSWORD)
                    server.send_message(msg)
                delivery_status = "delivered"
            except Exception as exc:
                delivery_status = "failed"
                error_reason = str(exc)

    elif channel == "webhook":
        if not settings.WEBHOOK_URL:
            delivery_status = "skipped_not_configured"
            error_reason = "WEBHOOK_URL is not configured."
        else:
            try:
                resp = httpx.post(
                    settings.WEBHOOK_URL,
                    json={
                        "title": title,
                        "message": message,
                        "recipient": recipient_name,
                        "workflow_id": workflow_id,
                    },
                    timeout=5.0,
                )
                resp.raise_for_status()
                delivery_status = "delivered"
            except Exception as exc:
                delivery_status = "failed"
                error_reason = str(exc)

    notif = Notification(
        organization_id=organization_id,
        recipient_type=recipient_type,
        recipient_id=recipient_id,
        recipient_name=recipient_name,
        recipient_contact=recipient_contact,
        channel=channel,
        title=title,
        message=message,
        origin_workflow_id=workflow_id,
        delivery_status=delivery_status,
        error_reason=error_reason,
        is_read=(channel != "in_app"),
    )
    db.add(notif)
    db.flush()

    event_bus.publish(
        organization_id,
        "notification.created",
        {
            "id": notif.id,
            "channel": channel,
            "recipient_name": recipient_name,
            "delivery_status": delivery_status,
            "title": title,
            "workflow_id": workflow_id,
        },
    )
    return notif

