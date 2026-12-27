import smtplib
import ssl
from unittest.mock import patch

import pytest
from setup_gmail import configure


@patch("setup_gmail.smtplib.SMTP")
def test_gmail_setup_replaces_only_email_values(smtp, tmp_path):
    env = tmp_path / ".env"
    other = b"DJANGO_DEBUG=1\r\n# test\r\nDB_PASSWORD='demo'\r\n"
    env.write_bytes(
        other
        + b"EMAIL_HOST=old\r\nexport EMAIL_HOST_PASSWORD = old\r\nEMAIL_HOST=twice\r\n"
    )
    for _ in range(2):
        configure(env, " Demo@GMAIL.COM ", "abcd efgh ijkl mnop")
    smtp.assert_called_with("smtp.gmail.com", 587, timeout=10)
    calls = smtp.return_value.__enter__.return_value.method_calls
    assert [c[0] for c in calls] == ["starttls", "login"] * 2
    assert calls[0].kwargs["context"].verify_mode == ssl.CERT_REQUIRED
    assert calls[1].args == ("demo@gmail.com", "abcdefghijklmnop")
    data = env.read_bytes()
    assert data.startswith(other)
    assert data.count(b"EMAIL_HOST=") == 1
    assert b"EMAIL_HOST_PASSWORD=abcdefghijklmnop\r\n" in data
    assert b"DEFAULT_FROM_EMAIL=demo@gmail.com" in data


@patch("setup_gmail.smtplib.SMTP")
def test_gmail_setup_preserves_file_on_failure(smtp, tmp_path):
    env = tmp_path / ".env"
    env.write_text("DB_NAME=demo")
    with pytest.raises(ValueError):
        configure(env, "demo@gmail.com", "short")
    with pytest.raises(ValueError):
        configure(env, "demo@gmail.com\nDB_NAME=test", "abcdefghijklmnop")
    smtp.assert_not_called()
    smtp.return_value.__enter__.return_value.login.side_effect = (
        smtplib.SMTPAuthenticationError(535, b"bad")
    )
    with pytest.raises(smtplib.SMTPAuthenticationError):
        configure(env, "demo@gmail.com", "abcdefghijklmnop")
    assert env.read_text() == "DB_NAME=demo"
