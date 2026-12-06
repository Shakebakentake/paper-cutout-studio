# Paper Cutout Studio

Turn a sarcastic two-host script into a papercut-style animated video — 9:16 Shorts or 16:9 — entirely on your own PC.
Python draws the frames, FFmpeg encodes them. No GPU, no account, no paid service.

<p align="center">
  <img src="docs/demo.gif" width="250" alt="Five seconds of the sample episode: two paper-cutout news hosts, word-by-word captions">
  &nbsp;&nbsp;
  <img src="docs/frame_16x9.jpg" width="520" alt="A 16:9 frame of the sample episode">
</p>

## Contents

- [What it does](#what-it-does)
- [Example output](#example-output)
- [What you need](#what-you-need)
- [Install, step by step](#install-step-by-step)
- [All commands](#all-commands)
- [The WebUI](#the-webui)
- [Writing a script](#writing-a-script)
- [episode.json reference](#episodejson-reference)
- [Your own characters, props, sets, music and fonts](#your-own-characters-props-sets-music-and-fonts)
- [Voices](#voices)
- [How it works](#how-it-works)
- [Verification](#verification)
- [Troubleshooting](#troubleshooting)
- [Project layout](#project-layout)
- [Known limits](#known-limits)
- [Licence](#licence)

## What it does

- **Layered paper cutouts.** Characters, props and sets are SVG or PNG layers. The renderer adds paper grain,
  slightly wavering hand-cut edges and a baked drop shadow under every piece.
- **Stop-motion feel.** The scene is redrawn 12 times a second inside a 30 or 60 fps video, with a grain that
  shifts on every step.
- **Spring physics.** Bodies lean, hop and bob on damped springs; heads tilt a beat later. The camera eases
  with the same springs.
- **Automatic lip-sync.** Mouth shapes and eyebrow height follow the loudness of the voice, on the speaker only.
- **Four emotions.** `deadpan`, `smug`, `panicked`, `shocked` each change eyes, brows, mouth, posture and delivery.
- **Kinetic captions.** Every word pops in on its own cutout label exactly when it is spoken.
- **Music that ducks.** A background bed drops under the dialogue and comes back in the pauses.
- **Pluggable voices.** Free online neural voices by default, offline Windows voices as a fallback, hooks for
  ElevenLabs and OpenAI.
- **A local WebUI.** Paste a script, choose who plays each speaker, preview any frame, batch-render.
- **Self-checking.** One command renders the sample and inspects the MP4 with ffprobe (sync, captions, loudness).

## Example output

Six frames pulled from the rendered 9:16 sample (`episodes/cloud_scandal.json`, 30 seconds):

![Six frames from the 9:16 sample video](docs/sample.jpg)

The same episode rendered 16:9:

![Six frames from the 16:9 sample video](docs/sample_16x9.jpg)

The two placeholder hosts in all four emotions, the three props and the set in both formats:

![Cast sheet: two hosts in four emotions, three props, two set formats](docs/cast_sheet.jpg)

## What you need

| Need | Notes |
|---|---|
| Windows 10 or 11 | The launchers are `.bat` files. macOS and Linux: see [below](#macos-and-linux-untested) |
| Python 3.10 or newer | Developed and tested on 3.13 |
| FFmpeg and ffprobe on your PATH | Any recent build |
| Git | Only to download the code; you can use the ZIP download instead |
| Internet | For the one-time package install and for the default voices |
| About 1 GB of free RAM and 1 GB of disk | No GPU needed |

## Install, step by step

### 1. Install Python, FFmpeg and Git

Open **PowerShell** and run these three commands. Skip any you already have.

```powershell
winget install --id Python.Python.3.13 -e
```

```powershell
winget install --id Gyan.FFmpeg -e
```

```powershell
winget install --id Git.Git -e
```

**Close PowerShell and open a new one**, so the new programs are found. Check them:

```powershell
python --version
```

```powershell
ffmpeg -version
```

### 2. Download the code

```powershell
git clone https://github.com/Shakebakentake/paper-cutout-studio.git
```

```powershell
cd paper-cutout-studio
```

No Git? On the GitHub page choose **Code → Download ZIP**, unzip it, and open PowerShell in that folder.
Keep the folder path short (for example `C:\paper-cutout-studio`): Windows limits paths to 260 characters.

### 3. Run setup

```powershell
.\setup.bat
```

This creates a private Python environment in `.venv`, installs the five packages from `requirements.txt`,
generates the placeholder art and music, and runs the self-tests. It takes a few minutes and ends with
`Setup OK`.

### 4. Make your first video

```powershell
.\render.bat
```

The 30-second sample appears as `output\cloud_scandal_9x16.mp4` after one to two minutes.

### 5. Open the WebUI

```powershell
.\run_ui.bat
```

Your browser opens http://localhost:8501. Close the PowerShell window to stop it.

### Manual install (what setup.bat does)

```powershell
py -3 -m venv .venv
```

```powershell
.venv\Scripts\python -m pip install -r requirements.txt
```

```powershell
.venv\Scripts\python make_assets.py
```

```powershell
.venv\Scripts\python -m papercut.verify --quick
```

### macOS and Linux (untested)

```
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
python make_assets.py
python -m papercut.verify --quick
python -m streamlit run app.py
python -m papercut.render episodes/cloud_scandal.json
```

Captions and lettering inside SVG art use Impact or DejaVu Sans Bold when installed. Put any bold `.ttf` in
`assets/fonts` to choose the font yourself. The offline `sapi` voice exists only on Windows.

### Update and uninstall

```powershell
git pull
```

```powershell
.\setup.bat
```

To uninstall, delete the folder. Nothing is installed outside it.

## All commands

Run these in PowerShell from the project folder.

| Command | What it does |
|---|---|
| `.\setup.bat` | Create `.venv`, install packages, generate placeholder art, run the self-tests |
| `.\run_ui.bat` | Start the WebUI at http://localhost:8501 |
| `.\render.bat` | Render the bundled sample to `output\` |
| `.\render.bat episodes\my_show.json` | Render one episode |
| `.\render.bat episodes\a.json episodes\b.json` | Batch: render several episodes |
| `.\render.bat episodes\*.json --format both` | Every episode, as a Short and as landscape |
| `.\render.bat episodes\my_show.json --frame 12.5` | Write one preview PNG at 12.5 seconds instead of a video |
| `.\verify.bat` | Self-tests, then render the sample in both formats and inspect the MP4s |
| `.\verify.bat --quick` | Self-tests only, no video |
| `.\verify.bat episodes\my_show.json --format 9:16` | Render and inspect your own episode |
| `.venv\Scripts\python make_assets.py` | Regenerate the placeholder hosts, props, set and music bed |
| `.venv\Scripts\python -m papercut.schema` | Self-test one module (also: `audio`, `assets`, `tts`, `timeline`, `captions`) |

Options for `render.bat`:

| Option | Values | Meaning |
|---|---|---|
| `--format` | `9:16`, `16:9`, `both` | Override the episode's format |
| `--tts` | `auto`, `edge`, `sapi`, `mumble`, `elevenlabs`, `openai` | Override the voice engine |
| `--out` | a folder | Where to write (default `output\`) |
| `--frame` | seconds | Write a single PNG at that time |

`verify.bat` accepts `--format`, `--tts` and `--quick`.

Examples:

```powershell
.\render.bat episodes\cloud_scandal.json --format 16:9 --tts sapi
```

```powershell
.\render.bat episodes\cloud_scandal.json --format both --tts mumble --frame 3 --out output\frames
```

Videos are named `output\<title>_9x16.mp4` and `output\<title>_16x9.mp4`.

## The WebUI

**1 · Script & cast** — paste a script, or load a saved episode. Every speaker name gets a picker for the
character that plays it. Errors are listed with their line numbers. *Save episode* writes
`episodes\<title>.json`.

![WebUI tab 1: script editor and cast pickers](docs/ui_script.png)

**2 · Preview frames** — drag the time slider or jump to a beat to see the exact frame, in either format.
*Draft* timing is instant; *Real voices* runs the voice engine once and caches it.

![WebUI tab 2: frame preview with per-host state](docs/ui_preview.png)

**3 · Batch render** — tick episodes and formats, press *Render*. Each video is checked with ffprobe when it
finishes. Leave the page alone while it renders: clicking around cancels the render.

![WebUI tab 3: batch render with verification result](docs/ui_batch.png)

## Writing a script

One line per beat. Only the name and the line are required. Lines starting with `#` are comments.

```text
BRENDA (deadpan): Breaking news. Our entire cloud was one laptop.
CHAD (panicked): Under a desk! Named Kevin!
```

| Tag | Meaning |
|---|---|
| `(emotion)` | `deadpan`, `smug`, `panicked` or `shocked`. Default `deadpan` |
| `[zoom 1.3]` | Camera zoom for this beat: 1 is wide, up to 3 |
| `[focus chad]` | What the camera centres on: a speaker, `center` (both hosts), `board`, or a point such as `[focus 0.3 0.4]` |
| `[pan 0.05 0]` | Slow drift during the beat, as a fraction of the frame. Needs a zoom above 1 |
| `[prop trophy]` | Show a prop on the board |
| `[prop trophy 0.5 0.58 1 -5]` | Prop with position x, y (0 to 1 inside the board), scale and rotation |
| `[prop trophy 0.5 1.5 0.6 0 front]` | End with `front` to draw the prop in front of the desk |
| `[react shocked]` | The other host's reaction during this line |
| `[pause 0.8]` | Silence after the line: the punchline pause |

A punchline with a pause and a reaction:

```text
BRENDA (deadpan) [zoom 1.35] [focus brenda]: The laptop is named Kevin?
CHAD (smug) [zoom 1.5] [focus chad] [react shocked] [pause 1.2]: No. The desk.
```

Props that stay up across beats (list the same prop on each beat it should stay for):

```text
BRENDA (deadpan) [prop error_404 0.5 0.58 1 4]: Four hundred million users lost everything.
CHAD (panicked) [zoom 1.2] [focus chad] [prop error_404 0.5 0.58 1 4]: It was only asleep!
BRENDA (smug) [prop laptop_cloud 0.3 0.6 0.85 -5] [prop error_404 0.72 0.58 0.8 6]: Naturally.
```

The complete bundled sample:

```text
BRENDA (deadpan) [prop laptop_cloud 0.5 0.58 1 -3]: Breaking news. Tech giant Blorp admits its entire cloud is one laptop.
CHAD (panicked) [zoom 1.35] [focus chad] [prop laptop_cloud 0.5 0.58 1 -3] [pause 0.5]: Under a desk! Named Kevin!
BRENDA (deadpan) [zoom 1.35] [focus brenda] [prop laptop_cloud 0.5 0.58 1 -3]: The laptop is named Kevin?
CHAD (smug) [zoom 1.5] [focus chad] [prop laptop_cloud 0.5 0.58 1 -3] [pause 1.2]: No. The desk.
BRENDA (deadpan) [prop error_404 0.5 0.58 1 4]: Four hundred million users lost everything when the laptop went to sleep.
CHAD (panicked) [zoom 1.2] [focus chad] [prop trophy 0.5 0.58 1 0]: But we won Most Secure Company!
BRENDA (smug) [zoom 1.4] [focus brenda] [pan 0.05 0] [prop trophy 0.5 0.58 1 0] [pause 0.6]: You gave that award to yourselves.
CHAD (shocked) [zoom 1.3] [focus chad] [prop trophy 0.5 0.58 1 0] [pause 1.1]: And it was a very close vote!
BRENDA (deadpan) [prop laptop_cloud 0.3 0.6 0.85 -5] [prop error_404 0.72 0.58 0.8 6]: Service will return as soon as someone finds the charger.
```

Rule of thumb for length: about 2.6 spoken words per second, plus your pauses.

## episode.json reference

The WebUI saves scripts as JSON in `episodes\`. You can also write them by hand:

```json
{
  "title": "Desk Named Kevin",
  "format": "9:16",
  "fps": 30,
  "step_fps": 12,
  "music": "auto",
  "music_gain": 0.5,
  "tts": "auto",
  "intro": 0.8,
  "outro": 1.6,
  "cast": {
    "brenda": {"preset": "brenda"},
    "chad": {"preset": "chad", "voice": {"edge": "en-GB-RyanNeural"}}
  },
  "beats": [
    {
      "speaker": "brenda",
      "emotion": "deadpan",
      "text": "The laptop is named Kevin?",
      "camera": {"zoom": 1.35, "focus": "brenda"},
      "props": [{"id": "laptop_cloud", "x": 0.5, "y": 0.58, "rot": -3}]
    },
    {
      "speaker": "chad",
      "emotion": "smug",
      "listener_emotion": "shocked",
      "text": "No. The desk.",
      "camera": {"zoom": 1.5, "focus": "chad", "pan": [0.03, 0]},
      "props": [{"id": "laptop_cloud", "x": 0.5, "y": 0.58, "rot": -3}],
      "pause_after": 1.2
    }
  ]
}
```

Top level:

| Field | Default | Meaning |
|---|---|---|
| `title` | `untitled` | Also the output file name |
| `format` | `9:16` | `9:16` (1080x1920) or `16:9` (1920x1080) |
| `fps` | `30` | 24, 25, 30, 50 or 60 |
| `step_fps` | `12` | Animation steps per second: the stop-motion feel. Set it equal to `fps` for smooth motion |
| `set` | `newsroom` | A folder in `assets\sets` |
| `music` | `auto` | `auto` (the bundled bed), a file path, or `null` for none |
| `music_gain` | `0.5` | 0 to 2 |
| `tts` | `auto` | Voice engine, see [Voices](#voices) |
| `intro`, `outro` | `0.4`, `0.8` | Seconds of silence before the first and after the last line |
| `gap` | `0.12` | Seconds between lines |
| `cast` | required | Speaker id → `{"preset": "<character folder>"}`, optionally with `"voice"` |
| `beats` | required | The lines, in order |

Each beat:

| Field | Default | Meaning |
|---|---|---|
| `speaker` | required | An id from `cast` |
| `text` | required | What they say |
| `emotion` | `deadpan` | `deadpan`, `smug`, `panicked`, `shocked` |
| `listener_emotion` | none | Emotion the other hosts switch to during this line |
| `camera.zoom` | `1.0` | 1 to 3 |
| `camera.focus` | `center` | `center`, `board`, a cast id, or `[x, y]` |
| `camera.pan` | `[0, 0]` | Drift over the beat, as fractions of the frame |
| `props` | `[]` | List of `{"id", "x", "y", "scale", "rot", "z"}`; `z` is `back` or `front` |
| `pause_after` | `0` | Seconds of silence after the line |

Mistakes are reported all at once, for example
`beats[3].emotion: 'angry' is not one of ('deadpan', 'smug', 'panicked', 'shocked')`.

## Your own characters, props, sets, music and fonts

**Characters** live in `assets\characters\<name>\` as `character.svg` plus `character.json`. In the SVG, every
top-level `<g id="...">` is one separately cut piece of paper:

| Layer id | Needed | Purpose |
|---|---|---|
| `body` | yes | Torso; turns around the `pivot` point |
| `head` | yes | Head; turns around the `neck` point |
| `eyes_deadpan`, `eyes_smug`, `eyes_panicked`, `eyes_shocked` | no | Eyes per emotion |
| `eyes_blink` | no | Shown for an instant every few seconds |
| `brows_<emotion>` | no | Eyebrows per emotion; they also bounce with the voice |
| `mouth_<emotion>` | no | Resting mouth per emotion |
| `mouth_mid`, `mouth_open` | no | Talking mouths, chosen by loudness |

```json
{
  "name": "Brenda Byte",
  "pivot": [300, 880],
  "neck": [302, 540],
  "accent": "#ff9f43",
  "voices": {"edge": "en-US-AriaNeural", "sapi": "Microsoft Zira Desktop", "openai": "nova", "elevenlabs": ""}
}
```

`pivot` and `neck` are in the SVG's own units. `accent` colours the caption label of the word being spoken.
Draw hosts facing right; whoever stands on the right is mirrored automatically.

Prefer PNG? Put same-size transparent PNGs named like the layers (`body.png`, `head.png`, `mouth_open.png`, …)
in `assets\characters\<name>\character\`.

**Props** are single files: `assets\props\<id>.svg` or `.png`. **Sets** are `assets\sets\<name>\9x16.svg` and
`16x9.svg`; layers whose id starts with `back` go behind the hosts, `front` in front. Grain, hand-cut edges and
shadows are added for you, so draw flat shapes.

**Text inside SVGs** only sees Impact, Arial Black and the fonts in `assets\fonts`. For other lettering, convert
the text to paths in your editor. A font dropped into `assets\fonts` also becomes the caption font.

**Music**: put a track in the project and set `"music": "assets/music/mytrack.mp3"`.

`make_assets.py` shows how the placeholder art is built; run it again to restore the originals.

## Voices

| Engine | Needs | Word timing | Notes |
|---|---|---|---|
| `edge` | Internet | Exact | Free Microsoft neural voices through the `edge-tts` package |
| `sapi` | Windows | Estimated | Built-in offline voices |
| `mumble` | Nothing | Exact | Robot gibberish for instant drafts and tests |
| `elevenlabs` | `ELEVENLABS_API_KEY` and a voice id in `character.json` | Estimated | Untested |
| `openai` | `OPENAI_API_KEY` | Estimated | Untested |
| `auto` | — | — | Tries `edge`, then `sapi`, then `mumble` |

List the available voices:

```powershell
.venv\Scripts\python -m edge_tts --list-voices
```

```powershell
Add-Type -AssemblyName System.Speech; (New-Object System.Speech.Synthesis.SpeechSynthesizer).GetInstalledVoices().VoiceInfo.Name
```

Give a host another voice in `character.json` (`"voices"`), or per episode in the cast:
`"chad": {"preset": "chad", "voice": {"edge": "en-GB-RyanNeural"}}`.

Set an API key for the current PowerShell window:

```powershell
$env:OPENAI_API_KEY = "your key"
```

Optional: `OPENAI_TTS_MODEL` (default `gpt-4o-mini-tts`) and `ELEVENLABS_MODEL` (default `eleven_multilingual_v2`).
To add another engine, write one function in `papercut\tts.py` and register it in `ADAPTERS`.

Voice clips are cached in `.cache`, so re-rendering the same lines is instant and works offline.

**Read this before you publish videos.** `edge-tts` is an unofficial client for Microsoft Edge's online read-aloud
service. Microsoft does not offer that service as a public API. It can change or stop without notice, and the terms
for using those voices in published or monetised videos are not spelled out. For commercial work, use a voice
service whose licence you have checked. Your script text is sent to whichever online voice service you choose.

## How it works

```
episode.json or pasted script
        │  schema.py     validate, fill defaults, parse the plain-text script
        ▼
   timeline.py  ◄── tts.py (voice clips, cached)  ◄── audio.py (decode, trim, loudness)
        │  beat times, word times, loudness per host, spring tracks, camera, prop cues, voice track
        ▼
   render.py    ◄── assets.py (SVG/PNG → hand-cut wobble → grain → shadows)  ◄── captions.py (word labels)
        │  one scene per animation step + captions at full frame rate → raw frames on a pipe
        ▼
   ffmpeg: H.264 video + voice + music through a sidechain compressor (ducking) → MP4
        ▼
   verify.py: ffprobe, full decode, frame comparison, caption / lip / audio sync, loudness
```

- Frames are composited with Pillow and piped straight into a single FFmpeg process, which also mixes the audio.
  There are no intermediate image files and audio and video cannot drift apart.
- A pose is only sampled `step_fps` times a second and held, which gives the stop-motion look and makes rendering
  faster. Captions are drawn on top at the full frame rate so word timing stays tight.
- Motion comes from damped springs chasing targets set by each emotion, kicked when a line starts and driven by the
  speaker's loudness. Props and caption words use the same spring maths to pop in.
- Lip-sync is the loudness envelope of each host's own voice clips, mapped to three mouth shapes.

## Verification

```powershell
.\verify.bat
```

runs every module's self-test, renders the sample in both formats and inspects each MP4:

```
== end-to-end render, 9:16
  rendered cloud_scandal_9x16.mp4: 29.96s of video in 77s, voices: edge
  [PASS] ffprobe: video stream: h264 1080x1920 yuv420p 30/1 fps, 899 frames
  [PASS] ffprobe: audio stream: aac 48000 Hz, 2 ch
  [PASS] ffprobe: video, audio and timeline lengths agree: video 29.967s / audio 29.958s / timeline 29.958s
  [PASS] plays: full decode with zero errors: clean
  [PASS] sync: audio in the file lines up with the timeline: offset +8 ms (limit: one frame)
  [PASS] sync: the file's loudness follows the scripted dialogue: correlation with the voice track 0.95
  [PASS] keyframes: dimensions: 6 frames, all 1080x1920
  [PASS] keyframes: not blank: pixel std-dev 63+
  [PASS] keyframes: file frames match the renderer at the same instant: PSNR 35.9-37.9 dB from 3.4s to 29.6s (no drift)
  [PASS] sync: caption words appear when they are spoken (+-2 frames): 10/10 sampled words
  [PASS] lip-sync: mouth flaps follow the voice peaks: mouth-open vs loudness correlation 0.64 over 284 steps
  [PASS] mix: music ducks under dialogue: bed plays at 31% of its level while someone speaks
  [PASS] mix: loudness suits YouTube (about -14 LUFS, no clipping): -15.1 LUFS integrated, true peak -0.9 dBFS
  [PASS] sample: runs about 30 seconds: 29.96s
```

Contact sheets of the checked frames are written to `output\_test\`, and the full result to
`output\verify_report.json`. [BUILD_LOG.md](BUILD_LOG.md) records how each module was tested and what was fixed.

## Troubleshooting

| Symptom | Fix |
|---|---|
| `ffmpeg was not found on PATH` | `winget install --id Gyan.FFmpeg -e`, then open a **new** terminal |
| `python` is not recognized | Install Python (step 1) and open a new terminal |
| Voices sound like Windows Zira or David, or like a robot | The online voices were unreachable. The console prints `[tts] edge unavailable`. Reconnect and render again |
| Captions slightly early or late | Only `edge` gives exact word timing. Other engines spread words evenly over each line |
| Render is slow | It is CPU and RAM bound. Close other heavy apps. Typical: 1 to 2 minutes per 30 seconds of video |
| `memory allocation of … bytes failed` | Windows ran out of memory because another big job is running. Close it and render again; nothing is corrupted |
| `DLL load failed … The filename or extension is too long` | The project sits in a very deep folder. Move it somewhere short like `C:\paper-cutout-studio`, delete `.venv`, run `setup.bat` |
| Moved or renamed the folder and nothing starts | Delete `.venv` and run `setup.bat` again |
| Port 8501 already in use | Close the other window, or change `port` in `.streamlit\config.toml` |
| Video too quiet or too loud next to other Shorts | Change the gain in `MASTER` at the top of `papercut\audio.py`. `verify.bat` prints the loudness (target about -14 LUFS) |
| A host's head floats or detaches | Fix `neck` and `pivot` in its `character.json` |
| Want to free disk space | Delete the `.cache` folder (cached voice clips); it is rebuilt on the next render |
| Anything else | Run `.\verify.bat --quick`: it names the failing module |

## Project layout

```
app.py                 WebUI (Streamlit)
make_assets.py         generates the placeholder hosts, props, set and music bed
papercut/schema.py     episode.json rules, script parser, stage layout per format
papercut/assets.py     SVG/PNG → paper sprites (grain, hand-cut edges, baked shadows)
papercut/tts.py        voice engines and their cache
papercut/audio.py      decode, loudness envelopes, music bed, ducking mix
papercut/timeline.py   beat timing, springs, lip-sync, camera, prop cues
papercut/captions.py   word-by-word cutout labels
papercut/render.py     frame renderer, FFmpeg encode, command line
papercut/verify.py     self-tests and ffprobe checks
assets/                characters, props, sets (and your fonts and music)
episodes/              episode.json files
output/                rendered videos (not in the repository)
setup.bat  run_ui.bat  render.bat  verify.bat
```

A shorter plain-English guide is in [README_START_HERE.md](README_START_HERE.md).

## Known limits

- Tested on Windows 11 only. macOS and Linux should work with the manual commands but are untested.
- The ElevenLabs and OpenAI voice adapters are untested.
- Only the `edge` and `mumble` engines give exact word timing; others estimate it per line.
- The camera crops and enlarges the finished picture: there is no parallax between layers, and zooms above about
  1.5x soften slightly.
- Rendering uses one CPU core for drawing.
- A WebUI render stops if you click elsewhere on the page while it runs.
- Sizes of edge wobble and shadows are tuned for 1080p-class frames.
- The bundled music bed is synthesized placeholder music.

## Licence

MIT, see [LICENSE](LICENSE). It covers the code, the placeholder characters, props and set, the sample script and
the synthesized music bed.

Dependencies are installed by `setup.bat`, not bundled, and keep their own licences: Pillow (MIT-CMU), NumPy
(BSD-3-Clause), resvg-py (MIT), Streamlit (Apache-2.0) and edge-tts (LGPL-3.0). FFmpeg is installed separately
under its own licence (LGPL or GPL, depending on the build).
