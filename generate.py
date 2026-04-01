#!/usr/bin/env python3
"""App Store Screenshot Generator — iPhone 6.9" & iPad 11" """

import argparse
import math
import os
from PIL import Image, ImageDraw, ImageFont, ImageFilter
import numpy as np

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))

# Device configs: output size, bezel file, screen hole (x, y, w, h)
DEVICES = {
    'iphone': {
        'output': (1320, 2868),
        'bezel': os.path.join(SCRIPT_DIR, 'iPhone 17 - Black - Portrait.png'),
        'screen': (72, 69, 1205, 2621),
    },
    'ipad': {
        'output': (2064, 2752),
        'bezel': os.path.join(SCRIPT_DIR, 'iPad Air 11" - M2 - Space Gray - Portrait.png'),
        'screen': (130, 130, 1639, 2359),
    },
}

MAX_DEVICE_WIDTH_RATIO = 0.75

FONT_SIZE = 86
FONT_PATH_BOLD = '/Library/Fonts/SF-Pro-Display-Bold.otf'
FONT_PATH_FALLBACK = '/System/Library/Fonts/SFNS.ttf'


CSS_COLORS = {
    'black': '#000000', 'white': '#ffffff', 'red': '#ff0000',
    'green': '#008000', 'blue': '#0000ff', 'yellow': '#ffff00',
    'cyan': '#00ffff', 'magenta': '#ff00ff', 'orange': '#ffa500',
    'purple': '#800080', 'pink': '#ffc0cb', 'gray': '#808080',
    'grey': '#808080', 'brown': '#a52a2a', 'navy': '#000080',
    'teal': '#008080', 'lime': '#00ff00', 'aqua': '#00ffff',
    'maroon': '#800000', 'olive': '#808000', 'silver': '#c0c0c0',
    'gold': '#ffd700', 'coral': '#ff7f50', 'salmon': '#fa8072',
    'indigo': '#4b0082', 'violet': '#ee82ee', 'turquoise': '#40e0d0',
    'tomato': '#ff6347', 'khaki': '#f0e68c', 'crimson': '#dc143c',
    'orchid': '#da70d6', 'tan': '#d2b48c', 'plum': '#dda0dd',
    'beige': '#f5f5dc', 'mint': '#98ff98', 'ivory': '#fffff0',
    'lavender': '#e6e6fa', 'chocolate': '#d2691e', 'skyblue': '#87ceeb',
}


def color_to_rgb(c):
    c = c.strip().lower()
    if c in CSS_COLORS:
        c = CSS_COLORS[c]
    c = c.lstrip('#')
    return tuple(int(c[i:i+2], 16) for i in (0, 2, 4))


def detect_device(img):
    """Detect iPhone vs iPad from screenshot aspect ratio."""
    w, h = img.size
    ratio = w / h
    return 'ipad' if ratio > 0.6 else 'iphone'


def find_perspective_coeffs(src, dst):
    """Compute PIL PERSPECTIVE transform coefficients from 4 point pairs."""
    matrix = []
    for (xs, ys), (xd, yd) in zip(src, dst):
        matrix.append([xd, yd, 1, 0, 0, 0, -xs * xd, -xs * yd])
        matrix.append([0, 0, 0, xd, yd, 1, -ys * xd, -ys * yd])
    A = np.array(matrix, dtype=float)
    B = np.array([c for pt in src for c in pt], dtype=float)
    return np.linalg.solve(A, B).tolist()


def apply_tilt(img, tilt_deg):
    """Apply 3D perspective tilt to an RGBA image. Positive = face left & upward."""
    if tilt_deg == 0:
        return img

    w, h = img.size
    rad = math.radians(abs(tilt_deg))
    # Vertical foreshortening on far side
    compression = 1.0 - math.sin(rad) * 0.35
    # Vertical shift for slight upward pitch
    v_shift = h * 0.03 * math.sin(rad)

    # Pre-scale width by cos(angle) for correct 3D proportions
    narrow_w = int(w * math.cos(rad))
    img = img.resize((narrow_w, h), Image.LANCZOS)

    # Pad image so perspective content doesn't clip
    pad = int(h * 0.1)
    padded = Image.new('RGBA', (narrow_w, h + pad * 2), (0, 0, 0, 0))
    padded.paste(img, (0, pad), img)
    pw, ph = padded.size

    # Source corners (in padded space)
    src = [(0, pad), (narrow_w, pad), (narrow_w, pad + h), (0, pad + h)]

    # Far side shrinks vertically, near side stays
    shrink = h * (1 - compression)
    if tilt_deg > 0:
        dst = [
            (0, pad + v_shift),
            (narrow_w, pad + shrink / 2 + v_shift),
            (narrow_w, pad + h - shrink / 2 + v_shift),
            (0, pad + h + v_shift),
        ]
    else:
        dst = [
            (0, pad + shrink / 2 + v_shift),
            (narrow_w, pad + v_shift),
            (narrow_w, pad + h + v_shift),
            (0, pad + h - shrink / 2 + v_shift),
        ]

    coeffs = find_perspective_coeffs(dst, src)
    result = padded.transform((pw, ph), Image.PERSPECTIVE, coeffs, Image.BICUBIC)
    return result


def generate(input_path, output_path, bg, text, text_color, tilt=10):
    input_path = os.path.expanduser(input_path)
    output_path = os.path.expanduser(output_path)
    bg = color_to_rgb(bg)
    text_color = color_to_rgb(text_color)

    screenshot = Image.open(input_path).convert('RGBA')
    device = detect_device(screenshot)
    cfg = DEVICES[device]

    W, H = cfg['output']
    sx, sy, sw, sh = cfg['screen']

    bezel = Image.open(cfg['bezel']).convert('RGBA')
    bw, bh = bezel.size

    # --- Step 1: Build device composite at full bezel resolution ---
    # Extract screen hole mask via flood fill
    bezel_alpha = bezel.split()[3]
    thresh = bezel_alpha.point(lambda p: 255 if p >= 128 else 0)
    fill_target = thresh.copy()
    ImageDraw.floodfill(fill_target, (sx + sw // 2, sy + sh // 2), 128, thresh=0)
    screen_mask = fill_target.point(lambda p: 255 if p == 128 else 0)

    # Place screenshot into screen hole
    screenshot = screenshot.resize((sw, sh), Image.LANCZOS)
    device_img = Image.new('RGBA', (bw, bh), (0, 0, 0, 0))
    screen_layer = Image.new('RGBA', (bw, bh), (0, 0, 0, 0))
    screen_layer.paste(screenshot, (sx, sy))
    screen_layer.putalpha(screen_mask)
    device_img = Image.alpha_composite(device_img, screen_layer)
    device_img = Image.alpha_composite(device_img, bezel)

    # --- Step 2: Apply tilt at full resolution ---
    device_img = apply_tilt(device_img, tilt)

    # Build shadow shape and tilt it too
    shadow_shape = Image.new('RGBA', (bw, bh), (0, 0, 0, 0))
    corner = 70 if device == 'iphone' else 40
    ImageDraw.Draw(shadow_shape).rounded_rectangle(
        [20, 20, bw - 20, bh - 20], radius=corner, fill=(0, 0, 0, 255))
    shadow_shape = apply_tilt(shadow_shape, tilt)

    # --- Step 3: Crop to content, then scale to fit canvas ---
    bbox = device_img.getbbox()
    if bbox:
        device_img = device_img.crop(bbox)
        shadow_shape = shadow_shape.crop(bbox)

    dw, dh = device_img.size
    text_zone = int(H * 0.22)
    # Max width = what the flat bezel would occupy (75% of output width)
    # Don't let tilted device scale wider than the original bezel
    flat_scale = min(int(W * MAX_DEVICE_WIDTH_RATIO) / bw, 1.0)
    max_w_px = int(bw * flat_scale)
    avail_h = H - text_zone - 60  # 60px bottom padding
    fit_scale = min(max_w_px / dw, avail_h / dh, flat_scale)
    new_dw = int(dw * fit_scale)
    new_dh = int(dh * fit_scale)
    device_img = device_img.resize((new_dw, new_dh), Image.LANCZOS)
    shadow_shape = shadow_shape.resize((new_dw, new_dh), Image.LANCZOS)

    # Center in available area
    place_x = (W - new_dw) // 2
    place_y = text_zone + (avail_h - new_dh) // 2

    # --- Step 4: Build canvas and composite ---
    canvas = Image.new('RGBA', (W, H), (*bg, 255))

    # Shadow behind device
    for offset, blur, alpha in [(8, 60, 45), (3, 25, 65), (16, 100, 25)]:
        s = Image.new('RGBA', (W, H), (0, 0, 0, 0))
        s.paste(shadow_shape, (place_x, place_y + offset), shadow_shape)
        s_a = s.split()[3].point(lambda p: min(p, alpha))
        s.putalpha(s_a)
        s = s.filter(ImageFilter.GaussianBlur(blur))
        canvas = Image.alpha_composite(canvas, s)

    # Place device on canvas
    canvas.paste(device_img, (place_x, place_y), device_img)

    # Text
    try:
        font = ImageFont.truetype(FONT_PATH_BOLD, FONT_SIZE)
    except OSError:
        font = ImageFont.truetype(FONT_PATH_FALLBACK, FONT_SIZE)

    draw = ImageDraw.Draw(canvas)
    lines = text.replace('\\n', '\n').split('\n')
    line_gap = 14
    line_bboxes = [draw.textbbox((0, 0), l, font=font) for l in lines]
    total_h = sum(b[3] - b[1] for b in line_bboxes) + line_gap * (len(lines) - 1)
    cur_y = (text_zone - total_h) // 2

    for i, line in enumerate(lines):
        bb = line_bboxes[i]
        tw = bb[2] - bb[0]
        th = bb[3] - bb[1]
        draw.text(((W - tw) // 2, cur_y), line, fill=(*text_color, 255), font=font)
        cur_y += th + line_gap

    canvas.convert('RGB').save(output_path, 'PNG')
    print(f"Saved: {output_path} ({device}, {W}x{H})")


if __name__ == '__main__':
    p = argparse.ArgumentParser(description='App Store Screenshot Generator')
    p.add_argument('input', help='Input screenshot image')
    p.add_argument('-o', '--output', default=None, help='Output path (default: input dir with -iPhone suffix)')
    p.add_argument('--bg', default='#2563EB', help='Background color (name or hex)')
    p.add_argument('--text', required=True, help='Text above phone (\\n for line breaks)')
    p.add_argument('--text-color', default='white', help='Text color (name or hex)')
    p.add_argument('--tilt', type=float, default=10, help='3D tilt in degrees (positive=face left, negative=face right)')
    args = p.parse_args()

    output = args.output
    if output is None:
        base, ext = os.path.splitext(args.input)
        output = f"{base}-iPhone{ext.lower()}"

    generate(args.input, output, args.bg, args.text, args.text_color, args.tilt)
