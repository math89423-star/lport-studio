"""Generate favicon and touch icons from the Seedream brand artwork.

Run from app/frontend:
    python scripts/make_brand_icons.py
"""

from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / 'public' / 'brand' / 'lport-studio-icon.png'
PUBLIC = ROOT / 'public'

# The artwork is 1536px with a lot of dark breathing room. Crop around the
# luminous mark so the L stays readable at 16px, then round the tile corners.
CROP_BOX = (268, 268, 1268, 1268)
CORNER_RADIUS = 220


def rounded_icon() -> Image.Image:
    image = Image.open(SOURCE).convert('RGBA').crop(CROP_BOX)
    mask = Image.new('L', image.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle(
        (0, 0, image.width - 1, image.height - 1),
        radius=CORNER_RADIUS,
        fill=255,
    )
    image.putalpha(mask)
    return image


def main() -> None:
    icon = rounded_icon()
    icon.resize((512, 512), Image.LANCZOS).save(PUBLIC / 'android-chrome-512x512.png', optimize=True)
    icon.resize((192, 192), Image.LANCZOS).save(PUBLIC / 'android-chrome-192x192.png', optimize=True)
    icon.resize((96, 96), Image.LANCZOS).save(PUBLIC / 'brand' / 'lport-studio-mark.png', optimize=True)
    icon.resize((180, 180), Image.LANCZOS).save(PUBLIC / 'apple-touch-icon.png', optimize=True)
    icon.resize((32, 32), Image.LANCZOS).save(PUBLIC / 'favicon-32x32.png', optimize=True)
    icon.resize((16, 16), Image.LANCZOS).save(PUBLIC / 'favicon-16x16.png', optimize=True)
    icon.resize((48, 48), Image.LANCZOS).save(
        PUBLIC / 'favicon.ico',
        format='ICO',
        sizes=[(16, 16), (32, 32), (48, 48)],
    )
    print('wrote favicon + touch icons')


if __name__ == '__main__':
    main()
