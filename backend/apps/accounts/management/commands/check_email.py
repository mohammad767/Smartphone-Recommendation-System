from email.utils import parseaddr

from django.conf import settings
from django.core.mail import get_connection, send_mail
from django.core.management.base import BaseCommand, CommandError

from apps.accounts.services.email_delivery import configuration_error, diagnostic


class Command(BaseCommand):
    help = "Check SMTP connectivity and credentials without printing them or sending mail by default."

    def add_arguments(self, parser):
        parser.add_argument(
            "--send-to-self",
            action="store_true",
            help="Send one test email to DEFAULT_FROM_EMAIL.",
        )

    def handle(self, *args, **options):
        error = configuration_error()
        if error:
            raise CommandError(error)
        try:
            with get_connection() as connection:
                if options["send_to_self"]:
                    sent = send_mail(
                        "آزمایش ارسال ایمیل گوشی‌یار",
                        "گوشی‌یار می‌تواند از این سرویس ایمیل بفرستد. این پیام کد ورود ندارد.",
                        settings.DEFAULT_FROM_EMAIL,
                        [parseaddr(settings.DEFAULT_FROM_EMAIL)[1]],
                        connection=connection,
                    )
                    if sent != 1:
                        raise CommandError("The test message was not accepted.")
        except CommandError:
            raise
        except Exception as exc:
            raise CommandError(diagnostic(exc)) from None
        self.stdout.write(
            self.style.SUCCESS(
                "SMTP accepted the test message. Check the inbox and spam folder."
                if options["send_to_self"]
                else "SMTP connection OK. No message sent."
            )
        )
