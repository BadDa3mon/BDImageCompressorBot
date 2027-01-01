# BD Image Compressor Bot

[![Tests](https://github.com/BadDa3mon/BDImageCompressorBot/actions/workflows/tests.yml/badge.svg?branch=main)](https://github.com/BadDa3mon/BDImageCompressorBot/actions/workflows/tests.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-18776B)](LICENSE)
[![Python 3.10–3.13](https://img.shields.io/badge/python-3.10–3.13-306998)](requirements.txt)

Compress a photo or an entire folder of images in Telegram. Send a ZIP and get a ZIP back with the same folder structure, converted images and other files kept in place. The bot reports progress and estimated time remaining while it processes each batch.

Self-hosted on Python with [aiogram](https://github.com/aiogram/aiogram) and [Pillow](https://github.com/python-pillow/Pillow). Bot replies are in Russian.

[Run the bot](#run-the-bot) · [Compare formats](#compare-formats) · [Configure limits](#configuration) · [Run tests](#development)

## Using the bot

Send an image as a **file** to avoid Telegram's photo compression. The bot also accepts photos and ZIP archives containing `.jpg`, `.jpeg` and `.png` files. It remembers your format and quality across uploads.

| Command | Effect |
| --- | --- |
| `/jpeg` | Select JPEG, the default. Transparent areas get a white or black background. |
| `/png` | Select PNG for assets that need transparency. |
| `/quality 8` | Set a level from 1 to 10 for both individual files and archives. The default is 10. |
| `/quality` | Show the current level. |
| `/start` or `/help` | Show a short guide. |

For a batch of transparent icons, send `/png`, then `/quality 10`, then `assets.zip`. In `assets_compressed.zip`, `icons/logo.png` stays in its folder and `notes.txt` stays unchanged. If two images would share an output filename, the bot adds a suffix such as `_2`. If an image cannot be encoded, the archive keeps its original file.

## Compare formats

These three files show the same 720 × 400 synthetic contour map. Open a file at full resolution to inspect edges and color bands.

| [Original PNG](examples/contours.png) | [JPEG · quality 8](examples/contours-q8.jpg) | [PNG · quality 5](examples/contours-q5.png) |
| :---: | :---: | :---: |
| ![Original contour map](examples/contours.png) | ![JPEG with softened contours](examples/contours-q8.jpg) | ![PNG with a reduced color palette](examples/contours-q5.png) |
| 154,789 bytes | 72,690 bytes | 47,760 bytes |
| Baseline | **53.0% smaller** | **69.1% smaller** |

JPEG levels map to encoder quality 10 through 95 and always use lossy compression. PNG levels 1–9 reduce the color palette and can change transparency. Level 10 skips palette reduction. With resizing off, PNG level 10 reproduced the original pixels and file size in this example. Some files can grow after conversion.

Run `python -m examples.compare` after installing the dependencies to regenerate the test pattern and measure all three conversions in a temporary directory. Results vary with the image and encoder build.

### Usage on one deployment

Between February 25 and September 24, 2026, one self-hosted instance processed **807 images in 42 completed jobs**. Of these, 34 were ZIP archives and 8 were individual images. The figures come from completion records for one Telegram account, counting each job ID once and excluding jobs with zero processed images. They describe workload on this instance only.

## Run the bot

Use Python 3.10–3.13 and a Telegram bot token from [@BotFather](https://t.me/BotFather). Run these commands from a new checkout on macOS or Linux.

```bash
git clone https://github.com/BadDa3mon/BDImageCompressorBot.git
cd BDImageCompressorBot
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
cp .env.example .env
```

Set `BOT_TOKEN` in `.env`. Leave `LOCAL_BOT_API_URL` empty to use the hosted Telegram API. Start the bot with `python bot.py`, open the bot in Telegram and send `/start`.

**Data retention.** The bot keeps uploaded files and results under `artifacts/<job_id>/input/` and `output/`. The `meta/job.txt` file, `data.conf` and logs can contain Telegram identifiers, names and file details. Restrict access to these paths and set a retention policy before accepting uploads. The bot does not automatically delete job directories.

## Configuration

See [`.env.example`](.env.example) for the full list. Restart your bot after changing these settings.

| Setting | Default in the example | Purpose |
| --- | --- | --- |
| `MAX_SIZE` | `0` | Cap the longest side in pixels. Zero leaves dimensions unchanged. |
| `PNG_JPEG_BG` | `white` | Use `white` or `black` behind transparency for JPEG output. |
| `MAX_INPUT_FILE_MB` | `100` | Limit the size of one upload. |
| `TELEGRAM_DOWNLOAD_LIMIT_MB` | `20` | Check download size before requesting a file. The lower of the two limits applies. |
| `ZIP_IMAGE_LIMIT` / `ZIP_FILE_LIMIT` | `2000` / `10000` | Limit supported images and total files in an archive. |
| `ZIP_MAX_EXTRACT_MB` | `512` | Limit total declared uncompressed size before extraction. |
| `LOG_DIR` / `STORAGE_DIR` | `logs` / `artifacts` | Store rotating logs and job files. |

Telegram commands supply explicit format and quality values. The standalone compressor also accepts `JPEG_QUALITY`, `PNG_TO_JPEG` and `PNG_QUANTIZE` as fallbacks when the caller omits those choices.

### Optional local Telegram Bot API

The [Compose file](docker-compose.yml) runs the API server. The Python bot runs separately.

1. Add `TELEGRAM_API_ID` and `TELEGRAM_API_HASH` from [my.telegram.org](https://my.telegram.org) to `.env`.
2. Set `LOCAL_BOT_API_URL=http://127.0.0.1:8082` and set `BOT_API_LOCAL_FILES_DIR` to the absolute path of this checkout's `data` directory. Keep `BOT_API_SERVER_FILES_DIR=/var/lib/telegram-bot-api` for the supplied container.
3. Review both upload limits above. Run `docker compose up -d botapi`, then start the Python bot. For an existing hosted bot, follow [Telegram's migration instructions](https://github.com/tdlib/telegram-bot-api#moving-a-bot-to-a-local-server) first.

### Optional systemd service

Adjust the user, group and absolute paths in [bdimagecompressorbot.service](bdimagecompressorbot.service) to match your installation. Stop any foreground polling instance before starting the service.

```bash
sudo cp bdimagecompressorbot.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now bdimagecompressorbot.service
sudo systemctl status bdimagecompressorbot.service
```

## Development

The tests use temporary directories, generated images and a simulated Telegram connection. No token, Docker container or running bot is required.

```bash
python -m py_compile bot.py compressor.py
python -m unittest discover -s tests -v
python -m examples.compare
```

For bug reports, include the input format, command sequence, expected output and Python version. Use a synthetic example and remove tokens, account details and private uploads from any diagnostics.

## License

[MIT](LICENSE)
