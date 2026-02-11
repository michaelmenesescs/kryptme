"""
Email alert delivery module.

Sends daily scanner reports via SMTP email with a nicely formatted
HTML body so the recipient can read and act on opportunities.
"""

import logging
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

from scanner import config

logger = logging.getLogger(__name__)


def is_configured() -> bool:
    """Check if email credentials and recipients are set."""
    return bool(
        config.EMAIL_ENABLED
        and config.EMAIL_SMTP_USER
        and config.EMAIL_SMTP_PASSWORD
        and config.EMAIL_TO
    )


def send_report(
    subject: str,
    html_body: str,
    plain_body: str = "",
) -> bool:
    """
    Send an email with the scanner report.

    Args:
        subject: Email subject line.
        html_body: HTML-formatted report body.
        plain_body: Plain-text fallback (optional, derived from html if empty).

    Returns:
        True if sent successfully, False otherwise.
    """
    if not is_configured():
        logger.warning(
            "Email not configured. Set EMAIL_ENABLED=true and provide "
            "SMTP credentials and EMAIL_TO in .env"
        )
        return False

    sender = config.EMAIL_FROM or config.EMAIL_SMTP_USER
    recipients = [r.strip() for r in config.EMAIL_TO.split(",") if r.strip()]

    if not recipients:
        logger.warning("No email recipients configured.")
        return False

    msg = MIMEMultipart("alternative")
    msg["Subject"] = f"{config.EMAIL_SUBJECT_PREFIX} {subject}"
    msg["From"] = sender
    msg["To"] = ", ".join(recipients)

    # Attach plain text first, then HTML (email clients prefer last)
    if plain_body:
        msg.attach(MIMEText(plain_body, "plain", "utf-8"))
    msg.attach(MIMEText(html_body, "html", "utf-8"))

    try:
        with smtplib.SMTP(
            config.EMAIL_SMTP_HOST, config.EMAIL_SMTP_PORT, timeout=30
        ) as server:
            server.ehlo()
            server.starttls()
            server.ehlo()
            server.login(config.EMAIL_SMTP_USER, config.EMAIL_SMTP_PASSWORD)
            server.sendmail(sender, recipients, msg.as_string())

        logger.info("Email sent to %s", ", ".join(recipients))
        return True
    except smtplib.SMTPAuthenticationError:
        logger.error(
            "SMTP authentication failed. Check EMAIL_SMTP_USER and "
            "EMAIL_SMTP_PASSWORD. For Gmail, use an App Password."
        )
        return False
    except smtplib.SMTPException as e:
        logger.error("SMTP error sending email: %s", e)
        return False
    except OSError as e:
        logger.error("Network error sending email: %s", e)
        return False
