from pathlib import Path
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
    async with httpx.AsyncClient(follow_redirects=True, timeout=30.0) as client:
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


@app.post("/api/extract")
async def extract_partitions(payload: ExtractRequest):
    if not storage.check_capacity():
        raise HTTPException(
            status_code=503,
            detail="Server is currently at full capacity. Please try again in 1–2 hours.",
        )

    clean_parts = []
    seen = set()
    for raw_name in payload.partitions:
        cleaned = raw_name.strip().removesuffix(".img")
        if cleaned and cleaned not in seen:
            seen.add(cleaned)
            clean_parts.append(cleaned)

    if not clean_parts:
        raise HTTPException(status_code=400, detail="Select at least one partition to extract.")

    storage.active_jobs += 1
    url_str = str(payload.url)

    try:
        async with httpx.AsyncClient(follow_redirects=True, timeout=90.0) as client:
            reader = RemoteZipReader(url_str, client)
            await reader.initialize()
            job_id, job_dir = storage.create_job_dir()
            extracted_paths: list[Path] = []

            if "payload.bin" in reader.entries:
                entry = reader.entries["payload.bin"]
                if entry["comp_method"] != 0:
                    raise HTTPException(status_code=400, detail="payload.bin must be uncompressed inside the ZIP.")
                payload_offset = await reader.get_data_offset(entry)
                manifest, block_size, data_base_offset = await read_payload_manifest(reader, payload_offset)

                for part_name in clean_parts:
                    out_path = job_dir / f"{part_name}.img"
                    await extract_partition_image(
                        reader,
                        manifest,
                        block_size,
                        data_base_offset,
                        part_name,
                        out_path,
                    )
                    extracted_paths.append(out_path)
            else:
                for part_name in clean_parts:
                    target_name = f"{part_name}.img"
                    matched = None
                    for name, info in reader.entries.items():
                        if name.split("/")[-1].lower() == target_name.lower() and info["comp_method"] == 0:
                            matched = info
                            break
                    if not matched:
                        raise HTTPException(status_code=404, detail=f"{target_name} not found in archive.")
                    data_offset = await reader.get_data_offset(matched)
                    raw_img = await reader.read_range(data_offset, matched["uncomp_size"])
                    out_path = job_dir / target_name
                    out_path.write_bytes(raw_img)
                    extracted_paths.append(out_path)

            if len(extracted_paths) == 1:
                final_file = extracted_paths[0]
            else:
                final_file = storage.bundle_files(job_dir, extracted_paths, "imgfetch_selected.zip")

            return {
                "job_id": job_id,
                "filename": final_file.name,
                "count": len(clean_parts),
                "size_bytes": final_file.stat().st_size,
                "download_url": f"/api/download/{job_id}/{final_file.name}",
                "ttl_seconds": storage.TTL_SECONDS,
            }
    except (RemoteRangeError, PayloadError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=502, detail=f"Network error while fetching partition: {exc}") from exc
    finally:
        storage.active_jobs = max(0, storage.active_jobs - 1)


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
