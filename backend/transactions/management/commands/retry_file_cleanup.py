from django.core.management.base import BaseCommand, CommandError

from transactions.cleanup import remove_file
from transactions.models import PendingFileDeletion


class Command(BaseCommand):
    help = "Retry committed file deletions after storage failures."

    def handle(self, **options):
        failed = 0
        for job in PendingFileDeletion.objects.order_by("pk").iterator(chunk_size=100):
            if not remove_file(job):
                failed += 1
        if failed:
            raise CommandError(f"{failed} file deletions still pending")
