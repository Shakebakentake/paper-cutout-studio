"""Paper Cutout Studio - local WebUI: paste a script, pick hosts, preview frames, batch-render.

Start it with run_ui.bat (or: .venv\\Scripts\\python -m streamlit run app.py).
"""
import json
import time

import streamlit as st

from papercut import render, schema, verify
from papercut.schema import ASSETS, LAYOUT, ROOT

EPISODES, OUTPUT = ROOT / "episodes", ROOT / "output"
VOICES = {"auto": "Auto: Edge, else Windows, else draft", "edge": "Edge neural voices (online, free)",
          "sapi": "Windows voices (offline)", "mumble": "Draft mumble (instant, offline)",
          "elevenlabs": "ElevenLabs (needs ELEVENLABS_API_KEY)", "openai": "OpenAI (needs OPENAI_API_KEY)"}
STARTER = """# One line per beat:  NAME (emotion) [tags]: what they say
# emotions: deadpan, smug, panicked, shocked
# tags: [zoom 1.3] [focus name|center|board] [pan dx dy] [prop id x y scale rot front] [react emotion] [pause 0.8]
BRENDA (deadpan) [prop laptop_cloud]: Breaking news. Our entire cloud was one laptop.
CHAD (panicked) [zoom 1.35] [focus chad] [prop laptop_cloud] [pause 0.6]: Under a desk! Named Kevin!
BRENDA (smug) [zoom 1.4] [focus brenda] [react shocked]: The desk is named Kevin."""

st.set_page_config(page_title="Paper Cutout Studio", page_icon=":scissors:", layout="wide")


def table(rows):
    """Markdown table from a list of dicts. (st.dataframe would load pandas + pyarrow just for this, and pyarrow's
    DLLs fail to load when the project sits in a very long Windows path.)"""
    head = list(rows[0])
    cell = lambda v: str(v).replace("|", "/")
    lines = ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    lines += ["| " + " | ".join(cell(r[h]) for h in head) + " |" for r in rows]
    return chr(10).join(lines)


def saved():
    return sorted(p.name for p in EPISODES.glob("*.json"))


def load_into_editor():
    name = st.session_state.load_pick
    if name != "(new script)":
        ep = schema.load(EPISODES / name)
        st.session_state.title, st.session_state.script = ep["title"], schema.to_script(ep)
        st.session_state.keep = {k: ep[k] for k in ("format", "fps", "step_fps", "set", "intro", "outro", "gap", "music")}
        st.session_state.voices = {cid: c["voice"] for cid, c in ep["cast"].items() if "voice" in c}
        for cid, c in ep["cast"].items():
            st.session_state[f"preset_{cid}"] = c["preset"]
    else:
        st.session_state.keep, st.session_state.voices = {}, {}


@st.cache_resource(max_entries=2, show_spinner="Building the stage (voices are cached after the first time)...")
def stage_for(ep_json, fmt, adapter):
    # NOTE: a Stage holds every sprite in RAM (~200 MB), so only the 2 most recent are kept
    return render.prepare(json.loads(ep_json), fmt, adapter)


if not schema.presets():
    st.error("No characters found in assets/characters. Run setup.bat (or: python make_assets.py) first.")
    st.stop()
st.session_state.setdefault("title", "My first short")
st.session_state.setdefault("script", STARTER)

with st.sidebar:
    st.header("Paper Cutout Studio")
    adapter = st.selectbox("Voice engine", list(VOICES), format_func=VOICES.get)
    use_music = st.checkbox("Music bed (ducks under dialogue)", True)
    music_gain = st.slider("Music level", 0.0, 1.5, 0.5, 0.05, disabled=not use_music)
    st.caption(f"Hosts: {', '.join(schema.presets())}")
    st.caption(f"Props: {', '.join(sorted(p.stem for p in (ASSETS / 'props').glob('*.*')))}")
    st.caption("Add your own art under assets/ - see README_START_HERE.md")


def music_for(current):
    """The sidebar switch turns music off; when on, an episode keeps its own track if it has one."""
    return (current or "auto") if use_music else None


tab_script, tab_preview, tab_batch = st.tabs(["1 · Script & cast", "2 · Preview frames", "3 · Batch render"])

# ---- 1. script and cast -------------------------------------------------------------------------------------------
ep, tl, problem = None, None, None
with tab_script:
    left, right = st.columns([3, 2])
    with left:
        st.selectbox("Start from", ["(new script)", *saved()], key="load_pick", on_change=load_into_editor)
        st.text_input("Title", key="title")
        st.text_area("Script", key="script", height=330)
    speakers = []
    for line in st.session_state.script.splitlines():       # speakers in order of appearance, before full validation
        m = schema.LINE.match(line.strip())
        if m and not line.strip().startswith("#") and m.group(1).lower() not in speakers:
            speakers.append(m.group(1).lower())
    with right:
        st.subheader("Cast")
        have, picks = schema.presets(), {}
        for n, cid in enumerate(speakers):
            default = cid if cid in have else have[n % len(have)]
            st.session_state.setdefault(f"preset_{cid}", default)
            picks[cid] = st.selectbox(f"{cid.upper()} is played by", have, key=f"preset_{cid}")
        if not speakers:
            st.info("Write a line like `BRENDA (deadpan): Hello.` to add a host.")
    try:
        keep = dict(st.session_state.get("keep", {}))     # settings of the loaded episode that the UI does not edit
        ep = schema.parse_script(st.session_state.script, picks, **{**keep, "music": music_for(keep.get("music"))},
                                 title=st.session_state.title.strip() or "untitled", tts=adapter, music_gain=music_gain)
        for cid, voice in st.session_state.get("voices", {}).items():
            if cid in ep["cast"]:
                ep["cast"][cid]["voice"] = voice
    except ValueError as e:
        problem = str(e)
    with left:
        if problem:
            st.error(problem)
        else:
            words = sum(len(b["text"].split()) for b in ep["beats"])
            st.success(f"{len(ep['beats'])} beats, {words} words - roughly {words / 2.6 + sum(b['pause_after'] for b in ep['beats']) + 2:.0f} s of video")
            if st.button("Save episode", type="primary"):
                EPISODES.mkdir(exist_ok=True)
                path = EPISODES / f"{render.slug(ep['title'])}.json"
                path.write_text(json.dumps(ep, indent=2), "utf-8")
                st.toast(f"Saved episodes/{path.name}")
            with st.expander("episode.json (what gets saved and rendered)"):
                st.json(ep, expanded=False)

# ---- 2. preview single frames --------------------------------------------------------------------------------------
with tab_preview:
    if not ep:
        st.warning("Fix the script on the first tab to preview it.")
    else:
        c1, c2 = st.columns(2)
        fmt = c1.radio("Format", list(LAYOUT), horizontal=True, key="preview_fmt")
        real = c2.radio("Timing", ["Draft (instant)", "Real voices"], horizontal=True,
                        help="Draft uses the offline mumble voice so previews are instant. Real voices runs your voice engine once and caches it.") == "Real voices"
        look = {k: ep[k] for k in ("cast", "beats", "fps", "step_fps", "set", "intro", "outro", "gap")}   # what the picture depends on
        try:
            _, tl, stage = stage_for(json.dumps(look), fmt, adapter if real else "mumble")   # keep cast order: it decides who stands left
        except Exception as e:
            tl = None
            st.error(f"Could not build the preview: {e}")
    if ep and tl:
        beats, dur = tl["beats"], float(tl["duration"])

        labels = [f"{i + 1} · {b['start']:.1f}s · {b['speaker'].upper()} ({b['emotion']}): {b['text'][:60]}" for i, b in enumerate(beats)]

        def jump():
            st.session_state.t = min(dur, beats[labels.index(st.session_state.beat_pick)]["start"] + 0.4)

        if st.session_state.get("beat_pick") not in labels:      # script changed since the last pick: reset the box
            st.session_state.beat_pick = labels[0]
        st.selectbox("Jump to beat", labels, key="beat_pick", on_change=jump)
        st.session_state.t = min(st.session_state.get("t", beats[0]["start"] + 0.4), dur)
        t = st.slider("Time (seconds)", 0.0, dur, key="t", step=1 / ep["step_fps"], format="%.2f")
        shot, facts = st.columns([2, 3] if fmt == "9:16" else [3, 2])
        frame = stage.frame(min(t, dur - 1e-3))
        shot.image(frame, width="stretch")
        on_screen = [tl["words"][i]["text"] for i in stage.caps.visible(t)]
        facts.markdown(
            f"**{frame.width}x{frame.height}** at **{t:.2f}s** of {dur:.1f}s  \n"
            f"Voices: `{'+'.join(tl['adapters'])}` · step {int(t * ep['step_fps'])} at {ep['step_fps']} fps inside {ep['fps']} fps  \n"
            f"Speaking: **{render.timeline.speaker_at(tl, t).upper()}** · caption: {' '.join(on_screen) or '-'}")
        facts.markdown(table([{"host": cid.upper(), "emotion": render.timeline.emotion_at(tl, cid, t),
                               "mouth": render.timeline.mouth_at(tl, cid, t) or "closed",
                               "lean (deg)": round(float(tl["tracks"][cid]["rot"][min(int(t * 120), tl["n"] - 1)]), 1)}
                              for cid in tl["cast"]]))

# ---- 3. batch render -----------------------------------------------------------------------------------------------
with tab_batch:
    names = saved()
    jobs = st.multiselect("Episodes to render", names, default=names[:1], help="Episodes saved on the first tab (the episodes/ folder)")
    fmts = st.multiselect("Formats", list(LAYOUT), default=["9:16"], format_func=lambda f: f + (" · Shorts" if f == "9:16" else " · landscape"))
    check = st.checkbox("Verify each video with ffprobe after rendering", True)
    # NOTE: the render runs inside this page request, so clicking around mid-render cancels it. Move to a job queue if that bites.
    if st.button(f"Render {len(jobs) * len(fmts)} video(s)", type="primary", disabled=not (jobs and fmts)):
        for name in jobs:
            for f in fmts:
                bar, t0 = st.progress(0.0, f"{name} · {f}: voices..."), time.time()
                try:
                    one = schema.load(EPISODES / name)
                    one.update(tts=adapter, music=music_for(one["music"]), music_gain=music_gain)
                    tick = lambda d, n, bar=bar, label=f"{name} · {f}": (d % 15 == 0 or d == n) and bar.progress(d / n, f"{label}: frame {d}/{n}")
                    one, tl, stage = render.prepare(one, f)
                    mp4 = render.encode(one, tl, stage, None, tick)
                    bar.progress(1.0, f"{name} · {f}: done in {time.time() - t0:.0f}s -> output/{mp4.name}")
                    if check:
                        with st.spinner("Verifying with ffprobe..."):
                            results = verify.check_video(mp4, one, tl, stage)
                        bad = [r for r in results if not r[1]]
                        (st.error if bad else st.success)(f"{len(results) - len(bad)}/{len(results)} checks passed" + "".join(f"\n- {n}: {d}" for n, _, d in bad))
                        with st.expander("Check details"):
                            st.markdown(table([{"check": n, "result": "PASS" if ok else "FAIL", "detail": d} for n, ok, d in results]))
                except Exception as e:
                    bar.empty()
                    st.error(f"{name} · {f} failed: {e}")
    videos = sorted(OUTPUT.glob("*.mp4"), key=lambda p: -p.stat().st_mtime)
    if videos:
        st.divider()
        pick = st.selectbox("Rendered videos (output/)", videos, format_func=lambda p: f"{p.name} · {p.stat().st_size / 1e6:.1f} MB")
        st.video(str(pick), width=340 if "9x16" in pick.name else 760)
