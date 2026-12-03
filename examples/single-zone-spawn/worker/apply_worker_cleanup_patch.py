from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path

UPSTREAM_VERSION = "0.9.0"
UPSTREAM_COMMIT = "9b1610bf7a108826bb3d22c72bffd2d71d7bb0a9"
UPSTREAM_IMAGE = os.environ.get(
    "NF_BOPTEST_UPSTREAM_WORKER_IMAGE", "nf-boptest/worker:0.9.0-9b1610b"
)
UPSTREAM_IMAGE_ID = os.environ.get("NF_BOPTEST_UPSTREAM_WORKER_IMAGE_ID", "unverified")
UPSTREAM_JOB = Path("/worker/jobs/boptest_run_test/job.py")
UPSTREAM_JOB_SHA256 = "64d729001cb00ad0c6c140a99526a8c4e6318a3abc5f9bd6dee0dd1a0602b0a1"
PROVENANCE = Path("/opt/nf-boptest-sdk/worker-cleanup-patch.json")
PATCH_ID = "nf-boptest-worker-cleanup-before-archive/2"

IMPORT_OLD = "from boptest.lib.testcase import TestCase\n"
IMPORT_NEW = IMPORT_OLD + "from .cleanup_compat import archive_after_fmu_shutdown\n"
BLOCK_OLD = '''        tarname = "%s.tar.gz" % self.testid
        tar = tarfile.open(tarname, "w:gz")
        tar.add(self.test_dir, filter=self.reset, arcname=self.testid)
        tar.close()
'''
BLOCK_NEW = '''        tarname = "%s.tar.gz" % self.testid
        archive_path = os.path.join(self.simulate_dir, tarname)
        archive_after_fmu_shutdown(
            self.tc.fmu,
            self.test_dir,
            archive_path,
            self.testid,
            self.reset,
            self.logger,
        )
'''
LEVEL_OLD = '''        # Disable logging to prevent a trailing log file to be generated in the simulat dir
        self.tc.fmu.set_log_level(0)
'''
LEVEL_NEW = "        os.remove(archive_path)\n"
UPLOAD_OLD = "        self.s3_bucket.upload_file(tarname, uploadkey, ExtraArgs={'ACL': 'public-read'})"
UPLOAD_NEW = "        self.s3_bucket.upload_file(archive_path, uploadkey, ExtraArgs={'ACL': 'public-read'})"


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def replace_once(text: str, old: str, new: str, label: str) -> str:
    count = text.count(old)
    if count != 1:
        raise SystemExit(f"refusing cleanup patch: expected one {label}, found {count}")
    return text.replace(old, new, 1)


def main() -> None:
    version = Path("/boptest/version.txt").read_text(encoding="utf-8").strip()
    if version != UPSTREAM_VERSION:
        raise SystemExit(f"refusing cleanup patch: BOPTEST version is {version!r}")
    original = UPSTREAM_JOB.read_bytes()
    original_sha = sha256(original)
    if original_sha != UPSTREAM_JOB_SHA256:
        raise SystemExit(f"refusing cleanup patch: job.py SHA256 is {original_sha}")
    newline = "\r\n" if b"\r\n" in original else "\n"
    text = original.decode("utf-8").replace("\r\n", "\n")
    text = replace_once(text, IMPORT_OLD, IMPORT_NEW, "TestCase import anchor")
    text = replace_once(text, BLOCK_OLD, BLOCK_NEW, "archive block")
    text = replace_once(text, LEVEL_OLD, LEVEL_NEW, "post-archive log-level block")
    text = replace_once(text, UPLOAD_OLD, UPLOAD_NEW, "archive upload source")
    patched = text.replace("\n", newline).encode("utf-8")
    UPSTREAM_JOB.write_bytes(patched)

    helper = Path("/worker/jobs/boptest_run_test/cleanup_compat.py").read_bytes()
    patcher = Path(__file__).read_bytes()
    image_id_status = "operator_supplied" if UPSTREAM_IMAGE_ID.startswith("sha256:") and len(UPSTREAM_IMAGE_ID) == 71 else "unverified"
    PROVENANCE.parent.mkdir(parents=True, exist_ok=True)
    PROVENANCE.write_text(json.dumps({
        "patch_id": PATCH_ID,
        "upstream_boptest_version": UPSTREAM_VERSION,
        "upstream_boptest_commit": UPSTREAM_COMMIT,
        "upstream_worker_image_reference": UPSTREAM_IMAGE,
        "upstream_worker_image_id_input": UPSTREAM_IMAGE_ID,
        "upstream_worker_image_id_status": image_id_status,
        "patched_file": str(UPSTREAM_JOB),
        "upstream_patched_file_sha256": original_sha,
        "patched_file_sha256": sha256(patched),
        "patcher_sha256": sha256(patcher),
        "cleanup_helper_sha256": sha256(helper),
        "scope": "set FMI log level, terminate and free PyFMI FMU before archiving its job directory; retain the directory and raise on shutdown failure",
    }, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"applied {PATCH_ID}; upstream job SHA verified {original_sha}")


if __name__ == "__main__":
    main()
