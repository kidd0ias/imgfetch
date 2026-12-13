![imgfetch banner](assets/banner-dark.png)

# imgfetch

A tool that fetches specific `.img` partition files (`boot.img`, `init_boot.img`, `vendor_boot.img`, `dtbo.img`, and more) from Android recovery or OTA firmware `.zip` links without forcing you to download an entire multi-gigabyte ROM.

## Planned Workflow

1. Paste a direct recovery or OTA firmware `.zip` URL.
2. Inspect the remote archive and locate `payload.bin` using HTTP range requests.
3. Browse available partitions and pick the `.img` files you need.
4. Extract and download only the selected `.img` partition.
5. Files auto-expire after 2 hours (2-hour TTL).
6. If server capacity is full, a notice prompts you to try again in 1–2 hours.

## Target Compatibility

- Xiaomi / HyperOS
- Google Pixel
- Nothing
- OnePlus
- Custom ROMs with `payload.bin`

## Project Status

Early build in progress — setting up the web interface, repository layout, and HTTP range-request workflow.
