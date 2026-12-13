import os
import shutil
import time
import uuid
import zipfile
from pathlib import Path

TEMP_DIR = Path("/tmp/imgfetch_sessions")
TTL_SECONDS = 60 * 60
MAX_ACTIVE_JOBS = 2
MIN_FREE_BYTES = 600 * 1024 * 1024

active_jobs = 0


def ensure_storage() -> None:
    TEMP_DIR.mkdir(parents=True, exist_ok=True)


def cleanup_expired() -> None:
    ensure_storage()
    now = time.time()
    for item in TEMP_DIR.iterdir():
        try:
            age = now - item.stat().st_mtime
            if age > TTL_SECONDS:
                if item.is_dir():
                    shutil.rmtree(item, ignore_errors=True)
                else:
                    item.unlink(missing_ok=True)
        except OSError:
            pass


def check_capacity() -> bool:
    cleanup_expired()
    if active_jobs >= MAX_ACTIVE_JOBS:
        return False
    usage = shutil.disk_usage(TEMP_DIR)
    if usage.free < MIN_FREE_BYTES:
        return False
    return True


def create_job_dir() -> tuple[str, Path]:
    ensure_storage()
    job_id = uuid.uuid4().hex[:12]
    job_path = TEMP_DIR / job_id
    job_path.mkdir(parents=True, exist_ok=True)
    return job_id, job_path


def bundle_files(job_dir: Path, file_paths: list[Path], zip_name: str = "imgfetch_partitions.zip") -> Path:
    bundle_path = job_dir / zip_name
    with zipfile.ZipFile(bundle_path, "w", compression=zipfile.ZIP_STORED) as zf:
        for fp in file_paths:
            if fp.is_file():
                zf.write(fp, arcname=fp.name)
    for fp in file_paths:
        try:
            fp.unlink(missing_ok=True)
        except OSError:
            pass
    return bundle_path


def get_job_file(job_id: str, filename: str) -> Path | None:
    cleanup_expired()
    safe_job = "".join(c for c in job_id if c.isalnum())
    safe_name = os.path.basename(filename)
    candidate = TEMP_DIR / safe_job / safe_name
    if candidate.is_file():
        return candidate
    return None
