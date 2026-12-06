"""Cutout art: SVG/PNG layers -> paper sprites with fibre grain and baked drop shadows."""
import glob
import io
import json
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import resvg_py
from PIL import Image, ImageChops, ImageFilter, ImageFont, ImageOps

from .schema import ASSETS

LIGHT = (0.5, 1.0)       # shadow offset per unit of lift: the key light sits top-left
CUT, CUT_CELL = 3.2, 34  # hand-cut wobble: edges waver by up to CUT px, with a new scissor angle every CUT_CELL px
                         # NOTE: px values tuned for 1080p-class frames; scale them with the canvas if you add 4K
SHADOW_RGB = (22, 13, 32)
# Bold display fonts for captions and for <text> inside SVG art; the first one that exists wins.
# Drop a .ttf/.otf into assets/fonts to override.
FONT_FILES = [f for f in (*sorted(glob.glob(str(ASSETS / "fonts" / "*.[to]tf"))), "C:/Windows/Fonts/impact.ttf",
                          "C:/Windows/Fonts/ariblk.ttf", "/System/Library/Fonts/Supplemental/Impact.ttf",
                          "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf") if Path(f).exists()]
ET.register_namespace("", "http://www.w3.org/2000/svg")
ET.register_namespace("xlink", "http://www.w3.org/1999/xlink")


@dataclass
class Sprite:
    img: Image.Image     # RGBA
    ox: int = 0          # top-left of img inside the canvas it was cut from
    oy: int = 0


def grain(w, h, seed=0, mean=243.0, fine=6.0, coarse=5.0):
    """Paper fibre texture ('L'): per-pixel grain plus soft mottling."""
    rng = np.random.default_rng(seed)
    blotch = Image.fromarray(rng.normal(0, coarse, (h // 8 + 2, w // 8 + 2)).astype("float32")).resize((w, h), Image.BICUBIC)
    tex = np.clip(mean + rng.normal(0, fine, (h, w)) + np.asarray(blotch), 0, 255).astype("uint8")
    return Image.fromarray(tex, "L").filter(ImageFilter.GaussianBlur(0.6))


def wobble(img, seed):
    """Hand-cut look: warp the picture on a coarse jittered mesh, so every straight edge becomes a run of slightly
    off-angle scissor cuts. The canvas border stays put. Same seed + size => same warp, so layers stay registered."""
    w, h = img.size
    nx, ny = max(2, round(w / CUT_CELL)), max(2, round(h / CUT_CELL))
    off = np.random.default_rng(seed).uniform(-CUT, CUT, (ny + 1, nx + 1, 2))
    off[[0, -1], :, :] = off[:, [0, -1], :] = 0
    xs, ys = np.linspace(0, w, nx + 1), np.linspace(0, h, ny + 1)
    mesh = []
    for j in range(ny):
        for i in range(nx):
            quad = [c for jj, ii in ((j, i), (j + 1, i), (j + 1, i + 1), (j, i + 1))       # NW, SW, SE, NE
                    for c in (xs[ii] + off[jj, ii, 0], ys[jj] + off[jj, ii, 1])]
            mesh.append(((int(xs[i]), int(ys[j]), int(xs[i + 1]), int(ys[j + 1])), quad))
    return img.transform(img.size, Image.MESH, mesh, Image.BICUBIC)


def over(dst, src, x, y):
    """Alpha-composite RGBA `src` onto RGBA `dst` at (x, y), clipped to dst."""
    x0, y0, x1, y1 = max(x, 0), max(y, 0), min(x + src.width, dst.width), min(y + src.height, dst.height)
    if x1 > x0 and y1 > y0:
        dst.alpha_composite(src, (x0, y0), (x0 - x, y0 - y, x1 - x, y1 - y))


def paper(img, lift, seed=0):
    """Flat RGBA cutout -> (same cutout with paper grain and a baked two-part drop shadow, padding added per side).

    `lift` is how far the piece floats above what is behind it, in px: it sets shadow offset and softness.
    """
    r, g, b, a = img.split()
    tex = grain(*img.size, seed)
    rgb = ImageChops.multiply(Image.merge("RGB", (r, g, b)), Image.merge("RGB", (tex, tex, tex)))
    img = Image.merge("RGBA", (*rgb.split(), a))
    if a.getextrema()[0] == 255:      # fully opaque (a backdrop): nothing behind it to shade
        return img, 0
    pad = int(lift * 2.6) + 6
    out = Image.new("RGBA", (img.width + 2 * pad, img.height + 2 * pad), (0, 0, 0, 0))
    sil = Image.new("L", out.size, 0)
    sil.paste(a, (pad, pad))
    for dx, dy, blur, opacity in ((lift * LIGHT[0], lift * LIGHT[1], lift * 0.6, 0.46),   # cast shadow
                                  (0, 1, max(1.5, lift * 0.14), 0.32)):                    # contact shadow
        s = ImageChops.offset(sil, round(dx), round(dy)).filter(ImageFilter.GaussianBlur(blur))
        layer = Image.new("RGBA", out.size, SHADOW_RGB + (0,))
        layer.putalpha(s.point(lambda v: int(v * opacity)))
        out.alpha_composite(layer)
    out.alpha_composite(img, (pad, pad))
    return out, pad


def cutout(full, lift, seed=0):
    """Full-canvas RGBA layer -> cropped paper Sprite that still knows where it sits on that canvas."""
    box = full.getchannel("A").getbbox()
    if not box:
        return None
    img, pad = paper(full.crop(box), lift, seed)
    return Sprite(img, box[0] - pad, box[1] - pad)


def rasterize(svg_text, width):
    """SVG text -> RGBA. Letting resvg discover system fonts costs ~10 s per call on Windows, so SVG <text> only
    sees FONT_FILES (other families fall back to the first of them). Convert fancy lettering to paths in your art."""
    fonts = {}
    if "<text" in svg_text and FONT_FILES:
        fonts = dict(font_files=FONT_FILES, font_family=ImageFont.truetype(FONT_FILES[0], 12).getname()[0])
    png = resvg_py.svg_to_bytes(svg_string=svg_text, width=int(width), skip_system_fonts=True, **fonts)
    return Image.open(io.BytesIO(png)).convert("RGBA")


def svg_layers(path):
    """Split an SVG into one standalone SVG per top-level <g id="...">, sharing <defs>/<style>.
    -> ({layer id: svg text}, (viewBox w, h)). An SVG without id'd groups is a single layer ''."""
    root = ET.parse(path).getroot()
    vb = [float(v) for v in root.get("viewBox", "").replace(",", " ").split()]
    if len(vb) != 4:
        raise ValueError(f"{path}: the <svg> needs a viewBox")
    shared = [e for e in root if e.tag.rsplit("}", 1)[-1] in ("defs", "style")]
    groups = [e for e in root if e.tag.rsplit("}", 1)[-1] == "g" and e.get("id")]
    if not groups:
        return {"": Path(path).read_text("utf-8")}, (vb[2], vb[3])
    out = {}
    for grp in groups:
        solo = ET.Element(root.tag, root.attrib)
        solo.extend(shared)
        solo.append(grp)
        out[grp.get("id")] = ET.tostring(solo, encoding="unicode")
    return out, (vb[2], vb[3])


def load_art(base, height=None, width=None):
    """Layered art -> ({layer: full-canvas RGBA}, scale). `base` is a path without extension, resolved as
    base.svg (top-level <g id> = layer), base.png (one layer) or a folder base/ of same-size PNG layers.
    Every layer gets the same hand-cut wobble."""
    base = Path(base)
    svg, seed = base.with_suffix(".svg"), sum(map(ord, base.parent.name + base.name))
    if svg.exists():
        parts, (vw, vh) = svg_layers(svg)
        s = height / vh if height else width / vw
        return {k: wobble(rasterize(v, round(vw * s)), seed) for k, v in parts.items()}, s
    png = base.with_suffix(".png")
    files = [png] if png.exists() else sorted(base.glob("*.png")) if base.is_dir() else []
    if not files:
        raise FileNotFoundError(f"no art found at {base}.svg, {base}.png or {base}/*.png")
    imgs = {(f.stem if len(files) > 1 or base.is_dir() else ""): Image.open(f).convert("RGBA") for f in files}
    vw, vh = next(iter(imgs.values())).size
    s = height / vh if height else width / vw
    return {k: wobble(im.resize((round(vw * s), round(vh * s)), Image.LANCZOS), seed) for k, im in imgs.items()}, s


class Character:
    """A layered host: body + head, with swappable eyes_*/brows_*/mouth_* overlays riding on the head."""
    LIFT = {"body": 0.017, "head": 0.024}       # fraction of host height; face overlays use 0.006

    def __init__(self, name, height, flip=False):
        d = ASSETS / "characters" / name
        self.meta = json.loads((d / "character.json").read_text("utf-8"))
        full, s = load_art(d / "character", height=height)
        w = next(iter(full.values())).width
        mx = (lambda x: w - x) if flip else (lambda x: x)
        self.pivot = (mx(self.meta["pivot"][0] * s), self.meta["pivot"][1] * s)   # hips: the body turns here
        self.neck = (mx(self.meta["neck"][0] * s), self.meta["neck"][1] * s)      # the head turns here
        self.height, self.layers, self._heads = height, {}, {}
        for i, (k, img) in enumerate(full.items()):
            sp = cutout(ImageOps.mirror(img) if flip else img, height * self.LIFT.get(k, 0.006), seed=i + 1)
            if sp:
                self.layers[k] = sp
        for need in ("body", "head"):
            if need not in self.layers:
                raise ValueError(f"character {name!r} has no '{need}' layer (have: {sorted(self.layers)})")

    def pick(self, *names):
        return next((self.layers[n] for n in names if n in self.layers), None)

    def head(self, emotion, mouth, blink=False):
        """Head with eyes and mouth for one facial state -> (RGBA, neck pivot inside it). Cached per state.
        Brows are drawn separately by the renderer so they can bounce with the voice."""
        key = (emotion, mouth, blink)
        if key not in self._heads:
            base, m = self.layers["head"], int(self.height * 0.03)
            img = Image.new("RGBA", (base.img.width + 2 * m, base.img.height + 2 * m), (0, 0, 0, 0))
            ox, oy = base.ox - m, base.oy - m
            for sp in (base, self.pick(*(["eyes_blink"] if blink else []), f"eyes_{emotion}", "eyes"),
                       self.pick(f"mouth_{mouth}", f"mouth_{emotion}", "mouth_closed")):
                if sp:
                    over(img, sp.img, sp.ox - ox, sp.oy - oy)
            self._heads[key] = (img, (self.neck[0] - ox, self.neck[1] - oy))
        return self._heads[key]


def load_prop(name, height):
    """Prop -> (RGBA sprite, its centre pivot)."""
    full, _ = load_art(ASSETS / "props" / name, height=height)
    layers = list(full.values())
    flat = layers[0]
    for extra in layers[1:]:
        flat = Image.alpha_composite(flat, extra)
    sp = cutout(flat, height * 0.035, seed=sum(map(ord, name)))
    return sp.img, (sp.img.width / 2, sp.img.height / 2)


def load_set(name, fmt, size):
    """Set -> (bg RGB canvas, fg Sprite or None). Layers named front* go in front of the hosts."""
    full, _ = load_art(ASSETS / "sets" / name / fmt.replace(":", "x"), width=size[0])
    bg = Image.new("RGB", size, "#20303a")
    fg = Image.new("RGBA", size, (0, 0, 0, 0))
    for i, (k, img) in enumerate(full.items()):
        front = k.startswith("front")
        sp = cutout(ImageOps.fit(img, size), size[1] * (0.012 if front else 0.007), seed=100 + i)
        if sp and front:
            over(fg, sp.img, sp.ox, sp.oy)
        elif sp:
            bg.paste(sp.img, (sp.ox, sp.oy), sp.img)
    box = fg.getchannel("A").getbbox()
    return bg, (Sprite(fg.crop(box), box[0], box[1]) if box else None)


def selftest(out_dir=None):
    """Loads every placeholder asset and writes a cast sheet PNG for eyeballing the cutout look."""
    from .schema import EMOTIONS, LAYOUT, ROOT
    out_dir = Path(out_dir or ROOT / "output" / "_test")
    out_dir.mkdir(parents=True, exist_ok=True)
    h = 420
    sheet = Image.new("RGB", (4 * 300 + 3 * 260, 2 * 460 + 40), "#3b6a7d")
    for row, name in enumerate(("brenda", "chad")):
        c = Character(name, h, flip=row == 1)
        need = {"body", "head", "eyes_blink", "mouth_mid", "mouth_open"} | {f"{p}_{e}" for p in ("eyes", "brows", "mouth") for e in EMOTIONS}
        assert need <= set(c.layers), f"{name} is missing layers {need - set(c.layers)}"
        body = c.layers["body"]
        assert body.img.mode == "RGBA" and body.img.getchannel("A").getextrema() == (0, 255)
        for col, emo in enumerate(EMOTIONS):
            x, y = 20 + col * 300, 20 + row * 460
            sheet.paste(body.img, (x + body.ox, y + body.oy), body.img)
            head, (px, py) = c.head(emo, ("open", "mid", emo, emo)[col])
            sheet.paste(head, (round(x + c.neck[0] - px), round(y + c.neck[1] - py)), head)
            brows = c.layers[f"brows_{emo}"]
            sheet.paste(brows.img, (x + brows.ox, y + brows.oy - 6 * (col % 2)), brows.img)
        assert c.head("smug", "mid") is c.head("smug", "mid"), "head cache miss"
        # shadow really is baked: pixels outside the art but inside the pad are dark and semi-transparent
        a = np.asarray(c.layers["head"].img.getchannel("A"))
        assert ((a > 20) & (a < 200)).mean() > 0.02, "no soft shadow around the head cutout"
    for i, prop in enumerate(("laptop_cloud", "error_404", "trophy")):
        img, _ = load_prop(prop, 230)
        assert img.getchannel("A").getbbox(), f"prop {prop} rendered empty"
        sheet.paste(img, (1230 + (i % 2) * 280 + (130 if i == 2 else 0), 30 + (i // 2) * 290), img)
    # PNG path: a PNG prop must load exactly like its SVG twin
    tmp = ASSETS / "props" / "_selftest_png.png"
    rasterize((ASSETS / "props" / "trophy.svg").read_text("utf-8"), 400).save(tmp)
    try:
        png_img, _ = load_prop("_selftest_png", 230)
        assert abs(png_img.height - load_prop("trophy", 230)[0].height) <= 2, "PNG prop scaled differently from SVG"
    finally:
        tmp.unlink()
    # ...and a whole host built from PNG layers (<name>/character/*.png) must match its SVG twin
    import shutil
    twin = ASSETS / "characters" / "_selftest_png"
    (twin / "character").mkdir(parents=True, exist_ok=True)
    try:
        parts, (vw, _) = svg_layers(ASSETS / "characters" / "brenda" / "character.svg")
        for k, svg_text in parts.items():
            rasterize(svg_text, vw).save(twin / "character" / f"{k}.png")
        shutil.copy(ASSETS / "characters" / "brenda" / "character.json", twin / "character.json")
        png_host, svg_host = Character("_selftest_png", h), Character("brenda", h)
        assert set(png_host.layers) == set(svg_host.layers) and png_host.neck == svg_host.neck, "PNG host differs from its SVG twin"
        assert abs(png_host.layers["head"].img.width - svg_host.layers["head"].img.width) <= 12, "PNG host scaled differently"
    finally:
        shutil.rmtree(twin, ignore_errors=True)
    for fmt, L in LAYOUT.items():
        bg, fg = load_set("newsroom", fmt, L["size"])
        assert bg.size == L["size"] and fg and fg.img.width >= L["size"][0], f"set {fmt} did not fill the canvas"
        thumb = bg.copy()
        thumb.paste(fg.img, (fg.ox, fg.oy), fg.img)
        thumb.thumbnail((440, 440))
        sheet.paste(thumb, (1250 + (0 if fmt == "9:16" else 260), 500 + (0 if fmt == "9:16" else 90)))
    sheet.save(out_dir / "cast_sheet.png")
    return f"assets: 2 hosts x 21 layers, 3 props, PNG prop + PNG-layer host match their SVG twins, 2 set formats OK -> {out_dir / 'cast_sheet.png'}"


if __name__ == "__main__":
    print(selftest())
