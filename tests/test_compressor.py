import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from PIL import Image

from compressor import CompressConfig, compress_image_file, load_config_from_env


class CompressorTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.src = self.root / "sample.PNG"
        self.image = Image.new("RGBA", (80, 40), (12, 21, 33, 0))
        self.image.paste((72, 90, 155, 128), (40, 0, 80, 40))
        self.image.save(self.src)

    def convert(self, fmt, level, **kwargs):
        dst = self.root / "out" / "sample.original"
        sizes = compress_image_file(
            str(self.src), str(dst), CompressConfig(**kwargs), fmt, level
        )
        output = dst.with_suffix(".jpg" if fmt == "jpeg" else ".png")
        self.assertEqual(sizes, (self.src.stat().st_size, output.stat().st_size))
        with Image.open(output) as result:
            self.assertEqual(result.format.lower(), fmt)
            return result.copy()

    def test_png_ten_keeps_every_channel(self):
        result = self.convert("png", 10)
        self.assertEqual(result.mode, "RGBA")
        self.assertEqual(result.tobytes(), self.image.tobytes())

    def test_png_palette_and_transparency(self):
        result = self.convert("png", 1)
        self.assertEqual(result.mode, "P")
        self.assertLessEqual(len(result.getcolors()), 16)
        self.assertEqual(result.convert("RGBA").getpixel((0, 0))[3], 0)

    def test_jpeg_backgrounds(self):
        for name, value in (("black", 0), ("white", 255)):
            with self.subTest(name=name):
                result = self.convert("jpeg", 10, png_jpeg_bg=name)
                self.assertEqual(result.mode, "RGB")
                self.assertTrue(all(abs(v - value) <= 2 for v in result.getpixel((8, 8))))

    def test_resize_preserves_aspect_ratio_without_upscaling(self):
        self.assertEqual(self.convert("jpeg", 7, max_size=30).size, (30, 15))
        self.assertEqual(self.convert("png", 10, max_size=100).size, self.image.size)

    def test_exif_orientation_applied_once(self):
        self.src = self.root / "rotated.jpeg"
        exif = Image.Exif()
        exif[274] = 6
        self.image.convert("RGB").save(self.src, exif=exif)
        rotated = self.convert("jpeg", 8)
        self.assertEqual(rotated.size, (40, 80))
        self.assertNotIn(274, rotated.getexif())

    def test_quality_limits(self):
        for level in (0, 11):
            with self.subTest(level=level), self.assertRaises(ValueError):
                self.convert("png", level)

    def test_environment_with_inline_comments(self):
        env = {"MAX_SIZE": "512 # px", "JPEG_PROGRESSIVE": "0", "PNG_JPEG_BG": "BLACK"}
        with patch.dict(os.environ, env, clear=True):
            cfg = load_config_from_env()
        self.assertEqual(cfg.max_size, 512)
        self.assertFalse(cfg.jpeg_progressive)
        self.assertEqual(cfg.png_jpeg_bg, "black")
