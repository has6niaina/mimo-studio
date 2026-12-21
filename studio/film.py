"""Frame loop -> ffmpeg, captions, and the final audio mix."""
import subprocess
from pathlib import Path

from PIL import Image

from .pen import SS, paste_text

W, H, FPS = 1080, 1920, 30
# Sound effects: Kenney "Interface Sounds" (CC0, public domain), shipped in sons/.
SFX_DIR = Path(__file__).resolve().parents[1] / "sons"


def cues(words, groups, hold=0.6):
    """groups: [(first_word_index, last_word_index), ...] split by meaning."""
    out = []
    for i, g in enumerate(groups):
        a, b = g[0], g[1]
        text = g[2] if len(g) > 2 else " ".join(w["word"] for w in words[a:b + 1])
        start = words[a]["start"]
        end = words[b]["end"] + hold
        if i + 1 < len(groups):
            end = min(end, words[groups[i + 1][0]]["start"] - 0.03)
            if words[groups[i + 1][0]]["start"] - words[b]["end"] < 0.9:
                end = words[groups[i + 1][0]]["start"] - 0.03
        out.append({"start": round(start, 3), "end": round(end, 3), "text": text})
    return out


def draw_caption(img, cue_list, t, color, y=1620, size=50):
    for c in cue_list:
        if c["start"] <= t < c["end"]:
            paste_text(img, c["text"], W / 2, y, size, color, anchor="mt")


def render(path, duration, frame_fn, bg):
    n = int(round(duration * FPS))
    cmd = ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS),
           "-i", "-", "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p", str(path)]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    for f in range(n):
        t = f / FPS
        img = Image.new("RGB", (W * SS, H * SS), bg)
        frame_fn(img, t)
        proc.stdin.write(img.resize((W, H), Image.LANCZOS).tobytes())
    proc.stdin.close()
    if proc.wait():
        raise RuntimeError("ffmpeg failed")


def still(path, t, frame_fn, bg):
    img = Image.new("RGB", (W * SS, H * SS), bg)
    frame_fn(img, t)
    img.resize((W, H), Image.LANCZOS).save(path)


def sfx_path(name):
    return SFX_DIR / name


def mix_and_mux(picture, voice_wav, sfx, out, duration, music=None):
    """sfx: [(file_name, time_s, volume)]; music: (path, volume) or None, looped and faded out."""
    inputs = ["-i", str(picture), "-i", str(voice_wav)]
    chains = [f"[1:a]aresample=48000,aformat=channel_layouts=stereo,apad=whole_dur={duration}[v]"]
    labels = ["[v]"]
    n = 2
    if music:
        inputs += ["-stream_loop", "-1", "-i", str(music[0])]
        chains.append(f"[{n}:a]aresample=48000,aformat=channel_layouts=stereo,atrim=0:{duration},volume={music[1]},"
                      f"afade=t=in:d=0.5,afade=t=out:st={max(0, duration - 1.5)}:d=1.5[m]")
        labels.append("[m]")
        n += 1
    for i, (name, t, vol) in enumerate(sfx):
        inputs += ["-i", str(sfx_path(name))]
        ms = max(0, int(t * 1000))
        chains.append(f"[{n}:a]aresample=48000,aformat=channel_layouts=stereo,volume={vol},adelay={ms}|{ms}[s{i}]")
        labels.append(f"[s{i}]")
        n += 1
    chains.append("".join(labels) + f"amix=inputs={len(labels)}:duration=first:normalize=0,"
                  f"atrim=0:{duration},loudnorm=I=-15:TP=-1.5:LRA=11[a]")
    cmd = ["ffmpeg", "-v", "error", "-y", *inputs, "-filter_complex", ";".join(chains),
           "-map", "0:v", "-map", "[a]", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
           "-movflags", "+faststart", str(out)]
    subprocess.run(cmd, check=True)
