from __future__ import annotations

import ast
import copy
import importlib.util
import os
import shutil
import tarfile
import tempfile
import unittest
from pathlib import Path

JOB = Path("/worker/jobs/boptest_run_test/job.py")
HELPER = Path("/worker/jobs/boptest_run_test/cleanup_compat.py")


class CleanupIntegrationTests(unittest.TestCase):
    def test_patched_job_cleanup_uploads_final_archive_then_removes_files(self):
        source = JOB.read_text(encoding="utf-8")
        tree = ast.parse(source, filename=str(JOB))
        cleanup = next(
            node
            for cls in tree.body if isinstance(cls, ast.ClassDef) and cls.name == "Job"
            for node in cls.body if isinstance(node, ast.FunctionDef) and node.name == "cleanup"
        )
        helper_spec = importlib.util.spec_from_file_location("cleanup_compat", HELPER)
        helper_module = importlib.util.module_from_spec(helper_spec)
        assert helper_spec.loader is not None
        helper_spec.loader.exec_module(helper_module)
        namespace = {
            "os": os,
            "shutil": shutil,
            "tarfile": tarfile,
            "archive_after_fmu_shutdown": helper_module.archive_after_fmu_shutdown,
        }
        exec(compile(ast.Module(body=[copy.deepcopy(cleanup)], type_ignores=[]), str(JOB), "exec"), namespace)
        cleanup_method = namespace["cleanup"]

        events = []

        class Logger:
            def info(self, *_args):
                events.append("info")

            def exception(self, *_args):
                events.append("exception")

        class FMU:
            def __init__(self, test_dir):
                self.test_dir = test_dir

            def set_log_level(self, level):
                self.assert_zero = level == 0
                events.append("log_level")

            def terminate(self):
                (Path(self.test_dir) / "eplusout.end").write_text("final report", encoding="utf-8")
                events.append("terminate")

            def free_instance(self):
                events.append("free")

        class Redis:
            def delete(self, *_args):
                events.append("redis_delete")

        class Client:
            def __init__(self, archive_path):
                self.archive_path = archive_path

            def put_object_tagging(self, **kwargs):
                assert self.archive_path.exists()
                events.append(("tag", kwargs["Key"]))

        class S3:
            def __init__(self, archive_path):
                self.meta = type("Meta", (), {"client": Client(archive_path)})()

        class Bucket:
            def __init__(self, archive_path):
                self.archive_path = archive_path

            def upload_file(self, local_path, key, ExtraArgs):
                assert Path(local_path) == self.archive_path
                assert Path(local_path).is_file()
                assert key == "tests/fake-test.tar.gz"
                assert key != str(local_path)
                assert ExtraArgs == {"ACL": "public-read"}
                with tarfile.open(local_path, "r:gz") as archive:
                    names = archive.getnames()
                    assert "fake-test/eplusout.end" in names
                    assert archive.extractfile("fake-test/eplusout.end").read() == b"final report"
                events.append(("upload", key))

        class Harness:
            def reset(self, tarinfo):
                tarinfo.uid = tarinfo.gid = 0
                tarinfo.uname = tarinfo.gname = "root"
                return tarinfo

            def unsubscribe(self):
                events.append("unsubscribe")

        with tempfile.TemporaryDirectory() as temp:
            simulate_dir = Path(temp) / "simulate"
            simulate_dir.mkdir()
            test_dir = simulate_dir / "fake-test"
            test_dir.mkdir()
            (test_dir / "initial.txt").write_text("initial", encoding="utf-8")
            archive_path = simulate_dir / "fake-test.tar.gz"
            harness = Harness()
            harness.testid = "fake-test"
            harness.logger = Logger()
            harness.redis = Redis()
            harness.testKey = "test-key"
            harness.userTestsKey = None
            harness.simulate_dir = str(simulate_dir)
            harness.test_dir = str(test_dir)
            harness.s3_bucket = Bucket(archive_path)
            harness.s3_bucket_name = "fake-bucket"
            harness.user = "test-user"
            harness.testcaseKey = "single_zone_spawn_g36"
            harness.s3 = S3(archive_path)
            harness.tc = type("TestCase", (), {"fmu": FMU(test_dir)})()
            original_cwd = os.getcwd()
            try:
                cleanup_method(harness)
            finally:
                os.chdir(original_cwd)

            self.assertFalse(archive_path.exists())
            self.assertFalse(test_dir.exists())
            self.assertIn(("upload", "tests/fake-test.tar.gz"), events)
            self.assertIn(("tag", "tests/fake-test.tar.gz"), events)
            self.assertLess(events.index("terminate"), events.index("free"))
            self.assertLess(events.index("free"), next(i for i, e in enumerate(events) if isinstance(e, tuple) and e[0] == "upload"))
            self.assertLess(next(i for i, e in enumerate(events) if isinstance(e, tuple) and e[0] == "upload"), next(i for i, e in enumerate(events) if isinstance(e, tuple) and e[0] == "tag"))


if __name__ == "__main__":
    unittest.main()
