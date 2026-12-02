#!/usr/bin/env python3
"""Write the BOPTEST SDK compatibility manifest from the checkout and locally available images.

Everything recorded is read from the files and images on this machine; nothing is assumed. Fields that could not be
read are written as null with a reason in "unavailable". Image presence and upstream platform constraints are kept
separate from test qualification; this script does not treat a local image or host architecture as test evidence.
"""

import argparse
import datetime
import hashlib
import json
import os
import platform
import re
import subprocess
import sys
import zipfile

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
UP = os.path.join(ROOT, "project1-boptest")
SCHEMA = "nf-boptest-compat/1"


def sh(*args, cwd=ROOT):
    try:
        return subprocess.check_output(args, cwd=cwd, stderr=subprocess.DEVNULL, text=True).strip()
    except Exception:
        return None


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def grep(path, pattern):
    try:
        with open(path, encoding="utf-8") as fh:
            m = re.search(pattern, fh.read(), re.M)
        return m.group(1) if m else None
    except OSError:
        return None


def fmu_info(path):
    info = {"sha256": sha256(path), "bytes": os.path.getsize(path)}
    try:
        with zipfile.ZipFile(path) as z:
            md = z.read("modelDescription.xml").decode("utf-8", "replace")
            for key in ("fmiVersion", "generationTool", "generationDateAndTime", "modelName"):
                m = re.search(r'\b%s="([^"]*)"' % key, md)
                info[key] = m.group(1) if m else None
            info["binaries"] = sorted({n.split("/")[1] for n in z.namelist() if n.startswith("binaries/") and n.count("/") >= 2})
    except Exception as exc:
        info["error"] = str(exc)
    return info


def image(ref):
    out = sh("docker", "image", "inspect", ref, "--format", "{{json .}}")
    if not out:
        return None
    d = json.loads(out)
    return {"ref": ref, "id": d.get("Id"), "repo_digests": d.get("RepoDigests") or [],
            "architecture": d.get("Architecture"), "os": d.get("Os"), "created": d.get("Created"),
            "size_bytes": d.get("Size")}


def platform_report(images):
    """Separate upstream platform constraints from locally observed images and qualification evidence."""
    observed = {}
    for name, record in images.items():
        if not isinstance(record, dict) or not record.get("os") or not record.get("architecture"):
            continue
        platform_id = "%s/%s" % (record["os"], record["architecture"])
        observed.setdefault(platform_id, []).append(name)
    return {
        "upstream_constraints": {
            "linux/amd64": "required by the pinned upstream worker and x86_64 testcase FMUs",
            "linux/arm64": "unsupported by the pinned upstream worker and x86_64 testcase FMUs",
        },
        "observed_local_images": {key: sorted(value) for key, value in sorted(observed.items())},
        "qualification": {
            "status": "not_provided",
            "receipt": None,
            "reason": "image presence and host platform do not prove a tested platform; no validated receipt was supplied",
        },
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="compatibility-manifest.json")
    ap.add_argument("--image-tag", default=os.getenv("BOPTEST_IMAGE_TAG", "0.9.0-9b1610b"))
    ap.add_argument("--sdk-image-tag", default=os.getenv("SDK_IMAGE_TAG", "dev"))
    ap.add_argument("--testcases", default="bestest_air,multizone_office_complex_air,multizone_office_simple_air")
    a = ap.parse_args()
    unavailable = {}
    worker_df = os.path.join(UP, "service", "worker", "Dockerfile")
    upstream_sha = sh("git", "rev-parse", "HEAD", cwd=UP)
    m = {
        "schema": SCHEMA,
        "generated_at": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
        "sdk": {"sha": sh("git", "rev-parse", "HEAD"), "branch": sh("git", "rev-parse", "--abbrev-ref", "HEAD"),
                "dirty": bool(sh("git", "status", "--porcelain", "--untracked-files=no")),
                "requirements_sha256": sha256(os.path.join(ROOT, "requirements.txt"))},
        "boptest": {"repo": "https://github.com/ibpsa/project1-boptest", "sha": upstream_sha,
                    "tag": sh("git", "describe", "--tags", "--exact-match", cwd=UP),
                    "version_txt": open(os.path.join(UP, "version.txt")).read().strip(),
                    "worker_requirements_sha256": sha256(os.path.join(UP, "service", "worker", "requirements", "production.txt")),
                    "web_package_lock_sha256": sha256(os.path.join(UP, "service", "web", "server", "package-lock.json"))},
        "runtime": {"worker_base_image": grep(worker_df, r"^FROM\s+(?:--platform=\S+\s+)?(\S+)"),
                    "worker_platform": grep(worker_df, r"^FROM\s+--platform=(\S+)"),
                    "spawn_version": grep(worker_df, r"SPAWN_VERSION[ =]+(\S+)"),
                    "miniconda": grep(worker_df, r"(Miniconda3-\S+\.sh)"),
                    "worker_python": grep(worker_df, r"conda create --name \S+ python=(\S+)"),
                    "pyfmi": grep(worker_df, r"pyfmi=(\S+)"),
                    "bridge_base_image": grep(os.path.join(ROOT, "Dockerfile"), r"^FROM\s+(\S+)")},
        "images": {},
        "testcases": {},
        "host": {"os": platform.system(), "release": platform.release(), "machine": platform.machine(),
                 "cpus": os.cpu_count(), "docker": sh("docker", "version", "--format", "{{.Server.Version}}")},
        "unavailable": unavailable,
    }
    for svc in ("web", "worker", "provision"):
        m["images"][svc] = image("nf-boptest/%s:%s" % (svc, a.image_tag))
    m["images"]["bacnet"] = image("nf-boptest/bacnet:%s" % a.sdk_image_tag)
    for k, v in m["images"].items():
        if v is None:
            unavailable["images.%s" % k] = "image not built on this machine"
    m["platforms"] = platform_report(m["images"])
    for tc in [t for t in a.testcases.split(",") if t]:
        d = os.path.join(UP, "testcases", tc)
        fmu = os.path.join(d, "models", "wrapped.fmu")
        entry = {"present": os.path.isdir(d)}
        if os.path.exists(fmu):
            entry["fmu"] = fmu_info(fmu)
        else:
            unavailable["testcases.%s.fmu" % tc] = "no models/wrapped.fmu in the checkout"
        cfg = os.path.join(d, "models", "config.json") if os.path.exists(os.path.join(d, "models", "config.json")) else None
        ttl = os.path.join(d, "models", "bacnet.ttl")
        if os.path.exists(ttl):
            entry["bacnet_ttl_sha256"] = sha256(ttl)
        if cfg:
            entry["config_sha256"] = sha256(cfg)
        m["testcases"][tc] = entry
    with open(os.path.join(ROOT, a.out) if not os.path.isabs(a.out) else a.out, "w") as fh:
        json.dump(m, fh, indent=1, sort_keys=True)
    print(json.dumps({"written": a.out, "unavailable": unavailable}))


if __name__ == "__main__":
    sys.exit(main())
