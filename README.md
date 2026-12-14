![imgfetch banner](assets/banner-dark.png)

# imgfetch

Extract specific `.img` partitions (`boot.img`, `init_boot.img`, `vendor_boot.img`, `dtbo.img`, `vbmeta.img`, and more) directly from Android recovery or full OTA `.zip` URLs using **HTTP Range requests** — no multi-gigabyte download required.

> [!NOTE]
> **Looking for upcoming features or the beta branch?** Check out the [`beta` branch](https://github.com/kidd0ias/imgfetch/tree/beta "Beta branch"). Keep in mind that **`beta` is not the final version** — it is actively being developed and may contain undiscovered bugs, rough edges, incomplete features, inaccurate metadata, or failed extractions. Verify critical images independently before flashing, and use it at your own risk.

## Highlights

- **Remote HTTP Range Inspection:** Scans ZIP headers and `payload.bin` metadata over range requests so you only pull what you need.
- **ROM & Developer Clues:** Identifies OEM and custom ROMs (Google Pixel, Xiaomi / HyperOS, OnePlus, Nothing, Samsung, LineageOS, crDroid, Evolution X, or **Unknown ROM**) along with codename, build ID, archive format, and entry count.
- **Fast Single & Batch Extraction:** Grab a single `.img` immediately or switch on **Select Mode** with **Select Common**, **Select All**, and **Deselect All** to bundle multiple partitions into a `.zip`.
- **60-Minute TTL & Capacity Guard:** Extracted files auto-expire after 60 minutes, and a capacity modal/notice appears when active server usage hits its limit.
- **Quality-of-Life UX:** Keeps recent firmware URLs in local browser history, surfaces toast notifications, and supports Dark and Light themes across desktop and mobile.

## Self-Host on Render

Want your own instance or custom ROM rules? You can deploy **imgfetch** in minutes:

1. **Fork the repo** on GitHub (`kidd0ias/imgfetch`) to your account.
2. **Edit on `main`** (`backend/`, `docs/`, `requirements.txt`, or `README.md`) if you want any tweaks.
3. **Create a Web Service on Render:**
   - Sign in to [Render](https://render.com) with GitHub and select **New + → Web Service**.
   - Connect your forked `imgfetch` repository (`main` branch).
   - Set **Language** to `Python` and leave **Root Directory** blank.
   - Set **Build Command** to `pip install -r requirements.txt`.
   - Set **Start Command** to `uvicorn backend.main:app --host 0.0.0.0 --port $PORT`.
   - Pick the **Free** (`$0 / month`) plan and click **Deploy web service**.
4. **Test your deployment** once live by pasting a direct recovery or full OTA `.zip` URL.

## Credits & License

- Built by [kidd0ias](https://github.com/kidd0ias).
- Also thanks for the help of AI.
- Released under the [MIT License](LICENSE).
