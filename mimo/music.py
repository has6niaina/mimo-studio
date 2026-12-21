"""Background music made on this computer: ``"music": {"mood": "suspense"}``.

No samples and no licences to worry about: every note is synthesised with numpy.
"""

from __future__ import annotations

import wave
from pathlib import Path

import numpy as np

SR = 44100
# mood: (seconds per bar, chords, melody notes per bar, instruments)
MOODS = {
    "suspense": (4.2, ("D2 A2 D3 F3", "D2 Bb2 F3", "C2 G2 Eb3", "D2 Ab2 D3"),
                 ("A4 F4", "E4", "Eb4 D4", ""), "pad piano"),
    "calm": (4.0, ("F2 C3 A3 E4", "D2 A2 F3 C4", "Bb1 F2 D3 A3", "C2 G2 E3 D4"),
             ("A4 C5", "F4 A4", "D5", "G4 E4"), "pad piano"),
    "happy": (2.0, ("C2 G3 C4 E4", "A1 A3 C4 E4", "F1 A3 C4 F4", "G1 B3 D4 G4"),
              ("E5 G5 E5 C5", "E5 C5 A4 C5", "F5 A5 F5 C5", "G5 D5 B4 D5"), "pluck beat"),
    "epic": (2.8, ("D2 A2 D3 F3 A3", "Bb1 F2 D3 F3", "F2 C3 F3 A3", "C2 G2 E3 G3"),
             ("D5 F5", "D5 Bb4", "C5 A4", "E5 G4"), "pad piano drum"),
}  # fmt: skip


def _hz(name: str) -> float:
    step = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}[name[0]] + name.count("#") - name.count("b")
    return 440 * 2 ** ((step + 12 * (int(name[-1]) - 4) - 9) / 12)


def _note(freq: float, seconds: float, partials, decay: float) -> np.ndarray:
    t = np.arange(int(seconds * SR)) / SR
    x = sum(a * np.sin(2 * np.pi * freq * m * t) * np.exp(-t * decay * (0.6 + 0.4 * m)) for m, a in partials)
    return x * np.minimum(1, t / 0.005) * np.minimum(1, (seconds - t) / 0.03)


def _pad(chord, seconds: float) -> np.ndarray:
    t = np.arange(int(seconds * SR)) / SR
    x = np.zeros((len(t), 2))
    for side in (0, 1):
        for i, name in enumerate(chord):
            f = _hz(name) * (1 + (0.0016 if side else -0.0016) * (i + 1))
            sway = 0.02 * np.sin(2 * np.pi * (4.5 + i * 0.3) * t + i)
            x[:, side] += sum(a * np.sin(2 * np.pi * f * m * t + sway * m) for m, a in ((1, 1), (2, 0.35), (3, 0.1)))
    edge = min(1.2, seconds / 3)
    return x / len(chord) * (np.minimum(1, t / edge) * np.minimum(1, (seconds - t) / edge))[:, None]


def compose(mood: str, seconds: float) -> np.ndarray:
    """Stereo samples between -1 and 1."""
    bar, chords, tune, band = MOODS[mood]
    out = np.zeros((int((seconds + 6) * SR), 2))
    noise = np.random.default_rng(5)

    def add(x, at, gain, pan=0.0):
        i = int(at * SR)
        x = np.repeat(x[:, None], 2, axis=1) * (1 - pan, 1 + pan) if x.ndim == 1 else x
        x = x[: max(0, len(out) - i)]
        out[i : i + len(x)] += x * gain

    piano, pluck = ((1, 1), (2, 0.42), (3, 0.2), (4, 0.1)), ((1, 1), (2, 0.5), (3, 0.25), (4, 0.12))
    for n in range(int(seconds / bar) + 1):
        at, chord, melody = n * bar, chords[n % 4].split(), tune[n % 4].split()
        if "pad" in band:
            add(_pad(chord, bar * 1.35), at, 0.55)
        for i, name in enumerate(melody):
            when = at + bar * i / max(len(melody), 1)
            if "pluck" in band:
                add(_note(_hz(name), 0.9, pluck, 6), when, 0.16, 0.3)
            elif n:  # let the pad speak first
                add(_note(_hz(name), 3.0, piano, 1.6), when, 0.26, 0.2)
                add(_note(_hz(name), 2.6, piano, 2.0), when + 0.34, 0.08, -0.5)
        if "pluck" in band:
            add(_note(_hz(chord[0]), 1.2, pluck, 4), at, 0.42)
            for beat in (0.25, 0.5, 0.75):
                for name in chord[1:]:
                    add(_note(_hz(name), 0.45, pluck, 11), at + bar * beat, 0.11, -0.25)
        t = np.arange(int(0.5 * SR)) / SR
        if "drum" in band:
            boom = np.sin(2 * np.pi * (48 * t + 5 * (1 - np.exp(-t * 26)))) * np.exp(-t * 8)
            add(boom, at, 0.6)
            add(boom, at + bar * 0.625, 0.35)
        if "beat" in band:
            for beat in (0, 0.5):
                add(np.sin(2 * np.pi * (55 * t + 4 * (1 - np.exp(-t * 35)))) * np.exp(-t * 14), at + bar * beat, 0.35)
            for beat in (0.25, 0.75):
                add(np.diff(noise.standard_normal(len(t)), prepend=0) * np.exp(-t * 45), at + bar * beat, 0.05)
    wet = out.copy()  # a little space around everything
    for delay, gain in ((0.043, 0.22), (0.071, 0.18), (0.113, 0.14), (0.187, 0.1), (0.29, 0.06)):
        i = int(delay * SR)
        wet[i:] += out[:-i, ::-1] * gain
    wet = wet[: int(seconds * SR)]
    return wet / (np.abs(wet).max() + 1e-9)


def write(mood: str, seconds: float, path) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    samples = (compose(mood, seconds) * 0.8 * 32767).astype("<i2")
    with wave.open(str(path), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(samples.tobytes())
    return path
