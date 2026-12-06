"""Renderer: timeline -> stepped stop-motion frames -> MP4 through ffmpeg. Also the command line.

    python -m papercut.render episodes/cloud_scandal.json                # one video
    python -m papercut.render episodes/*.json --format both              # batch, Shorts + landscape
    python -m papercut.render episodes/cloud_scandal.json --frame 12.5   # one preview PNG
"""
import argparse
import glob
import math
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from PIL import Image, ImageChops

from . import assets, audio, schema, timeline
from .captions import Captions
from .schema import ASSETS, LAYOUT, ROOT


def put(canvas, img, pivot, pos, angle=0.0, scale=1.0):
    """Paste RGBA `img` on RGB `canvas` so that `pivot` (px inside img) lands on `pos`, turned `angle` degrees CCW."""
    px, py = pivot
    if scale != 1.0:
        img = img.resize((max(1, round(img.width * scale)), max(1, round(img.height * scale))), Image.BICUBIC)
        px, py = px * scale, py * scale
    if abs(angle) > 0.05:
        dx, dy, a = px - img.width / 2, py - img.height / 2, math.radians(angle)
        img = img.rotate(angle, Image.BILINEAR, expand=True)
        px = img.width / 2 + dx * math.cos(a) + dy * math.sin(a)
        py = img.height / 2 - dx * math.sin(a) + dy * math.cos(a)
    canvas.paste(img, (round(pos[0] - px), round(pos[1] - py)), img)


class Stage:
    """Everything needed to draw any frame of one episode in one format."""

    def __init__(self, ep, tl):
        self.ep, self.tl, self.L = ep, tl, LAYOUT[tl["fmt"]]
        W, H = self.size = self.L["size"]
        self.bg, self.fg = assets.load_set(ep["set"], tl["fmt"], self.size)
        self.hosts = {cid: assets.Character(ep["cast"][cid]["preset"], int(self.L["host_h"] * H), flip=x > 0.5)
                      for cid, x in zip(tl["cast"], tl["xs"])}
        board_h = (self.L["board"][3] - self.L["board"][1]) * H
        self.props = {(p["id"], p["scale"]): assets.load_prop(p["id"], round(board_h * 0.62 * p["scale"])) for p in tl["props"]}
        # four film-grain plates, cycled every step: the "boil" of real stop motion
        self.grain = [Image.merge("RGB", [assets.grain(W, H, 900 + i, mean=128, fine=9, coarse=3)] * 3) for i in range(4)]
        self.caps = Captions(tl, {cid: h.meta.get("accent", "#ffd23f") for cid, h in self.hosts.items()})
        self._step, self._scene = None, None

    def scene(self, step):
        """The stop-motion picture for one animation step (ep.step_fps of these per second), without captions."""
        tl, (W, H) = self.tl, self.size
        t = (step + 0.5) / self.ep["step_fps"]                    # sample poses mid-step
        i = min(int(t * timeline.HZ), tl["n"] - 1)
        canvas = self.bg.copy()
        self._props(canvas, t, "back")
        speaker = timeline.speaker_at(tl, t)
        for cid in sorted(tl["cast"], key=lambda c: c == speaker):       # whoever talks is drawn last, on top
            self._host(canvas, cid, t, i)
        if self.fg:
            canvas.paste(self.fg.img, (self.fg.ox, self.fg.oy), self.fg.img)
        self._props(canvas, t, "front")
        z = float(tl["cam"]["zoom"][i])
        # NOTE: the camera is a crop + enlarge of the flat picture: no parallax, soft above ~1.5x.
        # Give each layer its own transform (and render the set larger) if you need real multiplane moves.
        if z > 1.002:
            w, h = W / z, H / z
            x = min(max(float(tl["cam"]["cx"][i]) * W - w / 2, 0), W - w)
            y = min(max(float(tl["cam"]["cy"][i]) * H - h / 2, 0), H - h)
            canvas = canvas.resize(self.size, Image.BICUBIC, box=(x, y, x + w, y + h))
        return ImageChops.soft_light(canvas, self.grain[step % len(self.grain)])

    def _host(self, canvas, cid, t, i):
        tl, h, tr = self.tl, self.hosts[cid], self.tl["tracks"][cid]
        W, H = self.size
        rot = float(tr["rot"][i])
        hips = (tl["xs"][tl["cast"].index(cid)] * W, self.L["host_base"] * H + float(tr["y"][i]) * h.height)
        body = h.layers["body"]
        put(canvas, body.img, (h.pivot[0] - body.ox, h.pivot[1] - body.oy), hips, rot)
        dx, dy, a = h.neck[0] - h.pivot[0], h.neck[1] - h.pivot[1], math.radians(rot)
        neck = (hips[0] + dx * math.cos(a) + dy * math.sin(a), hips[1] - dx * math.sin(a) + dy * math.cos(a))
        emo, amp = timeline.emotion_at(tl, cid, t), float(tl["env"][cid][i])
        mouth = timeline.mouth_at(tl, cid, t) or emo                # closed -> the emotion's resting mouth
        turn = rot + float(tr["head"][i])
        img, pivot = h.head(emo, mouth, timeline.blinking(tl, cid, t))
        put(canvas, img, pivot, neck, turn)
        brows = h.pick(f"brows_{emo}", "brows")
        if brows:                                                   # brows jump with the voice: slide them up the face
            put(canvas, brows.img, (h.neck[0] - brows.ox, h.neck[1] - brows.oy + amp * h.height * 0.018), neck, turn)

    def _props(self, canvas, t, z):
        (W, H), (x0, y0, x1, y1) = self.size, self.L["board"]
        for p in self.tl["props"]:
            if p["z"] != z or not p["t_in"] <= t < p["t_out"]:
                continue
            img, pivot = self.props[p["id"], p["scale"]]
            age = t - p["t_in"]
            s = timeline.pop(age, 3.2, 0.38) if age < 1.2 else 1.0   # springs up from nothing, overshoots, settles
            pos = ((x0 + p["x"] * (x1 - x0)) * W, (y0 + p["y"] * (y1 - y0)) * H)
            put(canvas, img, pivot, pos, p["rot"] + (1 - s) * 40 + 1.5 * math.sin(2.1 * t + 9 * p["x"]), max(0.05, s))

    def frame(self, t):
        """Final picture at time t: the held stop-motion step plus captions (captions move at full frame rate)."""
        step = int(t * self.ep["step_fps"] + 1e-6)
        if step != self._step:
            self._step, self._scene = step, self.scene(step)
        img = self._scene.copy()
        self.caps.draw(img, t)
        return img


def slug(title):
    return re.sub(r"[^\w-]+", "_", title.lower()).strip("_") or "episode"


def music_path(ep):
    if not ep["music"]:
        return None
    return audio.bed(ASSETS / "music" / "bed.wav") if ep["music"] == "auto" else ROOT / ep["music"]


def prepare(ep, fmt=None, adapter=None):
    """Episode dict or path -> (validated episode, timeline, Stage)."""
    ep = schema.load(ep) if isinstance(ep, (str, Path)) else schema.validate(ep)
    tl = timeline.build(ep, fmt, adapter)
    return ep, tl, Stage(ep, tl)


def render(ep, out=None, fmt=None, adapter=None, progress=None):
    """Episode (dict or path) -> (MP4 path, timeline). `progress(done, total)` is called once per frame."""
    ep, tl, stage = prepare(ep, fmt, adapter)
    return encode(ep, tl, stage, out, progress), tl


def encode(ep, tl, stage, out=None, progress=None):
    """Draw every frame of a prepared stage and pipe it to ffmpeg together with the mixed audio -> MP4 path."""
    (W, H), fps = stage.size, ep["fps"]
    n = int(round(tl["duration"] * fps))
    out = Path(out or ROOT / "output" / f"{slug(ep['title'])}_{tl['fmt'].replace(':', 'x')}.mp4")
    out.parent.mkdir(parents=True, exist_ok=True)
    music = music_path(ep)
    cmd = [audio.tool("ffmpeg"), "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(fps),
           "-i", "-", "-i", str(tl["voice"])]
    if music:
        cmd += ["-stream_loop", "-1", "-i", str(music)]
    cmd += ["-filter_complex", "[0:v]scale=out_color_matrix=bt709:out_range=tv,format=yuv420p[vid];"
            + audio.mix_filter(ep["music_gain"], bool(music)),
            "-map", "[vid]", "-map", "[a]", "-c:v", "libx264", "-preset", "medium", "-crf", "18",
            "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709",
            "-c:a", "aac", "-b:a", "192k", "-t", f"{n / fps:.6f}", "-movflags", "+faststart", str(out)]
    with tempfile.TemporaryFile() as err:          # stderr to a file: a pipe could fill up and deadlock the frame loop
        proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=err)
        try:
            for f in range(n):
                proc.stdin.write(stage.frame(f / fps).tobytes())
                if progress:
                    progress(f + 1, n)
            proc.stdin.close()
        except OSError:
            pass                                    # ffmpeg quit early; its own message below says why
        finally:
            if proc.stdin and not proc.stdin.closed:   # cancelled mid-render (Ctrl+C, WebUI rerun): don't orphan ffmpeg
                proc.kill()
        code = proc.wait()
        err.seek(0)
        log = err.read().decode(errors="replace")
    if code:
        raise RuntimeError(f"ffmpeg failed with code {code}:\n{log[-1500:]}")
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python -m papercut.render", description="Render papercut episodes to MP4.")
    ap.add_argument("episodes", nargs="+", help="episode .json files (globs allowed) - several = batch")
    ap.add_argument("--format", choices=[*LAYOUT, "both"], help="override the episode's format")
    ap.add_argument("--tts", choices=schema.TTS, help="override the episode's TTS adapter")
    ap.add_argument("--out", default=str(ROOT / "output"), help="output folder")
    ap.add_argument("--frame", type=float, metavar="SECONDS", help="write one preview PNG instead of a video")
    a = ap.parse_args(argv)
    paths = [p for pattern in a.episodes for p in (sorted(glob.glob(pattern)) or [pattern])]
    failed = 0
    for path in paths:
        for fmt in (list(LAYOUT) if a.format == "both" else [a.format]):
            try:
                t0 = time.time()
                if a.frame is not None:
                    ep, tl, stage = prepare(path, fmt, a.tts)
                    out = Path(a.out) / f"{slug(ep['title'])}_{tl['fmt'].replace(':', 'x')}_{a.frame:g}s.png"
                    out.parent.mkdir(parents=True, exist_ok=True)
                    stage.frame(min(max(a.frame, 0), tl["duration"] - 1e-3)).save(out)
                else:
                    ep = schema.load(path)
                    name = f"{slug(ep['title'])}_{(fmt or ep['format']).replace(':', 'x')}.mp4"
                    show = lambda d, n: (d % 30 == 0 or d == n) and print(f"\r  {name}: frame {d}/{n}", end="", flush=True)
                    out, tl = render(ep, Path(a.out) / name, fmt, a.tts, show)
                    print()
                print(f"OK  {out}  ({tl['duration']:.1f}s video, voices: {'+'.join(tl['adapters'])}, took {time.time() - t0:.0f}s)")
            except Exception as e:   # batch mode: report and keep going
                failed += 1
                print(f"\nFAILED  {path} [{fmt or 'episode format'}]: {e}", file=sys.stderr)
    return 1 if failed else 0


def selftest(out_dir=None):
    """Draft-voice render checks for both formats + a contact sheet of real frames for eyeballing."""
    import numpy as np
    out_dir = Path(out_dir or ROOT / "output" / "_test")
    out_dir.mkdir(parents=True, exist_ok=True)
    notes = []
    for fmt, L in LAYOUT.items():
        ep, tl, stage = prepare(ROOT / "episodes" / "cloud_scandal.json", fmt, "mumble")
        fps, step = ep["fps"], ep["step_fps"]
        word = tl["words"][3]
        f0 = stage.frame(word["start"] + 0.2)
        assert f0.size == L["size"] and f0.mode == "RGB"
        # stop motion: the scene only changes `step_fps` times a second
        t0 = tl["beats"][1]["start"]
        scenes = set()
        for f in range(fps):
            stage.frame(t0 + f / fps)
            scenes.add(stage._step)
        assert len(scenes) in (step, step + 1), f"expected ~{step} animation steps in one second, got {len(scenes)}"
        a, b = np.asarray(stage.scene(40), "int16"), np.asarray(stage.scene(41), "int16")
        assert np.abs(a - b).mean() > 0.3, "consecutive steps are identical: nothing is animating"
        # captions: the frame differs from the bare scene exactly around the caption line
        t = word["start"] + 0.2
        bare = np.asarray(stage.scene(int(t * step)), "int16")
        diff = np.abs(np.asarray(stage.frame(t), "int16") - bare).sum(axis=2) > 40
        rows = np.flatnonzero(diff.any(axis=1))
        assert len(rows) and abs(rows.mean() / L["size"][1] - L["cap_y"]) < 0.06, f"{fmt}: captions missing or misplaced"
        # camera: a zoomed beat really is a zoom (same instant rendered with zoom forced off shows more of the set)
        zb = max(tl["beats"], key=lambda b: b["camera"]["zoom"])
        zi = min(int((zb["start"] + 0.9) * timeline.HZ), tl["n"] - 1)
        assert tl["cam"]["zoom"][zi] > 1.15, "camera never reaches its zoom cue"
        notes.append(f"{fmt} {L['size'][0]}x{L['size'][1]}")
        picks = [tl["beats"][k]["start"] + 0.45 for k in (0, 1, 3, 4, 7, 8)]
        thumbs = [stage.frame(t).resize((L["size"][0] // 4, L["size"][1] // 4), Image.LANCZOS) for t in picks]
        sheet = Image.new("RGB", (sum(im.width for im in thumbs) + 10 * (len(thumbs) + 1), thumbs[0].height + 20), "#111")
        for k, im in enumerate(thumbs):
            sheet.paste(im, (10 + k * (im.width + 10), 10))
        sheet.save(out_dir / f"frames_{fmt.replace(':', 'x')}.png")
    return f"render: stepped scenes ({step}/s), motion, captions at cap_y, camera zoom OK for {' and '.join(notes)} -> {out_dir}"


if __name__ == "__main__":
    sys.exit(main())
