"""Pluggable text-to-speech.

An adapter is one function:  fn(text, voice, emotion, stem) -> (audio file path, word timings or None)
where `stem` is a cache path without extension and word timings are [{"text", "start", "end"}] in seconds.
To add an engine, write that function and register it in ADAPTERS at the bottom. Results are cached on disk.
"""
import asyncio
import hashlib
import json
import os
import subprocess
import sys
import urllib.request

import numpy as np

from .schema import ROOT

CACHE = ROOT / ".cache" / "tts"
# How an emotion colours delivery on engines with prosody control: (rate, pitch).
PROSODY = {"deadpan": ("-4%", "-3Hz"), "smug": ("-8%", "-6Hz"), "panicked": ("+16%", "+14Hz"), "shocked": ("+6%", "+22Hz")}


def _edge(text, voice, emotion, stem):
    """Microsoft Edge online voices (free, needs internet). Gives real word timings."""
    import edge_tts
    rate, pitch = PROSODY[emotion]
    out, words = stem.with_suffix(".mp3"), []

    async def run():
        talk = edge_tts.Communicate(text, voice or "en-US-AriaNeural", rate=rate, pitch=pitch, boundary="WordBoundary")
        with open(out, "wb") as f:
            async for chunk in talk.stream():
                if chunk["type"] == "audio":
                    f.write(chunk["data"])
                elif chunk["type"] == "WordBoundary":
                    words.append({"text": chunk["text"], "start": chunk["offset"] / 1e7,
                                  "end": (chunk["offset"] + chunk["duration"]) / 1e7})

    asyncio.run(run())
    if not out.exists() or out.stat().st_size < 500:
        raise RuntimeError("edge-tts returned no audio")
    return out, words or None


def _sapi(text, voice, emotion, stem):
    """Windows built-in voices via System.Speech: fully offline, nothing to install. No word timings."""
    if sys.platform != "win32":
        raise RuntimeError("the sapi adapter only exists on Windows")
    out = stem.with_suffix(".wav")
    script = ("Add-Type -AssemblyName System.Speech;"
              "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer;"
              "try { if ($env:PAPERCUT_VOICE) { $s.SelectVoice($env:PAPERCUT_VOICE) } } catch {};"
              "$s.Rate = [int]$env:PAPERCUT_RATE; $s.SetOutputToWaveFile($env:PAPERCUT_OUT);"
              "$s.Speak($env:PAPERCUT_TEXT); $s.Dispose()")
    env = {**os.environ, "PAPERCUT_TEXT": text, "PAPERCUT_VOICE": voice or "", "PAPERCUT_OUT": str(out),
           "PAPERCUT_RATE": {"panicked": "3", "shocked": "1", "smug": "-1"}.get(emotion, "0")}
    # The script text travels in an environment variable, never on the command line: nothing to escape or inject.
    p = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", script], env=env,
                       capture_output=True, text=True, timeout=120)
    if p.returncode or not out.exists() or out.stat().st_size < 500:
        raise RuntimeError(f"Windows speech failed: {p.stderr.strip()[:200] or 'no audio written'}")
    return out, None


def _mumble(text, voice, emotion, stem):
    """Offline gibberish voice: one pitched blip per syllable. Instant, exact word timings, no dependencies.
    Used for draft previews and tests, and as the last-resort fallback."""
    from .audio import SR, write_wav
    rng = np.random.default_rng(int(hashlib.sha1((voice + text).encode()).hexdigest()[:8], 16))
    base = 120 + int(hashlib.sha1(voice.encode()).hexdigest()[:4], 16) % 120
    speed = {"panicked": 0.78, "smug": 1.12}.get(emotion, 1.0)
    chunks, words, n = [np.zeros(int(0.05 * SR))], [], int(0.05 * SR)
    for w in text.split():
        start = n
        for _ in range(max(1, round(len(w.strip(".,!?;:")) / 3))):
            x = np.arange(int(0.12 * speed * rng.uniform(0.85, 1.2) * SR)) / SR
            f = base * 2 ** (rng.integers(-2, 5) / 12)
            tone = np.sin(2 * np.pi * f * x) + 0.5 * np.sin(4 * np.pi * f * x) + 0.25 * np.sin(6 * np.pi * f * x)
            chunks.append(0.25 * tone * np.abs(np.sin(np.pi * x / x[-1])) ** 0.6)
            n += len(x)
        words.append({"text": w, "start": start / SR, "end": n / SR})
        gap = int((0.3 if w[-1] in ".!?" else 0.14 if w[-1] in ",;:" else 0.05) * speed * SR)
        chunks.append(np.zeros(gap))
        n += gap
    return write_wav(stem.with_suffix(".wav"), np.concatenate(chunks).astype("float32")), words


def _post(url, headers, body, out):
    req = urllib.request.Request(url, json.dumps(body).encode(), {"Content-Type": "application/json", **headers})
    with urllib.request.urlopen(req, timeout=120) as r:
        out.write_bytes(r.read())
    return out


def _key(var):
    if not os.environ.get(var):
        raise RuntimeError(f"set the {var} environment variable to use this adapter")
    return os.environ[var]


def _elevenlabs(text, voice, emotion, stem):
    """HOOK (written from the public API docs, not run here: no key). Needs ELEVENLABS_API_KEY and a voice id
    in the character's voices.elevenlabs. No word timings: captions are estimated."""
    if not voice:
        raise RuntimeError('add your ElevenLabs voice id to character.json -> "voices": {"elevenlabs": "<voice id>"}')
    url = f"https://api.elevenlabs.io/v1/text-to-speech/{voice}?output_format=mp3_44100_128"
    body = {"text": text, "model_id": os.environ.get("ELEVENLABS_MODEL", "eleven_multilingual_v2")}
    return _post(url, {"xi-api-key": _key("ELEVENLABS_API_KEY")}, body, stem.with_suffix(".mp3")), None


def _openai(text, voice, emotion, stem):
    """HOOK (written from the public API docs, not run here: no key). Needs OPENAI_API_KEY."""
    model = os.environ.get("OPENAI_TTS_MODEL", "gpt-4o-mini-tts")
    body = {"model": model, "voice": voice or "alloy", "input": text, "response_format": "mp3"}
    if model.startswith("gpt-4o"):
        body["instructions"] = f"Satirical news sketch. Deliver this line in a {emotion} tone."
    return _post("https://api.openai.com/v1/audio/speech", {"Authorization": f"Bearer {_key('OPENAI_API_KEY')}"},
                 body, stem.with_suffix(".mp3")), None


ADAPTERS = {"edge": _edge, "sapi": _sapi, "mumble": _mumble, "elevenlabs": _elevenlabs, "openai": _openai}
AUTO = ("edge", "sapi", "mumble")     # 'auto' tries these in order
_dead = set()                          # adapters that failed in this process: 'auto' stops retrying them


def synth(adapter, text, voices, emotion="deadpan"):
    """-> (audio path, word timings or None, name of the adapter that produced it).
    `voices` is one voice name, or {adapter name: voice} so each engine gets its own."""
    err = None
    for name in (AUTO if adapter == "auto" else (adapter,)):
        if adapter == "auto" and name in _dead:
            continue
        voice = (voices.get(name) if isinstance(voices, dict) else voices) or ""
        key = hashlib.sha1(json.dumps([name, voice, emotion, text]).encode()).hexdigest()[:20]
        meta = CACHE / f"{key}.json"
        if meta.exists():
            hit = json.loads(meta.read_text("utf-8"))
            if (CACHE / hit["audio"]).exists():
                return CACHE / hit["audio"], hit["words"], name
        try:
            CACHE.mkdir(parents=True, exist_ok=True)
            path, words = ADAPTERS[name](text, voice, emotion, CACHE / key)
        except Exception as e:  # network down, missing key, engine not installed...
            if adapter != "auto":
                raise RuntimeError(f"TTS adapter '{name}' failed: {e}") from e
            err = e
            _dead.add(name)
            print(f"[tts] {name} unavailable ({type(e).__name__}: {e}) - falling back", file=sys.stderr)
            continue
        meta.write_text(json.dumps({"audio": path.name, "words": words}), "utf-8")
        return path, words, name
    raise RuntimeError(f"no TTS adapter worked (last error: {err})")


def words_for(text, timed, duration):
    """Caption words for a line: the engine's timings when it gave them, otherwise an estimate."""
    script = text.split()
    if timed and len(timed) == len(script):          # same word count: keep the script's own spelling/punctuation
        return [{"text": s, "start": w["start"], "end": w["end"]} for s, w in zip(script, timed)]
    if timed:                                         # engine split the text differently (numbers, symbols)
        return timed
    # NOTE: no timings from this engine, so words are spread over the clip by length.
    # If captions drift on long lines, add forced alignment (e.g. faster-whisper) here.
    weight = np.array([len(s) + 2 + (4 if s[-1] in ".!?,;:" else 0) for s in script], float)
    edges = np.concatenate([[0], np.cumsum(weight)]) / weight.sum() * duration
    return [{"text": s, "start": float(a), "end": float(b)} for s, a, b in zip(script, edges, edges[1:])]


def selftest():
    from . import audio
    line, notes = "Breaking news. The cloud is one laptop!", []
    path, words, used = synth("mumble", line, "test-voice", "panicked")
    pcm = audio.decode(path)
    assert used == "mumble" and [w["text"] for w in words] == line.split()
    assert abs(words[-1]["end"] - len(pcm) / audio.SR) < 0.4 and all(a["end"] <= b["start"] for a, b in zip(words, words[1:]))
    real, ADAPTERS["mumble"] = ADAPTERS["mumble"], None            # a cache hit must not call the adapter again
    try:
        assert synth("mumble", line, "test-voice", "panicked")[0] == path, "cache miss"
    finally:
        ADAPTERS["mumble"] = real

    est = words_for("One two, three.", None, 3.0)
    assert len(est) == 3 and est[0]["start"] == 0 and abs(est[-1]["end"] - 3.0) < 1e-9
    assert words_for("a b", [{"text": "x", "start": 0, "end": 1}], 2.0)[0]["text"] == "x"

    def boom(*a):
        raise OSError("simulated outage")
    saved, dead = (ADAPTERS["edge"], ADAPTERS["sapi"]), set(_dead)
    ADAPTERS["edge"] = ADAPTERS["sapi"] = boom
    try:
        _dead.clear()
        assert synth("auto", "Fallback check " + os.urandom(3).hex(), {}, "smug")[2] == "mumble", "auto did not fall back"
        assert {"edge", "sapi"} <= _dead
        try:
            synth("edge", "explicit adapter must raise " + os.urandom(3).hex(), "", "smug")
            raise AssertionError("explicit adapter swallowed its error")
        except RuntimeError:
            pass
    finally:
        ADAPTERS["edge"], ADAPTERS["sapi"] = saved
        _dead.clear()
        _dead.update(dead)

    for name, voice in (("edge", "en-US-AriaNeural"), ("sapi", "Microsoft Zira Desktop")):   # real engines: report, don't fail
        try:
            path, words, _ = synth(name, line, voice, "deadpan")
            pcm, lead = audio.trim(audio.decode(path))
            env = audio.envelope(pcm)
            note = f"{name} OK ({len(pcm) / audio.SR:.1f}s"
            if words:
                assert len(words) == len(line.split()), f"{name} word count {len(words)}"
                lit = [env[int(max(0, w["start"] - lead) * audio.ENV_HZ):int((w["end"] - lead) * audio.ENV_HZ) + 1].max() > 0.15 * env.max()
                       for w in words]
                assert all(lit), f"{name}: word timings do not line up with the audio {lit}"
                note += f", {len(words)} word timings land on voiced audio"
            notes.append(note + ")")
        except RuntimeError as e:
            notes.append(f"{name} UNAVAILABLE ({str(e)[:80]})")
    return "tts: mumble + cache + auto-fallback OK; " + "; ".join(notes) + "; elevenlabs/openai hooks not run (no keys)"


if __name__ == "__main__":
    print(selftest())
