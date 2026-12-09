"""Render a supplied ASCII raster or convert a portrait to genuine ASCII artwork."""

import argparse
from hashlib import sha256
from pathlib import Path

import numpy as np
from PIL import Image, ImageColor, ImageDraw, ImageFilter, ImageFont, ImageOps

from generate_profile_assets import C, TOKENS


RAMP = " .,:;irsXA253hMHGS#9B&@"


def existing_ascii(photo):
    width = min(photo.width, TOKENS["dimensions"]["portraitWidth"])
    height = max(1, round(photo.height * width / photo.width))
    rgb = np.asarray(photo, dtype=np.float32)

    # Estimate the blue background's red/green floor without moving rendered glyphs.
    signal = 0.55 * rgb[..., 0] + 0.45 * rgb[..., 1]
    floor, peak = np.percentile(signal, (18, 99.8))
    if peak - floor < 15:
        raise ValueError("Source has insufficient tonal separation for glyph recoloring")
    glyphs = np.clip((signal - floor) / (peak - floor), 0, 1) ** 0.92
    shade = Image.fromarray(np.uint8(np.rint(255 * glyphs)))
    shade = shade.resize((width, height), Image.Resampling.LANCZOS)
    return np.asarray(shade, dtype=np.float32) / 255


def portrait_ascii(photo, font_path, columns):
    font = ImageFont.truetype(str(font_path), 11)
    advance = font.getlength("M")
    if any(font.getlength(char) != advance for char in RAMP):
        raise ValueError("Image conversion requires a monospaced font")
    cw = round(advance)
    top = min(font.getbbox(char)[1] for char in RAMP)
    ch = max(font.getbbox(char)[3] for char in RAMP) - top + 1
    sprites = {}
    for char in RAMP:
        tile = Image.new("L", (cw, ch))
        ImageDraw.Draw(tile).text((0, -top), char, font=font, fill=255)
        sprites[char] = np.asarray(tile, dtype=np.float32) / 255
    ramp = sorted(RAMP, key=lambda char: float(sprites[char].mean()))
    rows = max(1, round(columns * cw * photo.height / (ch * photo.width)))

    rgb = np.asarray(photo, dtype=np.float32)
    red, green, blue = np.moveaxis(rgb, -1, 0)
    red_screen = (red > 70) & (red - green > 42) & (green < red * 0.40) & (blue < red * 0.50)
    flooded = ImageOps.expand(Image.fromarray(np.uint8(red_screen) * 255), border=1, fill=255)
    ImageDraw.floodfill(flooded, (0, 0), 128)
    foreground = np.asarray(flooded)[1:-1, 1:-1] != 128
    luminance = np.asarray(photo.convert("L"), dtype=np.float32)
    smooth = np.asarray(photo.convert("L").filter(ImageFilter.GaussianBlur(4)), dtype=np.float32)
    contrast = np.clip(luminance + 0.28 * (luminance - smooth), 0, 255)

    mask = Image.fromarray(np.uint8(foreground) * 255)
    coverage = np.asarray(mask.resize((columns, rows), Image.Resampling.BOX), dtype=np.float32) / 255
    masked = Image.fromarray(np.uint8(contrast * foreground))
    sampled = np.asarray(masked.resize((columns, rows), Image.Resampling.BOX), dtype=np.float32) / 255
    tone = np.clip(sampled / np.maximum(coverage, 0.01), 0, 1) ** 0.75
    indices = np.clip(np.rint((len(ramp) - 1) * (tone * 0.86 + 0.12)), 1, len(ramp) - 1).astype(int)
    indices[coverage < 0.43] = 0
    tiles = np.stack([sprites[char] for char in ramp])[indices]
    ink = np.minimum(1, 0.49 + 0.68 * tone)
    shade = (tiles * ink[..., None, None]).transpose(0, 2, 1, 3).reshape(rows * ch, columns * cw)
    matrix = "\n".join("".join(ramp[index] for index in row) for row in indices) + "\n"
    return shade, matrix


def generate(source, output, mode="existing-ascii", font=None, columns=100, still_only=False):
    source_hash = sha256(source.read_bytes()).digest()
    png = output / "ascii-portrait.png"
    gif = output / "ascii-portrait.gif"
    matrix_path = output / "ascii-portrait.txt"
    if source.resolve() in {path.resolve() for path in (png, gif, matrix_path)}:
        raise ValueError("The source must be separate from the output files")
    if mode == "image-to-ascii" and (font is None or not 8 <= columns <= 300):
        raise ValueError("Image conversion requires a monospaced font and a grid of 8–300 columns")
    with Image.open(source) as photo:
        photo = ImageOps.exif_transpose(photo).convert("RGB")
        if mode == "image-to-ascii":
            shade, matrix = portrait_ascii(photo, font, columns)
        else:
            shade, matrix = existing_ascii(photo), None

    height, width = shade.shape
    black = np.array(ImageColor.getrgb(C["piano" if matrix is not None else "matte"]))

    white = np.array(ImageColor.getrgb(C["platinum"]))
    teal = np.array(ImageColor.getrgb(C["teal"]))
    limits = TOKENS["animation"]
    maximum_mix = TOKENS["glow"]["scanPeakMix"]
    output.mkdir(parents=True, exist_ok=True)
    still = Image.fromarray(np.uint8(np.rint(black + shade[..., None] * (white - black))))
    still.convert("L").save(png, optimize=True)
    if matrix is not None:
        matrix_path.write_text(matrix, encoding="ascii", newline="\n")
    if not still_only:
        animate(shade, gif, black, white, teal, limits, maximum_mix)
    if sha256(source.read_bytes()).digest() != source_hash:
        raise RuntimeError("Source bytes changed during processing")
    for asset in (png,) if still_only else (png, gif):
        print(f"{asset.name}  {width} x {height}  {asset.stat().st_size:,} bytes")


def animate(shade, gif, black, white, teal, limits, maximum_mix):
    # Fixed brightness levels and teal mixes eliminate per-frame palette changes.
    palette = []
    for mix_step in range(8):
        ink = white + (teal - white) * (mix_step / 7) * maximum_mix
        for level in range(32):
            palette.extend(np.uint8(np.rint(black + level / 31 * (ink - black))).tolist())
    gray_index = np.uint8(np.rint(shade * 31))
    rows = np.linspace(0, 1, shade.shape[0])[:, None]
    band = limits["scanBandFraction"]
    frames = []
    for index in range(limits["frames"]):
        center = -4 * band + (1 + 8 * band) * index / (limits["frames"] - 1)
        mix = np.uint8(np.rint(7 * np.exp(-0.5 * ((rows - center) / band) ** 2)))
        indices = gray_index + mix * 32
        frame = Image.frombytes("P", (indices.shape[1], indices.shape[0]), indices.tobytes())
        frame.putpalette(palette)
        frames.append(frame)
    frames[0].save(gif, save_all=True, append_images=frames[1:],
                   duration=limits["frameMs"], loop=0, optimize=False)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="Owner-supplied image")
    parser.add_argument("output", type=Path, help="Explicit local review output directory")
    parser.add_argument("--mode", choices=("existing-ascii", "image-to-ascii"), default="existing-ascii")
    parser.add_argument("--font", type=Path, help="Local monospaced font for image-to-ASCII mode")
    parser.add_argument("--columns", type=int, default=100)
    parser.add_argument("--still-only", action="store_true", help="Render just the still for grid comparison")
    args = parser.parse_args()
    generate(args.source, args.output, args.mode, args.font, args.columns, args.still_only)
