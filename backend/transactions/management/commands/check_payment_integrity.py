"""Read-only preflight before applying transactions.0013."""
from django.core.management.base import BaseCommand, CommandError
from django.db.models import Count

from transactions.models import Alert, Card, Investigation, Transaction


class Command(BaseCommand):
    help = "Count constraint violations in existing payment data without printing records."

    def handle(self, **options):
        failed = False
        for model in (Card, Transaction, Alert, Investigation):
            checks = {c.name: Count("pk", filter=~c.condition) for c in model._meta.constraints}
            for name, count in model.objects.aggregate(**checks).items():
                self.stdout.write(f"{name} violations={count}")
                failed |= count > 0
        if failed:
            raise CommandError("Resolve invalid rows before migration 0013.")
