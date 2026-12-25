"""Run explicitly with pytest ci/browser.py after building the Next.js app."""

import json
import os
import shutil
import subprocess
from pathlib import Path
from unittest.mock import patch

from django.core.management import call_command

from apps.smartphones.models import Smartphone
from apps.smartphones.services import record_check


def test_browser(live_server, settings, tmp_path):
    settings.CSRF_TRUSTED_ORIGINS = ["http://127.0.0.1:3091"]
    settings.CATALOG_REDIS_URL = ""
    settings.OTP_SENDER = "ci.browser.capture_sms"
    call_command("create_smartphone_data")
    phone = Smartphone.objects.get(name="iPhone 17 Pro")
    data = Path(__file__).resolve().parents[1] / "apps/smartphones/data/details.json"
    phone.details = json.loads(data.read_text(encoding="utf-8"))["apple-iphone-17-pro"]
    phone.save(update_fields=["details"])
    for amount in (120000000, 100000000):
        record_check(
            phone,
            "zoomit",
            "available",
            amount=amount,
            url="https://www.zoomit.ir/product/apple-iphone-17-pro/",
            variants={(12, 1024): 130000000},
        )

    frontend = Path(__file__).resolve().parents[2] / "frontend"
    build = frontend / ".next"
    for src, dst in [
        (frontend / "public", "public"),
        (build / "static", ".next/static"),
    ]:
        shutil.copytree(src, build / "standalone" / dst, dirs_exist_ok=True)

    # Deliver the real generated code to the isolated browser test, never to an SMS provider.
    inbox = tmp_path / "sms.txt"
    with patch("apps.accounts.services.otp.import_string") as sender:
        sender.return_value.side_effect = lambda phone, code: inbox.write_text(code)
        subprocess.run(
            [shutil.which("npm"), "test"],
            cwd=frontend,
            env={
                **os.environ,
                "BACKEND_URL": live_server.url,
                "TEST_INBOX": str(inbox),
            },
            check=True,
        )
