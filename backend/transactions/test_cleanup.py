from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.db import transaction
from rest_framework.test import APITestCase

from .cleanup import enqueue
from .models import Card, PendingFileDeletion, UserBehaviorProfile, UserProfile


class DeletionTests(APITestCase):
    def test_account_cleanup_waits_for_commit_and_retries(self):
        owner = get_user_model().objects.create_user(username="delete")
        self.client.force_authenticate(owner)
        card = Card.objects.create(owner=owner, card_ref="test")
        with TemporaryDirectory() as folder, self.settings(ML_PERSONAL_DIR=folder, MEDIA_ROOT=folder):
            root = Path(folder)
            avatar = root / "avatars/test.png"
            avatar.parent.mkdir()
            avatar.touch()
            other = root / "other.joblib"
            other.touch()
            model = root / "usd_v1" / f"card_{card.pk}_iso.joblib"
            model.parent.mkdir()
            model.touch()
            UserProfile.objects.create(user=owner, avatar="avatars/test.png")
            UserBehaviorProfile.objects.create(card=card, model_artifact_path=str(other), usd_model_path=str(model))
            with patch.object(Path, "unlink", side_effect=OSError), self.captureOnCommitCallbacks(execute=True):
                response = self.client.delete("/api/v1/auth/me/", {}, format="json")
                self.assertEqual(response.status_code, 200)
                self.assertTrue(avatar.exists())
                self.assertTrue(model.exists())
            self.assertFalse(avatar.exists())
            self.assertEqual(PendingFileDeletion.objects.count(), 2)
            call_command("retry_file_cleanup")
            self.assertFalse(PendingFileDeletion.objects.exists())
            self.assertFalse(model.exists())
            self.assertTrue(other.exists())

    def test_rollback_discards_deletions(self):
        with self.captureOnCommitCallbacks(execute=True) as callbacks:
            with transaction.atomic():
                enqueue("avatar", "avatars/example.png")
                transaction.set_rollback(True)
        self.assertFalse(callbacks)
        self.assertFalse(PendingFileDeletion.objects.exists())
