from pathlib import Path
import logging
import re
from urllib.parse import urlparse
import httpx
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, HttpUrl

from backend import storage
from backend.payload_parser import (
    PayloadError,
    extract_partition_image,
    read_payload_manifest,
)
from backend.remote_zip import RemoteRangeError, RemoteZipReader

app = FastAPI(title="imgfetch")
logger = logging.getLogger("imgfetch")

BASE_DIR = Path(__file__).resolve().parent.parent
DOCS_DIR = BASE_DIR / "docs"

COMMON_PARTITIONS = {
    "boot",
    "init_boot",
    "vendor_boot",
    "dtbo",
    "vbmeta",
    "vbmeta_system",
    "recovery",
}

ROM_SIGNATURES = [
    {
        "id": "google",
        "company": "Google",
        "rom": "Pixel Factory / AOSP OTA",
        "domain": "store.google.com",
        "keywords": ["dl.google.com", "android/aosp", "-ota-", "pixel", "cheetah", "panther", "husky", "shiba", "tokay", "caiman", "komodo", "cubs"],
    },
    {
        "id": "xiaomi",
        "company": "Xiaomi",
        "rom": "HyperOS / MIUI Recovery",
        "domain": "mi.com",
        "keywords": ["miui.com", "xiaomi", "hyperos", "os1.", "os2.", "os3.", "miui_", "poco", "redmi"],
    },
    {
        "id": "oneplus",
        "company": "OnePlus",
        "rom": "OxygenOS / ColorOS OTA",
        "domain": "oneplus.com",
        "keywords": ["oneplus", "oplus.com", "oxygen", "cph", "kb200", "le21", "ne22"],
    },
    {
        "id": "nothing",
        "company": "Nothing",
        "rom": "Nothing OS OTA",
        "domain": "nothing.tech",
        "keywords": ["nothing", "tetris", "pong", "pacman", "spacewar", "asteroids"],
    },
    {
        "id": "samsung",
        "company": "Samsung",
        "rom": "One UI Firmware",
        "domain": "samsung.com",
        "keywords": ["samsung", "oneui", "sm-"],
    },
    {
        "id": "motorola",
        "company": "Motorola",
        "rom": "MyUX / Hello UI Firmware",
        "domain": "motorola.com",
        "keywords": ["motorola", "moto"],
    },
    {
        "id": "asus",
        "company": "ASUS",
        "rom": "ROG / ZenUI Firmware",
        "domain": "asus.com",
        "keywords": ["asus", "zenfone", "rog"],
    },
    {
        "id": "lineageos",
        "company": "LineageOS",
        "rom": "LineageOS Custom ROM",
        "domain": "lineageos.org",
        "keywords": ["lineage", "lineageos"],
    },
    {
        "id": "crdroid",
        "company": "crDroid",
        "rom": "crDroid Custom ROM",
        "domain": "crdroid.net",
        "keywords": ["crdroid"],
    },
    {
        "id": "evolutionx",
        "company": "Evolution X",
        "rom": "Evolution X Custom ROM",
        "domain": "evolution-x.org",
        "keywords": ["evolution", "evox"],
    },
]


def _extract_dev_clues(url_str: str, filename: str, entries: dict) -> dict:
    combined = f"{filename} {url_str}"
    codename = None
    build_id = None
    package_type = "OTA / Recovery ZIP"

    pixel_match = re.search(r"\b([a-z0-9_]+)-ota-([a-z0-9.]+)-", filename.lower())
    if pixel_match:
        codename = pixel_match.group(1)
        build_id = pixel_match.group(2).upper()
        package_type = "Android A/B Full OTA"

    if not codename:
        codename_match = re.search(
            r"\b(cubs|cheetah|panther|husky|shiba|tokay|caiman|komodo|tetris|pong|pacman|spacewar|asteroids)\b",
            combined.lower(),
        )
        if codename_match:
            codename = codename_match.group(1)

    if not build_id:
        build_match = re.search(r"\b([A-Z0-9]{2,6}\.[0-9]{6}\.[0-9]{3}(?:\.[A-Z0-9]+)?)\b", filename)
        if build_match:
            build_id = build_match.group(1)

    if "payload.bin" in entries:
        package_type = "Payload OTA (payload.bin)"
    elif any(k.lower().endswith(".img") for k in entries):
        package_type = "Direct .img Archive"

    entry_names = list(entries.keys())
    has_vbmeta = any("vbmeta" in k.lower() for k in entry_names)
    has_boot = any("boot" in k.lower() for k in entry_names)

    return {
        "codename": codename or "Not detected",
        "build_id": build_id or "Not detected",
        "package_type": package_type,
        "archive_entries": len(entry_names),
        "has_boot": has_boot,
        "has_vbmeta": has_vbmeta,
    }


def detect_rom_metadata(url_str: str, entries: dict) -> dict:
    parsed = urlparse(url_str)
    filename = Path(parsed.path).name or "firmware.zip"
    haystack = f"{parsed.netloc} {parsed.path} {' '.join(list(entries.keys())[:25])}".lower()
    dev_clues = _extract_dev_clues(url_str, filename, entries)

    for sig in ROM_SIGNATURES:
        if any(kw in haystack for kw in sig["keywords"]):
            return {
                "known": True,
                "id": sig["id"],
                "company": sig["company"],
                "rom": sig["rom"],
                "archive_name": filename,
                "logo_url": f"https://www.google.com/s2/favicons?domain={sig['domain']}&sz=128",
                "dev": dev_clues,
            }

    return {
        "known": False,
        "id": "unknown",
        "company": "Unknown Vendor",
        "rom": "Unknown ROM",
        "archive_name": filename,
        "logo_url": "",
        "dev": dev_clues,
    }


class InspectRequest(BaseModel):
    url: HttpUrl


class ExtractRequest(BaseModel):
    url: HttpUrl
    partitions: list[str]


@app.post("/api/inspect")
async def inspect_firmware(payload: InspectRequest):
    if not storage.check_capacity():
        raise HTTPException(
            status_code=503,
            detail="Server is currently at full capacity. Please try again in 1–2 hours.",
        )

    url_str = str(payload.url)
    async with httpx.AsyncClient(follow_redirects=False, timeout=30.0, trust_env=False) as client:
        try:
            reader = RemoteZipReader(url_str, client)
            await reader.initialize()
            rom_info = detect_rom_metadata(url_str, reader.entries)

            if "payload.bin" in reader.entries:
                entry = reader.entries["payload.bin"]
                if entry["comp_method"] != 0:
                    raise HTTPException(
                        status_code=400,
                        detail="payload.bin is compressed inside the ZIP; only uncompressed STORE payload.bin archives are supported via HTTP Range.",
                    )
                payload_offset = await reader.get_data_offset(entry)
                manifest, _, _ = await read_payload_manifest(reader, payload_offset)

                partitions = []
                for p in manifest.partitions:
                    partitions.append(
                        {
                            "name": p.partition_name,
                            "filename": f"{p.partition_name}.img",
                            "size_bytes": p.new_partition_info.size,
                            "common": p.partition_name.lower() in COMMON_PARTITIONS,
                            "operation_count": len(p.operations),
                            "operation_types": sorted({int(op.type) for op in p.operations}),
                            "image_sha256": p.new_partition_info.hash.hex() if p.new_partition_info.hash else None,
                        }
                    )

                return {
                    "mode": "payload",
                    "archive_size": reader.size,
                    "rom": rom_info,
                    "partitions": partitions,
                    "ttl_seconds": storage.TTL_SECONDS,
                }

            direct_imgs = [
                {
                    "name": name.rsplit(".", 1)[0].split("/")[-1],
                    "filename": name.split("/")[-1],
                    "zip_path": name,
                    "size_bytes": info["uncomp_size"],
                    "common": name.rsplit(".", 1)[0].split("/")[-1].lower() in COMMON_PARTITIONS,
                }
                for name, info in reader.entries.items()
                if name.lower().endswith(".img") and info["comp_method"] == 0
            ]

            if direct_imgs:
                return {
                    "mode": "direct_img",
                    "archive_size": reader.size,
                    "rom": rom_info,
                    "partitions": direct_imgs,
                    "ttl_seconds": storage.TTL_SECONDS,
                }

            raise HTTPException(
                status_code=400,
                detail="No payload.bin or uncompressed .img partitions were found in this archive.",
            )
        except (RemoteRangeError, PayloadError) as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except httpx.HTTPError as exc:
            raise HTTPException(status_code=502, detail=f"Failed to reach firmware URL: {exc}") from exc


# In-process job registry: run the beta service as a single Render instance.
import asyncio
import shutil
import time
import uuid
from dataclasses import dataclass, field


@dataclass
class ExtractionJob:
    id: str
    url: str
    partitions: list[str]
    status: str = "queued"
    progress: int = 0
    current_partition: str | None = None
    message: str = "Waiting to start"
    bytes_processed: int = 0
    bytes_total: int = 0
    created_at: float = field(default_factory=time.time)
    updated_at: float = field(default_factory=time.time)
    result: dict | None = None
    error: str | None = None
    task: asyncio.Task | None = None
    cancel_requested: bool = False

    def public(self):
        return {
            "job_id": self.id, "status": self.status, "progress": self.progress,
            "current_partition": self.current_partition, "message": self.message,
            "bytes_processed": self.bytes_processed, "bytes_total": self.bytes_total,
            "result": self.result, "error": self.error,
            "created_at": self.created_at, "updated_at": self.updated_at,
        }


JOBS: dict[str, ExtractionJob] = {}
JOBS_LOCK = asyncio.Lock()


def _job_update(job: ExtractionJob, **values):
    for key, value in values.items():
        setattr(job, key, value)
    job.updated_at = time.time()


def _cancel_check(job: ExtractionJob):
    if job.cancel_requested:
        raise asyncio.CancelledError()


async def _run_extraction(job: ExtractionJob):
    job_dir = None
    reserved = False
    try:
        if not storage.reserve_capacity():
            _job_update(job, status="failed", error="Server is at extraction capacity.", message="Capacity limit reached")
            return
        reserved = True
        _job_update(job, status="running", message="Opening firmware archive")
        async with httpx.AsyncClient(follow_redirects=False, timeout=90.0, trust_env=False) as client:
            _cancel_check(job)
            reader = RemoteZipReader(job.url, client)
            await reader.initialize()
            job_id, job_dir = storage.create_job_dir()
            extracted_paths: list[Path] = []

            if "payload.bin" in reader.entries:
                entry = reader.entries["payload.bin"]
                if entry["comp_method"] != 0:
                    raise PayloadError("payload.bin must be uncompressed inside the ZIP.")
                payload_offset = await reader.get_data_offset(entry)
                manifest, block_size, data_base_offset = await read_payload_manifest(reader, payload_offset)
                manifest_parts = {p.partition_name: p for p in manifest.partitions}
                missing = [name for name in job.partitions if name not in manifest_parts]
                if missing:
                    raise PayloadError("Partition not found in payload.bin: " + ", ".join(missing))
                total_ops = sum(max(1, len(manifest_parts[n].operations)) for n in job.partitions)
                done_ops = 0
                for part_name in job.partitions:
                    _cancel_check(job)
                    part = manifest_parts[part_name]
                    _job_update(job, current_partition=part_name, message=f"Extracting {part_name}", bytes_total=sum(manifest_parts[n].new_partition_info.size for n in job.partitions))
                    out_path = job_dir / f"{part_name}.img"
                    def progress_cb(done, total, part_name=part_name):
                        nonlocal done_ops
                        _cancel_check(job)
                        job.bytes_processed = sum(manifest_parts[n].new_partition_info.size for n in job.partitions[:job.partitions.index(part_name)]) + int(part.new_partition_info.size * (done / max(1,total)))
                        job.progress = min(99, int((done_ops + done) * 100 / total_ops))
                        job.message = f"Extracting {part_name}: operation {done}/{total}"
                        job.updated_at = time.time()
                    await extract_partition_image(reader, manifest, block_size, data_base_offset, part_name, out_path, progress_callback=progress_cb)
                    done_ops += max(1, len(part.operations))
                    extracted_paths.append(out_path)
            else:
                selected = []
                for part_name in job.partitions:
                    _cancel_check(job)
                    target_name = f"{part_name}.img"
                    matched = next((info for name, info in reader.entries.items() if name.split("/")[-1].lower() == target_name.lower() and info["comp_method"] == 0), None)
                    if not matched:
                        raise PayloadError(f"{target_name} not found in archive.")
                    selected.append((part_name, matched))
                job.bytes_total = sum(info["uncomp_size"] for _, info in selected)
                for part_name, info in selected:
                    _cancel_check(job)
                    _job_update(job, current_partition=part_name, message=f"Extracting {part_name}")
                    data_offset = await reader.get_data_offset(info)
                    raw_img = await reader.read_range(data_offset, info["uncomp_size"])
                    _cancel_check(job)
                    out_path = job_dir / f"{part_name}.img"
                    out_path.write_bytes(raw_img)
                    extracted_paths.append(out_path)
                    job.bytes_processed += len(raw_img)
                    job.progress = min(99, int(job.bytes_processed * 100 / max(1, job.bytes_total)))
                    job.updated_at = time.time()

            _cancel_check(job)
            # Produce a SHA-256 summary for every extracted image. Payload images
            # have already been checked against the manifest hash by the parser;
            # direct ZIP images have no trusted expected hash to compare against.
            import hashlib
            image_summaries = []
            for image_path in extracted_paths:
                digest = hashlib.sha256()
                with image_path.open("rb") as image_file:
                    for chunk in iter(lambda: image_file.read(1024 * 1024), b""):
                        digest.update(chunk)
                image_summaries.append({
                    "filename": image_path.name,
                    "size_bytes": image_path.stat().st_size,
                    "sha256": digest.hexdigest(),
                    "verification": "manifest_verified" if "payload.bin" in reader.entries else "sha256_computed_no_reference",
                })
            final_file = extracted_paths[0] if len(extracted_paths) == 1 else storage.bundle_files(job_dir, extracted_paths, "imgfetch_selected.zip")
            result = {
                "job_id": job.id, "filename": final_file.name,
                "count": len(extracted_paths), "size_bytes": final_file.stat().st_size,
                "download_url": f"/api/download/{job.id}/{final_file.name}",
                "ttl_seconds": storage.TTL_SECONDS,
                "images": image_summaries,
            }
            # Rename the temporary extraction directory to the public job id.
            public_dir = storage.TEMP_DIR / job.id
            if job_dir != public_dir:
                if public_dir.exists():
                    shutil.rmtree(public_dir, ignore_errors=True)
                job_dir.rename(public_dir)
            _job_update(job, status="completed", progress=100, current_partition=None, message="Extraction completed", result=result, bytes_processed=job.bytes_total or job.bytes_processed)
    except asyncio.CancelledError:
        _job_update(job, status="cancelled", message="Extraction cancelled", current_partition=None)
        if job_dir:
            shutil.rmtree(job_dir, ignore_errors=True)
    except (RemoteRangeError, PayloadError) as exc:
        _job_update(job, status="failed", error=str(exc), message="Extraction failed", current_partition=None)
        if job_dir:
            shutil.rmtree(job_dir, ignore_errors=True)
    except httpx.HTTPError as exc:
        _job_update(job, status="failed", error=f"Network error: {exc}", message="Network error", current_partition=None)
        if job_dir:
            shutil.rmtree(job_dir, ignore_errors=True)
    except Exception as exc:
        logger.exception(
            "Unexpected extraction error for job %s (partitions=%s)",
            job.id,
            job.partitions,
        )
        _job_update(
            job,
            status="failed",
            error=f"Unexpected extraction error: {type(exc).__name__}: {exc}",
            message="Extraction failed",
            current_partition=None,
        )
        if job_dir:
            shutil.rmtree(job_dir, ignore_errors=True)
    finally:
        if reserved:
            storage.release_capacity()


@app.post("/api/extract")
async def extract_partitions(payload: ExtractRequest):
    clean_parts = []
    seen = set()
    for raw_name in payload.partitions:
        cleaned = raw_name.strip() if isinstance(raw_name, str) else ""
        if cleaned.lower().endswith(".img"):
            cleaned = cleaned[:-4]
        if re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,99}", cleaned) and cleaned not in seen:
            seen.add(cleaned)
            clean_parts.append(cleaned)
    if not clean_parts:
        raise HTTPException(status_code=400, detail="Select valid partition names to extract.")
    if len(clean_parts) > 40:
        raise HTTPException(status_code=400, detail="A maximum of 40 partitions can be extracted per request.")
    async with JOBS_LOCK:
        # Expire old in-memory job records; files are independently TTL-cleaned.
        cutoff = time.time() - storage.TTL_SECONDS
        for old_id, old in list(JOBS.items()):
            if old.updated_at < cutoff and old.status in {"completed", "failed", "cancelled"}:
                JOBS.pop(old_id, None)
        job_id = uuid.uuid4().hex[:12]
        job = ExtractionJob(id=job_id, url=str(payload.url), partitions=clean_parts)
        JOBS[job_id] = job
        job.task = asyncio.create_task(_run_extraction(job))
    return {"job_id": job_id, "status_url": f"/api/jobs/{job_id}", "cancel_url": f"/api/jobs/{job_id}/cancel"}


@app.get("/api/jobs/{job_id}")
async def get_extraction_job(job_id: str):
    if not re.fullmatch(r"[a-f0-9]{12}", job_id):
        raise HTTPException(status_code=404, detail="Job not found.")
    job = JOBS.get(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found. It may have expired or the server restarted.")
    return job.public()


@app.post("/api/jobs/{job_id}/cancel")
async def cancel_extraction_job(job_id: str):
    job = JOBS.get(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found.")
    if job.status in {"completed", "failed", "cancelled"}:
        return job.public()
    job.cancel_requested = True
    job.message = "Cancellation requested…"
    job.updated_at = time.time()
    return job.public()


@app.post("/api/jobs/{job_id}/retry")
async def retry_extraction_job(job_id: str):
    old = JOBS.get(job_id)
    if not old:
        raise HTTPException(status_code=404, detail="Job not found.")
    if old.status not in {"failed", "cancelled"}:
        raise HTTPException(status_code=409, detail="Only failed or cancelled jobs can be retried.")
    return await extract_partitions(ExtractRequest(url=old.url, partitions=old.partitions))

@app.get("/api/download/{job_id}/{filename}")
async def download_partition(job_id: str, filename: str):
    file_path = storage.get_job_file(job_id, filename)
    if not file_path:
        raise HTTPException(
            status_code=404,
            detail="This file has expired (60-minute TTL) or does not exist.",
        )
    return FileResponse(
        path=file_path,
        filename=file_path.name,
        media_type="application/octet-stream",
    )


app.mount("/", StaticFiles(directory=str(DOCS_DIR), html=True), name="static")
