"""End-to-end verification.

    python -m papercut.verify                     # module self-tests, then render + inspect the sample in both formats
    python -m papercut.verify --quick             # module self-tests only (no video)
    python -m papercut.verify episodes/x.json --format 9:16 --tts mumble
"""
import argparse
import json
import re
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
from PIL import Image

from . import assets, audio, captions, render, schema, timeline, tts
from .schema import LAYOUT, ROOT

SAMPLE = ROOT / "episodes" / "cloud_scandal.json"


def probe(path):
    p = subprocess.run([audio.tool("ffprobe"), "-v", "error", "-print_format", "json", "-show_streams", "-show_format", str(path)],
                       capture_output=True, text=True)
    if p.returncode:
        raise RuntimeError(f"ffprobe failed on {path}: {p.stderr.strip()}")
    return json.loads(p.stdout)


def grab(mp4, f, fps, size):
    """Decode frame number `f` of the MP4 -> RGB image."""
    p = subprocess.run([audio.tool("ffmpeg"), "-v", "error", "-ss", f"{max(0.0, (f - 0.4) / fps):.5f}", "-i", str(mp4),
                        "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True)
    if p.returncode or len(p.stdout) != size[0] * size[1] * 3:
        raise RuntimeError(f"could not decode frame {f} of {mp4}: {p.stderr.decode(errors='replace')[:200]}")
    return Image.frombytes("RGB", size, p.stdout)


def _diff(a, b):
    return float(np.abs(np.asarray(a, "int16") - np.asarray(b, "int16")).mean())


def check_video(mp4, ep, tl, stage, shots_dir=None):
    """Inspect a rendered MP4 against the timeline it was rendered from. -> [(check, passed, detail)]"""
    out, (W, H), fps, step = [], stage.size, ep["fps"], ep["step_fps"]
    add = lambda name, ok, detail: out.append((name, bool(ok), detail))

    # 1. container and streams
    info = probe(mp4)
    v = next((s for s in info["streams"] if s["codec_type"] == "video"), None)
    a = next((s for s in info["streams"] if s["codec_type"] == "audio"), None)
    if not v or not a:
        add("ffprobe: has a video and an audio stream", False, f"streams: {[s['codec_type'] for s in info['streams']]}")
        return out
    frames, dv, da = int(v.get("nb_frames", 0)), float(v["duration"]), float(a["duration"])
    add("ffprobe: video stream", (v["codec_name"], v["width"], v["height"], v["pix_fmt"], v["r_frame_rate"]) == ("h264", W, H, "yuv420p", f"{fps}/1"),
        f"{v['codec_name']} {v['width']}x{v['height']} {v['pix_fmt']} {v['r_frame_rate']} fps, {frames} frames")
    add("ffprobe: audio stream", (a["codec_name"], int(a["sample_rate"]), a["channels"]) == ("aac", 48000, 2),
        f"{a['codec_name']} {a['sample_rate']} Hz, {a['channels']} ch")
    add("ffprobe: video, audio and timeline lengths agree",
        frames == round(tl["duration"] * fps) and abs(dv - tl["duration"]) < 1.5 / fps and abs(da - dv) < 0.06,
        f"video {dv:.3f}s / audio {da:.3f}s / timeline {tl['duration']:.3f}s")

    # 2. it plays: decode every frame and sample, any decoder complaint fails
    p = subprocess.run([audio.tool("ffmpeg"), "-v", "error", "-i", str(mp4), "-f", "null", "-"], capture_output=True, text=True)
    add("plays: full decode with zero errors", p.returncode == 0 and not p.stderr.strip(), p.stderr.strip()[:200] or "clean")

    # 3. audio sync: the muxed audio must sit exactly where the timeline put the voice
    mix, voice = audio.envelope(audio.decode(mp4)), audio.envelope(audio.decode(tl["voice"]))
    m = min(len(mix), len(voice))
    raw, mix, voice = mix[:m], mix[:m] - mix[:m].mean(), voice[:m] - voice[:m].mean()
    shifted = lambda k: (mix[max(0, k):m + min(0, k)], voice[max(0, -k):m - max(0, k)])
    lag = max(range(-36, 37), key=lambda k: float(np.dot(*shifted(k))))
    add("sync: audio in the file lines up with the timeline", abs(lag) / audio.ENV_HZ <= 1 / fps + 0.01,
        f"offset {lag / audio.ENV_HZ * 1000:+.0f} ms (limit: one frame)")
    r = float(np.corrcoef(*shifted(lag))[0, 1])
    add("sync: the file's loudness follows the scripted dialogue", r > 0.6, f"correlation with the voice track {r:.2f}")

    # 4. keyframes: right size, not blank, and identical to what the renderer draws for that instant
    shots, psnr = [], []
    for t in [(b["start"] + b["end"]) / 2 for b in tl["beats"][::2]] + [tl["duration"] - 0.4]:
        f = round(t * fps)
        got, want = grab(mp4, f, fps, (W, H)), stage.frame(f / fps)
        mse = float(((np.asarray(got, "float32") - np.asarray(want, "float32")) ** 2).mean())
        psnr.append(10 * np.log10(255 ** 2 / max(mse, 1e-6)))
        shots.append((f / fps, got))
    add("keyframes: dimensions", all(im.size == (W, H) for _, im in shots), f"{len(shots)} frames, all {W}x{H}")
    add("keyframes: not blank", all(np.asarray(im).std() > 20 for _, im in shots),
        f"pixel std-dev {min(np.asarray(im).std() for _, im in shots):.0f}+")
    add("keyframes: file frames match the renderer at the same instant", min(psnr) > 27,
        f"PSNR {min(psnr):.1f}-{max(psnr):.1f} dB from {shots[0][0]:.1f}s to {shots[-1][0]:.1f}s (no drift)")
    if shots_dir:
        Path(shots_dir).mkdir(parents=True, exist_ok=True)
        thumbs = [im.resize((W // 4, H // 4), Image.LANCZOS) for _, im in shots]
        sheet = Image.new("RGB", (sum(t.width + 8 for t in thumbs) + 8, thumbs[0].height + 16), "#111")
        for k, im in enumerate(thumbs):
            sheet.paste(im, (8 + k * (im.width + 8), 8))
        sheet.save(Path(shots_dir) / f"keyframes_{tl['fmt'].replace(':', 'x')}.png")

    # 5. caption sync: a word's label is absent the frame before it is spoken and present 2 frames after
    caps, good, worst = stage.caps, 0, ""
    mid_page = [i for p in caps.pages for i in p[2][1:]]
    picks = mid_page[::max(1, len(mid_page) // 10)][:10]
    for i in picks:
        w, (x, y) = tl["words"][i], caps.slot[i]
        hw, hh = captions.label_width(captions.clean(w["text"]), caps.size) * 0.4, caps.size * 0.5
        box = tuple(round(c) for c in (x - hw, y - hh, x + hw, y + hh))
        f_on = int(np.ceil(w["start"] * fps))
        seen = []
        for f in (f_on - 1, f_on + 2):
            bare = stage.scene(int(f / fps * step + 1e-6))
            seen.append(_diff(grab(mp4, f, fps, (W, H)).crop(box), bare.crop(box)))
        ok = seen[0] < 12 and seen[1] > 25
        good += ok
        if not ok:
            worst = f"; '{w['text']}' at {w['start']:.2f}s: before={seen[0]:.0f} after={seen[1]:.0f}"
    add("sync: caption words appear when they are spoken (+-2 frames)", picks and good == len(picks),
        f"{good}/{len(picks)} sampled words{worst}")

    # 6. lip-sync: mouths are open when the file's audio is loud, on the speaker only
    opened, loud = [], []
    for b in tl["beats"]:
        for t in np.arange(b["start"], b["end"], 1 / step):
            opened.append(timeline.mouth_at(tl, b["speaker"], t) is not None)
            loud.append(raw[min(int(t * audio.ENV_HZ), m - 1)])
    r = float(np.corrcoef(opened, loud)[0, 1])
    add("lip-sync: mouth flaps follow the voice peaks", r > 0.35, f"mouth-open vs loudness correlation {r:.2f} over {len(opened)} steps")

    # 7. ducking: the bed, exactly as mixed, drops under speech
    music = render.music_path(ep)
    if music:
        ratio = audio.duck_ratio(audio.ducked_music(tl["voice"], music, ep["music_gain"], tl["duration"]), timeline.speech_mask(tl))
        add("mix: music ducks under dialogue", ratio < 0.5, f"bed plays at {ratio:.0%} of its level while someone speaks")

    # 8. loudness: near YouTube's -14 LUFS reference, peaks under the limiter ceiling
    p = subprocess.run([audio.tool("ffmpeg"), "-hide_banner", "-nostats", "-i", str(mp4), "-map", "0:a", "-filter:a", "ebur128=peak=true",
                        "-f", "null", "-"], capture_output=True, text=True)
    summary = p.stderr[p.stderr.rfind("Integrated loudness"):]
    lufs, peak = (re.search(pat, summary) for pat in (r"I:\s+(-?[\d.]+) LUFS", r"Peak:\s+(-?[\d.]+) dBFS"))
    add("mix: loudness suits YouTube (about -14 LUFS, no clipping)", lufs and peak and -17 <= float(lufs[1]) <= -12 and float(peak[1]) <= -0.3,
        f"{lufs[1]} LUFS integrated, true peak {peak[1]} dBFS" if lufs and peak else "could not measure")
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python -m papercut.verify")
    ap.add_argument("episode", nargs="?", default=str(SAMPLE))
    ap.add_argument("--format", choices=[*LAYOUT, "both"], default="both")
    ap.add_argument("--tts", choices=schema.TTS)
    ap.add_argument("--quick", action="store_true", help="module self-tests only")
    a = ap.parse_args(argv)
    results, test_dir = [], ROOT / "output" / "_test"

    print("== module self-tests")
    for mod in (schema, audio, assets, tts, timeline, captions, render):
        name = mod.__name__.split(".")[-1]
        try:
            t0, msg = time.time(), mod.selftest()
            results.append((f"selftest: {name}", True, msg))
        except Exception as e:
            results.append((f"selftest: {name}", False, f"{type(e).__name__}: {e}"))
        print(f"  [{'PASS' if results[-1][1] else 'FAIL'}] {results[-1][2]}  ({time.time() - t0:.0f}s)")

    if not a.quick:
        for fmt in (list(LAYOUT) if a.format == "both" else [a.format]):
            print(f"== end-to-end render, {fmt}")
            try:
                t0 = time.time()
                show = lambda d, n: (d % 60 == 0 or d == n) and print(f"\r  frame {d}/{n}", end="", flush=True)
                ep, tl, stage = render.prepare(a.episode, fmt, a.tts)
                mp4 = render.encode(ep, tl, stage, None, show)
                print(f"\r  rendered {mp4.name}: {tl['duration']:.2f}s of video in {time.time() - t0:.0f}s, voices: {'+'.join(tl['adapters'])}")
                checks = check_video(mp4, ep, tl, stage, test_dir)
                if Path(a.episode).resolve() == SAMPLE.resolve():
                    checks.append(("sample: runs about 30 seconds", 27 <= tl["duration"] <= 33, f"{tl['duration']:.2f}s"))
            except Exception as e:
                checks = [("render", False, f"{type(e).__name__}: {e}")]
            for name, ok, detail in checks:
                print(f"  [{'PASS' if ok else 'FAIL'}] {name}: {detail}")
                results.append((f"{fmt} {name}", ok, detail))

    failed = [r for r in results if not r[1]]
    test_dir.mkdir(parents=True, exist_ok=True)
    (ROOT / "output" / "verify_report.json").write_text(json.dumps(
        [dict(check=n, passed=ok, detail=d) for n, ok, d in results], indent=2), "utf-8")
    print(f"\n{len(results) - len(failed)}/{len(results)} checks passed" + ("" if not failed else " - FAILED: " + ", ".join(r[0] for r in failed)))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
