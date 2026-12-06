# BUILD LOG — Paper Cutout Studio

Built and tested on Windows 11, Python 3.13 (venv), FFmpeg 9.1 (Gyan full build), Pillow 13.0,
NumPy 2.5, resvg-py 0.5, edge-tts 7.3, Streamlit 1.67.

Every module has a `selftest()`; `python -m papercut.verify` runs them all, renders the sample and inspects the MP4.
Each entry below is: what was built → the check that was run → what it found.

## Architecture

```
episode.json / pasted script
        │  schema.py     validate + defaults, plain-text script parser, per-format stage LAYOUT
        ▼
   timeline.py  ◄── tts.py (edge │ sapi │ mumble │ elevenlabs │ openai, cached)  ◄── audio.py (decode, trim, envelope)
        │  beat times, word times, loudness per host, spring tracks (pose, camera), prop cues, voice.wav
        ▼
   render.py Stage  ◄── assets.py (SVG/PNG → wobble → grain → baked shadow sprites)   ◄── captions.py (word labels)
        │  scene(step) at 12 fps  +  captions at full fps  →  raw RGB frames on a pipe
        ▼
   ffmpeg: libx264 (bt709, yuv420p) + voice + music bed through sidechaincompress (ducking) → MP4
        ▼
   verify.py: ffprobe, full decode, frame-vs-renderer PSNR, caption/lip/audio sync, ducking
```

Design decisions:

- **Frames are composited in Python (Pillow) and piped raw into one ffmpeg process.** No intermediate image files;
  ffmpeg does the encode and the audio mix in the same pass, so audio and video cannot drift apart.
- **Stop motion = the scene is only redrawn `step_fps` (12) times a second** and held, sampled mid-step. Captions are
  drawn on top at the full 30/60 fps so word timing stays tight. A film-grain plate changes every step ("boil").
- **Shadows are baked per paper piece** (soft cast shadow offset from a top-left key light + tight contact shadow),
  sized by how far the piece "floats". Head overlays shade the face, the head shades the body, hosts shade the set.
- **Springs**: body lean, vertical bob and head tilt are damped springs (semi-implicit Euler at 120 Hz) chasing
  emotion targets, kicked at the start of each line and driven by the speaker's loudness. Camera uses the same
  spring, nearly critically damped. Props and caption words use the closed-form step response.
- **Lip-sync** is the RMS envelope of each host's own clips: three mouth shapes by threshold; brows slide up with it.
- **Hand-cut edges, grain and shadows are added by the loader, not drawn into the art**, so any SVG/PNG gets the look.

## Log

### 1. Environment
- Found Python 3.14/3.13, FFmpeg 9.1 with `libx264`, `sidechaincompress`, `alimiter`; `uv` present.
- Created `.venv` (3.13) and installed 5 packages. Checked the installed APIs first:
  `resvg_py.svg_to_bytes` returns PNG bytes; `edge_tts.Communicate` now defaults to sentence boundaries, so the
  adapter passes `boundary="WordBoundary"`.

### 2. schema.py — PASS
`schema: defaults, 9 validation errors caught, script parser + round-trip OK`
- Validator reports every problem at once; ids are restricted to `[\w-]` because they become file paths.

### 3. make_assets.py + assets.py (core renderer, part 1) — PASS after 4 fixes
`assets: 2 hosts x 21 layers, 3 props (SVG + PNG path), 2 set formats OK`
- Looked at `output/_test/cast_sheet.png` by eye, not just asserts.
- **Bug**: prop lettering was unreadable — the SVG turbulence filter first used for hand-cut edges mangled text.
- **Bug (performance)**: loading the set took 72 s and each host 31 s. Two causes, found by profiling:
  1. `feTurbulence` in every layer (1.7 s per layer). Fix: removed all noise filters from the art; the loader now
     warps each layer on a jittered mesh (`assets.wobble`), ~30 ms, and text stays legible.
  2. resvg scans every installed system font whenever an SVG contains `<text>` (10 s per call). Fix: system fonts
     off; only Impact / Arial Black / `assets/fonts` are passed in. Board layer: 10.1 s → 0.3 s.
  Set load is now ~3 s.

### 4. audio.py — PASS
`audio: decode/trim/envelope OK, 18.5s music bed, ducking ratio 0.22`
- Ducking is measured, not assumed: the bed is rendered through the real filter graph with the voice removed and
  its level compared between speech and silence.
- Own 48 kHz WAVs are read directly instead of spawning ffmpeg (process start was 0.6 s each on the test machine).

### 5. tts.py — PASS after 1 fix
`tts: mumble + cache + auto-fallback OK; edge OK (3.4s, 7 word timings land on voiced audio); sapi OK (3.1s)`
- **Bug**: the mumble voice wrote NaN samples (`sin(pi)` is slightly negative, raised to 0.6). Fixed with `abs`.
- Fallback chain tested by simulating an Edge + Windows outage. Explicit adapters raise instead of falling back.
- **Not run: `elevenlabs` and `openai`** — no API keys were available. They are ~10-line hooks written from the public docs.

### 6. timeline.py — PASS after 2 fixes
`timeline: 9 beats, 66 words, springs overshoot+settle, lip flaps 8.0/s only on the speaker, 5 prop cues`
- **Caught by the self-test**: the deadpan host moved 14 px in the whole video. Retuned voice bob and hop strength.
- **Bug**: `camera.focus` given as `[x, y]` crashed (list used as a dict key). Fixed.

### 7. captions.py — PASS
`captions: paging, layout inside both canvases, word-by-word reveal OK (font: Impact)`
- Labels are drawn at 2x and scaled down because Pillow polygons are not anti-aliased.

### 8. render.py (core renderer, part 2) — PASS after 4 fixes
`render: stepped scenes (12/s), motion, captions at cap_y, camera zoom OK for 9:16 1080x1920 and 16:9 1920x1080`
- Looked at contact sheets of real frames in both formats.
- **Framing bug**: in 9:16 the hosts were small and a centre zoom slid their chins under the captions. Hosts
  enlarged (46% → 50% of height), board moved up, and `focus: "center"` now means "both hosts at face height";
  `focus: "board"` added.
- **Performance**: rotation switched from bicubic to bilinear (40 ms → 13 ms per sprite, no visible change).
  Brows became their own sprite on the head, which shrank the head cache 7x and made brow motion smooth.
- **Bug**: first real encode failed — the video chain and the voice split both used the ffmpeg label `[v]`.
- Cancelling a render (Ctrl+C, WebUI rerun) now kills ffmpeg instead of leaving it waiting on the pipe.

### 9. verify.py + end-to-end render — PASS, final run 35/35
Final `python -m papercut.verify` (7 module self-tests + both formats, real Edge voices):

| Check | 9:16 (1080x1920) | 16:9 (1920x1080) |
|---|---|---|
| ffprobe video | h264, yuv420p, 30/1 fps, 899 frames | h264, yuv420p, 30/1 fps, 899 frames |
| ffprobe audio | aac, 48000 Hz, 2 ch | aac, 48000 Hz, 2 ch |
| lengths video / audio / timeline | 29.967 / 29.958 / 29.958 s | 29.967 / 29.958 / 29.958 s |
| full decode | zero errors | zero errors |
| audio offset vs timeline | +8 ms (limit: one frame) | +8 ms |
| loudness follows the voice track | r = 0.95 | r = 0.95 |
| keyframes: size, not blank | 6 frames, all 1080x1920 | 6 frames, all 1920x1080 |
| file frame vs renderer at same instant | PSNR 35.9-37.9 dB, 3.4 s to 29.6 s | PSNR 36.4-37.9 dB |
| caption words appear when spoken (+-2 frames) | 10/10 sampled | 10/10 sampled |
| mouth-open vs loudness | r = 0.64 over 284 steps | r = 0.64 |
| music under dialogue | 31% of its level | 30% |
| loudness | -15.1 LUFS, true peak -0.9 dBFS | -15.1 LUFS, -0.9 dBFS |
| render time | 77 s | 120 s |

- "Synced" is measured three ways: the muxed audio is cross-correlated against the voice track the timeline built;
  frames pulled from the MP4 are compared with what the renderer draws for that timestamp (start to end, so drift
  would show); and a word's caption label must be absent one frame before its spoken time and present two after.
- **Bug**: the mix measured -19.3 LUFS, about 5 dB quieter than YouTube's -14 reference. Added make-up gain and a
  limiter with headroom (`MASTER` in `audio.py`) plus a loudness check. Now -15.1 LUFS.
- **Edge-case run** (60 fps, `[x, y]` camera focus, a `front` prop, listener reaction, draft voice): 20/20, ffprobe
  reports 60/1 fps.
- **Incident**: one run died with `memory allocation of 1990656 bytes failed` inside the SVG rasterizer. Cause was the
  machine, not the pipeline: Windows was at its commit limit (other applications were holding most of the memory). The
  pipeline itself peaks at 296 MB working set / 803 MB commit. Re-ran clean once memory freed up. In the README.
- Audio was verified by measurement only (sync, loudness, ducking). No listening test is recorded here.

### 10. app.py (WebUI) — PASS, driven in a real browser, after 4 fixes
Walked through: load a saved episode, type a new script with a new speaker, cast pickers, preview in both formats,
jump to a beat, batch-render one Short (118 s) and read its in-page verification (12/12 at the time).
- **Bug**: `st.dataframe` crashed with `DLL load failed ... filename or extension is too long` — pyarrow's DLLs exceed
  Windows' 260-character path limit in a deep folder. The two tables are now plain markdown; pyarrow is never loaded.
- **Bug**: the beat dropdown kept showing a label from the previous script. Now reset explicitly.
- **Bug**: loading an episode and saving it again silently dropped its `intro`/`outro`/`fps`/music/voice settings,
  and the script text could not express a `front` prop or an `[x, y]` focus. Settings are carried through, and the
  script format gained both (round-trip is asserted in the schema self-test).
- **Bug**: the preview's cache key sorted the cast alphabetically, so the preview could place hosts left/right
  differently from the real render. Found with a speaker named ZOE. Fixed.

### 11. Launchers — PASS
- `setup.bat`: ran start to finish, exit 0 (packages, assets, 7/7 self-tests).
- `render.bat episodes\cloud_scandal.json --frame 21.5`: wrote the PNG, exit 0.
- `verify.bat`: launches the verifier correctly (it was the run that hit the out-of-memory incident above; the
  35/35 run was the same command started directly).
- `run_ui.bat`: its server command is the one the browser test used. The delayed "open browser" line was tested on
  its own with a harmless echo. The file as a whole was not launched by double-click during testing.

### 12. Known limits (the deliberate shortcuts are marked `NOTE:` in the code)
- ElevenLabs / OpenAI adapters are untested hooks (no API keys were available).
- Only Edge TTS gives real word timing; other engines spread words across each line by length.
- Camera is crop + enlarge of the finished picture: no parallax between layers, slight softness above ~1.5x zoom.
- One process, one core for drawing. About 1.5-2 minutes per 30 s of video on the test machine while it was under load.
- A WebUI render runs inside the page request: clicking around cancels it (ffmpeg is cleaned up).
- Pixel constants (edge wobble, shadows) are tuned for 1080p-class frames.
- The music bed is synthesized placeholder music.
