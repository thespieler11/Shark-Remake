"""
Shark! Hunting the Great White - Remastered (R32)
Clean-Room 2x-Supersampled Native Frosted Ocean-Glass UI Art Kit Generator
Generates 7 RGBA PNG textures matching the authentic 2001/Remaster frosted sea-glass UI language,
plus a visual contact sheet & in-context mockups for QA inspection.
"""
# --- Clean-room dynamic path bindings (auto-injected, zero hardcoded user paths) ---
import os as _cr_os
from pathlib import Path as _CRPath
_CR_REPO = _CRPath(_cr_os.environ.get("SHARK_REPO_ROOT", _CRPath(__file__).resolve().parents[2])).resolve()
_CR_WORK = _CRPath(_cr_os.environ.get("SHARK_WORK_DIR", _CR_REPO / "build")).resolve()
_CR_CB   = (_CR_REPO / "scripts" / "core_build").resolve()
_CR_LV   = (_CR_REPO / "scripts" / "levels").resolve()
_CR_SRC  = _CRPath(_cr_os.environ.get("SHARK_BUILD_SRC", _CR_WORK / "src")).resolve()
_CR_PROC = _CRPath(_cr_os.environ.get("SHARK_PROCEDURAL_DIR", _CR_WORK / "procedural")).resolve()
_CR_PROJ = _CRPath(_cr_os.environ.get("SHARK_PROJECT_DIR", _CR_WORK / "SharkRemake")).resolve()
_CR_LOGS = (_CR_WORK / "logs").resolve()
_CR_LOGS.mkdir(parents=True, exist_ok=True)
# -----------------------------------------------------------------------------------
import math
import os
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

OUT_DIR = _cr_os.environ.get("R32_UI_OUT_DIR", str(_CR_PROC / "ui_r32"))
import sys as _r32_sys
if "--out" in _r32_sys.argv:
    OUT_DIR = _r32_sys.argv[_r32_sys.argv.index("--out") + 1]
BRAIN_DIR = str(_CR_LOGS / 'f5a9cfcf-ad24-46b6-8502-fd9e454e5c67')
LOAD_REF = str(_CR_SRC / 'loading/T_Load_CaribicWreck.png')
os.makedirs(OUT_DIR, exist_ok=True)


def clamp(v, lo=0, hi=255):
    return lo if v < lo else (hi if v > hi else v)


def lerp(a, b, t):
    return a + (b - a) * t


def smoothstep(t):
    t = max(0.0, min(1.0, t))
    return t * t * (3.0 - 2.0 * t)


def lerp_rgba(c0, c1, t):
    return tuple(int(round(lerp(c0[i], c1[i], t))) for i in range(4))


def vgrad_rgba(w, h, stops):
    """Fast vertical RGBA gradient from list of (pos 0..1, (r,g,b,a))."""
    col_rows = bytearray(h * 4)
    for y in range(h):
        t = y / max(1, h - 1)
        c = stops[-1][1]
        for i in range(len(stops) - 1):
            t0, c0 = stops[i]
            t1, c1 = stops[i + 1]
            if t0 <= t <= t1:
                lt = (t - t0) / max(1e-6, t1 - t0)
                c = lerp_rgba(c0, c1, lt)
                break
        off = y * 4
        col_rows[off:off + 4] = bytes(c)
    strip = Image.frombytes("RGBA", (1, h), bytes(col_rows))
    return strip.resize((w, h), Image.NEAREST)


def hgrad_l(w, h, fn):
    """Fast horizontal grayscale mask from fn(t in 0..1) -> 0..255."""
    row = bytes(clamp(int(round(fn(x / max(1, w - 1))))) for x in range(w))
    strip = Image.frombytes("L", (w, 1), row)
    return strip.resize((w, h), Image.NEAREST)


def vgrad_l(w, h, fn):
    """Fast vertical grayscale mask from fn(t in 0..1) -> 0..255."""
    col = bytes(clamp(int(round(fn(y / max(1, h - 1))))) for y in range(h))
    strip = Image.frombytes("L", (1, h), col)
    return strip.resize((w, h), Image.NEAREST)


def apply_mask_to_alpha(img_rgba, mask_l):
    """Multiply img_rgba alpha channel by mask_l."""
    r, g, b, a = img_rgba.split()
    a2 = ImageChops.multiply(a, mask_l)
    return Image.merge("RGBA", (r, g, b, a2))


def solid_rgba(w, h, rgba):
    return Image.new("RGBA", (w, h), rgba)


def rr_mask(w, h, box, radius):
    m = Image.new("L", (w, h), 0)
    d = ImageDraw.Draw(m)
    d.rounded_rectangle(box, radius=radius, fill=255)
    return m


def rr_outline_mask(w, h, box, radius, width):
    m = Image.new("L", (w, h), 0)
    d = ImageDraw.Draw(m)
    d.rounded_rectangle(box, radius=radius, outline=255, width=width)
    return m


def shift_img(img, dx, dy):
    out = Image.new(img.mode, img.size, 0 if img.mode == "L" else (0, 0, 0, 0))
    out.paste(img, (int(dx), int(dy)))
    return out


def add_radial_glow(canvas, cx, cy, rx, ry, rgba, blur_r=0):
    w, h = canvas.size
    layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    d.ellipse([cx - rx, cy - ry, cx + rx, cy + ry], fill=rgba)
    if blur_r > 0:
        layer = layer.filter(ImageFilter.GaussianBlur(blur_r))
    return Image.alpha_composite(canvas, layer)


def draw_feathered_hline(canvas, x0, x1, y, thickness, rgb, max_alpha, feather_frac=0.18):
    """Horizontal luminous hairline that feathers cleanly to 0 alpha at left & right tips."""
    w, h = canvas.size
    lw = max(2, int(x1 - x0))
    lh = max(2, int(thickness))
    def hfn(t):
        if t < feather_frac:
            f = smoothstep(t / max(1e-5, feather_frac))
        elif t > 1.0 - feather_frac:
            f = smoothstep((1.0 - t) / max(1e-5, feather_frac))
        else:
            f = 1.0
        return max_alpha * f
    hm = hgrad_l(lw, lh, hfn)
    vm = vgrad_l(lw, lh, lambda t: 255.0 * math.sin(math.pi * t) ** 0.75)
    am = ImageChops.multiply(hm, vm)
    bar = Image.merge("RGBA", (
        Image.new("L", (lw, lh), rgb[0]),
        Image.new("L", (lw, lh), rgb[1]),
        Image.new("L", (lw, lh), rgb[2]),
        am,
    ))
    layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    layer.paste(bar, (int(x0), int(y - lh // 2)))
    return Image.alpha_composite(canvas, layer)


def build_ocean_glass_box(
    w, h, pad_x, pad_y, radius,
    body_stops,
    outer_shadow=(2, 16, 32, 130), shadow_dy=6, shadow_blur=14,
    outer_glow=(80, 215, 250, 70), glow_blur=10,
    outer_stroke=(12, 62, 98, 225), outer_stroke_w=3,
    inner_rim_top=(208, 248, 255, 235), inner_rim_bot=(105, 205, 236, 150), inner_rim_w=4,
    top_bevel_rgba=(232, 252, 255, 165), top_bevel_dy=7, top_bevel_blur=6,
    bot_bounce_rgba=(115, 220, 248, 80), bot_bounce_dy=-6, bot_bounce_blur=7,
    sheen_top_rgba=(225, 250, 255, 108), sheen_bot_rgba=(160, 232, 255, 8), sheen_y_frac=0.46,
    inner_bloom_rgba=(140, 232, 255, 42),
    side_tabs=False,
):
    """
    Core authentic Shark! Hunting the Great White translucent beveled ocean-glass surface builder.
    Works at 2x supersampled resolution and returns an RGBA Image at (w, h).
    """
    box = [pad_x, pad_y, w - pad_x - 1, h - pad_y - 1]
    bw = box[2] - box[0]
    bh = box[3] - box[1]
    canvas = Image.new("RGBA", (w, h), (0, 0, 0, 0))

    base_mask = rr_mask(w, h, box, radius)

    # 1. Soft ocean drop shadow
    if outer_shadow[3] > 0:
        sh_m = shift_img(base_mask, 0, shadow_dy).filter(ImageFilter.GaussianBlur(shadow_blur))
        sh_img = apply_mask_to_alpha(solid_rgba(w, h, outer_shadow), sh_m)
        canvas = Image.alpha_composite(canvas, sh_img)

    # 2. Soft luminous outer rim halo
    if outer_glow[3] > 0:
        gl_box = [box[0] - 2, box[1] - 2, box[2] + 2, box[3] + 2]
        gl_m = rr_mask(w, h, gl_box, radius + 2).filter(ImageFilter.GaussianBlur(glow_blur))
        gl_img = apply_mask_to_alpha(solid_rgba(w, h, outer_glow), gl_m)
        canvas = Image.alpha_composite(canvas, gl_img)

    # 3. Translucent ocean-glass gradient body
    grad = vgrad_rgba(w, h, body_stops)
    body = apply_mask_to_alpha(grad, base_mask)
    canvas = Image.alpha_composite(canvas, body)

    # 4. Subtle internal center-top underwater sunbeam bloom
    if inner_bloom_rgba[3] > 0:
        bl = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        bl = add_radial_glow(
            bl,
            (box[0] + box[2]) * 0.5,
            box[1] + bh * 0.16,
            bw * 0.44,
            bh * 0.34,
            inner_bloom_rgba,
            blur_r=max(8, int(min(bw, bh) * 0.14)),
        )
        bl = apply_mask_to_alpha(bl, base_mask)
        canvas = Image.alpha_composite(canvas, bl)

    # 5. Signature curved glossy glass upper sheen (Frutiger/2001 acrylic highlight)
    if sheen_top_rgba[3] > 0:
        inset = max(4, inner_rim_w + 2)
        sbox = [box[0] + inset, box[1] + inset, box[2] - inset, box[3] - inset]
        inner_m = rr_mask(w, h, sbox, max(4, radius - inset))
        # Arched ellipse defining the lower curved boundary of the glass reflection
        curve_m = Image.new("L", (w, h), 0)
        cd = ImageDraw.Draw(curve_m)
        arc_y = box[1] + int(bh * sheen_y_frac)
        cd.ellipse(
            [box[0] - int(bw * 0.28), box[1] - int(bh * 0.72),
             box[2] + int(bw * 0.28), arc_y + int(bh * 0.12)],
            fill=255,
        )
        curve_m = curve_m.filter(ImageFilter.GaussianBlur(max(3, int(bh * 0.025))))
        sheen_m = ImageChops.multiply(inner_m, curve_m)
        sheen_grad = vgrad_rgba(w, h, [
            (max(0.0, (box[1] + inset) / h), sheen_top_rgba),
            (min(1.0, (arc_y + int(bh * 0.08)) / h), sheen_bot_rgba),
            (1.0, (sheen_bot_rgba[0], sheen_bot_rgba[1], sheen_bot_rgba[2], 0)),
        ])
        sheen_img = apply_mask_to_alpha(sheen_grad, sheen_m)
        canvas = Image.alpha_composite(canvas, sheen_img)

    # 6. Soft carved-glass inner top specular bevel + lower bounce glow
    if top_bevel_rgba[3] > 0:
        shifted_down = shift_img(base_mask, 0, top_bevel_dy)
        top_edge_m = ImageChops.subtract(base_mask, shifted_down)
        top_edge_m = top_edge_m.filter(ImageFilter.GaussianBlur(top_bevel_blur))
        top_edge_m = ImageChops.multiply(top_edge_m, base_mask)
        top_bevel = apply_mask_to_alpha(solid_rgba(w, h, top_bevel_rgba), top_edge_m)
        canvas = Image.alpha_composite(canvas, top_bevel)

    if bot_bounce_rgba[3] > 0:
        shifted_up = shift_img(base_mask, 0, bot_bounce_dy)
        bot_edge_m = ImageChops.subtract(base_mask, shifted_up)
        bot_edge_m = bot_edge_m.filter(ImageFilter.GaussianBlur(bot_bounce_blur))
        bot_edge_m = ImageChops.multiply(bot_edge_m, base_mask)
        bot_bounce = apply_mask_to_alpha(solid_rgba(w, h, bot_bounce_rgba), bot_edge_m)
        canvas = Image.alpha_composite(canvas, bot_bounce)

    # 7. Crisp inner luminous beveled rim (gradient bright-ice top -> soft-aqua bottom)
    if inner_rim_w > 0:
        ibox = [box[0] + outer_stroke_w - 1, box[1] + outer_stroke_w - 1,
                box[2] - outer_stroke_w + 1, box[3] - outer_stroke_w + 1]
        irim_m = rr_outline_mask(w, h, ibox, max(3, radius - outer_stroke_w + 1), inner_rim_w)
        irim_grad = vgrad_rgba(w, h, [
            (max(0.0, box[1] / h), inner_rim_top),
            (min(1.0, (box[1] + bh * 0.48) / h), lerp_rgba(inner_rim_top, inner_rim_bot, 0.55)),
            (min(1.0, box[3] / h), inner_rim_bot),
        ])
        canvas = Image.alpha_composite(canvas, apply_mask_to_alpha(irim_grad, irim_m))

    # 8. Crisp dark-ocean outer hairline rim
    if outer_stroke_w > 0:
        orim_m = rr_outline_mask(w, h, box, radius, outer_stroke_w)
        canvas = Image.alpha_composite(canvas, apply_mask_to_alpha(solid_rgba(w, h, outer_stroke), orim_m))

    # 9. Signature Shark! frosted glass vertical pill tabs on lower-left & lower-right rims
    if side_tabs:
        tab_w = 18
        tab_h = 92
        tab_y1 = box[3] - 64 - tab_h
        tab_y2 = box[3] - 64
        for tx0 in (box[0] - 4, box[2] - tab_w + 4):
            tbox = [tx0, tab_y1, tx0 + tab_w, tab_y2]
            tm = rr_mask(w, h, tbox, 9)
            tg = vgrad_rgba(w, h, [
                (tab_y1 / h, (225, 250, 255, 195)),
                (((tab_y1 + tab_y2) * 0.5) / h, (168, 232, 248, 160)),
                (tab_y2 / h, (118, 204, 232, 130)),
            ])
            canvas = Image.alpha_composite(canvas, apply_mask_to_alpha(tg, tm))
            to_m = rr_outline_mask(w, h, tbox, 9, 2)
            canvas = Image.alpha_composite(canvas, apply_mask_to_alpha(solid_rgba(w, h, (25, 92, 132, 190)), to_m))

    return canvas


def draw_compass_emblem(canvas, cx, cy, r_outer):
    """Delicate translucent etched nautical compass rose behind the modal header title."""
    w, h = canvas.size
    layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)

    # Soft luminous aqua halo behind compass
    layer = add_radial_glow(layer, cx, cy, r_outer * 1.45, r_outer * 0.85, (145, 235, 255, 58), blur_r=18)
    d = ImageDraw.Draw(layer)

    # Outer frosted glass medallion ring
    d.ellipse([cx - r_outer, cy - r_outer, cx + r_outer, cy + r_outer],
              fill=(110, 212, 242, 42), outline=(210, 248, 255, 135), width=3)
    r_mid = int(r_outer * 0.78)
    d.ellipse([cx - r_mid, cy - r_mid, cx + r_mid, cy + r_mid],
              outline=(175, 238, 255, 92), width=2)
    r_in = int(r_outer * 0.42)
    d.ellipse([cx - r_in, cy - r_in, cx + r_in, cy + r_in],
              outline=(195, 244, 255, 78), width=2)

    # 16 fine degree ticks around perimeter
    for i in range(16):
        ang = i * (math.pi / 8.0)
        t_in = r_outer * (0.72 if i % 4 == 0 else (0.82 if i % 2 == 0 else 0.88))
        t_out = r_outer * 0.98
        x0, y0 = cx + math.cos(ang) * t_in, cy + math.sin(ang) * t_in
        x1, y1 = cx + math.cos(ang) * t_out, cy + math.sin(ang) * t_out
        alpha = 145 if i % 4 == 0 else (95 if i % 2 == 0 else 65)
        d.line([(x0, y0), (x1, y1)], fill=(215, 248, 255, alpha), width=3 if i % 4 == 0 else 2)

    # 4-point subtle etched compass star (N/S/E/W)
    for ang_deg in (0, 90, 180, 270):
        ang = math.radians(ang_deg)
        tip = (cx + math.cos(ang) * r_outer * 0.88, cy + math.sin(ang) * r_outer * 0.88)
        left = (cx + math.cos(ang + math.pi / 4) * r_outer * 0.22, cy + math.sin(ang + math.pi / 4) * r_outer * 0.22)
        right = (cx + math.cos(ang - math.pi / 4) * r_outer * 0.22, cy + math.sin(ang - math.pi / 4) * r_outer * 0.22)
        d.polygon([tip, left, (cx, cy)], fill=(225, 250, 255, 78))
        d.polygon([tip, (cx, cy), right], fill=(120, 210, 240, 48))

    return Image.alpha_composite(canvas, layer)


def make_glass_panel():
    """T_R32_GlassPanel.png (900x560) - Authentic frosted ocean-glass modal for CUSTOMIZE SHARKS."""
    W, H = 900 * 2, 560 * 2  # 1800 x 1120 (2x supersampled)
    pad_x, pad_y, rad = 24, 24, 52
    box = [pad_x, pad_y, W - pad_x - 1, H - pad_y - 1]

    img = build_ocean_glass_box(
        W, H, pad_x, pad_y, rad,
        body_stops=[
            (0.00, (78, 178, 218, 198)),
            (0.14, (44, 138, 182, 206)),
            (0.50, (22, 92, 136, 216)),
            (0.88, (14, 68, 110, 224)),
            (1.00, (18, 80, 124, 228)),
        ],
        outer_shadow=(2, 14, 28, 145), shadow_dy=10, shadow_blur=20,
        outer_glow=(88, 215, 250, 75), glow_blur=14,
        outer_stroke=(12, 62, 96, 232), outer_stroke_w=4,
        inner_rim_top=(216, 250, 255, 235), inner_rim_bot=(115, 212, 242, 165), inner_rim_w=5,
        top_bevel_rgba=(236, 253, 255, 170), top_bevel_dy=10, top_bevel_blur=8,
        bot_bounce_rgba=(125, 226, 250, 92), bot_bounce_dy=-8, bot_bounce_blur=9,
        sheen_top_rgba=(230, 252, 255, 86), sheen_bot_rgba=(160, 234, 255, 6), sheen_y_frac=0.34,
        inner_bloom_rgba=(145, 235, 255, 48),
        side_tabs=True,
    )

    inner_mask = rr_mask(W, H, [box[0] + 6, box[1] + 6, box[2] - 6, box[3] - 6], rad - 6)

    # Frosted top header band (y = 24..148 at 2x -> 12..74 at 1x) with rich cerulean center depth so gold title pops!
    hdr_y2 = 148
    hdr = vgrad_rgba(W, H, [
        (0.0, (118, 214, 244, 72)),
        (0.055, (38, 132, 178, 86)),
        (hdr_y2 / H, (18, 86, 132, 74)),
        ((hdr_y2 + 4) / H, (0, 0, 0, 0)),
        (1.0, (0, 0, 0, 0)),
    ])
    img = Image.alpha_composite(img, apply_mask_to_alpha(hdr, inner_mask))

    # Subtle top compass rose emblem cleanly framed inside the header band (never overlapping MIN/MAX well!)
    hdr_clip = Image.new("L", (W, H), 0)
    ImageDraw.Draw(hdr_clip).rectangle([box[0] + 6, box[1] + 6, box[2] - 6, hdr_y2 - 2], fill=255)
    hdr_clip = ImageChops.multiply(inner_mask, hdr_clip)
    comp = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    comp = draw_compass_emblem(comp, W // 2, 86, 62)
    img = Image.alpha_composite(img, apply_mask_to_alpha(comp, hdr_clip))

    # Header accent ribbon hairline (golden-cyan glow center fading to soft cyan)
    img = draw_feathered_hline(img, box[0] + 44, box[2] - 44, hdr_y2, 4, (195, 245, 255), 185, 0.16)
    img = draw_feathered_hline(img, W * 0.28, W * 0.72, hdr_y2, 6, (255, 228, 128), 115, 0.35)

    # Recessed frosted glass well for MIN/MAX Shark Count strip (y = 162..250 at 2x -> 81..125 at 1x)
    well1 = [box[0] + 46, 162, box[2] - 46, 250]
    w1_m = rr_mask(W, H, well1, 22)
    w1_g = vgrad_rgba(W, H, [
        (162 / H, (125, 218, 246, 46)),
        (250 / H, (14, 64, 102, 58)),
    ])
    img = Image.alpha_composite(img, apply_mask_to_alpha(w1_g, w1_m))
    w1_o = rr_outline_mask(W, H, well1, 22, 2)
    img = Image.alpha_composite(img, apply_mask_to_alpha(solid_rgba(W, H, (175, 238, 255, 82)), w1_o))

    # Subtle vertical center divider inside MIN/MAX strip
    div_h = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    dd = ImageDraw.Draw(div_h)
    dd.line([(W // 2, 178), (W // 2, 234)], fill=(185, 240, 255, 80), width=2)
    img = Image.alpha_composite(img, div_h)

    # Recessed soft frosted glass container for the 9 Species rows (y = 264..928 at 2x -> 132..464 at 1x)
    well2 = [box[0] + 46, 264, box[2] - 46, 926]
    w2_m = rr_mask(W, H, well2, 24)
    w2_g = vgrad_rgba(W, H, [
        (264 / H, (12, 56, 92, 64)),
        (926 / H, (8, 42, 74, 82)),
    ])
    img = Image.alpha_composite(img, apply_mask_to_alpha(w2_g, w2_m))
    w2_o = rr_outline_mask(W, H, well2, 24, 2)
    img = Image.alpha_composite(img, apply_mask_to_alpha(solid_rgba(W, H, (165, 232, 252, 74)), w2_o))

    # Column header soft tint + divider inside species well (y = 264..314)
    img = draw_feathered_hline(img, well2[0] + 24, well2[2] - 24, 314, 3, (175, 238, 255), 115, 0.12)

    # 8 whisper-soft horizontal row dividers between the 9 species rows (row height ~68px at 2x -> 34px at 1x)
    row_top = 318
    row_pitch = 67.5
    for i in range(1, 9):
        ry = int(round(row_top + i * row_pitch))
        img = draw_feathered_hline(img, well2[0] + 28, well2[2] - 28, ry, 2, (168, 234, 252), 54, 0.14)

    # Subtle alternating whisper-tint bands on even rows for effortless horizontal eye tracking
    for i in range(0, 9, 2):
        ry0 = int(round(row_top + i * row_pitch + 2))
        ry1 = int(round(row_top + (i + 1) * row_pitch - 2))
        bm = rr_mask(W, H, [well2[0] + 12, ry0, well2[2] - 12, ry1], 10)
        img = Image.alpha_composite(img, apply_mask_to_alpha(solid_rgba(W, H, (145, 228, 255, 16)), bm))

    # Footer separator hairline above RESET / DONE shelf (y = 978 at 2x)
    img = draw_feathered_hline(img, box[0] + 56, box[2] - 56, 976, 3, (175, 238, 255), 110, 0.18)

    return img.resize((900, 560), Image.LANCZOS)


def make_glass_btn(gold=False):
    """T_R32_GlassBtn.png & T_R32_GlassBtnGold.png (320x72) - Authentic frosted aqua/gold beveled glass button."""
    W, H = 320 * 2, 72 * 2  # 640 x 144 (2x supersampled)
    pad_x, pad_y, rad = 12, 12, 34

    if not gold:
        img = build_ocean_glass_box(
            W, H, pad_x, pad_y, rad,
            body_stops=[
                (0.00, (124, 222, 248, 178)),
                (0.46, (62, 166, 208, 192)),
                (0.54, (40, 134, 178, 206)),
                (1.00, (24, 102, 148, 218)),
            ],
            outer_shadow=(2, 16, 32, 132), shadow_dy=6, shadow_blur=10,
            outer_glow=(105, 224, 255, 76), glow_blur=8,
            outer_stroke=(12, 66, 104, 228), outer_stroke_w=3,
            inner_rim_top=(224, 252, 255, 242), inner_rim_bot=(124, 220, 248, 175), inner_rim_w=4,
            top_bevel_rgba=(240, 254, 255, 185), top_bevel_dy=6, top_bevel_blur=5,
            bot_bounce_rgba=(135, 232, 255, 105), bot_bounce_dy=-5, bot_bounce_blur=5,
            sheen_top_rgba=(236, 253, 255, 128), sheen_bot_rgba=(185, 242, 255, 18), sheen_y_frac=0.50,
            inner_bloom_rgba=(165, 242, 255, 58),
        )
    else:
        img = build_ocean_glass_box(
            W, H, pad_x, pad_y, rad,
            body_stops=[
                (0.00, (132, 228, 242, 196)),
                (0.42, (64, 176, 206, 212)),
                (0.55, (42, 142, 176, 224)),
                (1.00, (28, 108, 146, 232)),
            ],
            outer_shadow=(4, 18, 30, 138), shadow_dy=6, shadow_blur=10,
            outer_glow=(255, 212, 86, 135), glow_blur=11,
            outer_stroke=(138, 92, 16, 236), outer_stroke_w=3,
            inner_rim_top=(255, 244, 172, 252), inner_rim_bot=(244, 188, 56, 226), inner_rim_w=5,
            top_bevel_rgba=(255, 248, 204, 200), top_bevel_dy=6, top_bevel_blur=5,
            bot_bounce_rgba=(255, 212, 92, 132), bot_bounce_dy=-5, bot_bounce_blur=6,
            sheen_top_rgba=(255, 250, 224, 132), sheen_bot_rgba=(255, 232, 150, 22), sheen_y_frac=0.50,
            inner_bloom_rgba=(255, 230, 126, 76),
        )

    # Extra crisp specular glint pill along upper rim center
    img = draw_feathered_hline(
        img, pad_x + 48, W - pad_x - 48, pad_y + 10, 4,
        (255, 252, 235) if gold else (238, 253, 255),
        190 if gold else 170, 0.25,
    )
    return img.resize((320, 72), Image.LANCZOS)


def make_glass_pill_small():
    """
    T_R32_GlassPillSmall.png (120x44) - Neutral-luminous pearl-aqua frosted mini-pill.
    Looks authentic ice-blue untinted, AND tints cleanly via DrawTexture TintColor into
    seafoam-emerald (ON), coral-rose (OFF), or sunlit-gold (hover/active)!
    """
    W, H = 120 * 2, 44 * 2  # 240 x 88 (2x supersampled)
    pad_x, pad_y, rad = 8, 8, 26

    img = build_ocean_glass_box(
        W, H, pad_x, pad_y, rad,
        body_stops=[
            (0.00, (172, 224, 242, 196)),
            (0.46, (112, 182, 208, 212)),
            (0.56, (82, 152, 184, 224)),
            (1.00, (62, 128, 164, 232)),
        ],
        outer_shadow=(4, 18, 32, 122), shadow_dy=4, shadow_blur=7,
        outer_glow=(140, 226, 252, 62), glow_blur=6,
        outer_stroke=(24, 78, 110, 228), outer_stroke_w=3,
        inner_rim_top=(238, 252, 255, 240), inner_rim_bot=(160, 224, 246, 182), inner_rim_w=3,
        top_bevel_rgba=(244, 253, 255, 168), top_bevel_dy=5, top_bevel_blur=4,
        bot_bounce_rgba=(175, 234, 250, 102), bot_bounce_dy=-4, bot_bounce_blur=4,
        sheen_top_rgba=(236, 252, 255, 104), sheen_bot_rgba=(205, 242, 255, 14), sheen_y_frac=0.46,
        inner_bloom_rgba=(208, 245, 255, 48),
    )
    return img.resize((120, 44), Image.LANCZOS)


def make_nameplate():
    """T_R32_NamePlate.png (360x64) - Translucent frosted ocean-glass nameplate pill between < > arrows."""
    W, H = 360 * 2, 64 * 2  # 720 x 128 (2x supersampled)
    pad_x, pad_y, rad = 12, 10, 32

    img = build_ocean_glass_box(
        W, H, pad_x, pad_y, rad,
        body_stops=[
            (0.00, (86, 186, 224, 152)),
            (0.44, (38, 128, 172, 168)),
            (0.60, (24, 102, 146, 178)),
            (1.00, (18, 84, 128, 186)),
        ],
        outer_shadow=(2, 16, 30, 112), shadow_dy=5, shadow_blur=8,
        outer_glow=(105, 224, 255, 68), glow_blur=8,
        outer_stroke=(16, 74, 112, 212), outer_stroke_w=3,
        inner_rim_top=(218, 250, 255, 235), inner_rim_bot=(124, 220, 246, 165), inner_rim_w=3,
        top_bevel_rgba=(236, 253, 255, 165), top_bevel_dy=6, top_bevel_blur=5,
        bot_bounce_rgba=(128, 226, 250, 96), bot_bounce_dy=-5, bot_bounce_blur=5,
        sheen_top_rgba=(232, 252, 255, 104), sheen_bot_rgba=(175, 238, 255, 12), sheen_y_frac=0.46,
        inner_bloom_rgba=(150, 236, 255, 44),
    )

    # Subtle luminous side-bracket arcs on left & right interior edges to hug the < > arrows
    arc_layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ad = ImageDraw.Draw(arc_layer)
    ad.arc([pad_x + 12, pad_y + 18, pad_x + 48, H - pad_y - 18], start=115, end=245, fill=(210, 248, 255, 125), width=3)
    ad.arc([W - pad_x - 48, pad_y + 18, W - pad_x - 12, H - pad_y - 18], start=295, end=65, fill=(210, 248, 255, 125), width=3)
    img = Image.alpha_composite(img, arc_layer)

    # Whisper-thin specular highlight along top interior
    img = draw_feathered_hline(img, pad_x + 56, W - pad_x - 56, pad_y + 9, 3, (235, 253, 255), 155, 0.25)
    return img.resize((360, 64), Image.LANCZOS)


def make_load_tip_glass():
    """
    T_R32_LoadTipGlass.png (560x148) - Ultra-clean, subtle translucent deep-ocean frosted glass card
    for top-left Loading Screen tip. Melts organically into dark ocean artwork!
    """
    W, H = 560 * 2, 148 * 2  # 1120 x 296 (2x supersampled)
    pad_x, pad_y, rad = 18, 18, 36
    box = [pad_x, pad_y, W - pad_x - 1, H - pad_y - 1]

    img = build_ocean_glass_box(
        W, H, pad_x, pad_y, rad,
        body_stops=[
            (0.00, (18, 72, 118, 126)),
            (0.35, (10, 46, 84, 134)),
            (1.00, (5, 26, 54, 146)),
        ],
        outer_shadow=(0, 6, 16, 92), shadow_dy=6, shadow_blur=14,
        outer_glow=(72, 198, 245, 58), glow_blur=12,
        outer_stroke=(32, 118, 162, 132), outer_stroke_w=2,
        inner_rim_top=(162, 236, 255, 168), inner_rim_bot=(72, 168, 212, 78), inner_rim_w=3,
        top_bevel_rgba=(195, 244, 255, 92), top_bevel_dy=6, top_bevel_blur=6,
        bot_bounce_rgba=(84, 192, 232, 42), bot_bounce_dy=-5, bot_bounce_blur=7,
        sheen_top_rgba=(185, 240, 255, 48), sheen_bot_rgba=(120, 212, 248, 4), sheen_y_frac=0.40,
        inner_bloom_rgba=(95, 208, 248, 34),
    )

    # Extra soft top-left specular ocean light sheen (fades smoothly right & down)
    inner_m = rr_mask(W, H, [box[0] + 4, box[1] + 4, box[2] - 4, box[3] - 4], rad - 4)
    tl_glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    tl_glow = add_radial_glow(tl_glow, box[0] + 220, box[1] + 38, 420, 120, (148, 228, 255, 32), blur_r=48)
    img = Image.alpha_composite(img, apply_mask_to_alpha(tl_glow, inner_m))

    # Whisper-thin luminous hairline separator under "DIVER TIP" header (y = 88 at 2x -> 44 at 1x)
    img = draw_feathered_hline(img, box[0] + 34, box[2] - 34, 88, 2, (132, 222, 252), 125, 0.20)
    img = draw_feathered_hline(img, box[0] + 34, box[0] + 320, 88, 3, (255, 224, 118), 110, 0.32)

    return img.resize((560, 148), Image.LANCZOS)


def make_load_prompt_glow():
    """
    T_R32_LoadPromptGlow.png (520x54) - Subtle translucent frosted horizon-glow ribbon
    with soft feathered edges (ZERO harsh rectangular border!) for PRESS ANY KEY/BUTTON TO DIVE.
    """
    W, H = 520 * 2, 54 * 2  # 1040 x 108 (2x supersampled)
    canvas = Image.new("RGBA", (W, H), (0, 0, 0, 0))

    # 1. Soft horizontal cosine-feathered translucent aqua ribbon body
    def h_env(t):
        # Smooth bell tapering cleanly to 0 at left/right 18%
        d = abs(t - 0.5) * 2.0  # 0 at center, 1 at edges
        if d >= 1.0:
            return 0.0
        # Flat-ish center plateau then smooth cosine falloff
        if d <= 0.42:
            return 255.0
        u = (d - 0.42) / 0.58
        return 255.0 * (0.5 * (1.0 + math.cos(math.pi * u))) ** 1.45

    def v_env(t):
        # Soft vertical feathering (top/bottom 18% smoothly fade out)
        d = abs(t - 0.5) * 2.0
        if d >= 0.92:
            return 0.0
        if d <= 0.56:
            return 255.0
        u = (d - 0.56) / 0.36
        return 255.0 * (0.5 * (1.0 + math.cos(math.pi * u))) ** 1.3

    hm = hgrad_l(W, H, h_env)
    vm = vgrad_l(W, H, v_env)
    ribbon_m = ImageChops.multiply(hm, vm)

    body_grad = vgrad_rgba(W, H, [
        (0.00, (32, 118, 168, 90)),
        (0.45, (14, 72, 118, 134)),
        (1.00, (8, 46, 86, 118)),
    ])
    canvas = Image.alpha_composite(canvas, apply_mask_to_alpha(body_grad, ribbon_m))

    # 2. Soft bioluminescent center horizon bloom
    canvas = add_radial_glow(canvas, W * 0.5, H * 0.5, W * 0.36, H * 0.38, (118, 226, 255, 70), blur_r=22)

    # 3. Delicate tapered top & bottom luminous specular horizon hairlines (dissolve to 0 at ends)
    canvas = draw_feathered_hline(canvas, 34, W - 34, 20, 3, (175, 238, 255), 180, 0.32)
    canvas = draw_feathered_hline(canvas, W * 0.22, W * 0.78, 20, 4, (255, 234, 148), 130, 0.38)
    canvas = draw_feathered_hline(canvas, 54, W - 54, H - 20, 2, (135, 220, 248), 132, 0.34)

    return canvas.resize((520, 54), Image.LANCZOS)


def load_font(size, bold=True):
    candidates = [
        r"C:\Windows\Fonts\arialbd.ttf" if bold else r"C:\Windows\Fonts\arial.ttf",
        r"C:\Windows\Fonts\segoeuib.ttf" if bold else r"C:\Windows\Fonts\segoeui.ttf",
    ]
    for p in candidates:
        if os.path.exists(p):
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()


def draw_centered_text(draw, box, text, font, fill, shadow=(4, 18, 34, 195)):
    x0, y0, x1, y1 = box
    tb = draw.textbbox((0, 0), text, font=font)
    tw, th = tb[2] - tb[0], tb[3] - tb[1]
    tx = x0 + (x1 - x0 - tw) / 2 - tb[0]
    ty = y0 + (y1 - y0 - th) / 2 - tb[1]
    if shadow:
        draw.text((tx + 1, ty + 2), text, font=font, fill=shadow)
    draw.text((tx, ty), text, font=font, fill=fill)


def make_underwater_backdrop(w, h):
    """Authentic bright sunlit underwater backdrop mimicking the game's live MenuCam ocean."""
    bg = vgrad_rgba(w, h, [
        (0.00, (82, 194, 226, 255)),
        (0.22, (34, 142, 186, 255)),
        (0.62, (16, 94, 144, 255)),
        (1.00, (10, 58, 102, 255)),
    ])
    # Subtle underwater sun rays
    rays = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    rd = ImageDraw.Draw(rays)
    for rx, rw in [(0.14, 0.10), (0.34, 0.14), (0.58, 0.12), (0.80, 0.11)]:
        x0 = int(w * rx)
        pts = [(x0, 0), (x0 + int(w * rw), 0), (x0 + int(w * rw) - int(w * 0.16), h), (x0 - int(w * 0.14), h)]
        rd.polygon(pts, fill=(140, 232, 255, 22))
    rays = rays.filter(ImageFilter.GaussianBlur(28))
    return Image.alpha_composite(bg, rays)


def tint_rgba(img, mult):
    """Multiply RGBA channels by (r,g,b,a) floats matching UE5 DrawTexture TintColor."""
    r, g, b, a = img.split()
    r = r.point(lambda v: clamp(int(round(v * mult[0]))))
    g = g.point(lambda v: clamp(int(round(v * mult[1]))))
    b = b.point(lambda v: clamp(int(round(v * mult[2]))))
    a = a.point(lambda v: clamp(int(round(v * mult[3]))))
    return Image.merge("RGBA", (r, g, b, a))


def build_contact_sheet(assets):
    """Builds a comprehensive 2x2 art-direction contact sheet + live in-context mockups."""
    CW, CH = 2160, 1440
    sheet = Image.new("RGBA", (CW, CH), (8, 20, 34, 255))
    f_hdr = load_font(26, bold=True)
    f_lbl = load_font(18, bold=True)
    f_sub = load_font(15, bold=False)
    f_sm = load_font(14, bold=True)
    d = ImageDraw.Draw(sheet)

    # Top title banner
    d.rectangle([0, 0, CW, 56], fill=(6, 26, 46, 255))
    d.text((28, 13), "SHARK! REMASTERED (R32) - NATIVE FROSTED OCEAN-GLASS UI ART KIT & IN-CONTEXT MOCKUPS", font=f_hdr, fill=(255, 222, 92, 255))

    # --- Quadrant 1 (Top-Left): Individual Glass Components over Live Underwater Ocean ---
    q1x, q1y, q1w, q1h = 24, 76, 1044, 648
    bg1 = make_underwater_backdrop(q1w, q1h)
    sheet.paste(bg1, (q1x, q1y))
    d = ImageDraw.Draw(sheet)
    d.rectangle([q1x, q1y, q1x + q1w, q1y + 34], fill=(4, 22, 38, 195))
    d.text((q1x + 14, q1y + 7), "1. CORE OCEAN-GLASS COMPONENTS (2x SUPERSAMPLED ALPHA OVER LIVE OCEAN)", font=f_lbl, fill=(200, 242, 255, 255))

    # Place buttons, nameplate, mini-pills with realistic tinted states
    def paste_a(im, x, y):
        sheet.alpha_composite(im, (int(x), int(y)))

    # Default & Gold buttons
    paste_a(assets["T_R32_GlassBtn"], q1x + 48, q1y + 74)
    draw_centered_text(d, (q1x + 48, q1y + 74, q1x + 368, q1y + 146), "CUSTOMIZE SHARKS", f_lbl, (240, 252, 255, 255))
    d.text((q1x + 48, q1y + 150), "T_R32_GlassBtn.png (320x72) - Default", font=f_sub, fill=(205, 242, 255, 235))

    paste_a(assets["T_R32_GlassBtnGold"], q1x + 420, q1y + 74)
    draw_centered_text(d, (q1x + 420, q1y + 74, q1x + 740, q1y + 146), "CUSTOMIZE SHARKS", f_lbl, (255, 234, 118, 255))
    d.text((q1x + 420, q1y + 150), "T_R32_GlassBtnGold.png (320x72) - Hover / Active", font=f_sub, fill=(255, 232, 130, 240))

    # NamePlate
    paste_a(assets["T_R32_NamePlate"], q1x + 48, q1y + 206)
    draw_centered_text(d, (q1x + 48, q1y + 212, q1x + 408, q1y + 244), "CARIBIC WRECK", f_lbl, (255, 224, 88, 255))
    draw_centered_text(d, (q1x + 48, q1y + 242, q1x + 408, q1y + 264), "LEVEL 12 / 16", f_sm, (195, 234, 255, 240))
    d.text((q1x + 48, q1y + 276), "T_R32_NamePlate.png (360x64) - Level Select Nameplate", font=f_sub, fill=(205, 242, 255, 235))

    # Mini-pills (untinted + ON + OFF + GOLD + +/-)
    pill = assets["T_R32_GlassPillSmall"]
    states = [
        ("UNTINTED", (1.0, 1.0, 1.0, 1.0), "AUTO", (245, 252, 255, 255)),
        ("ON (SEAFOAM)", (0.52, 1.0, 0.78, 1.0), "ON", (240, 255, 246, 255)),
        ("OFF (CORAL)", (1.0, 0.54, 0.52, 0.92), "OFF", (255, 236, 234, 255)),
        ("ACTIVE GOLD", (1.0, 0.90, 0.46, 1.0), "MEDIUM", (255, 245, 192, 255)),
    ]
    for idx, (cap, tcol, lbl, txtc) in enumerate(states):
        px = q1x + 48 + idx * 168
        py = q1y + 332
        paste_a(tint_rgba(pill, tcol), px, py)
        draw_centered_text(d, (px, py, px + 120, py + 44), lbl, f_sm, txtc)
        d.text((px, py + 50), cap, font=f_sub, fill=(205, 242, 255, 235))
    d.text((q1x + 48, q1y + 404), "T_R32_GlassPillSmall.png (120x44) - Tintable Mini-Pill (- / + / ON / OFF / Difficulty)", font=f_sub, fill=(205, 242, 255, 235))

    # Mode badge preview + Career Difficulty Bar preview
    mode_im = assets["T_R32_GlassBtn"].resize((216, 40), Image.LANCZOS)
    paste_a(mode_im, q1x + 48, q1y + 462)
    draw_centered_text(d, (q1x + 48, q1y + 462, q1x + 264, q1y + 502), "MODE: ORIGINAL", f_sm, (232, 248, 255, 255))
    d.text((q1x + 48, q1y + 508), "Main Menu Mode Badge (reuses T_R32_GlassBtn)", font=f_sub, fill=(205, 242, 255, 235))

    # Career difficulty bar mockup
    bar_bg = assets["T_R32_NamePlate"].resize((472, 46), Image.LANCZOS)
    paste_a(bar_bg, q1x + 48, q1y + 554)
    d.text((q1x + 68, q1y + 568), "DIFFICULTY:", font=f_sm, fill=(200, 238, 255, 245))
    for i, dl in enumerate(["EASY", "MEDIUM", "HARD"]):
        bx = q1x + 188 + i * 106
        by = q1y + 560
        pim = assets["T_R32_GlassBtnGold"].resize((98, 34), Image.LANCZOS) if i == 1 else assets["T_R32_GlassPillSmall"].resize((98, 34), Image.LANCZOS)
        paste_a(pim, bx, by)
        draw_centered_text(d, (bx, by, bx + 98, by + 34), dl, f_sm, (255, 238, 128, 255) if i == 1 else (228, 246, 255, 240))
    d.text((q1x + 48, q1y + 606), "Career Mission Difficulty Selector (NamePlate + GlassPillSmall / GlassBtnGold)", font=f_sub, fill=(205, 242, 255, 235))

    # --- Quadrant 2 (Top-Right): Loading Screen Components Isolated over Deep Sea ---
    q2x, q2y, q2w, q2h = 1092, 76, 1044, 648
    bg2 = vgrad_rgba(q2w, q2h, [(0.0, (2, 24, 58, 255)), (1.0, (1, 10, 24, 255))])
    sheet.paste(bg2, (q2x, q2y))
    d = ImageDraw.Draw(sheet)
    d.rectangle([q2x, q2y, q2x + q2w, q2y + 34], fill=(4, 18, 34, 210))
    d.text((q2x + 14, q2y + 7), "2. LOADING SCREEN DEEP-SEA GLASS ASSETS (ISOLATED OVER DARK OCEAN)", font=f_lbl, fill=(200, 242, 255, 255))

    paste_a(assets["T_R32_LoadTipGlass"], q2x + 64, q2y + 92)
    d.text((q2x + 92, q2y + 108), "DIVER TIP", font=f_sm, fill=(255, 224, 92, 250))
    d.text((q2x + 92, q2y + 146), "FLARES WILL HELP YOU SEE IN DARK DEPTHS,", font=f_lbl, fill=(232, 246, 255, 245))
    d.text((q2x + 92, q2y + 174), "BUT MAY ATTRACT UNWANTED ATTENTION.", font=f_lbl, fill=(232, 246, 255, 245))
    d.text((q2x + 64, q2y + 252), "T_R32_LoadTipGlass.png (560x148) - Translucent Deep-Ocean Tip Card (Top-Left)", font=f_sub, fill=(180, 228, 250, 235))

    paste_a(assets["T_R32_LoadPromptGlow"], q2x + 64, q2y + 356)
    draw_centered_text(d, (q2x + 64, q2y + 356, q2x + 584, q2y + 410), "PRESS ANY KEY OR CLICK TO DIVE", f_lbl, (255, 234, 128, 248))
    d.text((q2x + 64, q2y + 422), "T_R32_LoadPromptGlow.png (520x54) - Soft Feathered Horizon Ribbon (Bottom-Center)", font=f_sub, fill=(180, 228, 250, 235))

    paste_a(assets["T_R32_LoadPromptGlow"], q2x + 64, q2y + 488)
    draw_centered_text(d, (q2x + 64, q2y + 488, q2x + 584, q2y + 542), "PRESS ANY BUTTON TO DIVE", f_lbl, (255, 234, 128, 248))
    d.text((q2x + 64, q2y + 554), "Xbox Gamepad Prompt Variant (zero harsh rectangular borders!)", font=f_sub, fill=(180, 228, 250, 235))

    # --- Quadrant 3 (Bottom-Left): Live Mockup of CUSTOMIZE SHARKS Modal ---
    q3x, q3y, q3w, q3h = 24, 744, 1044, 672
    bg3 = make_underwater_backdrop(q3w, q3h)
    # Dim veil like in-game modal (alpha 0.45 so live ocean still shimmers through)
    bg3 = Image.alpha_composite(bg3, solid_rgba(q3w, q3h, (2, 16, 30, 118)))
    sheet.paste(bg3, (q3x, q3y))
    d = ImageDraw.Draw(sheet)
    d.rectangle([q3x, q3y, q3x + q3w, q3y + 34], fill=(4, 22, 38, 195))
    d.text((q3x + 14, q3y + 7), "3. MOCKUP: CUSTOMIZE SHARKS MODAL (T_R32_GlassPanel 900x560 + GLASS PILLS & BUTTONS)", font=f_lbl, fill=(200, 242, 255, 255))

    px, py = q3x + 72, q3y + 68
    paste_a(assets["T_R32_GlassPanel"], px, py)
    draw_centered_text(d, (px, py + 16, px + 900, py + 66), "CUSTOMIZE SHARKS", load_font(25, bold=True), (255, 224, 86, 255))

    # Side-by-side MIN SHARKS & MAX SHARKS inside upper glass well
    f_row = load_font(16, bold=True)
    btn_sm = assets["T_R32_GlassPillSmall"].resize((40, 28), Image.LANCZOS)
    d.text((px + 72, py + 94), "MIN SHARKS", font=f_row, fill=(210, 242, 255, 255))
    paste_a(btn_sm, px + 240, py + 89); draw_centered_text(d, (px + 240, py + 89, px + 280, py + 117), "-", f_row, (255, 255, 255, 255))
    draw_centered_text(d, (px + 286, py + 89, px + 346, py + 117), "1", load_font(20, bold=True), (255, 228, 96, 255))
    paste_a(btn_sm, px + 352, py + 89); draw_centered_text(d, (px + 352, py + 89, px + 392, py + 117), "+", f_row, (255, 255, 255, 255))

    d.text((px + 492, py + 94), "MAX SHARKS", font=f_row, fill=(210, 242, 255, 255))
    paste_a(btn_sm, px + 668, py + 89); draw_centered_text(d, (px + 668, py + 89, px + 708, py + 117), "-", f_row, (255, 255, 255, 255))
    draw_centered_text(d, (px + 714, py + 89, px + 774, py + 117), "3", load_font(20, bold=True), (255, 228, 96, 255))
    paste_a(btn_sm, px + 780, py + 89); draw_centered_text(d, (px + 780, py + 89, px + 820, py + 117), "+", f_row, (255, 255, 255, 255))

    # Column headers
    d.text((px + 72, py + 136), "SPECIES", font=f_sm, fill=(168, 226, 250, 235))
    draw_centered_text(d, (px + 420, py + 134, px + 530, py + 154), "STATUS", f_sm, (168, 226, 250, 235))
    draw_centered_text(d, (px + 610, py + 134, px + 820, py + 154), "QUANTITY", f_sm, (168, 226, 250, 235))

    species = [
        ("BLUE SHARK", True, "AUTO"),
        ("BULL SHARK", True, "AUTO"),
        ("HAMMERHEAD", True, "1"),
        ("LEMON SHARK", True, "AUTO"),
        ("MAKO SHARK", True, "AUTO"),
        ("MEGALODON", False, "AUTO"),
        ("TIGER SHARK", True, "AUTO"),
        ("GREAT WHITE", True, "1"),
        ("WHITETIP", True, "AUTO"),
    ]
    pill_on = tint_rgba(assets["T_R32_GlassPillSmall"].resize((96, 26), Image.LANCZOS), (0.52, 1.0, 0.78, 1.0))
    pill_off = tint_rgba(assets["T_R32_GlassPillSmall"].resize((96, 26), Image.LANCZOS), (1.0, 0.54, 0.52, 0.92))
    btn_st = assets["T_R32_GlassPillSmall"].resize((38, 26), Image.LANCZOS)
    for i, (sp, is_on, qty) in enumerate(species):
        ry = py + 162 + int(round(i * 33.75))
        d.text((px + 72, ry + 4), sp, font=f_row, fill=(242, 250, 255, 255) if is_on else (142, 182, 206, 200))
        paste_a(pill_on if is_on else pill_off, px + 427, ry)
        draw_centered_text(d, (px + 427, ry, px + 523, ry + 26), "ON" if is_on else "OFF", f_sm, (255, 255, 255, 255))
        paste_a(btn_st, px + 616, ry); draw_centered_text(d, (px + 616, ry, px + 654, ry + 26), "-", f_row, (255, 255, 255, 255))
        draw_centered_text(d, (px + 658, ry, px + 774, ry + 26), qty, f_row, (255, 226, 94, 255) if qty != "AUTO" else (216, 240, 255, 235))
        paste_a(btn_st, px + 778, ry); draw_centered_text(d, (px + 778, ry, px + 816, ry + 26), "+", f_row, (255, 255, 255, 255))

    draw_centered_text(d, (px + 60, py + 468, px + 840, py + 486), "PINNED: 2 / MAX 3   -   AUTO FILLS REMAINING FROM ENABLED SHARKS", f_sm, (186, 230, 252, 235))

    fbtn_rst = assets["T_R32_GlassBtn"].resize((230, 48), Image.LANCZOS)
    fbtn_done = assets["T_R32_GlassBtnGold"].resize((230, 48), Image.LANCZOS)
    paste_a(fbtn_rst, px + 140, py + 494); draw_centered_text(d, (px + 140, py + 494, px + 370, py + 542), "RESET DEFAULT", f_row, (238, 250, 255, 255))
    paste_a(fbtn_done, px + 530, py + 494); draw_centered_text(d, (px + 530, py + 494, px + 760, py + 542), "DONE", f_row, (255, 238, 128, 255))

    # --- Quadrant 4 (Bottom-Right): Live Mockup of Loading Screen over Real T_Load_CaribicWreck.png ---
    q4x, q4y, q4w, q4h = 1092, 744, 1044, 672
    sheet.paste(solid_rgba(q4w, q4h, (2, 10, 22, 255)), (q4x, q4y))
    d = ImageDraw.Draw(sheet)
    d.rectangle([q4x, q4y, q4x + q4w, q4y + 34], fill=(4, 18, 34, 210))
    d.text((q4x + 14, q4y + 7), "4. MOCKUP: LOADING SCREEN (TOP-LEFT GLASS TIP + BOTTOM-CENTER FEATHERED PROMPT)", font=f_lbl, fill=(200, 242, 255, 255))

    if os.path.exists(LOAD_REF):
        lref = Image.open(LOAD_REF).convert("RGBA")
        # Fit 16:9 inside 1020x574 preview area
        lw, lh = 1020, 574
        lref_s = lref.resize((lw, lh), Image.LANCZOS)
        lx, ly = q4x + 12, q4y + 52
        # Map 1024x768 HUD virtual coords onto 16:9 preview (SX = SY = lh / 768, OX = (lw - 1024*SX)/2)
        sc = lh / 768.0
        ox = (lw - 1024.0 * sc) / 2.0

        # Composite Top-Left Tip Glass (HUD: x=18..458, y=18..134 -> 440x116)
        tip_w, tip_h = int(round(440 * sc)), int(round(116 * sc))
        tip_x, tip_y = int(round(ox + 18 * sc)), int(round(18 * sc))
        lref_s.alpha_composite(assets["T_R32_LoadTipGlass"].resize((tip_w, tip_h), Image.LANCZOS), (tip_x, tip_y))

        # Composite Bottom-Center Feathered Horizon Prompt (HUD: x=252..772, y=724..762 -> 520x38)
        pr_w, pr_h = int(round(520 * sc)), int(round(38 * sc))
        pr_x, pr_y = int(round(ox + 252 * sc)), int(round(724 * sc))
        lref_s.alpha_composite(assets["T_R32_LoadPromptGlow"].resize((pr_w, pr_h), Image.LANCZOS), (pr_x, pr_y))

        ld = ImageDraw.Draw(lref_s)
        ld.text((tip_x + int(22 * sc), tip_y + int(12 * sc)), "DIVER TIP", font=load_font(12, bold=True), fill=(255, 224, 92, 245))
        ld.text((tip_x + int(22 * sc), tip_y + int(44 * sc)), "FLARES WILL HELP YOU SEE IN DARK DEPTHS,", font=load_font(12, bold=True), fill=(235, 247, 255, 245))
        ld.text((tip_x + int(22 * sc), tip_y + int(68 * sc)), "BUT MAY ATTRACT UNWANTED ATTENTION.", font=load_font(12, bold=True), fill=(235, 247, 255, 245))
        draw_centered_text(ld, (pr_x, pr_y, pr_x + pr_w, pr_y + pr_h), "PRESS ANY KEY OR CLICK TO DIVE", load_font(14, bold=True), (255, 234, 128, 248))

        sheet.paste(lref_s, (lx, ly))
        d = ImageDraw.Draw(sheet)
        d.text((q4x + 14, q4y + 636), "ZERO overlap with CARIBIC WRECK / baked TIP / LOADING (ends y=721) - prompt sits cleanly at y=724..762!", font=f_sub, fill=(165, 232, 252, 235))

    out_sheet = os.path.join(BRAIN_DIR, "r32_ui_kit_sheet.png")
    sheet.convert("RGB").save(out_sheet, "PNG")
    print("Saved contact sheet:", out_sheet)


def main():
    builders = {
        "T_R32_GlassPanel": make_glass_panel,
        "T_R32_GlassBtn": lambda: make_glass_btn(gold=False),
        "T_R32_GlassBtnGold": lambda: make_glass_btn(gold=True),
        "T_R32_GlassPillSmall": make_glass_pill_small,
        "T_R32_NamePlate": make_nameplate,
        "T_R32_LoadTipGlass": make_load_tip_glass,
        "T_R32_LoadPromptGlow": make_load_prompt_glow,
    }
    assets = {}
    for name, fn in builders.items():
        im = fn()
        out_path = os.path.join(OUT_DIR, f"{name}.png")
        im.save(out_path, "PNG")
        assets[name] = im
        # Verify RGBA & transparency stats
        a_min, a_max = im.getchannel("A").getextrema()
        print(f"Generated {name}.png: {im.size[0]}x{im.size[1]} mode={im.mode} alpha=[{a_min}..{a_max}] -> {out_path}")
    build_contact_sheet(assets)


if __name__ == "__main__":
    main()
