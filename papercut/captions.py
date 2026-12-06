"""Kinetic word-by-word captions, drawn as bold hand-cut paper labels."""
import bisect
from functools import lru_cache

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from .assets import FONT_FILES, paper
from .schema import LAYOUT
from .timeline import pop

INK, PLAIN = "#1c1a22", "#fbf3dc"
LINGER = 0.6           # seconds a finished page stays up if nothing replaces it
SS = 2                 # labels are drawn at 2x and scaled down: PIL polygons have no anti-aliasing


@lru_cache(maxsize=None)
def font(size):
    for f in FONT_FILES:
        try:
            return ImageFont.truetype(f, size)
        except OSError:
            continue
    return ImageFont.load_default(size)


def clean(word):
    """Caption spelling: caps, keep ? ! and apostrophes, drop the rest of the punctuation."""
    return word.strip('.,;:"()[]\u201c\u201d').upper() or word.upper()


def label_width(text, size):
    return font(size).getlength(text) + size * 0.56


def label(text, size, fill, seed):
    """One word on its own slightly crooked paper strip (RGBA, grain and shadow baked in)."""
    rng = np.random.default_rng(seed)
    w, h, j, m = int(label_width(text, size) * SS), int(size * 1.3 * SS), size * 0.07 * SS, 4 * SS
    img = Image.new("RGBA", (w + 2 * m, h + 2 * m), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.polygon([(m + rng.uniform(0, j), m + rng.uniform(0, j)), (m + w - rng.uniform(0, j), m + rng.uniform(0, j)),
               (m + w - rng.uniform(0, j), m + h - rng.uniform(0, j)), (m + rng.uniform(0, j), m + h - rng.uniform(0, j))], fill=fill)
    d.text((img.width / 2, img.height / 2), text, font=font(size * SS), fill=INK, anchor="mm")
    img = img.rotate(rng.uniform(-3, 3), Image.BICUBIC, expand=True)
    return paper(img.resize((img.width // SS, img.height // SS), Image.LANCZOS), lift=size * 0.09, seed=seed)[0]


def paginate(words, max_w, size, gap):
    """Group words into pages of at most 2 lines. A page ends at a sentence end, a pause or a new line of dialogue.
    -> [[line, ...], ...] where line = {"w": pixel width, "ids": [word index, ...]}"""
    pages = []
    for i, w in enumerate(words):
        width, prev = label_width(clean(w["text"]), size), words[i - 1] if i else None
        fresh = prev is None or w["beat"] != prev["beat"] or prev["text"][-1] in ".!?" or w["start"] - prev["end"] > 0.45
        if not fresh and pages[-1][-1]["w"] + gap + width > max_w:
            if len(pages[-1]) == 2:
                fresh = True
            else:
                pages[-1].append({"w": -gap, "ids": []})
        if fresh:
            pages.append([{"w": -gap, "ids": []}])
        pages[-1][-1]["ids"].append(i)
        pages[-1][-1]["w"] += gap + width
    return pages


class Captions:
    def __init__(self, tl, accents):
        L = LAYOUT[tl["fmt"]]
        W, H = L["size"]
        self.words, self.size, self.accents = tl["words"], int(L["cap_size"] * H), accents
        gap, line_h = self.size * 0.14, self.size * 1.5
        self.slot, self.pages = {}, []                  # word index -> label centre; [start, end, word ids]
        for page in paginate(self.words, L["cap_w"] * W, self.size, gap):
            ids = [i for line in page for i in line["ids"]]
            y = L["cap_y"] * H - line_h * (len(page) - 1) / 2
            for line in page:
                x = W / 2 - line["w"] / 2
                for i in line["ids"]:
                    width = label_width(clean(self.words[i]["text"]), self.size)
                    self.slot[i] = (x + width / 2, y)
                    x += width + gap
                y += line_h
            self.pages.append([self.words[ids[0]]["start"], self.words[ids[-1]]["end"] + LINGER, ids])
        for a, b in zip(self.pages, self.pages[1:]):
            a[1] = min(a[1], b[0])
        self.starts = [p[0] for p in self.pages]
        self._sprites = {}

    def sprite(self, i, active):
        if (i, active) not in self._sprites:
            w = self.words[i]
            self._sprites[i, active] = label(clean(w["text"]), self.size, self.accents[w["speaker"]] if active else PLAIN, seed=i)
        return self._sprites[i, active]

    def visible(self, t):
        """Word indices on screen at time t; the last one is the word being spoken."""
        k = bisect.bisect_right(self.starts, t) - 1
        if k < 0 or t >= self.pages[k][1]:
            return []
        return [i for i in self.pages[k][2] if self.words[i]["start"] <= t]

    def draw(self, frame, t):
        ids = self.visible(t)
        for i in ids:
            img, age = self.sprite(i, i == ids[-1]), t - self.words[i]["start"]
            s = (0.5 + 0.5 * pop(age) if age < 0.45 else 1.0) * (1.06 if i == ids[-1] else 1.0)   # pop in; spoken word is bigger
            if abs(s - 1) > 0.004:
                img = img.resize((max(1, round(img.width * s)), max(1, round(img.height * s))), Image.BICUBIC)
            x, y = self.slot[i]
            frame.paste(img, (round(x - img.width / 2), round(y - img.height / 2)), img)


def selftest():
    words = [dict(text=t, start=s, end=s + 0.3, speaker="a", beat=b) for t, s, b in (
        ("Breaking", 0.0, 0), ("news.", 0.4, 0), ("Tech", 0.8, 0), ("giant", 1.2, 0), ("Blorp", 1.6, 0), ("admits", 2.0, 0),
        ("everything", 2.4, 0), ("immediately", 2.8, 0), ("today", 3.2, 0), ("Kevin?", 5.0, 1))]
    for fmt, L in LAYOUT.items():
        W, H = L["size"]
        caps = Captions(dict(fmt=fmt, words=words), {"a": "#ff9f43"})
        ids = [p[2] for p in caps.pages]
        assert ids[0] == [0, 1] and ids[-1] == [9], f"pages should break after a sentence and on a new beat: {ids}"
        assert sorted(i for p in ids for i in p) == list(range(10)), "a word went missing"
        for i, (x, y) in caps.slot.items():        # every label fits inside the frame
            half = label_width(clean(words[i]["text"]), caps.size) / 2
            assert 0 <= x - half and x + half <= W and 0 < y < H, f"{fmt}: label {words[i]['text']} off-canvas"
        assert caps.visible(-1) == [] and caps.visible(0.1) == [0] and caps.visible(0.5) == [0, 1]
        assert caps.visible(0.9) == [2], "previous page should clear when the next one starts"
        assert caps.visible(3.3 + LINGER + 0.3) == [], "page should not linger forever"
        frame = Image.new("RGB", (W, H), "#264a5c")
        caps.draw(frame, 0.55)
        box = Image.eval(frame.convert("L"), lambda v: 255 if v > 150 else 0).getbbox()
        assert box and abs((box[1] + box[3]) / 2 - L["cap_y"] * H) < caps.size, f"{fmt}: captions not drawn at cap_y"
        assert clean('"Kevin?"') == "KEVIN?" and clean("news.") == "NEWS" and clean("it's,") == "IT'S"
    return f"captions: paging, layout inside both canvases, word-by-word reveal OK (font: {font(64).getname()[0]})"


if __name__ == "__main__":
    print(selftest())
