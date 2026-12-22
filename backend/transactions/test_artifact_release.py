from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from django.conf import settings
from django.test import SimpleTestCase

from .artifact_release import load_model, load_spec


class ArtifactTests(SimpleTestCase):
    def test_concurrent_first_load_returns_only_complete_modules(self):
        import sys
        from concurrent.futures import ThreadPoolExecutor
        from threading import Event
        from . import ml_service

        name = "_fraudlens_concurrent_test"
        self.addCleanup(sys.modules.pop, name, None)
        started, release, second = Event(), Event(), Event()

        def initialize(module):
            started.set()
            if not release.wait(5):
                raise TimeoutError()
            module.ready = True

        def reader():
            second.set()
            return ml_service._load_module(name, "features.py").ready

        with patch("importlib.machinery.SourceFileLoader.exec_module", side_effect=initialize) as execute:
            with ThreadPoolExecutor(2) as pool:
                first = pool.submit(ml_service._load_module, name, "features.py")
                try:
                    self.assertTrue(started.wait(3))
                    other = pool.submit(reader)
                    self.assertTrue(second.wait(3))
                    self.assertFalse(other.done())
                finally:
                    release.set()
                self.assertTrue(first.result().ready)
                self.assertTrue(other.result())
                execute.assert_called_once()

    def test_failed_import_can_retry(self):
        import sys
        from .ml_service import _load_module

        name = "_fraudlens_failed_test"
        self.addCleanup(sys.modules.pop, name, None)
        with self.assertRaises(FileNotFoundError):
            _load_module(name, "missing_test_module.py")
        self.assertNotIn(name, sys.modules)
        self.assertTrue(_load_module(name, "features.py").FEATURES)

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
