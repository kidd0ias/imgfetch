![imgfetch banner](assets/banner-dark.png)

# imgfetch

Extract specific `.img` partitions (`boot.img`, `init_boot.img`, `vendor_boot.img`, `dtbo.img`, `vbmeta.img`, and more) from Android recovery or OTA `.zip` firmware URLs via HTTP Range requests without downloading the entire ROM.

## Features

- **HTTP Range Archive Inspection:** Reads ZIP headers and `payload.bin` metadata remotely instead of downloading multi-gigabyte packages.
- **ROM & Dev Recognition:** Detects OEM/custom ROMs (Google Pixel, Xiaomi / HyperOS, OnePlus, Nothing, Samsung, LineageOS, crDroid, Evolution X, or Unknown ROM) alongside developer clues like device codename, build ID, archive format, and entry count.
- **Selection Tools:** Click a single partition for instant extraction, or toggle **Select Mode**, **Select Common**, **Select All**, and **Deselect All** to bundle multiple `.img` files into a ZIP.
- **60-Minute TTL & Capacity Guard:** Extracted files automatically expire after 60 minutes, and a capacity notice appears when active usage is full.
- **Local History, Toasts & Dark/Light Theme:** Saves recent inspected links in your browser, shows toast notifications, and supports Dark and Light modes on both desktop and mobile.

## Fork & Host Your Own Site (Render)

Want to fork `imgfetch`, customize ROM detection, or run your own instance? You can set it up directly from your browser:

1. **Fork the repository** on GitHub (`Fork` on `kidd0ias/imgfetch`) so you have your own copy.
2. **Make your edits** on your fork's `main` branch (`backend/`, `docs/`, `requirements.txt`, or `README.md`).
3. **Create a Web Service on Render:**
   - Sign in to [Render](https://render.com) with GitHub and choose **New + → Web Service**.
   - Connect your forked `imgfetch` repository on branch `main`.
   - Set **Language** to `Python`.
   - Leave **Root Directory** blank.
   - Set **Build Command** to `pip install -r requirements.txt`.
   - Set **Start Command** to `uvicorn backend.main:app --host 0.0.0.0 --port $PORT`.
   - Choose the **Free** (`$0 / month`) instance plan and click **Deploy web service**.
4. **Open your live URL** once the build finishes and test with a direct recovery or full OTA `.zip` URL.

## Credits & License

- Built by [kidd0ias](https://github.com/kidd0ias).
- Also thanks for the help of AI.
- Licensed under the [MIT License](LICENSE) — feel free to fork, modify, and improve `imgfetch`.
