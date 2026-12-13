from pathlib import Path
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
PUBLIC_DIR = BASE_DIR / "public"


class InspectRequest(BaseModel):
    url: HttpUrl


class ExtractRequest(BaseModel):
    url: HttpUrl
    partition: str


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
                        }
                    )

                return {
                    "mode": "payload",
                    "archive_size": reader.size,
                    "partitions": partitions,
                }

            direct_imgs = [
                {
                    "name": name.rsplit(".", 1)[0].split("/")[-1],
                    "filename": name.split("/")[-1],
                    "zip_path": name,
                    "size_bytes": info["uncomp_size"],
                }
                for name, info in reader.entries.items()
                if name.lower().endswith(".img") and info["comp_method"] == 0
            ]

            if direct_imgs:
                return {
                    "mode": "direct_img",
                    "archive_size": reader.size,
                    "partitions": direct_imgs,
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
async def extract_partition(payload: ExtractRequest):
    if not storage.check_capacity():
        raise HTTPException(
            status_code=503,
            detail="Server is currently at full capacity. Please try again in 1–2 hours.",
        )

    storage.active_jobs += 1
    url_str = str(payload.url)
    clean_part = payload.partition.removesuffix(".img")

    try:
        async with httpx.AsyncClient(follow_redirects=True, timeout=60.0) as client:
            reader = RemoteZipReader(url_str, client)
            await reader.initialize()
            job_id, job_dir = storage.create_job_dir()
            out_filename = f"{clean_part}.img"
            out_path = job_dir / out_filename

            if "payload.bin" in reader.entries:
                entry = reader.entries["payload.bin"]
                if entry["comp_method"] != 0:
                    raise HTTPException(status_code=400, detail="payload.bin must be uncompressed inside the ZIP.")
                payload_offset = await reader.get_data_offset(entry)
                manifest, block_size, data_base_offset = await read_payload_manifest(reader, payload_offset)
                await extract_partition_image(
                    reader,
                    manifest,
                    block_size,
                    data_base_offset,
                    clean_part,
                    out_path,
                )
            else:
                matched = None
                for name, info in reader.entries.items():
                    if name.split("/")[-1].lower() == out_filename.lower() and info["comp_method"] == 0:
                        matched = info
                        break
                if not matched:
                    raise HTTPException(status_code=404, detail=f"{out_filename} not found in archive.")
                data_offset = await reader.get_data_offset(matched)
                raw_img = await reader.read_range(data_offset, matched["uncomp_size"])
                out_path.write_bytes(raw_img)

            return {
                "job_id": job_id,
                "filename": out_filename,
                "size_bytes": out_path.stat().st_size,
                "download_url": f"/api/download/{job_id}/{out_filename}",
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
            detail="This file has expired (2-hour TTL) or does not exist.",
        )
    return FileResponse(
        path=file_path,
        filename=file_path.name,
        media_type="application/octet-stream",
    )


app.mount("/", StaticFiles(directory=str(PUBLIC_DIR), html=True), name="static")
                      
