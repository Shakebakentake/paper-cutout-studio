"""Timeline: voice clips -> beat timing, lip-sync envelopes, spring-driven poses, camera moves and prop cues."""
import bisect
import hashlib
import json

import numpy as np

from . import audio, tts
from .schema import ASSETS, LAYOUT, ROOT

HZ = audio.ENV_HZ      # simulation rate for envelopes, springs and the camera
FACE = 0.62            # face centre above the hips, as a fraction of host height
# lean/head: degrees toward (+) or away from (-) the other host.  bob: how hard the voice drives the body.
# hop: jump when the line starts.  jitter: nervous shaking for the whole beat.
POSE = {
    "deadpan": dict(lean=0.0, head=-1.5, bob=0.5, hop=0.25, jitter=0.0),
    "smug": dict(lean=-5.0, head=6.0, bob=0.8, hop=0.3, jitter=0.0),
    "panicked": dict(lean=4.0, head=-4.0, bob=1.5, hop=0.6, jitter=1.0),
    "shocked": dict(lean=-8.0, head=-7.0, bob=0.8, hop=1.0, jitter=0.0),
}
MOUTH_MID, MOUTH_OPEN = 0.12, 0.42      # loudness (0..1) thresholds for the three mouth shapes


def spring(target, kick=None, hz=2.5, zeta=0.3):
    """Damped spring chasing `target` (one sample per 1/HZ s); `kick` adds velocity impulses.
    hz = how fast it oscillates, zeta = damping (below 1 it overshoots and wobbles). Semi-implicit Euler."""
    w, dt = 2 * np.pi * hz, 1 / HZ
    x, v, out = float(target[0]), 0.0, np.empty(len(target))
    for i in range(len(target)):
        if kick is not None:
            v += kick[i]
        v += (-w * w * (x - target[i]) - 2 * zeta * w * v) * dt
        x += v * dt
        out[i] = x
    return out


def pop(t, hz=4.5, zeta=0.42):
    """Closed-form spring step response: 0 -> overshoot -> settles on 1. For things that pop in."""
    if t <= 0:
        return 0.0
    w = 2 * np.pi * hz
    wd = w * np.sqrt(1 - zeta * zeta)
    return float(1 - np.exp(-zeta * w * t) * (np.cos(wd * t) + zeta * w / wd * np.sin(wd * t)))


def host_xs(n, L):
    a, b = L["host_x"]
    return [0.5] if n == 1 else [a + (b - a) * i / (n - 1) for i in range(n)]


def build(ep, fmt=None, adapter=None):
    """Validated episode -> timeline dict. Runs (cached) TTS, so the first call for a script takes a few seconds."""
    fmt, adapter = fmt or ep["format"], adapter or ep["tts"]
    L, cast = LAYOUT[fmt], list(ep["cast"])
    xs = host_xs(len(cast), L)
    voices = {}
    for cid, c in ep["cast"].items():
        preset = json.loads((ASSETS / "characters" / c["preset"] / "character.json").read_text("utf-8")).get("voices", {})
        voices[cid] = c["voice"] if isinstance(c.get("voice"), str) else {**preset, **(c.get("voice") or {})}

    # --- speech: one clip per beat, laid end to end with gaps and punchline pauses
    t, beats, clips, words, used = ep["intro"], [], [], [], set()
    for i, b in enumerate(ep["beats"]):
        path, timed, name = tts.synth(adapter, b["text"], voices[b["speaker"]], b["emotion"])
        used.add(name)
        pcm, lead = audio.trim(audio.decode(path))
        dur = len(pcm) / audio.SR
        if timed:
            timed = [{**w, "start": min(max(w["start"] - lead, 0.0), dur), "end": min(max(w["end"] - lead, 0.0), dur)} for w in timed]
        words += [{"text": w["text"], "start": t + w["start"], "end": t + w["end"], "speaker": b["speaker"], "beat": i}
                  for w in tts.words_for(b["text"], timed, dur)]
        beats.append({**b, "start": t, "end": t + dur})
        clips.append((t, pcm))
        t += dur + b["pause_after"] + (ep["gap"] if i < len(ep["beats"]) - 1 else 0)
    duration = t + ep["outro"]
    n = int(np.ceil(duration * HZ)) + 1
    tag = hashlib.sha1(json.dumps([ep["beats"], sorted(used), ep["intro"], ep["gap"]], sort_keys=True).encode()).hexdigest()[:12]
    voice = ROOT / ".cache" / "build" / f"voice_{tag}.wav"
    audio.voice_track(clips, duration, voice)

    # --- loudness per host, 0..1: drives mouths, brows and body bob
    env = {cid: np.zeros(n) for cid in cast}
    for (start, pcm), b in zip(clips, beats):
        e, i = audio.envelope(pcm), int(round(start * HZ))
        env[b["speaker"]][i:i + len(e)] = e[:n - i]
    peak = np.percentile(np.concatenate([e[e > 0] for e in env.values()]), 95)
    env = {cid: np.clip(e / max(peak, 1e-6), 0, 1) for cid, e in env.items()}

    # --- poses: springs chase emotion targets, get kicked on new lines, and ride the voice
    tt = np.arange(n) / HZ
    rng = np.random.default_rng(len(words))
    tracks, emotions, blinks = {}, {}, {}
    for k, cid in enumerate(cast):
        side = 1.0 if xs[k] <= 0.5 else -1.0             # left host: "toward the other host" = clockwise
        lean, head, bob, kick_rot, kick_y = (np.zeros(n) for _ in range(5))
        when, what = [0.0], ["deadpan"]
        for b in beats:
            emo = b["emotion"] if b["speaker"] == cid else b["listener_emotion"]
            if not emo:
                continue
            P, i0, i1 = POSE[emo], int(b["start"] * HZ), int(b["end"] * HZ)
            lean[i0:], head[i0:] = P["lean"], P["head"]
            kick_y[i0] -= 1.4 * P["hop"]
            kick_rot[i0] += side * 18 * P["hop"]
            if b["speaker"] == cid:
                bob[i0:i1] = P["bob"]
            for j in range(i0, i1, HZ // 11) if P["jitter"] else ():
                kick_rot[j] += rng.normal(0, 22 * P["jitter"])
                kick_y[j] += rng.normal(0, 0.22 * P["jitter"])
            when.append(b["start"])
            what.append(emo)
        drive = env[cid] * bob
        tracks[cid] = dict(
            rot=spring(-side * lean + 0.9 * np.sin(2 * np.pi * 0.21 * tt + 1.9 * k), kick_rot, 2.4, 0.30),  # degrees, CCW+
            y=spring(-0.030 * drive, kick_y, 3.2, 0.30),                                                    # host heights, up = negative
            head=spring(-side * (head + 5 * drive), None, 3.3, 0.26))                                       # degrees on top of rot
        emotions[cid] = (when, what)
        blinks[cid], tb = [], rng.uniform(0.8, 2.5)
        while tb < duration:
            blinks[cid].append(tb)
            tb += rng.uniform(2.2, 4.8)

    # --- camera: every beat sets a target, a nearly critically damped spring eases into it
    zoom, cx, cy = np.ones(n), np.full(n, 0.5), np.full(n, 0.5)
    for j, b in enumerate(beats):
        i0 = 0 if j == 0 else int(b["start"] * HZ)
        i1 = int(beats[j + 1]["start"] * HZ) if j + 1 < len(beats) else n
        f, c = b["camera"]["focus"], b["camera"]
        face_y, (bx0, by0, bx1, by1) = L["host_base"] - FACE * L["host_h"], L["board"]
        named = {"center": (0.5, face_y), "board": ((bx0 + bx1) / 2, (by0 + by1) / 2)}
        fx, fy = (named.get(f) or (xs[cast.index(f)], face_y)) if isinstance(f, str) else f
        drift = np.linspace(0, 1, max(1, i1 - i0))
        zoom[i0:i1], cx[i0:i1], cy[i0:i1] = c["zoom"], fx + c["pan"][0] * drift, fy + c["pan"][1] * drift
    cam = {k: spring(v, None, 1.5, 0.8) for k, v in (("zoom", zoom), ("cx", cx), ("cy", cy))}

    # --- props: on screen while consecutive beats list the same prop; they pop in when first listed
    props, live = [], {}
    for b in beats:
        keys = [json.dumps(p, sort_keys=True) for p in b["props"]]
        for key in [k for k in live if k not in keys]:
            live.pop(key)["t_out"] = b["start"]
        for key, p in zip(keys, b["props"]):
            if key not in live:
                live[key] = {**p, "t_in": b["start"], "t_out": duration}
                props.append(live[key])

    return dict(fmt=fmt, duration=duration, n=n, cast=cast, xs=xs, beats=beats, words=words, voice=voice, env=env,
                tracks=tracks, emotions=emotions, blinks=blinks, cam=cam, props=props, adapters=sorted(used))


def emotion_at(tl, cid, t):
    when, what = tl["emotions"][cid]
    return what[bisect.bisect_right(when, t) - 1]


def speaker_at(tl, t):
    return tl["beats"][max(0, bisect.bisect_right([b["start"] for b in tl["beats"]], t) - 1)]["speaker"]


def mouth_at(tl, cid, t):
    """'open', 'mid' or None (mouth closed: the renderer shows the emotion's resting mouth)."""
    a = tl["env"][cid][min(int(t * HZ), tl["n"] - 1)]
    return "open" if a > MOUTH_OPEN else "mid" if a > MOUTH_MID else None


def blinking(tl, cid, t):
    i = bisect.bisect_right(tl["blinks"][cid], t) - 1
    return i >= 0 and t - tl["blinks"][cid][i] < 0.11 and emotion_at(tl, cid, t) in ("deadpan", "smug")


def speech_mask(tl):
    """True where somebody is talking, sampled at HZ."""
    m = np.zeros(tl["n"], bool)
    for b in tl["beats"]:
        m[int(b["start"] * HZ):int(b["end"] * HZ)] = True
    return m


def selftest():
    from . import schema
    step = spring(np.concatenate([np.zeros(10), np.ones(HZ * 3)]), None, 2.4, 0.3)
    assert step.max() > 1.15 and abs(step[-1] - 1) < 0.01, "spring should overshoot, then settle on target"
    kicked = spring(np.zeros(HZ * 3), np.eye(1, HZ * 3, 5)[0] * 10, 3.0, 0.3)
    assert kicked.max() > 0.2 and abs(kicked[-1]) < 0.01, "kick should displace, then die out"
    assert pop(0) == 0 and pop(0.11) > 1.05 and abs(pop(2.0) - 1) < 1e-3

    ep = schema.load(ROOT / "episodes" / "cloud_scandal.json")
    tl = build(ep, "9:16", "mumble")
    bs = tl["beats"]
    assert abs(bs[0]["start"] - ep["intro"]) < 1e-9
    for a, b in zip(bs, bs[1:]):
        assert abs(b["start"] - (a["end"] + a["pause_after"] + ep["gap"])) < 1e-6, "beat spacing is off"
    assert abs(tl["duration"] - (bs[-1]["end"] + bs[-1]["pause_after"] + ep["outro"])) < 1e-6
    assert abs(len(audio.decode(tl["voice"])) / audio.SR - tl["duration"]) < 0.01, "voice track length != timeline"
    for w in tl["words"]:
        b = bs[w["beat"]]
        assert b["start"] - 1e-6 <= w["start"] <= w["end"] <= b["end"] + 1e-6, f"word {w['text']!r} outside its beat"
    assert len(tl["words"]) == sum(len(b["text"].split()) for b in bs)

    flaps = 0
    for cid in tl["cast"]:
        tr = tl["tracks"][cid]
        assert all(np.isfinite(v).all() for v in tr.values())
        assert np.abs(tr["rot"]).max() < 25 and np.abs(tr["y"]).max() < 0.2 and np.abs(tr["head"]).max() < 30, "pose blew up"
        assert np.ptp(tr["rot"]) > 3 and np.ptp(tr["y"]) > 0.02, f"{cid} barely moves"
        for b in bs:      # mouths only move for whoever is speaking
            ts = np.arange(b["start"], b["end"], 1 / 12)
            shapes = [mouth_at(tl, cid, t) for t in ts]
            if b["speaker"] == cid:
                flaps += sum(x != y for x, y in zip(shapes, shapes[1:]))
                assert "open" in shapes or "mid" in shapes, f"{cid} never opens their mouth on beat {b['text'][:20]!r}"
            else:
                assert not any(shapes), f"{cid} moves their mouth while {b['speaker']} talks"
    rate = flaps / sum(b["end"] - b["start"] for b in bs)
    assert rate > 2.5, f"mouths flap only {rate:.1f} times/s"
    assert emotion_at(tl, bs[1]["speaker"], bs[1]["start"] + 0.01) == bs[1]["emotion"]
    assert speaker_at(tl, 0) == bs[0]["speaker"] and speaker_at(tl, bs[2]["start"] + 0.01) == bs[2]["speaker"]
    first = tl["props"][0]
    assert first["t_in"] == bs[0]["start"] and first["t_out"] > bs[1]["start"], "prop shared by beats should stay up"
    assert tl["cam"]["zoom"].min() >= 0.99 and tl["cam"]["zoom"].max() > 1.2
    aimed = build(schema.validate({**ep, "beats": [{**ep["beats"][0], "camera": {"zoom": 1.5, "focus": [0.3, 0.4]}}]}), "16:9", "mumble")
    assert abs(aimed["cam"]["cx"][-1] - 0.3) < 0.01 and abs(aimed["cam"]["zoom"][-1] - 1.5) < 0.01, "[x, y] camera focus ignored"
    return (f"timeline: {len(bs)} beats, {len(tl['words'])} words, {tl['duration']:.1f}s (mumble timing), springs overshoot+settle, "
            f"lip flaps {rate:.1f}/s only on the speaker, {len(tl['props'])} prop cues")


if __name__ == "__main__":
    print(selftest())
