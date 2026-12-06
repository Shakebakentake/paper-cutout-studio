# Paper Cutout Studio — start here

Turns a sarcastic two-host script into a papercut-style animated video (9:16 Shorts or 16:9), fully on your PC:
layered paper cutouts with real drop shadows and grain, stop-motion stepping, springy bobbing, mouths that flap to the
voice, word-by-word cutout captions, and a music bed that ducks under the dialogue.

## 1. Setup (one command)

Double-click **`setup.bat`** (or run it in a terminal). It creates a private Python environment in `.venv`, installs
the packages, generates the placeholder art and runs the self-tests. Takes a few minutes the first time.

You need: Windows 10/11, **Python 3.10+** (python.org) and **FFmpeg** on your PATH (`winget install Gyan.FFmpeg`).

## 2. Make a video

| You want | Do this |
|---|---|
| The WebUI | double-click **`run_ui.bat`** → opens http://localhost:8501 |
| The 30-second sample, no UI | **`render.bat`** → `output\cloud_scandal_9x16.mp4` |
| Batch from the terminal | `render.bat episodes\*.json --format both` |
| One preview frame | `render.bat episodes\cloud_scandal.json --frame 12.5` |
| Prove everything works | **`verify.bat`** (self-tests + renders both formats + inspects them with ffprobe) |

In the WebUI: **tab 1** paste a script and pick which host plays each speaker, then *Save episode*.
**Tab 2** drag the time slider to preview any frame (Draft timing is instant; Real voices runs TTS once).
**Tab 3** tick episodes and formats and hit *Render*. Don't click around while it renders — that cancels it.

## 3. Writing a script

One line per beat. Only the name and the line are required:

```
BRENDA (deadpan) [prop laptop_cloud]: Breaking news. Our entire cloud was one laptop.
CHAD (panicked) [zoom 1.35] [focus chad] [pause 0.6]: Under a desk! Named Kevin!
BRENDA (smug) [zoom 1.4] [focus brenda] [react shocked]: The desk is named Kevin.
```

| Tag | Meaning |
|---|---|
| `(emotion)` | `deadpan`, `smug`, `panicked` or `shocked` — changes face, pose, voice pace |
| `[zoom 1.3]` | camera zoom for this beat (1 = wide, up to 3) |
| `[focus chad]` | what the camera centres on: a speaker, `center` (both hosts), `board`, or a point like `[focus 0.3 0.4]` |
| `[pan 0.05 0]` | slow drift during the beat (fraction of the frame; needs zoom above 1) |
| `[prop trophy 0.5 0.58 1 -5]` | show a prop on the board: id, then optional x, y (0–1 inside the board), scale, rotation. End with `front` to put it in front of the desk |
| `[react shocked]` | the *other* host's reaction during this line |
| `[pause 0.8]` | silence after the line — the punchline pause |

The same thing as JSON is `episodes\cloud_scandal.json`; every field is listed in `papercut\schema.py`
(`DEFAULTS`, `BEAT_DEFAULTS`). Top-level knobs worth knowing: `format`, `fps` (30/60), `step_fps` (12 = stop-motion feel),
`music` (`"auto"`, a file path, or `null`), `music_gain`, `tts`, `intro`, `outro`, `gap`.

## 4. Your own art, voices and music

- **Characters** live in `assets\characters\<name>\`: `character.svg` + `character.json`. In the SVG every top-level
  `<g id="...">` is one piece of paper. Needed: `body`, `head`. Optional overlays, swapped automatically:
  `eyes_<emotion>`, `eyes_blink`, `brows_<emotion>`, `mouth_<emotion>` (resting), `mouth_mid`, `mouth_open`.
  Prefer PNG? Put same-size transparent PNGs named like the layers in `assets\characters\<name>\character\`.
  `character.json` holds `pivot` (hips) and `neck` in SVG units, the caption `accent` colour and the voices.
  Draw hosts facing right; whoever stands on the right is mirrored for you.
- **Props**: `assets\props\<id>.svg` or `.png`. **Sets**: `assets\sets\<name>\9x16.svg` and `16x9.svg`; groups named
  `back…` go behind the hosts, `front…` in front. Grain, hand-cut edges and shadows are added for you.
- **Text inside SVGs** only sees Impact / Arial Black and fonts in `assets\fonts`. For other lettering, convert the
  text to paths in your editor. A font dropped into `assets\fonts` also becomes the caption font.
- **Music**: put a track anywhere in the folder and set `"music": "assets/music/mytrack.mp3"`.
- **Voices** (`"tts"` or the WebUI sidebar): `edge` (free Microsoft neural voices, needs internet, exact word
  timing), `sapi` (built-in Windows voices, offline), `mumble` (instant robot gibberish for drafts),
  `elevenlabs` / `openai` (set `ELEVENLABS_API_KEY` / `OPENAI_API_KEY`; ElevenLabs also needs a voice id in
  `character.json`). `auto` tries edge → sapi → mumble. To add an engine, write one function in `papercut\tts.py`
  and add it to `ADAPTERS`.

## 5. Troubleshooting

| Symptom | Fix |
|---|---|
| `ffmpeg was not found on PATH` | `winget install Gyan.FFmpeg`, then open a **new** terminal |
| Voices sound like Windows Zira/David, or like a robot | Edge TTS was unreachable (offline or blocked). The console prints `[tts] edge unavailable`. Reconnect and render again |
| Captions slightly early/late | Only `edge` gives real word timing. Other engines spread words evenly over each line |
| Render is slow | It is CPU + RAM bound. Close other heavy apps. Typical: 1–2 minutes per 30 s of video |
| Crash with `memory allocation of … bytes failed` | Windows ran out of memory, usually because another big job is running. Close it (or wait for it) and render again — nothing is corrupted |
| Moved or renamed the folder and nothing starts | Delete `.venv` and run `setup.bat` again |
| `DLL load failed … The filename or extension is too long` | The project sits in a very deep folder (Windows' 260-character limit). Move it somewhere short like `C:\papercut`, delete `.venv`, run `setup.bat` |
| Video is too quiet or too loud next to other Shorts | Change the gain in `MASTER` at the top of `papercut\audio.py`. `verify.bat` prints the loudness (target about -14 LUFS) |
| Port 8501 already in use | Close the other Streamlit window, or change `port` in `.streamlit\config.toml` |
| Changed art but the video looks the same | Voices are cached in `.cache`; art is not. Re-run `make_assets.py` only if you want the placeholders back |
| A host's head floats or detaches | Fix `neck` / `pivot` in its `character.json` (SVG units) |
| Anything else | Run `verify.bat` — it names the failing module. Then check `BUILD_LOG.md` |

## 6. What is where

```
app.py             WebUI (Streamlit)
make_assets.py     regenerates the placeholder hosts, props, set and music bed
papercut\schema.py     episode.json rules, script parser, stage layouts per format
papercut\assets.py     SVG/PNG -> paper sprites (grain, hand-cut edges, baked shadows)
papercut\tts.py        voice adapters + cache
papercut\audio.py      decode, loudness envelopes, music bed, ducking mix
papercut\timeline.py   beat timing, springs, lip-sync, camera, prop cues
papercut\captions.py   word-by-word cutout labels
papercut\render.py     frame renderer, ffmpeg encode, command line
papercut\verify.py     self-tests + ffprobe checks
episodes\          your episode.json files        output\   rendered videos
```

Not tested: the ElevenLabs and OpenAI adapters (no API keys were available) — they are short hooks written
from the public API docs.
