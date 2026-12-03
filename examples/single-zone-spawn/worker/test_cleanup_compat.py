import logging
import shutil
import tarfile
import tempfile
import unittest
from pathlib import Path

from cleanup_compat import archive_after_fmu_shutdown


class FakeFMU:
    def __init__(self, directory, events, terminate_error=None):
        self.directory = Path(directory)
        self.events = events
        self.terminate_error = terminate_error

    def set_log_level(self, level):
        self.events.append(("log_level", level, self.directory.exists()))

    def terminate(self):
        self.events.append(("terminate", self.directory.exists()))
        if self.terminate_error is not None:
            raise self.terminate_error
        (self.directory / "final-energyplus-report.txt").write_text("shutdown output", encoding="utf-8")

    def free_instance(self):
        self.events.append(("free_instance", self.directory.exists()))


class RecordingLogger:
    def __init__(self):
        self.exception_messages = []

    def exception(self, message):
        self.exception_messages.append(message)


def reset_tarinfo(member):
    member.uid = member.gid = 0
    member.uname = member.gname = "root"
    return member


class CleanupCompatTests(unittest.TestCase):
    def test_terminate_output_is_archived_before_directory_removal(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            test_dir = root / "test-id"
            test_dir.mkdir()
            (test_dir / "ordinary.txt").write_text("before", encoding="utf-8")
            archive_path = root / "test-id.tar.gz"
            events = []
            fmu = FakeFMU(test_dir, events)

            archive_after_fmu_shutdown(
                fmu, test_dir, archive_path, "test-id", reset_tarinfo, RecordingLogger()
            )

            self.assertEqual(events, [
                ("log_level", 0, True),
                ("terminate", True),
                ("free_instance", True),
            ])
            self.assertTrue(test_dir.exists())
            with tarfile.open(archive_path, "r:gz") as archive:
                self.assertEqual(
                    archive.extractfile("test-id/final-energyplus-report.txt").read(),
                    b"shutdown output",
                )
                self.assertEqual(archive.extractfile("test-id/ordinary.txt").read(), b"before")
            shutil.rmtree(test_dir)
            self.assertFalse(test_dir.exists())

    def test_terminate_failure_preserves_error_and_working_directory(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            test_dir = root / "test-id"
            test_dir.mkdir()
            (test_dir / "diagnostic.txt").write_text("keep", encoding="utf-8")
            archive_path = root / "test-id.tar.gz"
            events = []
            original = RuntimeError("original terminate failure")
            logger = RecordingLogger()
            fmu = FakeFMU(test_dir, events, original)

            with self.assertRaises(RuntimeError) as caught:
                archive_after_fmu_shutdown(
                    fmu, test_dir, archive_path, "test-id", reset_tarinfo, logger
                )

            self.assertIs(caught.exception, original)
            self.assertEqual(len(logger.exception_messages), 1)
            self.assertEqual(events, [
                ("log_level", 0, True),
                ("terminate", True),
                ("free_instance", True),
            ])
            self.assertTrue(test_dir.exists())
            self.assertFalse(archive_path.exists())


if __name__ == "__main__":
    unittest.main()
