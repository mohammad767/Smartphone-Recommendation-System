"""Interactive host-side Gmail setup. No Django installation or CLI secrets needed."""

import getpass
import os
from pathlib import Path
import re
import smtplib
import ssl
import sys
import tempfile
import warnings

ENV = Path(__file__).resolve().parents[1] / ".env"


def gmail_values(address, password):
    address = address.strip().lower()
    password = password.replace(" ", "")
    if not re.fullmatch(r"[a-z0-9][a-z0-9.]{0,63}@gmail\.com", address):
        raise ValueError("Enter the primary @gmail.com address of the sender.")
    if not re.fullmatch("[a-zA-Z0-9]{16}", password):
        raise ValueError("Use a 16-character Google App Password.")
    return {
        "EMAIL_HOST": "smtp.gmail.com",
        "EMAIL_PORT": "587",
        "EMAIL_USE_TLS": "1",
        "EMAIL_USE_SSL": "0",
        "EMAIL_HOST_USER": address,
        "EMAIL_HOST_PASSWORD": password,
        "DEFAULT_FROM_EMAIL": address,
    }


def configure(path, address, password):
    values = gmail_values(address, password)
    if path.is_symlink() or not path.is_file():
        raise ValueError("Create a regular .env file in the project root first.")
    original = path.read_bytes()
    text = original.decode("utf-8-sig")
    newline = "\r\n" if "\r\n" in text else "\n"
    keys = "|".join(values)
    # Replace even duplicate definitions without rewriting unrelated lines.
    kept = [
        line
        for line in text.splitlines(keepends=True)
        if not re.match(rf"^\s*(?:export\s+)?(?:{keys})\s*=", line)
    ]
    updated = "".join(kept)
    if updated and not updated.endswith("\n"):
        updated += newline
    updated += "".join(f"{key}={value}{newline}" for key, value in values.items())
    # Authenticate only against Google's fixed endpoint, before changing the file.
    with smtplib.SMTP("smtp.gmail.com", 587, timeout=10) as smtp:
        smtp.starttls(context=ssl.create_default_context())
        smtp.login(values["EMAIL_HOST_USER"], values["EMAIL_HOST_PASSWORD"])
    if path.read_bytes() != original:
        raise ValueError(".env changed during verification. Please run setup again.")
    temp = tempfile.NamedTemporaryFile(dir=path.parent, prefix=".env.", delete=False)
    try:
        with temp:
            temp.write(updated.encode("utf-8"))
        os.replace(temp.name, path)
    finally:
        Path(temp.name).unlink(missing_ok=True)


def main():
    if not sys.stdin.isatty():
        sys.exit("Run interactively in a terminal. Do not pipe passwords.")
    print(
        "Gmail setup replaces the email settings in the local .env after successful login."
    )
    print(
        "Enable 2-Step Verification and create an app password at https://myaccount.google.com/apppasswords"
    )
    try:
        address = input("Sender Gmail address: ")
        with warnings.catch_warnings():
            warnings.simplefilter("error", getpass.GetPassWarning)
            password = getpass.getpass("Google App Password (hidden): ")
        configure(ENV, address, password)
    except smtplib.SMTPAuthenticationError:
        sys.exit(
            "Google rejected the login. Check the address and App Password, not your usual password."
        )
    except (smtplib.SMTPException, ssl.SSLError, ConnectionError, TimeoutError):
        sys.exit(
            "Secure connection to Gmail failed. Check access to smtp.gmail.com:587 and TLS."
        )
    except (KeyboardInterrupt, EOFError, getpass.GetPassWarning):
        sys.exit("Setup cancelled. Use an interactive terminal with hidden input.")
    except (OSError, UnicodeError):
        sys.exit(
            "Cannot read/write UTF-8 .env or reach Gmail. No credentials were printed."
        )
    except ValueError as exc:
        sys.exit(str(exc))
    print("Login verified. Credentials saved locally in .env. Keep this file private.")
    print("Run: docker compose up -d --wait web")


if __name__ == "__main__":
    main()
