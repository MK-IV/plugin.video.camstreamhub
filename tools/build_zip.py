#!/usr/bin/env python3
"""Build the installable Kodi zip, generating icon.png/fanart.jpg first.

Binary art is generated rather than committed, so the repo stays text-only.
Requires Pillow:  pip install pillow
Usage:            python3 tools/build_zip.py
"""
import os
import re
import zipfile

from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ADDON = os.path.join(ROOT, 'plugin.video.camstreamhub')
COLORS = [(229, 9, 20), (0, 100, 255), (17, 60, 207), (0, 168, 225)]
LABELS = ['NETFLIX', 'PARAMOUNT+', 'DISNEY+', 'PRIME']


def font(size, bold=True):
    name = 'DejaVuSans-Bold.ttf' if bold else 'DejaVuSans.ttf'
    for base in ('/usr/share/fonts/truetype/dejavu/', 'C:/Windows/Fonts/'):
        path = base + name
        if os.path.exists(path):
            return ImageFont.truetype(path, size)
    return ImageFont.load_default()


def make_art():
    res = os.path.join(ADDON, 'resources')
    img = Image.new('RGB', (512, 512), (12, 12, 18))
    d = ImageDraw.Draw(img)
    for i, (c, label) in enumerate(zip(COLORS, LABELS)):
        y = 110 + i * 86
        d.rounded_rectangle([56, y, 456, y + 56], radius=14, fill=c)
        d.text((256, y + 28), label, font=font(28), fill='white', anchor='mm')
    img.save(os.path.join(res, 'icon.png'))

    img = Image.new('RGB', (1280, 720), (10, 10, 16))
    d = ImageDraw.Draw(img)
    for row in range(3):
        for col in range(6):
            x, y = 60 + col * 200, 250 + row * 150
            c = COLORS[(row + col) % 4]
            d.rounded_rectangle([x, y, x + 170, y + 110], radius=12,
                                fill=tuple(v // 3 for v in c), outline=c, width=3)
    d.text((60, 80), 'STREAM HUB', font=font(72), fill='white')
    d.text((62, 165), 'Netflix · Paramount+ · Disney+ · Prime Video',
           font=font(30, False), fill=(200, 200, 210))
    img.save(os.path.join(res, 'fanart.jpg'), quality=88)


def main():
    make_art()
    with open(os.path.join(ADDON, 'addon.xml'), encoding='utf-8') as f:
        version = re.search(r'<addon[^>]*\bversion="([^"]+)"', f.read()).group(1)
    out = os.path.join(ROOT, 'plugin.video.camstreamhub-%s.zip' % version)
    with zipfile.ZipFile(out, 'w', zipfile.ZIP_DEFLATED) as z:
        for dirpath, _dirs, files in os.walk(ADDON):
            for name in files:
                full = os.path.join(dirpath, name)
                z.write(full, os.path.relpath(full, ROOT))
    print('Wrote', out)


if __name__ == '__main__':
    main()
