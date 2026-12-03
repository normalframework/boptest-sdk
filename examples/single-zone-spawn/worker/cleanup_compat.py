"""Narrow PyFMI/Spawn shutdown compatibility for the pinned BOPTEST worker."""
from __future__ import annotations

import tarfile
from pathlib import Path
from typing import Callable, Any


def archive_after_fmu_shutdown(
    fmu: Any,
    test_dir: str | Path,
    archive_path: str | Path,
    archive_name: str,
    reset: Callable,
    logger: Any,
) -> None:
    """Close the FMU while its working tree exists, then archive final reports.

    On shutdown failure, attempt ``free_instance`` once, log the failures, and
    re-raise the original error. The working directory is left intact and no
    archive is presented as complete.
    """
    shutdown_error = None
    try:
        fmu.set_log_level(0)
        fmu.terminate()
    except Exception as exc:
        shutdown_error = exc
        logger.exception("FMU termination failed; preserving simulation files")
        try:
            fmu.free_instance()
        except Exception:
            logger.exception("FMU free_instance also failed; preserving simulation files")
        raise

    try:
        fmu.free_instance()
    except Exception:
        logger.exception("FMU free_instance failed; preserving simulation files")
        raise

    # Keep the archive outside the directory being archived so it cannot be
    # included as a partially written self-member.
    archive_path = Path(archive_path)
    with tarfile.open(archive_path, "w:gz") as archive:
        archive.add(str(test_dir), filter=reset, arcname=archive_name)
