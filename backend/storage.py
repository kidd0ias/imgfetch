import os
import re
import shutil
import threading
import time
import uuid
import zipfile
from pathlib import Path

TEMP_DIR = Path(os.getenv("IMGFETCH_TEMP_DIR", "/tmp/imgfetch_sessions")).resolve()
TTL_SECONDS = 60 * 60
MAX_ACTIVE_JOBS = int(os.getenv("IMGFETCH_MAX_ACTIVE_JOBS", "2"))
MIN_FREE_BYTES = int(os.getenv("IMGFETCH_MIN_FREE_BYTES", str(600 * 1024 * 1024)))

_active_jobs = 0
_capacity_lock = threading.Lock()
JOB_ID_RE = re.compile(r"^[a-f0-9]{12}$")
FILENAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")


def ensure_storage() -> None:
    TEMP_DIR.mkdir(parents=True, exist_ok=True, mode=0o700)
    try:
        TEMP_DIR.chmod(0o700)
    except OSError:
        pass


def cleanup_expired() -> None:
    ensure_storage()
    now = time.time()
    for item in TEMP_DIR.iterdir():
        try:
            if now - item.stat().st_mtime > TTL_SECONDS:
                if item.is_dir() and not item.is_symlink():
                    shutil.rmtree(item, ignore_errors=True)
                elif item.is_file() or item.is_symlink():
                    item.unlink(missing_ok=True)
        except OSError:
            pass


def reserve_capacity() -> bool:
    """Atomically reserve one in-process extraction slot."""
    global _active_jobs
    cleanup_expired()
    ensure_storage()
    with _capacity_lock:
        if _active_jobs >= MAX_ACTIVE_JOBS:
            return False
        if shutil.disk_usage(TEMP_DIR).free < MIN_FREE_BYTES:
            return False
        _active_jobs += 1
        return True


def release_capacity() -> None:
    global _active_jobs
    with _capacity_lock:
        _active_jobs = max(0, _active_jobs - 1)


def check_capacity() -> bool:
    cleanup_expired()
    ensure_storage()
    with _capacity_lock:
        return _active_jobs < MAX_ACTIVE_JOBS and shutil.disk_usage(TEMP_DIR).free >= MIN_FREE_BYTES


def create_job_dir() -> tuple[str, Path]:
    ensure_storage()
    job_id = uuid.uuid4().hex[:12]
    job_path = TEMP_DIR / job_id
    job_path.mkdir(mode=0o700, parents=False, exist_ok=False)
    return job_id, job_path


def bundle_files(job_dir: Path, file_paths: list[Path], zip_name: str = "imgfetch_partitions.zip") -> Path:
    if not FILENAME_RE.fullmatch(zip_name) or zip_name in {".", ".."}:
        raise ValueError("Invalid bundle filename.")
    resolved_dir = job_dir.resolve()
    bundle_path = resolved_dir / zip_name
    with zipfile.ZipFile(bundle_path, "w", compression=zipfile.ZIP_STORED) as zf:
        for fp in file_paths:
            resolved = fp.resolve()
            if resolved.parent != resolved_dir or not resolved.is_file():
                raise ValueError("Refusing to bundle a file outside the job directory.")
            zf.write(resolved, arcname=resolved.name)
    for fp in file_paths:
        try:
            fp.unlink(missing_ok=True)
        except OSError:
            pass
    return bundle_path


def get_job_file(job_id: str, filename: str) -> Path | None:
    if not JOB_ID_RE.fullmatch(job_id) or not FILENAME_RE.fullmatch(filename) or filename in {".", ".."}:
        return None
    cleanup_expired()
    job_dir = TEMP_DIR / job_id
    try:
        if job_dir.is_symlink() or job_dir.resolve().parent != TEMP_DIR:
            return None
        candidate = job_dir / filename
        if candidate.is_symlink() or candidate.resolve().parent != job_dir.resolve():
            return None
        if candidate.is_file():
            return candidate
    except OSError:
        return None
    return None
    
