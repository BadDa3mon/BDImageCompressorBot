"""Generate a test pattern and measure the same encoders used by the bot."""

from math import cos, hypot, sin
from pathlib import Path
from tempfile import TemporaryDirectory

from PIL import Image

from compressor import CompressConfig, compress_image_file


def pattern():
    # A synthetic contour map with gradients and sharp edges.
    width, height = 720, 400
    colors = [(14, 25, 58), (19, 103, 134), (55, 190, 163),
              (253, 229, 143), (251, 129, 83), (158, 42, 87)]
    palette = []
    for step in range(256):
        pos = step / 256 * (len(colors) - 1)
        i = int(pos)
        palette.append(tuple(round(a + (b - a) * (pos - i))
                             for a, b in zip(colors[i], colors[i + 1])))
    pixels = []
    for row in range(height):
        for col in range(width):
            x, y = col / height, row / height
            r = hypot(x - 0.62, y - 0.46)
            z = (sin(7*x + 2*cos(5*y)) + cos(7*y - 2*x)
                 + 0.7*cos(16*r + sin(9*x + 8*y)) + 0.3*sin(24*x + 9*y))
            t = (z + 3) / 6
            pixels.append(palette[int(255*t)] if t * 14 % 1 > 0.045 else (255, 251, 222))
    image = Image.new("RGB", (width, height))
    image.putdata(pixels)
    return image


def compare(folder):
    src = folder / "contours.png"
    pattern().save(src, optimize=True)
    for fmt, level in (("jpeg", 8), ("png", 5), ("png", 10)):
        ext = "jpg" if fmt == "jpeg" else "png"
        dst = folder / f"contours-q{level}.{ext}"
        before, after = compress_image_file(str(src), str(dst), CompressConfig(), fmt, level)
        with Image.open(dst) as result:
            result.load()
            if result.size != (720, 400) or result.format.lower() != fmt:
                raise ValueError(f"Unexpected output for {dst.name}")
        print(f"{dst.name}: {before:,} -> {after:,} bytes ({after / before - 1:+.1%})")


if __name__ == "__main__":
    with TemporaryDirectory() as tmp:
        compare(Path(tmp))
