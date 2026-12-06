"""Audio: decode + trim voice clips, loudness envelopes, the voice track, a synthesized music bed, the ducking mix."""
import shutil
import subprocess
import wave
from pathlib import Path

import numpy as np

SR = 48000        # everything is mixed at 48 kHz
ENV_HZ = 120      # loudness envelope / motion simulation rate
# Final make-up gain + peak limiter. Measured: 1.0 gives about -19 LUFS; 1.7 lands near YouTube's -14 LUFS reference.
# Voices differ, so re-check with verify.bat (it prints the LUFS) if you switch TTS engine and it sounds quiet/loud.
MASTER = "volume=1.7,alimiter=limit=0.89:level=false"


def tool(name):
    path = shutil.which(name)
    if not path:
        raise RuntimeError(f"{name} was not found on PATH. Install FFmpeg (Windows: winget install Gyan.FFmpeg), "
                           "then open a new terminal.")
    return path


def decode(path):
    """Any audio file -> mono float32 at 48 kHz."""
    if str(path).endswith(".wav"):                      # our own 48k mono WAVs: skip the ffmpeg process
        with wave.open(str(path), "rb") as w:
            if (w.getframerate(), w.getnchannels(), w.getsampwidth()) == (SR, 1, 2):
                return np.frombuffer(w.readframes(w.getnframes()), "<i2").astype("float32") / 32767
    p = subprocess.run([tool("ffmpeg"), "-v", "error", "-i", str(path), "-f", "f32le", "-ac", "1", "-ar", str(SR), "-"],
                       capture_output=True)
    if p.returncode or not p.stdout:
        raise RuntimeError(f"ffmpeg could not decode {path}: {p.stderr.decode(errors='replace')[:300]}")
    return np.frombuffer(p.stdout, dtype="<f4").copy()


def envelope(pcm, hz=ENV_HZ):
    """RMS loudness sampled `hz` times a second, smoothed over ~25 ms so pitch periods do not flicker."""
    hop = SR // hz
    n = len(pcm) // hop
    if not n:
        return np.zeros(0)
    rms = np.sqrt((pcm[:n * hop].reshape(n, hop).astype("float64") ** 2).mean(axis=1))
    return np.convolve(rms, np.ones(3) / 3, mode="same")


def trim(pcm, pad=0.03, target_rms=0.11):
    """Strip leading/trailing silence and level the clip. -> (pcm, seconds removed from the front)."""
    env = envelope(pcm)
    loud = np.flatnonzero(env > 0.06 * env.max()) if env.size and env.max() > 0 else []
    if not len(loud):
        return pcm, 0.0
    hop = SR // ENV_HZ
    a, b = max(0, loud[0] * hop - int(pad * SR)), min(len(pcm), (loud[-1] + 1) * hop + int(pad * SR))
    cut = pcm[a:b] * (target_rms / max(1e-6, float(np.sqrt((pcm[a:b] ** 2).mean()))))
    return (cut * min(1.0, 0.95 / max(1e-6, float(np.abs(cut).max())))).astype("float32"), a / SR


def write_wav(path, pcm):
    """float array, shape (n,) mono or (n, 2) stereo -> 16-bit WAV."""
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1 if pcm.ndim == 1 else pcm.shape[1])
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes((np.clip(pcm, -1, 1) * 32767).astype("<i2").tobytes())
    return Path(path)


def voice_track(clips, duration, path):
    """clips = [(start seconds, pcm)] -> one mono WAV exactly `duration` long. Returns the samples."""
    out = np.zeros(int(round(duration * SR)), dtype="float32")
    for start, pcm in clips:
        i = int(round(start * SR))
        out[i:i + len(pcm)] += pcm[:max(0, len(out) - i)]
    write_wav(path, out)
    return out


def bed(path, bpm=104):
    """Synthesize a loopable 8-bar 'sneaky pizzicato' comedy bed if `path` does not exist yet.
    NOTE: placeholder music. Drop a real track in assets/music and set episode.music to its path."""
    path = Path(path)
    if path.exists():
        return path
    beat, n = 60 / bpm, int(32 * 60 / bpm * SR)
    out = np.zeros((n, 2))
    rng = np.random.default_rng(7)

    def pluck(at, midi, decay=0.2, gain=0.3, pan=0.0, harm=(1, 0.5, 0.25, 0.12)):
        t = np.arange(int(decay * 6 * SR)) / SR
        f = 440 * 2 ** ((midi - 69) / 12)
        tone = sum(h * np.sin(2 * np.pi * f * (k + 1) * t) for k, h in enumerate(harm)) * np.exp(-t / decay)
        idx = (int(at * beat * SR) + np.arange(len(t))) % n          # tails wrap, so the loop is seamless
        out[idx, 0] += gain * (1 - 0.5 * pan) * tone
        out[idx, 1] += gain * (1 + 0.5 * pan) * tone

    chords = [(36, (60, 63, 67)), (36, (60, 63, 67)), (32, (56, 60, 63)), (31, (55, 59, 62)),
              (36, (60, 63, 67)), (36, (60, 63, 67)), (29, (53, 56, 60)), (31, (55, 59, 62))]
    for bar, (root, triad) in enumerate(chords):
        pluck(bar * 4, root, 0.32, 0.5, harm=(1, 0.7, 0.2))                 # oom
        pluck(bar * 4 + 2, root + 7, 0.28, 0.42, harm=(1, 0.7, 0.2))
        for off in (1, 3):                                                  # pah
            for note in triad:
                pluck(bar * 4 + off, note, 0.09, 0.12, pan=-0.5)
    melody = [(0, 67), (1, 68), (1.5, 67), (2.5, 66), (3, 67), (4, 63), (5, 62), (5.5, 63), (7, 60),
              (8, 68), (9, 67), (9.5, 68), (10.5, 70), (11, 72), (12, 71), (13, 67), (14, 62), (15, 59)]
    melody += [(b + 16, m) for b, m in melody[:9]] + [(24, 65), (25, 68), (25.5, 65), (26.5, 63), (27, 65),
                                                       (28, 62), (29, 59), (30, 55), (31.5, 67)]
    for at, note in melody:
        pluck(at, note + 12, 0.14, 0.2, pan=0.5, harm=(1, 0.3, 0.4))
    for eighth in range(64):                                                # woodblock-ish tick
        t = np.arange(int(0.03 * SR)) / SR
        tick = rng.normal(0, 1, len(t)) * np.exp(-t / 0.006) * (0.07 if eighth % 2 else 0.035)
        idx = (int(eighth * beat / 2 * SR) + np.arange(len(t))) % n
        out[idx] += tick[:, None]
    return write_wav(path, out * (0.5 / np.abs(out).max()))


def mix_filter(gain, music=True, voice_in=1, music_in=2, duck_only=False):
    """ffmpeg filter_complex: the music bed ducks under the voice through a sidechain compressor.
    Output pad is [a]. `duck_only` returns just the ducked music (used to measure the ducking)."""
    fmt = "aformat=sample_rates=48000:channel_layouts=stereo"
    if not music:
        return f"[{voice_in}:a]{fmt},{MASTER}[a]"
    duck = (f"[{voice_in}:a]{fmt},asplit=2[v][sc];[{music_in}:a]{fmt},volume={gain}[m];"
            "[m][sc]sidechaincompress=threshold=0.015:ratio=10:attack=15:release=320[duck];")
    if duck_only:
        return duck + "[v]anullsink;[duck]anull[a]"
    return duck + f"[v][duck]amix=inputs=2:duration=first:normalize=0,{MASTER}[a]"


def ducked_music(voice_path, music_path, gain, seconds):
    """The music bed exactly as it sits in the final mix (voice removed) -> mono float32."""
    p = subprocess.run([tool("ffmpeg"), "-v", "error", "-i", str(voice_path), "-stream_loop", "-1", "-i", str(music_path),
                        "-filter_complex", mix_filter(gain, voice_in=0, music_in=1, duck_only=True), "-map", "[a]",
                        "-t", f"{seconds:.3f}", "-f", "f32le", "-ac", "1", "-ar", str(SR), "-"], capture_output=True)
    if p.returncode:
        raise RuntimeError(p.stderr.decode(errors="replace")[:400])
    return np.frombuffer(p.stdout, dtype="<f4")


def duck_ratio(music, speech_mask):
    """RMS of the bed while someone speaks / RMS while nobody does (both masks at ENV_HZ)."""
    env = envelope(music)
    m = speech_mask[:len(env)]
    return float(env[:len(m)][m].mean() / max(1e-9, env[:len(m)][~m].mean()))


def selftest(tmp=None):
    import tempfile
    tmp = Path(tmp or tempfile.mkdtemp(prefix="papercut_audio_"))
    t = np.arange(SR) / SR
    burst = (0.3 * np.sin(2 * np.pi * 220 * t)).astype("float32")
    clip = np.concatenate([np.zeros(SR // 2, "float32"), burst, np.zeros(SR // 4, "float32")])
    back = decode(write_wav(tmp / "clip.wav", clip))
    assert abs(len(back) - len(clip)) < 10, "decode changed the clip length"
    cut, lead = trim(back)
    assert abs(lead - 0.47) < 0.03 and abs(len(cut) / SR - 1.06) < 0.04, f"trim off: lead={lead:.3f}s len={len(cut) / SR:.3f}s"
    assert abs(float(np.sqrt((cut ** 2).mean())) - 0.11) < 0.02, "trim did not level the clip"
    env = envelope(clip)
    assert len(env) == len(clip) // (SR // ENV_HZ) and env[:50].max() < 1e-3 < env[90]

    music = bed(tmp / "bed.wav")
    m = decode(music)
    assert abs(len(m) / SR - 32 * 60 / 104) < 0.01 and 0.02 < float(np.sqrt((m ** 2).mean())) < 0.4, "music bed looks wrong"

    # ducking: voice on for the middle 2 s of 6 s -> the bed must drop there and recover after
    voice = np.zeros(6 * SR, "float32")
    voice[2 * SR:4 * SR] = np.tile(burst, 2) * 0.4
    write_wav(tmp / "voice.wav", voice)
    duck = ducked_music(tmp / "voice.wav", music, 0.5, 6.0)
    mask = envelope(voice) > 0.01
    ratio = duck_ratio(duck, mask)
    assert ratio < 0.5, f"music is not ducking under the voice (ratio {ratio:.2f})"
    return f"audio: decode/trim/envelope OK, {len(m) / SR:.1f}s music bed, ducking ratio {ratio:.2f} (bed drops to {ratio:.0%} under speech)"


if __name__ == "__main__":
    print(selftest())
