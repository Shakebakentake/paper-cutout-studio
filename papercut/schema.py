"""Episode schema: defaults, validation, the plain-text script parser, and per-format stage layouts."""
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"
EMOTIONS = ("deadpan", "smug", "panicked", "shocked")
TTS = ("auto", "edge", "sapi", "mumble", "elevenlabs", "openai")

# Stage layout per format. Everything is a fraction of canvas width (x) or height (y).
LAYOUT = {
    "9:16": dict(size=(1080, 1920), host_h=0.50, host_x=(0.265, 0.735), host_base=0.865,
                 board=(0.08, 0.06, 0.92, 0.355), desk=0.80, cap_y=0.745, cap_w=0.90, cap_size=0.048),
    "16:9": dict(size=(1920, 1080), host_h=0.80, host_x=(0.20, 0.80), host_base=0.925,
                 board=(0.345, 0.10, 0.655, 0.60), desk=0.80, cap_y=0.885, cap_w=0.52, cap_size=0.072),
}
DEFAULTS = dict(title="untitled", format="9:16", fps=30, step_fps=12, set="newsroom", music="auto",
                music_gain=0.5, tts="auto", intro=0.4, outro=0.8, gap=0.12)
BEAT_DEFAULTS = dict(emotion="deadpan", listener_emotion=None, camera={}, props=[], pause_after=0.0)
CAMERA_DEFAULTS = dict(zoom=1.0, focus="center", pan=[0.0, 0.0])
PROP_DEFAULTS = dict(x=0.5, y=0.58, scale=1.0, rot=0.0, z="back")
NAME = re.compile(r"^[\w-]+$")  # ids become file names: no slashes, no dots


def _is_num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def _pair(v):
    return isinstance(v, (list, tuple)) and len(v) == 2 and all(_is_num(n) for n in v)


def _art(kind, name):
    base = ASSETS / kind / str(name)
    return isinstance(name, str) and bool(NAME.match(name)) and (
        base.with_suffix(".svg").exists() or base.with_suffix(".png").exists() or base.is_dir())


def presets():
    """Names of the character presets on disk (assets/characters/<name>/character.json)."""
    return sorted(p.parent.name for p in (ASSETS / "characters").glob("*/character.json"))


def validate(ep):
    """Return a normalized copy of `ep` with defaults filled in. Raises ValueError listing every problem."""
    if not isinstance(ep, dict):
        raise ValueError("Invalid episode: expected a JSON object at the top level")
    errs = []
    out = {**DEFAULTS, **ep}

    def num(path, v, lo, hi):
        if not _is_num(v) or not lo <= v <= hi:
            errs.append(f"{path}: expected a number between {lo} and {hi}, got {v!r}")

    if out["format"] not in LAYOUT:
        errs.append(f"format: {out['format']!r} is not one of {list(LAYOUT)}")
    if out["fps"] not in (24, 25, 30, 50, 60):
        errs.append(f"fps: {out['fps']!r} is not one of 24, 25, 30, 50, 60")
    num("step_fps", out["step_fps"], 1, 60)
    num("music_gain", out["music_gain"], 0, 2)
    for k in ("intro", "outro", "gap"):
        num(k, out[k], 0, 10)
    if out["tts"] not in TTS:
        errs.append(f"tts: {out['tts']!r} is not one of {TTS}")
    if not (isinstance(out["set"], str) and NAME.match(out["set"]) and (ASSETS / "sets" / out["set"]).is_dir()):
        errs.append(f"set: no folder assets/sets/{out['set']}")
    if out["music"] not in (None, "", "auto") and not (
            isinstance(out["music"], str) and (ROOT / out["music"]).is_file()):
        errs.append(f"music: {out['music']!r} is not 'auto', null or an existing audio file")

    cast = {}
    if not isinstance(out.get("cast"), dict) or not out["cast"]:
        errs.append('cast: need at least one host, e.g. {"brenda": {"preset": "brenda"}}')
    else:
        for cid, c in out["cast"].items():
            c = {"preset": c} if isinstance(c, str) else dict(c) if isinstance(c, dict) else {}
            c.setdefault("preset", cid)
            ok = isinstance(c["preset"], str) and NAME.match(c["preset"])
            if not ok or not (ASSETS / "characters" / c["preset"] / "character.json").exists():
                errs.append(f"cast.{cid}.preset: no character preset assets/characters/{c['preset']} "
                            f"(have: {presets()})")
            cast[cid] = c

    beats = []
    if not isinstance(out.get("beats"), list) or not out["beats"]:
        errs.append("beats: need a non-empty list")
    else:
        for i, b in enumerate(out["beats"]):
            p = f"beats[{i}]"
            if not isinstance(b, dict):
                errs.append(f"{p}: expected an object")
                continue
            b = {**BEAT_DEFAULTS, **b}
            if b.get("speaker") not in cast:
                errs.append(f"{p}.speaker: {b.get('speaker')!r} is not in cast {sorted(cast)}")
            if not isinstance(b.get("text"), str) or not b["text"].strip():
                errs.append(f"{p}.text: missing or empty")
                b["text"] = ""
            for k in ("emotion", "listener_emotion"):
                if b[k] not in EMOTIONS and not (k == "listener_emotion" and b[k] is None):
                    errs.append(f"{p}.{k}: {b[k]!r} is not one of {EMOTIONS}")
            num(f"{p}.pause_after", b["pause_after"], 0, 10)

            cam = {**CAMERA_DEFAULTS, **(b["camera"] if isinstance(b["camera"], dict) else {})}
            if not isinstance(b["camera"], dict):
                errs.append(f"{p}.camera: expected an object like {{\"zoom\": 1.3, \"focus\": \"center\"}}")
            num(f"{p}.camera.zoom", cam["zoom"], 1, 3)
            if not (_pair(cam["focus"]) or (isinstance(cam["focus"], str) and cam["focus"] in ("center", "board", *cast))):
                errs.append(f"{p}.camera.focus: {cam['focus']!r} is not 'center', 'board', a cast id or [x, y]")
            if not _pair(cam["pan"]):
                errs.append(f"{p}.camera.pan: expected [dx, dy], got {cam['pan']!r}")

            props = []
            if not isinstance(b["props"], list):
                errs.append(f"{p}.props: expected a list")
                b["props"] = []
            for j, pr in enumerate(b["props"]):
                q = f"{p}.props[{j}]"
                pr = {"id": pr} if isinstance(pr, str) else dict(pr) if isinstance(pr, dict) else {}
                pr = {**PROP_DEFAULTS, **pr}
                if not _art("props", pr.get("id")):
                    errs.append(f"{q}.id: no prop art assets/props/{pr.get('id')}(.svg|.png)")
                num(f"{q}.x", pr["x"], -1, 2)
                num(f"{q}.y", pr["y"], -1, 2)
                num(f"{q}.scale", pr["scale"], 0.05, 5)
                num(f"{q}.rot", pr["rot"], -360, 360)
                if pr["z"] not in ("back", "front"):
                    errs.append(f"{q}.z: {pr['z']!r} is not 'back' or 'front'")
                props.append(pr)
            beats.append({**b, "text": b["text"].strip(), "camera": cam, "props": props})

    if errs:
        raise ValueError("Invalid episode:\n  - " + "\n  - ".join(errs))
    out["cast"], out["beats"] = cast, beats
    return out


def load(path):
    return validate(json.loads(Path(path).read_text("utf-8")))


LINE = re.compile(r"^([A-Za-z_][\w-]*)\s*(?:\((\w+)\))?\s*((?:\[[^\]]*\]\s*)*):\s*(.+)$")


def parse_script(text, cast_presets=None, **top):
    """Plain-text script -> validated episode. One beat per line:

        NAME (emotion) [zoom 1.3] [focus name] [pan dx dy] [prop id x y scale rot front] [react emotion] [pause 0.8]: line

    Only NAME and the line are required. Lines starting with # are comments. [focus] takes a speaker, center, board
    or two numbers; a prop's numbers and its trailing front/back are optional.
    """
    have = presets()
    beats, cast, errs = [], {}, []
    for n, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        m = LINE.match(line)
        if not m:
            errs.append(f"line {n}: expected 'NAME (emotion): what they say', got {line[:50]!r}")
            continue
        who, emo, tags, said = m.groups()
        cid = who.lower()
        if cid not in cast:
            pick = (cast_presets or {}).get(cid) or (cid if cid in have else have[len(cast) % len(have)] if have else cid)
            cast[cid] = {"preset": pick}
        b = {"speaker": cid, "text": said, "emotion": (emo or "deadpan").lower()}
        for tag, arg in re.findall(r"\[(\w+)\s*([^\]]*)\]", tags):
            a = arg.split()
            try:
                if tag == "zoom":
                    b.setdefault("camera", {})["zoom"] = float(a[0])
                elif tag == "focus":
                    b.setdefault("camera", {})["focus"] = [float(a[0]), float(a[1])] if len(a) == 2 else a[0].lower()
                elif tag == "pan":
                    b.setdefault("camera", {})["pan"] = [float(a[0]), float(a[1])]
                elif tag == "pause":
                    b["pause_after"] = float(a[0])
                elif tag == "react":
                    b["listener_emotion"] = a[0].lower()
                elif tag == "prop":
                    z = {"z": a.pop()} if a[-1] in ("front", "back") else {}
                    b.setdefault("props", []).append(
                        {**dict(zip(("id", "x", "y", "scale", "rot"), [a[0], *map(float, a[1:5])])), **z})
                else:
                    errs.append(f"line {n}: unknown tag [{tag}] (use zoom, focus, pan, prop, react, pause)")
            except (IndexError, ValueError):
                errs.append(f"line {n}: bad arguments in [{tag} {arg}]".replace(" ]", "]"))
        beats.append(b)
    if errs:
        raise ValueError("Script problems:\n  - " + "\n  - ".join(errs))
    return validate({**top, "cast": cast, "beats": beats})


def to_script(ep):
    """Inverse of parse_script (for showing a saved episode back in the WebUI)."""
    rows = []
    for b in ep["beats"]:
        tags, cam = [], {**CAMERA_DEFAULTS, **b.get("camera", {})}
        if cam["zoom"] != 1:
            tags.append(f"[zoom {cam['zoom']:g}]")
        if cam["focus"] != "center":
            tags.append(f"[focus {cam['focus']}]" if isinstance(cam["focus"], str) else f"[focus {cam['focus'][0]:g} {cam['focus'][1]:g}]")
        if any(cam["pan"]):
            tags.append(f"[pan {cam['pan'][0]:g} {cam['pan'][1]:g}]")
        for p in b.get("props", []):
            p = {**PROP_DEFAULTS, **p}
            tags.append(f"[prop {p['id']} {p['x']:g} {p['y']:g} {p['scale']:g} {p['rot']:g}{' front' if p['z'] == 'front' else ''}]")
        if b.get("listener_emotion"):
            tags.append(f"[react {b['listener_emotion']}]")
        if b.get("pause_after"):
            tags.append(f"[pause {b['pause_after']:g}]")
        rows.append(f"{b['speaker'].upper()} ({b.get('emotion', 'deadpan')}) {' '.join(tags)}: {b['text']}".replace(" :", ":"))
    return "\n".join(rows)


def selftest():
    ok = {"cast": {"a": "brenda", "b": {"preset": "chad"}},
          "beats": [{"speaker": "a", "text": " Hi. ", "props": ["trophy"], "camera": {"zoom": 1.2, "focus": "b"}}]}
    ep = validate(ok)
    assert ep["fps"] == 30 and ep["beats"][0]["emotion"] == "deadpan" and ep["beats"][0]["text"] == "Hi."
    assert ep["beats"][0]["props"][0] == {**PROP_DEFAULTS, "id": "trophy"} and ep["cast"]["a"] == {"preset": "brenda"}
    bad = {"format": "4:3", "cast": {"a": "../../etc"},
           "beats": [{"speaker": "zed", "text": "", "emotion": "angry", "camera": {"zoom": 9},
                      "props": [{"id": "nope", "z": "top"}], "pause_after": -1}]}
    try:
        validate(bad)
        raise AssertionError("bad episode was accepted")
    except ValueError as e:
        msg = str(e)
        for needle in ("format", "cast.a.preset", "speaker", "text", "emotion", "zoom", "props[0].id", ".z", "pause_after"):
            assert needle in msg, f"validator missed {needle}: {msg}"
    ep = parse_script("# hi\nBRENDA (smug) [zoom 1.3] [focus chad] [prop trophy 0.4 0.5 1.2 -5] [pause 0.7]: Well, well.\n"
                      "Chad [react shocked]: It's fine: really!\n"
                      "BRENDA [zoom 1.5] [focus 0.3 0.4] [pan 0.05 0] [prop error_404 front] [prop trophy 0.2 0.9 0.5 10 front]: Look.")
    b0, b1, b2 = ep["beats"]
    assert b2["camera"] == {"zoom": 1.5, "focus": [0.3, 0.4], "pan": [0.05, 0.0]}
    assert [(p["id"], p["z"], p["x"]) for p in b2["props"]] == [("error_404", "front", 0.5), ("trophy", "front", 0.2)]
    assert (b0["speaker"], b0["emotion"], b0["pause_after"], b0["camera"]["zoom"], b0["camera"]["focus"]) == (
        "brenda", "smug", 0.7, 1.3, "chad")
    assert b0["props"][0] == {"id": "trophy", "x": 0.4, "y": 0.5, "scale": 1.2, "rot": -5.0, "z": "back"}
    assert b1["text"] == "It's fine: really!" and b1["listener_emotion"] == "shocked"
    assert parse_script(to_script(ep))["beats"] == ep["beats"], "script round-trip changed the beats"
    for junk in ("just some words", "BRENDA [warp 9]: hi", "BRENDA [zoom fast]: hi", "BRENDA [prop front]: hi"):
        try:
            parse_script(junk)
            raise AssertionError(f"accepted {junk!r}")
        except ValueError:
            pass
    return "schema: defaults, 9 validation errors caught, script parser + round-trip OK"


if __name__ == "__main__":
    print(selftest())
