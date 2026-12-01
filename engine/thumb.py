"""thumb.py: the thumbnail, 1280x720. It is made from a still and not from the video: a still is sharp, she is posed
and her mouth is closed. The title is set as a neon tube with the room dimmed behind it, down whichever side of
the picture has less in it. Whoever directs still looks at it: YouTube age-restricts a thumbnail whose point is a body and not a face."""
import io, subprocess
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont, ImageStat
from . import lib, stills

W, H = 1280, 720


def font(want, size):
    try: return ImageFont.truetype(subprocess.run(["fc-match", "-f", "%{file}", want], capture_output=True, text=True, check=True, **lib.QUIET).stdout, size)
    except Exception: pass
    for name in ("arialbd.ttf", "Arial Bold.ttf", "DejaVuSans-Bold.ttf"):      # no fontconfig (Windows, macOS): a bold face by its file name
        try: return ImageFont.truetype(name, size)
        except OSError: pass
    return ImageFont.load_default(size)


def neon(img, lines, box, core=(255, 240, 248), glow=(255, 30, 140), right=False):
    """`lines` of text set as large as fits in box (x, y, w, h), as a glowing tube with the room dimmed behind it."""
    x0, y0, bw, bh = box; size = 240
    while size > 20:
        f = font("Lato:weight=900", size); wide = [f.getlength(l) for l in lines]; tall = size * 1.05 * len(lines)
        if max(wide) <= bw and tall <= bh: break
        size -= 6
    ink = Image.new("L", img.size, 0); d = ImageDraw.Draw(ink); y = y0 + (bh - tall) / 2
    for l, w in zip(lines, wide): d.text((x0 + bw - w if right else x0, y), l, font=f, fill=255); y += size * 1.05
    shade = ink.filter(ImageFilter.GaussianBlur(34)).point(lambda v: min(255, v * 3))
    img = Image.composite(Image.eval(img, lambda v: v * 0.45), img, shade)
    for r, k in ((26, 2.2), (11, 1.6), (4, 1.2)):
        halo = ink.filter(ImageFilter.GaussianBlur(r)).point(lambda v, k=k: min(255, v * k))
        img = ImageChops.screen(img, Image.composite(Image.new("RGB", img.size, glow), Image.new("RGB", img.size), halo))
    img.paste(Image.new("RGB", img.size, core), mask=ink)
    return img


def calm(img, box):
    """How little is going on in a part of the picture (lower = emptier): the mean step between neighbouring pixels."""
    x, y, w, h = box; g = img.crop((x, y, x + w, y + h)).convert("L").filter(ImageFilter.FIND_EDGES)
    return ImageStat.Stat(g).mean[0]


def wrap(text, most=8):
    """A title as short lines, so it can be set large."""
    out = []
    for w in text.split():
        if out and len(out[-1]) + 1 + len(w) <= most: out[-1] += " " + w
        else: out.append(w)
    return out


def make(sp, picks, log=print):
    name = sp["thumbnail"]["still"] or next((s["name"] for s in sp["shots"] if s["who"] and s["kind"] in ("close", "medium") and not s["still"]), None) \
        or next(s["name"] for s in sp["shots"] if not s["still"])
    img = Image.open(stills.path(sp, name, picks)).convert("RGB"); f = max(W / img.width, H / img.height)
    img = img.resize((round(img.width * f), round(img.height * f)), Image.LANCZOS); x, y = (img.width - W) // 2, (img.height - H) // 2
    img = img.crop((x, y, x + W, y + H)); left, right = (44, 50, 430, 620), (W - 474, 50, 430, 620)     # the title goes on the emptier side of her
    side = right if calm(img, right) < calm(img, left) else left
    img = neon(img, wrap(sp["thumbnail"]["text"]) or ["?"], side, right=side is right)
    out = sp["dir"] / "thumbnail.jpg"; buf = io.BytesIO(); img.save(buf, "JPEG", quality=92); lib.write(out, buf.getvalue()); log(f"thumbnail: from still {name}")
    return out
