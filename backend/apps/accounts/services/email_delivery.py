"""Only operator-facing diagnostics. Never expose SMTP responses or secrets."""

from smtplib import (
    SMTPAuthenticationError,
    SMTPNotSupportedError,
    SMTPRecipientsRefused,
    SMTPSenderRefused,
)
from ssl import SSLError
from email.utils import parseaddr
from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import validate_email


def configuration_error():
    if not settings.EMAIL_HOST or not settings.DEFAULT_FROM_EMAIL:
        return "Set EMAIL_HOST and DEFAULT_FROM_EMAIL."
    try:
        validate_email(parseaddr(settings.DEFAULT_FROM_EMAIL)[1])
    except ValidationError:
        return "DEFAULT_FROM_EMAIL is invalid."
    if bool(settings.EMAIL_HOST_USER) != bool(settings.EMAIL_HOST_PASSWORD):
        return "Set both EMAIL_HOST_USER and EMAIL_HOST_PASSWORD."
    if (
        settings.EMAIL_HOST.lower() == "smtp.gmail.com"
        and not settings.EMAIL_HOST_PASSWORD
    ):
        return "Gmail requires an address and an App Password."
    if (
        settings.EMAIL_HOST_USER or settings.EMAIL_HOST.lower() == "smtp.gmail.com"
    ) and not (settings.EMAIL_USE_TLS or settings.EMAIL_USE_SSL):
        return "Enable STARTTLS or implicit TLS before authenticating."
    return None


def diagnostic(error):
    if isinstance(error, SMTPAuthenticationError):
        return "SMTP authentication failed. For Gmail, check 2-Step Verification and the App Password."
    if isinstance(error, (SSLError, SMTPNotSupportedError)):
        return "SMTP TLS failed. Check the server certificate and the TLS mode for this port."
    if isinstance(error, (SMTPRecipientsRefused, SMTPSenderRefused)):
        return "SMTP rejected the sender or recipient. Check the authorized address."
    if isinstance(error, (ConnectionError, TimeoutError)):
        return "Cannot connect to SMTP. Check the host, port and network."
    return "SMTP delivery unavailable. Check the server, port, TLS mode and sender settings."
