"""Generate the placeholder papercut art: 2 hosts, 3 props, the newsroom set (9:16 + 16:9) and a music bed.

Safe to re-run. Edit the SVGs afterwards, or drop in your own art with the same layer ids.
"""
import json
import math

from papercut.schema import ASSETS, LAYOUT

INK, CREAM, MOUTH = "#1d1a22", "#f6ecd2", "#3b1620"
FONT = "font-family=\"Impact, 'Arial Black', sans-serif\""


def svg(w, h, body):
    """SVG wrapper. #sh is a soft shadow for paper glued on paper inside one layer. The hand-cut edge wobble,
    grain and the big drop shadows are added by the renderer (papercut/assets.py), so the art stays plain."""
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}"><defs>'
            '<filter id="sh" x="-30%" y="-30%" width="160%" height="170%">'
            '<feDropShadow dx="0" dy="4" stdDeviation="4" flood-color="#160d1c" flood-opacity=".42"/></filter>'
            f'</defs>{body}</svg>')


def g(layer, *parts, text=""):
    """One top-level group = one separately cut piece of paper (`text` = lettering glued on top)."""
    return f'<g id="{layer}">{"".join(parts)}{text}</g>'


def cap(x, y, rx, ry, frac, fill):
    """Top slice of an ellipse covering `frac` of its height (eyelids, teeth)."""
    if frac >= 1:
        return f'<ellipse cx="{x}" cy="{y}" rx="{rx}" ry="{ry}" fill="{fill}"/>'
    yc = y - ry + 2 * ry * frac
    a = rx * (1 - ((yc - y) / ry) ** 2) ** 0.5
    return f'<path d="M{x - a:.1f} {yc:.1f} A{rx} {ry} 0 {int(frac > .5)} 1 {x + a:.1f} {yc:.1f} Z" fill="{fill}"/>'


# ---- faces: every host shares these overlays, positioned by its own measurements -------------------------------
EYES = {  # white scale, lid cover, look toward partner (px), pupil radius
    "deadpan": (1.0, 0.48, 0, 12), "smug": (1.0, 0.40, 10, 12),
    "panicked": (1.1, 0, -3, 7), "shocked": (1.28, 0, 0, 5), "blink": (1.0, 1, 0, 0)}
BROWS = {  # per eye (outer, partner side): y offsets of (left end, curve control, right end)
    "deadpan": ((0, 0, 0), (0, 0, 0)), "smug": ((4, 2, 6), (-24, -52, -18)),
    "panicked": ((-4, -30, -44), (-44, -30, -4)), "shocked": ((-34, -66, -34), (-34, -66, -34))}


def eyes(c, emo):
    s, lid, look, pr = EYES[emo]
    out = []
    for i, x in enumerate(c["eye_x"]):
        y, rx, ry = c["eye_y"], c["eye_r"][0] * s, c["eye_r"][1] * s
        out.append(f'<ellipse cx="{x}" cy="{y}" rx="{rx:.1f}" ry="{ry:.1f}" fill="#fffdf4" stroke="{INK}" stroke-width="5"/>')
        if pr:
            py = y + (9 if lid else 0)
            out.append(f'<circle cx="{x + look}" cy="{py}" r="{pr}" fill="{INK}"/>'
                       f'<circle cx="{x + look + pr * .35:.1f}" cy="{py - pr * .35:.1f}" r="{pr * .28:.1f}" fill="#fff"/>')
        if emo == "blink":
            out.append(cap(x, y, rx + 3, ry + 3, 1, c["shade"]))
            out.append(f'<path d="M{x - rx * .8:.0f} {y + 2} Q{x} {y + ry * .55:.0f} {x + rx * .8:.0f} {y + 2}" '
                       f'fill="none" stroke="{INK}" stroke-width="6" stroke-linecap="round"/>')
        elif lid:
            lid_i = lid + (0.14 if emo == "smug" and i == 0 else 0)
            out.append(cap(x, y, rx + 3, ry + 3, lid_i, c["shade"]))
            yc = y - ry - 3 + 2 * (ry + 3) * lid_i
            out.append(f'<path d="M{x - rx - 3:.0f} {yc:.1f} H{x + rx + 3:.0f}" stroke="{INK}" stroke-width="6" stroke-linecap="round"/>')
    if emo == "panicked":  # sweat drop on the outer temple
        x, y = c["eye_x"][0] - c["eye_r"][0] - 46, c["eye_y"] - 70
        out.append(f'<path d="M{x} {y} C{x - 18} {y + 28} {x - 14} {y + 48} {x} {y + 48} C{x + 14} {y + 48} {x + 18} {y + 28} {x} {y} Z" '
                   'fill="#8fd8f8" filter="url(#sh)"/>')
    return "".join(out)


def brows(c, emo):
    out = []
    for x, (y1, yc, y2) in zip(c["eye_x"], BROWS[emo]):
        y, w = c["eye_y"] - c["eye_r"][1] - 22, c["eye_r"][0] + 14
        out.append(f'<path d="M{x - w} {y + y1} Q{x} {y + yc} {x + w} {y + y2}" fill="none" stroke="{c["brow"]}" '
                   'stroke-width="17" stroke-linecap="round"/>')
    return "".join(out)


def mouth(c, kind):
    x, y = c["mouth"]
    line = f'fill="none" stroke="{MOUTH}" stroke-width="11" stroke-linecap="round"'
    if kind == "deadpan":
        return f'<path d="M{x - 36} {y} H{x + 36}" {line}/>'
    if kind == "smug":
        return (f'<path d="M{x - 34} {y + 6} Q{x + 8} {y + 18} {x + 42} {y - 16}" {line}/>'
                f'<path d="M{x + 52} {y - 30} q10 10 2 22" fill="none" stroke="{c["shade"]}" stroke-width="7" stroke-linecap="round"/>')
    if kind == "panicked":
        teeth = "".join(f'<path d="M{x + dx} {y - 10} V{y + 10}" stroke="{MOUTH}" stroke-width="3"/>' for dx in (-18, 0, 18))
        return (f'<rect x="{x - 46}" y="{y - 18}" width="92" height="36" rx="16" fill="{MOUTH}"/>'
                f'<rect x="{x - 37}" y="{y - 10}" width="74" height="20" rx="5" fill="#fffdf4"/>{teeth}')
    if kind == "shocked":
        return f'<ellipse cx="{x}" cy="{y + 6}" rx="21" ry="27" fill="{MOUTH}"/>'
    if kind == "mid":
        return (f'<ellipse cx="{x}" cy="{y + 2}" rx="34" ry="17" fill="{MOUTH}"/>'
                f'<ellipse cx="{x}" cy="{y + 11}" rx="17" ry="6" fill="#e2585c"/>')
    return (f'<ellipse cx="{x}" cy="{y + 8}" rx="38" ry="33" fill="{MOUTH}"/>' + cap(x, y + 8, 38, 33, 0.27, "#fffdf4")
            + f'<ellipse cx="{x}" cy="{y + 29}" rx="21" ry="9" fill="#e2585c"/>')  # open


def face(c):
    return ("".join(g(f"eyes_{e}", eyes(c, e)) for e in EYES) + "".join(g(f"brows_{e}", brows(c, e)) for e in BROWS)
            + "".join(g(f"mouth_{k}", mouth(c, k)) for k in ("deadpan", "smug", "panicked", "shocked", "mid", "open")))


# ---- host 1: Brenda Byte, the anchor who has seen things ---------------------------------------------------------
BRENDA = dict(eye_x=(246, 356), eye_y=332, eye_r=(33, 37), mouth=(304, 438), skin="#f3c9a2", shade="#e0a67c", brow="#9c3212")


def brenda():
    c = BRENDA
    body = g("body",
             f'<rect x="262" y="468" width="80" height="130" rx="24" fill="{c["shade"]}"/>',
             '<path d="M60 900 V705 Q60 592 188 566 L262 548 L342 548 L412 566 Q540 592 540 705 V900 Z" fill="#1f7a8c" filter="url(#sh)"/>',
             '<path d="M256 550 L302 704 L348 550 Z" fill="#fdf6e3"/>',
             '<path d="M262 546 L302 704 L212 644 L224 556 Z" fill="#165c6a" filter="url(#sh)"/>',
             '<path d="M342 546 L302 704 L392 644 L380 556 Z" fill="#165c6a" filter="url(#sh)"/>',
             '<circle cx="302" cy="748" r="12" fill="#f2b134"/><circle cx="302" cy="808" r="12" fill="#f2b134"/>',
             f'<rect x="398" y="664" width="26" height="46" rx="9" fill="{INK}" filter="url(#sh)"/>')
    head = g("head",
             '<path d="M112 350 Q96 104 300 94 Q504 104 488 350 L508 506 Q476 548 424 522 L176 522 Q124 548 92 506 Z" fill="#b93f18"/>',
             f'<ellipse cx="300" cy="338" rx="142" ry="166" fill="{c["skin"]}" filter="url(#sh)"/>',
             '<circle cx="206" cy="402" r="27" fill="#f29b85" opacity=".55"/><circle cx="396" cy="402" r="27" fill="#f29b85" opacity=".55"/>',
             '<path d="M148 322 Q128 128 300 120 Q472 128 454 322 Q422 226 340 212 Q306 254 240 226 Q184 244 148 322 Z" fill="#e2572b" filter="url(#sh)"/>',
             f'<path d="M314 356 q22 30 -6 40" fill="none" stroke="{c["shade"]}" stroke-width="10" stroke-linecap="round"/>',
             '<circle cx="152" cy="436" r="14" fill="#f2b134" filter="url(#sh)"/><circle cx="450" cy="436" r="14" fill="#f2b134" filter="url(#sh)"/>')
    meta = dict(name="Brenda Byte", pivot=[300, 880], neck=[302, 540], accent="#ff9f43",
                voices=dict(edge="en-US-AriaNeural", sapi="Microsoft Zira Desktop", openai="nova", elevenlabs=""))
    return svg(600, 900, body + head + face(c)), meta


# ---- host 2: Chad Cache, spokes-bro for whatever just broke ------------------------------------------------------
CHAD = dict(eye_x=(240, 370), eye_y=356, eye_r=(31, 34), mouth=(308, 456), skin="#c98b5e", shade="#a96d43", brow="#2a1c14")


def chad():
    c = CHAD
    ex1, ex2, ey = *c["eye_x"], c["eye_y"]
    body = g("body",
             '<path d="M170 612 Q300 462 430 612 Q300 676 170 612 Z" fill="#4b3391"/>',
             f'<rect x="258" y="486" width="88" height="124" rx="26" fill="{c["shade"]}"/>',
             '<path d="M40 900 V724 Q40 604 176 578 L258 560 Q302 604 346 560 L424 578 Q560 604 560 724 V900 Z" fill="#6c4ab6" filter="url(#sh)"/>',
             f'<path d="M276 596 V716 M330 596 V698" stroke="{CREAM}" stroke-width="9" stroke-linecap="round"/>',
             f'<circle cx="276" cy="724" r="10" fill="{CREAM}"/><circle cx="330" cy="706" r="10" fill="{CREAM}"/>',
             f'<g fill="{CREAM}" filter="url(#sh)"><circle cx="424" cy="722" r="22"/><circle cx="452" cy="712" r="29"/>'
             '<circle cx="482" cy="726" r="20"/><rect x="410" y="722" width="86" height="26" rx="13"/></g>',
             f'<path d="M206 600 Q300 700 396 600" fill="none" stroke="{INK}" stroke-width="20" stroke-linecap="round" filter="url(#sh)"/>',
             '<rect x="180" y="556" width="50" height="82" rx="20" fill="#2c2833" filter="url(#sh)"/>'
             '<rect x="372" y="556" width="50" height="82" rx="20" fill="#2c2833" filter="url(#sh)"/>')
    head = g("head",
             f'<circle cx="154" cy="376" r="31" fill="{c["shade"]}"/><circle cx="454" cy="376" r="31" fill="{c["shade"]}"/>',
             f'<rect x="156" y="190" width="296" height="340" rx="122" fill="{c["skin"]}" filter="url(#sh)"/>',
             '<path d="M172 424 Q304 566 436 424 Q424 524 304 532 Q182 524 172 424 Z" fill="#6b4226" opacity=".32"/>',
             '<circle cx="304" cy="88" r="40" fill="#fdf6e3" filter="url(#sh)"/>',
             '<path d="M146 272 Q140 92 304 88 Q468 92 462 272 Z" fill="#f2b134" filter="url(#sh)"/>',
             '<rect x="132" y="222" width="344" height="64" rx="26" fill="#d9952a" filter="url(#sh)"/>',
             "".join(f'<path d="M{x} 232 V276" stroke="#b97a1c" stroke-width="6" stroke-linecap="round"/>' for x in range(168, 460, 34)),
             f'<path d="M316 378 q20 26 -4 36" fill="none" stroke="{c["shade"]}" stroke-width="10" stroke-linecap="round"/>',
             f'<g fill="none" stroke="{INK}" stroke-width="10" filter="url(#sh)"><circle cx="{ex1}" cy="{ey}" r="53"/>'
             f'<circle cx="{ex2}" cy="{ey}" r="53"/><path d="M{ex1 + 53} {ey - 6} Q{(ex1 + ex2) / 2} {ey - 20} {ex2 - 53} {ey - 6}"/>'
             f'<path d="M{ex1 - 53} {ey - 8} L158 {ey - 2} M{ex2 + 53} {ey - 8} L452 {ey - 2}"/></g>')
    meta = dict(name="Chad Cache", pivot=[300, 880], neck=[302, 548], accent="#7fe0c3",
                voices=dict(edge="en-US-GuyNeural", sapi="Microsoft David Desktop", openai="onyx", elevenlabs=""))
    return svg(600, 900, body + head + face(c)), meta


# ---- props ---------------------------------------------------------------------------------------------------------
def laptop_cloud():
    return svg(480, 400, g(
        "laptop",
        '<rect x="70" y="40" width="340" height="232" rx="18" fill="#2c2833" filter="url(#sh)"/>',
        '<rect x="92" y="60" width="296" height="192" rx="8" fill="#bfe6f5"/>',
        '<g fill="#fffdf4" filter="url(#sh)"><circle cx="192" cy="140" r="32"/><circle cx="240" cy="118" r="44"/>'
        '<circle cx="294" cy="140" r="34"/><rect x="162" y="138" width="164" height="36" rx="18"/></g>',
        '<path d="M30 270 H450 L476 330 Q480 350 458 350 H22 Q0 350 4 330 Z" fill="#9a94a6" filter="url(#sh)"/>',
        '<rect x="186" y="290" width="108" height="14" rx="7" fill="#6f6a79"/>',
        '<rect x="356" y="18" width="100" height="96" fill="#ffd23f" transform="rotate(9 404 70)" filter="url(#sh)"/>',
        text=f'<text x="240" y="232" text-anchor="middle" {FONT} font-size="36" fill="#2c2833">THE CLOUD</text>'
             f'<g transform="rotate(9 404 70)" text-anchor="middle" {FONT} fill="{INK}">'
             '<text x="406" y="58" font-size="26">PW:</text><text x="406" y="94" font-size="30">1234</text></g>'))


def error_404():
    return svg(480, 400, g(
        "sign",
        '<path d="M30 74 L112 46 L200 66 L290 38 L380 62 L452 50 L462 150 L446 240 L458 330 L370 354 L280 336 '
        'L190 360 L100 340 L26 352 L38 250 L22 160 Z" fill="#e0563b" filter="url(#sh)"/>',
        '<rect x="330" y="50" width="130" height="62" rx="10" fill="#ffd23f" transform="rotate(-10 395 81)" filter="url(#sh)"/>',
        text=f'<text x="240" y="232" text-anchor="middle" {FONT} font-size="170" fill="#fdf6e3">404</text>'
             f'<text x="240" y="300" text-anchor="middle" {FONT} font-size="42" fill="{INK}">CLOUD NOT FOUND</text>'
             f'<text x="395" y="98" text-anchor="middle" {FONT} font-size="46" fill="{INK}" transform="rotate(-10 395 81)">Zzz</text>'))


def trophy():
    return svg(400, 440, g(
        "trophy",
        '<path d="M112 92 Q36 88 48 150 Q58 204 132 198" fill="none" stroke="#d9952a" stroke-width="22" stroke-linecap="round"/>',
        '<path d="M288 92 Q364 88 352 150 Q342 204 268 198" fill="none" stroke="#d9952a" stroke-width="22" stroke-linecap="round"/>',
        '<rect x="180" y="236" width="40" height="80" fill="#d9952a"/>',
        '<path d="M104 48 H296 Q296 232 200 252 Q104 232 104 48 Z" fill="#f2b134" filter="url(#sh)"/>',
        '<rect x="112" y="306" width="176" height="42" rx="8" fill="#5b3a29" filter="url(#sh)"/>',
        '<rect x="70" y="342" width="260" height="76" rx="10" fill="#6e4733" filter="url(#sh)"/>',
        '<rect x="90" y="358" width="220" height="44" rx="4" fill="#fdf6e3"/>',
        text=f'<text x="200" y="176" text-anchor="middle" {FONT} font-size="104" fill="#fdf6e3">#1</text>'
             f'<text x="200" y="392" text-anchor="middle" {FONT} font-size="30" fill="{INK}">MOST SECURE</text>'))


# ---- set -----------------------------------------------------------------------------------------------------------
def newsroom(fmt):
    """Layers named back_* sit behind the hosts, front_* in front. Drawn to the exact canvas of each format."""
    L = LAYOUT[fmt]
    W, H = L["size"]
    x0, y0, x1, y1 = L["board"][0] * W, L["board"][1] * H, L["board"][2] * W, L["board"][3] * H
    bw, bh, cx, cy, R = x1 - x0, y1 - y0, W / 2, (y0 + y1) / 2, W + H
    pt = lambda a: f"{cx + R * math.cos(math.radians(a)):.0f} {cy + R * math.sin(math.radians(a)):.0f}"
    wall = (f'<rect x="-80" y="-80" width="{W + 160}" height="{H + 160}" fill="#264a5c"/>'
            + "".join(f'<path d="M{cx} {cy} L{pt(a)} L{pt(a + 15)} Z" fill="#2f5a6e"/>' for a in range(0, 360, 30)))
    m, hh = min(W, H) * 0.016, bh * 0.15
    board = (f'<rect x="{x0:.0f}" y="{y0:.0f}" width="{bw:.0f}" height="{bh:.0f}" rx="{m * 1.6:.0f}" fill="{CREAM}"/>'
             f'<rect x="{x0 + m:.0f}" y="{y0 + m:.0f}" width="{bw - 2 * m:.0f}" height="{bh - 2 * m:.0f}" rx="{m:.0f}" fill="#173543"/>'
             f'<rect x="{x0 + m:.0f}" y="{y0 + m:.0f}" width="{bw - 2 * m:.0f}" height="{hh:.0f}" rx="{m:.0f}" fill="#e0563b"/>'
             f'<circle cx="{x1 - m - hh * .55:.0f}" cy="{y0 + m + hh / 2:.0f}" r="{hh * .2:.0f}" fill="{CREAM}"/>')
    title = (f'<text x="{cx}" y="{y0 + m + hh * .77:.0f}" text-anchor="middle" {FONT} font-size="{hh * .7:.0f}" '
             f'letter-spacing="{hh * .05:.1f}" fill="{CREAM}">NEWS-ISH</text>')
    dy = L["desk"] * H
    desk = (f'<rect x="-80" y="{dy:.0f}" width="{W + 160}" height="{H - dy + 80:.0f}" fill="#b5452e"/>'
            f'<rect x="-80" y="{dy:.0f}" width="{W + 160}" height="{H * .018:.0f}" fill="#e2714e"/>'
            f'<rect x="-80" y="{dy + (H - dy) * .52:.0f}" width="{W + 160}" height="{(H - dy) * .1:.0f}" fill="#9c3a26"/>')
    plate = ""
    if H - dy > 300:      # tall desk (Shorts): hang a name plate on it so the bottom of the frame is not a blank slab
        pw, ph, py = W * 0.62, (H - dy) * 0.3, dy + (H - dy) * 0.16
        plate = g("front_plate", f'<rect x="{cx - pw / 2:.0f}" y="{py:.0f}" width="{pw:.0f}" height="{ph:.0f}" rx="12" fill="{CREAM}"/>',
                  text=f'<text x="{cx}" y="{py + ph * .72:.0f}" text-anchor="middle" {FONT} font-size="{ph * .62:.0f}" '
                       f'fill="{INK}">TOTALLY REAL NEWS</text>')
    return svg(W, H, g("back_wall", wall) + g("back_board", board, text=title) + g("front_desk", desk) + plate)


def main():
    for name, (art, meta) in {"brenda": brenda(), "chad": chad()}.items():
        d = ASSETS / "characters" / name
        d.mkdir(parents=True, exist_ok=True)
        (d / "character.svg").write_text(art, "utf-8")
        (d / "character.json").write_text(json.dumps(meta, indent=2), "utf-8")
    (ASSETS / "props").mkdir(parents=True, exist_ok=True)
    for fn in (laptop_cloud, error_404, trophy):
        (ASSETS / "props" / f"{fn.__name__}.svg").write_text(fn(), "utf-8")
    (ASSETS / "sets" / "newsroom").mkdir(parents=True, exist_ok=True)
    for fmt in LAYOUT:
        (ASSETS / "sets" / "newsroom" / f"{fmt.replace(':', 'x')}.svg").write_text(newsroom(fmt), "utf-8")
    from papercut import audio
    audio.bed(ASSETS / "music" / "bed.wav")
    print("assets written to", ASSETS)


if __name__ == "__main__":
    main()
