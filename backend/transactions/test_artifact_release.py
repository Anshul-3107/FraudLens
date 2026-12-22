from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from django.conf import settings
from django.test import SimpleTestCase

from .artifact_release import load_model, load_spec


class ArtifactTests(SimpleTestCase):
    @patch("transactions.artifact_release.joblib.load")
    def test_reject_before_deserialization(self, load):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "xgb_with_iso.joblib"
            path.write_bytes(b"unexpected")
            with self.assertRaises(ValueError):
                load_model(path, path.name)
            load.assert_not_called()

    def test_threshold_line_endings_and_substitution(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "threshold.json"
            spec = (Path(settings.ML_ARTIFACTS_DIR) / path.name).read_text()
            for newline in ("\n", "\r\n"):
                path.write_bytes(spec.replace("\n", newline).encode())
                self.assertIn("threshold", load_spec(path, path.name))
            path.write_text('{"threshold": 0.01}')
            with self.assertRaises(ValueError):
                load_spec(path, path.name)
