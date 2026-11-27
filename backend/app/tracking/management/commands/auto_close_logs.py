from django.core.management.base import BaseCommand

from app.tracking.services.autoclose import close_stale_logs


class Command(BaseCommand):
    help = "Close OPEN daily logs past the auto-close cutoff (BR-07). Idempotent."

    def handle(self, *args, **options):
        closed = close_stale_logs()
        self.stdout.write(
            self.style.SUCCESS(f"Closed {closed} stale log(s).")
        )
