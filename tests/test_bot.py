"""Exercise the Telegram handlers with local files and no network or credentials."""

import io
import os
import unittest
import zipfile
from contextlib import nullcontext
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from PIL import Image

# bot.py sets up logging and reads .env at import time.
with TemporaryDirectory() as logs, patch.dict(os.environ, {"LOG_DIR": logs}, clear=True), \
        patch("dotenv.load_dotenv"):
    import bot

for handler in list(bot.log.handlers):
    bot.log.removeHandler(handler)
    handler.close()


def image_bytes(fmt):
    data = io.BytesIO()
    mode = "RGBA" if fmt == "PNG" else "RGB"
    Image.new(mode, (48, 28), (0, 0, 0, 0) if mode == "RGBA" else "navy").save(data, fmt)
    return data.getvalue()


def archive():
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w") as bundle:
        bundle.writestr("a/icon.PNG", image_bytes("PNG"))
        bundle.writestr("b/photo.jpeg", image_bytes("JPEG"))
        bundle.writestr("notes.txt", "keep me")
    return data.getvalue()


class BotTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        for ctx in (
            patch.dict(os.environ, {}, clear=True),
            patch.object(bot, "DATA_CONF_PATH", self.root / "data.conf"),
            patch.object(bot, "STORAGE_DIR", self.root / "jobs"),
            patch.object(bot.ChatActionSender, "typing", return_value=nullcontext()),
            patch.object(bot, "log"),
        ):
            ctx.start()
            self.addCleanup(ctx.stop)
        self.msg = SimpleNamespace(
            chat=SimpleNamespace(id=1), photo=None, document=None,
            from_user=SimpleNamespace(id=7, username=None, first_name=None, last_name=None),
            answer=AsyncMock(), answer_document=AsyncMock(),
        )

    async def upload(self, name, data, photo=False):
        async def download(client, file_id, dst, job_id):
            dst.write_bytes(data)

        file = SimpleNamespace(file_name=name, file_size=len(data), file_id="test",
                               file_unique_id="sample", mime_type=None)
        if photo:
            self.msg.photo = [file]
        else:
            self.msg.document = file
        with patch.object(bot, "_download_file", side_effect=download):
            await bot.media_handler(self.msg, object())
        self.msg.answer_document.assert_awaited_once()
        job, = (self.root / "jobs").iterdir()
        source, = (job / "input").iterdir()
        self.assertEqual(source.read_bytes(), data)
        self.assertTrue((job / "meta/job.txt").is_file())
        result, = (job / "output").iterdir()
        self.assertEqual(self.msg.answer_document.await_args.kwargs["document"].filename, result.name)
        return result

    async def test_jpeg_document_defaults(self):
        result = await self.upload("sample.jpeg", image_bytes("JPEG"))
        self.assertEqual(result.name, "sample_compressed.jpg")
        with Image.open(result) as image:
            self.assertEqual(image.format, "JPEG")
            image.verify()

    async def test_photo_to_png(self):
        await bot.png_handler(self.msg)
        result = await self.upload("photo.jpg", image_bytes("JPEG"), photo=True)
        with Image.open(result) as image:
            self.assertEqual(image.format, "PNG")

    async def test_png_to_jpeg(self):
        result = await self.upload("icon.png", image_bytes("PNG"))
        with Image.open(result) as image:
            self.assertEqual(image.format, "JPEG")
            self.assertEqual(image.getpixel((0, 0)), (255, 255, 255))

    async def test_zip_uses_selected_settings_and_keeps_other_files(self):
        await bot.png_handler(self.msg)
        self.msg.text = "/quality 5"
        await bot.quality_handler(self.msg)
        result = await self.upload("assets.zip", archive())
        self.assertEqual(result.name, "assets_compressed.zip")
        with zipfile.ZipFile(result) as bundle:
            self.assertCountEqual(bundle.namelist(), ["a/icon.png", "b/photo.png", "notes.txt"])
            self.assertEqual(bundle.read("notes.txt"), b"keep me")
            for name in ("a/icon.png", "b/photo.png"):
                with Image.open(io.BytesIO(bundle.read(name))) as image:
                    self.assertEqual(image.format, "PNG")
                    self.assertEqual(image.mode, "P")
                    image.load()

    async def test_zip_keeps_both_images_with_same_stem(self):
        data = io.BytesIO()
        with zipfile.ZipFile(data, "w") as bundle:
            bundle.writestr("a/photo.png", image_bytes("PNG"))
            bundle.writestr("a/photo.jpg", image_bytes("JPEG"))
        result = await self.upload("photos.zip", data.getvalue())
        with zipfile.ZipFile(result) as bundle:
            self.assertCountEqual(bundle.namelist(), ["a/photo.jpg", "a/photo_2.jpg"])
            with Image.open(io.BytesIO(bundle.read("a/photo.jpg"))) as original:
                self.assertLess(original.getpixel((0, 0))[0], 10)
            with Image.open(io.BytesIO(bundle.read("a/photo_2.jpg"))) as converted:
                self.assertEqual(converted.getpixel((0, 0)), (255, 255, 255))

    async def test_failed_encode_keeps_original_and_continues(self):
        encode = bot.compress_image_file

        def fail_first(src, dst, *args):
            if src.endswith("icon.PNG"):
                Path(dst).parent.mkdir(exist_ok=True)
                Path(dst).write_bytes(b"partial output")
                raise OSError("test write error")
            return encode(src, dst, *args)

        with patch.object(bot, "compress_image_file", side_effect=fail_first):
            result = await self.upload("photos.zip", archive())
        with zipfile.ZipFile(result) as bundle:
            self.assertCountEqual(bundle.namelist(), ["a/icon.PNG", "b/photo.jpg", "notes.txt"])
            self.assertEqual(bundle.read("a/icon.PNG"), image_bytes("PNG"))

    async def test_zip_with_symlinked_temp_root(self):
        real = self.root / "real"
        real.mkdir()
        link = self.root / "alias"
        link.symlink_to(real, target_is_directory=True)
        with patch("tempfile.tempdir", str(link)):
            result = await self.upload("photos.zip", archive())
        with zipfile.ZipFile(result) as bundle:
            self.assertCountEqual(bundle.namelist(), ["a/icon.jpg", "b/photo.jpg", "notes.txt"])

    async def test_preferences_do_not_leak_between_users(self):
        await bot.png_handler(self.msg)
        for text in ("/quality 4", "/quality 11", "/quality invalid"):
            self.msg.text = text
            await bot.quality_handler(self.msg)
        self.assertEqual(await bot.get_user_quality(self.msg), 4)
        self.assertEqual(await bot.get_user_output_format(self.msg), "png")
        self.msg.from_user.id = 8
        self.assertEqual(await bot.get_user_quality(self.msg), 10)
        self.assertEqual(await bot.get_user_output_format(self.msg), "jpeg")

    async def test_zip_limits_stop_delivery(self):
        data = archive()
        for limit in ("ZIP_FILE_LIMIT", "ZIP_MAX_EXTRACT_BYTES", "ZIP_IMAGE_LIMIT"):
            with self.subTest(limit=limit), patch.object(bot, limit, 1), \
                    patch.object(bot, "_download_file") as download:
                download.side_effect = lambda client, file_id, dst, job: dst.write_bytes(data)
                with self.assertRaises(RuntimeError):
                    await bot._process_zip("job", object(), self.msg, "file", "test.zip", "jpeg", 7)
        self.msg.answer_document.assert_not_awaited()
