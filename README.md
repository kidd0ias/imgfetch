![imgfetch banner](assets/banner-dark.png)

# imgfetch — Android Firmware Inspector

<sup><strong>BETA / PRE-RELEASE VERSION</strong></sup>

**imgfetch** remotely inspects Android recovery and full OTA ZIP archives, discovers available partition images, and extracts selected `.img` files. It uses HTTP Range requests to read only the relevant parts of a remote archive when the host supports the required range behavior.

> [!WARNING]
> **This is a beta build, not the final version or a stable release.** imgfetch is actively being developed. Many bugs may still be undiscovered, features may be incomplete, and behavior or APIs may change. Inspection results and extracted files can be incorrect or incomplete. Verify important images independently before flashing or otherwise relying on them. Use at your own risk and report issues with enough detail to reproduce them.
>
> Site: [Link](https://imgfetch-beta.onrender.com/)
> 
> If you want the stable version, go to [**this link**](https://github.com/kidd0ias/imgfetch/)

## What it can do

- **Remote ZIP inspection:** reads ZIP metadata using HTTP Range requests rather than requiring a full archive download when the remote server supports byte ranges.
- **Payload inspection:** reads `payload.bin` metadata and lists partition names and sizes.
- **Firmware clues:** attempts to identify OEM / ROM family, archive name, device codename, build ID, package format, and ZIP entry count. These are heuristics, not guaranteed identifications.
- **Selective extraction:** extracts one partition or a selected batch of partition images for download.
- **Background jobs:** reports `queued`, `running`, `completed`, `failed`, and `cancelled` states, with progress polling, cancellation requests, and retry support.
- **SHA-256 summaries:** calculates a SHA-256 digest for each output. For payload images, the app can report manifest verification when a trusted expected partition hash is present. For direct ZIP images, the digest is calculated without a trusted reference hash in this flow.
- **Temporary storage:** generated files are temporary and are subject to a 60-minute time-to-live (TTL).
- **Browser conveniences:** recent inspection links are stored in local browser storage, with dark and light theme support and toast notifications.

## Important limitations

- Remote inspection depends on the source server supporting the HTTP Range behavior required by the application. Servers, CDNs, redirects, or signed links may behave differently.
- `payload.bin` must be stored uncompressed inside the ZIP for the current Range-based flow.
- Some OTA payload operation types or firmware layouts may not be supported. A partition can be listed but still fail during extraction.
- ROM, vendor, and build detection is best-effort and may be wrong or incomplete.
- A calculated SHA-256 digest proves the bytes that imgfetch processed; it does not by itself prove that an image is authentic or safe. A digest is only compared against a trusted manifest value when one is available.
- The beta job registry is in process memory and extracted files are stored on the instance's temporary filesystem. A Render restart, redeploy, or instance replacement can interrupt jobs and make their status or files unavailable.
- The current beta deployment is designed for **one Render instance and one Uvicorn worker**. It is not a durable distributed job queue and is not ready for horizontal scaling.
- Capacity limits and cleanup behavior are safeguards, not guarantees of uninterrupted service or permanent storage.

## Beta status and feedback

This project is under active development. Expect rough edges, undiscovered bugs, occasional failed jobs, and changes between beta updates. Please include the following when reporting an issue:

1. The firmware source type (recovery ZIP or OTA ZIP) and a redacted example URL or domain if possible.
2. The partition name(s) involved.
3. The exact error shown by the app.
4. Relevant Render log output and the approximate time of the attempt.
5. Whether inspection succeeded and extraction failed, or both failed.

Do not post private signed URLs, access tokens, cookies, or other credentials in public issue reports.

**There is no guarantee that beta output is suitable for flashing.** Always independently verify critical images and follow the device manufacturer's or ROM maintainer's instructions.

## Deployment notes

The hosted development service is deployed separately from the production `main` branch. Development changes should be made on the `beta` branch and deployed to the separate beta Render service. Do not assume that the beta service represents the stable production version.

For self-hosting, use your own fork and deployment. The following is a basic Render setup:

1. Fork the repository.
2. Create a Render **Web Service** connected to your fork.
3. Choose the Python runtime and leave the root directory blank.
4. Build command: `pip install -r requirements.txt`
5. Start command: `uvicorn backend.main:app --host 0.0.0.0 --port $PORT`
6. For this beta job implementation, configure a single instance and a single Uvicorn worker.

Your own deployment may require additional security, storage, and operational configuration. Review [SECURITY_NOTES.md](SECURITY_NOTES.md) before exposing an instance publicly.

## Development

The project is developed in stages. The current beta includes the security foundation and asynchronous extraction-job workflow, but validation is ongoing. Automated tests are not a substitute for testing against real firmware archives and a live deployment.

Useful project files:

- `backend/main.py` — FastAPI routes and extraction jobs
- `backend/remote_zip.py` — remote ZIP and HTTP Range handling
- `backend/payload_parser.py` — Android payload metadata and partition extraction
- `backend/security.py` — URL and outbound-request protections
- `backend/storage.py` — temporary storage and capacity handling
- `docs/` — browser interface
- `tests/` — automated tests

## Credits and license

- Built by [kidd0ias](https://github.com/kidd0ias).
- Repository: [kidd0ias/imgfetch](https://github.com/kidd0ias/imgfetch)
- Also thanks for the help of AI.
- Released under the [MIT License](LICENSE).
