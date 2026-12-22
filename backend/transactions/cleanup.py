"""Commit account changes before removing files. Retry failed removals safely."""
import logging
from pathlib import Path
import re

from django.conf import settings
from django.db import transaction

from .models import PendingFileDeletion, UserProfile

logger = logging.getLogger("fraudlens.security")


def enqueue(kind, name):
    job = PendingFileDeletion.objects.create(kind=kind, name=name)
    transaction.on_commit(lambda: remove_file(job), robust=True)


def remove_file(job):
    try:
        if job.kind == "avatar" and re.fullmatch(r"avatars/[A-Za-z0-9_.-]+", job.name):
            if not UserProfile.objects.filter(avatar=job.name).exists():
                UserProfile._meta.get_field("avatar").storage.delete(job.name)
        elif job.kind == "model" and re.fullmatch(r"(?:usd_v1/)?card_[0-9]+_iso\.joblib", job.name):
            root = Path(settings.ML_PERSONAL_DIR).resolve()
            target = root / job.name
            if target.parent.resolve() != target.parent:
                raise ValueError("Unexpected model directory")
            target.unlink(missing_ok=True)
        else:
            raise ValueError("Unexpected file name")
    except (ValueError, OSError) as exc:
        logger.error("Cleanup pending job=%s type=%s", job.pk, type(exc).__name__)
        return False
    job.delete()
    return True
