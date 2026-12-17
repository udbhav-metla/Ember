"""Cuts the demo video to the narration: one voice clip per line, footage from docs/video/shots.

    .venv\\Scripts\\python scripts\\edit.py --voice take.mp3                   # one recording of every line, in order
    .venv\\Scripts\\python scripts\\edit.py --voice-dir path\\to\\recordings   # or one clip per line, in name order
    .venv\\Scripts\\python scripts\\edit.py --preview                         # Windows' built-in voice, for timing

Writes docs/video/ember-final.mp4 (1920x1080, 30 fps): short-form editing, so jump cuts with a whip zoom and a
whoosh on every scene change, punch-ins on clicks, captions that pop in a few words at a time, big callouts with
pops, clicks and typing ticks, and a progress bar. Sound effects are synthesized here (no downloads).
"""
import argparse
import difflib
import json
import os
import re
import subprocess
import wave
from pathlib import Path

import imageio_ffmpeg
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
VID = ROOT / "docs" / "video"
SHOTS = VID / "shots"
WORK = VID / "work"
FFMPEG = imageio_ffmpeg.get_ffmpeg_exe()
SR = 48000
GAP = 0.12  # breath between lines: tight, short-form pacing

ORANGE, NAVY, WHITE, RED = "&H0050A0FF&", "&H00402A12&", "&H00FFFFFF&", "&H005A5AFF&"  # ASS is BGR

# what you say | footage (shot, second it starts at) | zoom focus | callout | extra sound
LINES = [
    dict(say="Hi, I'm Udbhav. I built Ember, an inbox for open-source maintainers.",
         shot="hero", at=0, focus=(0.3, 0.45), sticker="POV: you answer the same GitHub question every week"),
    dict(say="It drafts replies from your past answers, learns your style from your edits, and lets the public ask "
             "your past answers directly.", shot="finale", at=2, focus=(0.7, 0.35)),
    dict(say="The memory runs on Hindsight.", shot="memory", at=0.4, focus=(0.85, 0.3),
         callout="powered by Hindsight memory"),
    dict(say="Maintainers answer the same question every week, across GitHub, YouTube and forums.",
         shot="chapters", at=0, focus=(0.6, 0.4), callout="same question. every. week."),
    dict(say="Without memory, an AI draft is generic.", shot="inbox", at=0.2, focus=(0.2, 0.4)),
    dict(say="Here's the draft without memory: long, a greeting, a sign-off, no real fix. I would rewrite most of it.",
         shot="compare", at=0.4, focus=(0.35, 0.5), callout="397 words of filler", bad=True),
    dict(say="Now with memory. Before writing, Ember recalls related answers from Hindsight.",
         shot="draft", at=0, focus=(0.55, 0.45), callout="139 words. straight to the fix"),
    dict(say="These are the ones it pulled, and these are the ones it actually used.",
         shot="draft", at=4.2, focus=(0.55, 0.5)),
    dict(say="Every command and link is checked against my past answers. Anything I never said gets flagged in red.",
         shot="checks", at=0, focus=(0.4, 0.45), callout="no made-up commands"),
    dict(say="When I mark it answered, Ember saves two memories: my reply for the public, and the asker's question, "
             "kept private.", shot="answer", at=0, focus=(0.6, 0.6), callout="public reply + private question"),
    dict(say="Then it learns a lesson from my edit, and the voice model updates.",
         shot="memory", at=1.2, focus=(0.85, 0.45)),
    dict(say="Questions that ask the same thing get grouped. Answer one, and Ember drafts the rest from your answer.",
         shot="repeats", at=0, focus=(0.3, 0.4), callout="answer once. resolve the repeats."),
    dict(say="And my team gets a digest in my Band room. Counts only. A stranger's text never goes there.",
         shot="band", at="reveal", focus=(0.5, 0.4), callout="Band digest"),
    dict(say="This is the public page. It can only recall approved answers.", shot="ask", at=0.2, focus=(0.5, 0.3)),
    dict(say="Here's the answer, built from my past replies.", shot="ask", at="reveal", focus=(0.5, 0.45),
         sfx="ding"),
    dict(say="And the proof: with memory, drafts needed almost no changes. Without it, most of each reply was "
             "rewritten.", shot="report", at="reveal", focus=(0.5, 0.5), callout="84% rewritten  >  under 2%",
         sfx="impact"),
    dict(say="Every project gets its own Hindsight bank, so one repo's answers can never leak into another's.",
         shot="memory", at=2.5, focus=(0.85, 0.4), callout="one memory bank per repo"),
    dict(say="What surprised me: the hard part of agent memory isn't recall. It's trust.",
         shot="hero", at=4, focus=(0.32, 0.55), callout="it's trust", sfx="impact"),
    dict(say="Once I tagged every memory by who it came from, the public page could safely answer for me.",
         shot="finale", at=7, focus=(0.6, 0.4)),
    dict(say="If people keep asking you the same things, point Ember at your repo and let it remember for you.",
         shot="finale", at=4, focus=(0.6, 0.4)),
    dict(say="The code's on GitHub. Link below.", shot="hero", at=9, focus=(0.3, 0.45),
         callout="github.com/udbhav-metla/Ember"),
]

KEYWORDS = {"memory", "hindsight", "ember", "trust", "public", "approved", "red", "voice", "private", "proof",
            "never", "generic", "github", "used", "pulled", "same", "two", "lesson", "safely"}


# ---------- sound effects, synthesized ----------
def env(n, attack, decay):
    t = np.arange(n) / SR
    return np.minimum(1, t / max(attack, 1e-4)) * np.exp(-t / decay)


def noise(n, seed):
    return np.random.default_rng(seed).standard_normal(n)


def lowpass(x, k):
    k = max(1, int(k))
    return np.convolve(x, np.ones(k) / k, mode="same")


def sfx_whoosh():
    n = int(0.42 * SR)
    t = np.arange(n) / n
    x = noise(n, 1)
    out = np.zeros(n)
    for i, k in enumerate((40, 16, 6)):  # noise sweeping from dark to bright and back
        w = np.exp(-((t - (0.35 + 0.15 * i)) ** 2) / 0.02)
        out += lowpass(x, k) * w
    return out / np.abs(out).max() * 0.55


def sfx_click():
    n = int(0.05 * SR)
    t = np.arange(n) / SR
    return (noise(n, 2) * env(n, 0.0005, 0.004) * 0.5 + np.sin(2 * np.pi * 1800 * t) * env(n, 0.0005, 0.012)) * 0.5


def sfx_tick(seed):
    n = int(0.03 * SR)
    return lowpass(noise(n, seed), 3) * env(n, 0.0003, 0.005) * 0.22


def sfx_pop():
    n = int(0.12 * SR)
    t = np.arange(n) / SR
    f = 500 + 900 * (t / t[-1])
    return np.sin(2 * np.pi * np.cumsum(f) / SR) * env(n, 0.002, 0.035) * 0.55


def sfx_ding():
    n = int(1.1 * SR)
    t = np.arange(n) / SR
    tone = sum(a * np.sin(2 * np.pi * f * t) for f, a in ((1318.5, 1), (1975.5, 0.45), (2637, 0.2)))
    return tone * env(n, 0.003, 0.32) * 0.3


def sfx_impact():
    n = int(0.9 * SR)
    t = np.arange(n) / SR
    f = 110 * np.exp(-t * 6) + 42
    boom = np.sin(2 * np.pi * np.cumsum(f) / SR) * env(n, 0.002, 0.28)
    return (boom + lowpass(noise(n, 3), 8) * env(n, 0.001, 0.05) * 0.6) * 0.7


SFX = {"whoosh": sfx_whoosh(), "click": sfx_click(), "pop": sfx_pop(), "ding": sfx_ding(),
       "impact": sfx_impact(), "tick": [sfx_tick(s) for s in range(4, 10)]}


# ---------- voice ----------
def read_audio(path) -> np.ndarray:
    raw = subprocess.run([FFMPEG, "-loglevel", "error", "-i", str(path), "-f", "s16le", "-ac", "1", "-ar", str(SR),
                          "-"], capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.int16).astype(np.float32) / 32768


def trim_silence(x: np.ndarray) -> np.ndarray:
    win = int(0.02 * SR)
    frames = np.sqrt(np.convolve(x ** 2, np.ones(win) / win, mode="same"))
    loud = np.where(frames > max(0.01, frames.max() * 0.06))[0]
    if not len(loud):
        return x
    pad = int(0.06 * SR)
    return x[max(0, loud[0] - pad): loud[-1] + pad]


def level(x: np.ndarray) -> np.ndarray:
    rms = np.sqrt(np.mean(x ** 2)) or 1
    return x * (0.1 / rms)  # about -20 dBFS: room on top for the effects


def tts_preview(n: int) -> list[Path]:
    """Windows' built-in voice reads each line: a stand-in to check the cut until the real takes arrive."""
    out = WORK / "tts"
    out.mkdir(parents=True, exist_ok=True)
    script = out / "speak.ps1"
    lines = "\n".join(f"$s.SetOutputToWaveFile('{out / f'{i:02d}.wav'}'); $s.Speak('{l['say'].replace(chr(39), chr(39) * 2)}')"
                      for i, l in enumerate(LINES[:n], 1))
    script.write_text("Add-Type -AssemblyName System.Speech\n$s = New-Object System.Speech.Synthesis.SpeechSynthesizer\n"
                      "$s.Rate = 1\n" + lines + "\n$s.Dispose()\n", encoding="utf-8")
    subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(script)], check=True)
    return [out / f"{i:02d}.wav" for i in range(1, n + 1)]


CLEAN = "highpass=f=80,afftdn=nr=18:nf=-38:tn=1,agate=threshold=0.02:ratio=3:attack=5:release=180,lowpass=f=13000"


def transcribe(path) -> list[dict]:
    """Word timings for a whole take, on this machine (faster-whisper); cached next to the work files."""
    cache = WORK / f"words-{Path(path).stem}.json"
    if cache.exists():
        return json.loads(cache.read_text())
    os.environ.pop("HF_TOKEN", None)  # the model is public: a stale login only gets in the way
    os.environ["HF_HUB_DISABLE_IMPLICIT_TOKEN"] = "1"
    from faster_whisper import WhisperModel
    wav = WORK / "take16k.wav"  # decode with ffmpeg: phone MP3s can carry a header that hides most of the take
    subprocess.run([FFMPEG, "-y", "-loglevel", "error", "-i", str(path), "-ac", "1", "-ar", "16000", str(wav)], check=True)
    segs, _ = WhisperModel("small.en", device="cpu", compute_type="int8").transcribe(
        str(wav), word_timestamps=True, condition_on_previous_text=False,
        initial_prompt="Ember, Hindsight, GitHub, Band, maintainers.")  # the speech-detector filter dropped whole takes
    words = [{"w": w.word.strip(), "s": round(w.start, 2), "e": round(w.end, 2)} for s in segs for w in s.words]
    cache.write_text(json.dumps(words))
    return words


def norm_words(text):
    return [re.sub(r"[^a-z0-9]", "", w.lower()) for w in text.split()]


def align(words) -> list[tuple[int, int]]:
    """Which transcript words belong to each script line: match the two word streams, then each line starts at
    its first matched word (moved back by any unmatched words before it)."""
    script, owner = [], []
    for i, l in enumerate(LINES):
        script += norm_words(l["say"])
        owner += [i] * len(norm_words(l["say"]))
    heard = [re.sub(r"[^a-z0-9]", "", w["w"].lower()) for w in words]
    to_heard = {}
    for a, b, n in difflib.SequenceMatcher(None, script, heard, autojunk=False).get_matching_blocks():
        for k in range(n):
            to_heard[a + k] = b + k
    firsts, lasts = [], []
    for i in range(len(LINES)):
        hits = [to_heard[j] for j in range(len(script)) if owner[j] == i and j in to_heard]
        if not hits:
            raise SystemExit(f"Line {i + 1} wasn't found in the recording: \"{LINES[i]['say']}\"")
        firsts.append(hits[0])
        lasts.append(hits[-1])
    # unmatched words between two lines (misheard, or said twice) go to whichever side of the longest pause they're on
    starts = [0]
    for i in range(1, len(LINES)):
        lo, hi = lasts[i - 1] + 1, max(firsts[i], lasts[i - 1] + 1)
        starts.append(max(range(lo, hi + 1), key=lambda k: (round(words[k]["s"] - words[k - 1]["e"], 2), k) if k < len(words) else (-1, k)))
    return list(zip(starts, starts[1:] + [len(words)]))


def split_take(path) -> tuple[list[np.ndarray], list[list[float]]]:
    """One recording of the whole script -> a cleaned clip per line, plus each line's word start times."""
    words = transcribe(path)
    raw = subprocess.run([FFMPEG, "-loglevel", "error", "-i", str(path), "-af", CLEAN, "-f", "s16le", "-ac", "1",
                          "-ar", str(SR), "-"], capture_output=True, check=True).stdout
    full = np.frombuffer(raw, np.int16).astype(np.float32) / 32768
    win = int(0.03 * SR)
    energy = np.sqrt(np.convolve(full ** 2, np.ones(win) / win, mode="same"))

    def quiet(t, before, after):  # word timings can be off by a syllable: cut where the audio is quietest
        a, b = int(max(0, t - before) * SR), int(min(len(full) / SR, t + after) * SR)
        return (a + int(np.argmin(energy[a:b]))) / SR if b > a else t

    clips, times = [], []
    for a, b in align(words):
        t0 = quiet(words[a]["s"], 0.35, 0.05) if a else max(0, words[a]["s"] - 0.1)
        t1 = quiet(words[b - 1]["e"], 0.05, 0.35) if b < len(words) else words[b - 1]["e"] + 0.2
        clip = full[int(t0 * SR): int(t1 * SR)].copy()
        fade = int(0.02 * SR)
        clip[:fade] *= np.linspace(0, 1, fade)
        clip[-fade:] *= np.linspace(1, 0, fade)
        clips.append(level(clip))
        times.append([w["s"] - t0 for w in words[a:b]])
    return clips, times


# ---------- music, synthesized ----------
def music(total, voice_env) -> np.ndarray:
    """A soft lo-fi bed: warm chords, a quiet arpeggio and a muted kick at 84 bpm, ducked under the voice."""
    n = int(total * SR)
    t = np.arange(n) / SR
    beat = 60 / 84
    bar = beat * 4
    chords = [(57, 60, 64, 67), (53, 57, 60, 64), (48, 52, 55, 59), (55, 59, 62, 66)]  # Am7 Fmaj7 Cmaj7 G
    hz = lambda m: 440 * 2 ** ((m - 69) / 12)
    out = np.zeros(n, np.float32)
    for k in range(int(total / bar) + 1):
        notes, s = chords[k % 4], int(k * bar * SR)
        seg = np.arange(min(int(bar * SR) + int(0.6 * SR), n - s)) / SR
        if not len(seg):
            break
        shape = np.minimum(1, seg / 0.5) * np.exp(-seg / (bar * 1.2))
        pad = sum(np.sin(2 * np.pi * hz(m) * seg) + 0.3 * np.sin(2 * np.pi * hz(m) * 2.003 * seg) for m in notes)
        pad += 0.8 * np.sin(2 * np.pi * hz(notes[0] - 12) * seg)
        out[s:s + len(seg)] += (pad * shape * 0.05).astype(np.float32)
        for j in range(8):  # eighth-note arpeggio
            a = int(s + j * beat / 2 * SR)
            m = notes[[0, 2, 1, 3, 2, 1, 3, 2][j]] + 12
            ln = min(int(0.4 * SR), n - a)
            if ln <= 0:
                continue
            tt = np.arange(ln) / SR
            out[a:a + ln] += (np.sin(2 * np.pi * hz(m) * tt) * env(ln, 0.004, 0.12) * 0.035).astype(np.float32)
        for j in range(4):  # muted kick on every beat
            a = int(s + j * beat * SR)
            ln = min(int(0.25 * SR), n - a)
            if ln <= 0:
                continue
            tt = np.arange(ln) / SR
            out[a:a + ln] += (np.sin(2 * np.pi * np.cumsum(55 + 60 * np.exp(-tt * 30)) / SR)
                              * env(ln, 0.002, 0.07) * 0.09).astype(np.float32)
    out = lowpass(out, 6)  # soften the top
    duck = 1 - 0.55 * np.clip(voice_env[:n] / 0.05, 0, 1)  # dip under the voice
    fade = np.minimum(1, np.minimum(t / 1.5, (total - t) / 2.5))
    return out * duck * fade * 0.9


# ---------- picture ----------
def clip_length(path) -> float:
    err = subprocess.run([FFMPEG, "-hide_banner", "-i", str(path), "-f", "null", "-"], capture_output=True,
                         text=True).stderr
    return float(sum(x * float(y) for x, y in zip((3600, 60, 1), re.findall(r"time=(\d+):(\d+):([\d.]+)", err)[-1])))


def first_good_frame(path) -> float:
    """The recorder's first frames can be the page still sizing up: a small page on grey. Find where it fills."""
    raw = subprocess.run([FFMPEG, "-loglevel", "error", "-i", str(path), "-t", "8", "-vf", "fps=10,scale=32:18",
                          "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True, check=True).stdout
    frames = np.frombuffer(raw, np.uint8).reshape(-1, 18, 32, 3).astype(int)
    for k, f in enumerate(frames):
        corner = f[12:, 22:].reshape(-1, 3)
        grey = np.mean((np.abs(corner - 128) < 12).all(axis=1))
        if grey < 0.3:
            return k / 10
    return 0.0


def clean_shot(name) -> Path:
    src = SHOTS / f"{name}.mp4"
    cut = first_good_frame(src)
    if cut < 0.05:
        return src
    out = WORK / "clean" / f"{name}.mp4"
    out.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run([FFMPEG, "-y", "-loglevel", "error", "-ss", f"{cut + 0.1:.2f}", "-i", str(src), "-c:v", "libx264",
                    "-preset", "fast", "-crf", "16", str(out)], check=True)
    print(f"  {name}: cut {cut + 0.1:.1f}s of unsized frames", flush=True)
    return out


def shot_meta():
    """Clips can come out shorter than logged (the recorder drops frames under load); they end where the action
    ends, so shift every logged time by the difference."""
    meta = json.loads((SHOTS / "shots.json").read_text())
    for name, m in meta.items():
        m["path"] = clean_shot(name)
        real = clip_length(m["path"])
        m["shift"] = real - m["duration"]
        m["duration"] = real
        for e in m["events"]:
            e["t"] += m["shift"]
    return meta


def in_point(line, meta):
    at = line["at"]
    if at == "reveal":
        rv = [e["t"] for e in meta[line["shot"]]["events"] if e["kind"] == "reveal"]
        return max(0, (rv[0] if rv else 0) - 0.4)
    return max(0, min(at + meta[line["shot"]]["shift"], meta[line["shot"]]["duration"] - 1.5))


def render_segment(i, line, start, dur, meta, new_scene):
    m = meta[line["shot"]]
    avail = m["duration"] - start
    slow = 1.0  # never stretch footage: duplicated frames read as lag. Short footage holds its last frame.
    fx, fy = line["focus"]
    # punch-in: on the first click inside this segment, cut to 1.28x centred on the click
    clicks = [e for e in m["events"] if e["kind"] == "click" and start + 0.3 < e["t"] < start + dur / slow - 0.4]
    # steady framing per line (a slow continuous zoom wobbles a pixel every frame); moves are short and eased
    base = 1.0 if i % 2 else 1.12
    ease = lambda a, d: f"(1-pow(1-min(1,max(0,(t-{a:.3f})/{d})),3))"  # ease-out cubic, 0 -> 1
    zexpr = f"({base}+0.16*(1-{ease(0, 0.35)}))" if new_scene else f"{base}"
    xexpr, yexpr = f"{fx}", f"{fy}"
    if clicks:
        c = clicks[0]
        tc = (c["t"] - start) * slow - 0.1
        px, py, e = c["x"] / 1920, c["y"] / 1080, ease(tc, 0.3)
        zexpr = f"({zexpr}+({1.3 - base:.3f})*{e})"
        xexpr, yexpr = f"({fx}+({px - fx:.3f})*{e})", f"({fy}+({py - fy:.3f})*{e})"
    xexpr, yexpr = f"(in_w-1920)*{xexpr}", f"(in_h-1080)*{yexpr}"
    vf = (f"trim=start={start:.3f},setpts=(PTS-STARTPTS)*{slow:.3f},tpad=stop_mode=clone:stop_duration={dur + 1:.2f},"
          f"trim=duration={dur:.3f},fps=30,"
          f"scale=w='trunc(1920*{zexpr}/2)*2':h=-2:eval=frame:flags=lanczos,"
          f"crop=1920:1080:x='max(0,min(in_w-1920,{xexpr}))':y='max(0,min(in_h-1080,{yexpr}))',setsar=1,"
          f"vignette=angle=PI/7,eq=contrast=1.04:saturation=1.06,format=yuv420p")
    out = WORK / f"seg{i:02d}.mp4"
    subprocess.run([FFMPEG, "-y", "-loglevel", "error", "-i", str(m["path"]), "-vf", vf, "-an",
                    "-c:v", "libx264", "-preset", "medium", "-crf", "17", str(out)], check=True)
    # clicks and keystrokes that land in this segment, in segment time
    hits = [((e["t"] - start) * slow, e["kind"]) for e in m["events"]
            if e["kind"] in ("click", "key") and 0 <= (e["t"] - start) * slow < dur]
    return out, hits


# ---------- captions and callouts (ASS) ----------
def ass_time(s):
    return f"{int(s // 3600)}:{int(s % 3600 // 60):02d}:{s % 60:05.2f}"


def chunks(text):
    words = text.split()
    out, cur = [], []
    for w in words:
        cur.append(w)
        if len(cur) == 3 or re.search(r"[.,:?!]$", w):
            out.append(cur)
            cur = []
    if cur:
        out.append(cur)
    return out


def caption_text(words):
    parts = []
    for w in words:
        bare = re.sub(r"[^\w'-]", "", w).lower()
        parts.append("{\\c" + ORANGE + "}" + w + "{\\c" + WHITE + "}" if bare in KEYWORDS else w)
    return " ".join(parts)


def build_ass(timeline, word_times):
    head = f"""[Script Info]
ScriptType: v4.00+
PlayResX: 1920
PlayResY: 1080
WrapStyle: 0

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Cap,Bahnschrift,78,{WHITE},{WHITE},&H50000000&,&H78000000&,-1,0,0,0,100,100,0.5,0,1,2.5,4,2,160,160,100,1
Style: Callout,Bahnschrift,80,{NAVY},{NAVY},{ORANGE},&H00000000&,-1,0,0,0,100,100,0.5,0,3,20,0,8,160,160,104,1
Style: Bad,Bahnschrift,80,{WHITE},{WHITE},{RED},&H00000000&,-1,0,0,0,100,100,0.5,0,3,20,0,8,160,160,104,1
Style: Sticker,Bahnschrift,50,&H00101010&,&H00101010&,{WHITE},&H00000000&,-1,0,0,0,100,100,0.3,0,3,14,0,8,160,160,72,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    # a soft rise, not a bounce; a blurred dark halo keeps words readable over busy code
    pop = "{\\fad(70,0)\\bord7\\3c&H000000&\\3a&H70&\\blur7\\fscx86\\fscy86\\t(0,140,0.5,\\fscx100\\fscy100)}"
    ev, pops = [], []
    for (line, t0, dur, voice_dur), heard in zip(timeline, word_times):
        groups = chunks(line["say"])
        if heard:  # each chunk appears when its first word is spoken (script and transcript counts can differ)
            n, k, starts = len(line["say"].split()), 0, []
            for g in groups:
                starts.append(t0 + heard[min(len(heard) - 1, round(k * len(heard) / n))])
                k += len(g)
        else:
            weights = [sum(len(w) for w in g) + 4 for g in groups]
            starts = list(t0 + 0.04 + np.cumsum([0] + weights[:-1]) * voice_dur / sum(weights))
        ends = starts[1:] + [t0 + voice_dur]
        for g, a, b in zip(groups, starts, ends):
            ev.append(f"Dialogue: 1,{ass_time(a)},{ass_time(max(b, a + 0.2))},Cap,,0,0,0,,{pop}{caption_text(g)}")
        if line.get("callout"):
            ct = t0 + min(0.6, dur * 0.2)
            style = "Bad" if line.get("bad") else "Callout"
            ev.append(f"Dialogue: 2,{ass_time(ct)},{ass_time(t0 + dur - 0.05)},{style},,0,0,0,,"
                      "{\\fad(90,140)\\frz-1.5\\fscx70\\fscy70\\t(0,200,0.4,\\fscx100\\fscy100)}"
                      + line["callout"])
            pops.append(ct)
        if line.get("sticker"):
            ev.append(f"Dialogue: 2,{ass_time(t0 + 0.2)},{ass_time(t0 + dur)},Sticker,,0,0,0,,"
                      "{\\fad(90,140)\\frz1.5\\fscx70\\fscy70\\t(0,200,0.4,\\fscx100\\fscy100)}"
                      + line["sticker"])
            pops.append(t0 + 0.2)
    return head + "\n".join(ev) + "\n", pops


# ---------- assembly ----------
def write_wav(path, x):
    x = np.clip(x, -1, 1)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes((x * 32767).astype(np.int16).tobytes())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--voice", help="one recording of the whole script, read in order")
    ap.add_argument("--voice-dir", help="folder with one recording per line, sorted by file name")
    ap.add_argument("--preview", action="store_true", help="use Windows' built-in voice instead")
    a = ap.parse_args()
    WORK.mkdir(parents=True, exist_ok=True)
    word_times = [None] * len(LINES)
    if a.voice:
        voices, word_times = split_take(a.voice)
    elif a.voice_dir:
        files = sorted((p for p in Path(a.voice_dir).iterdir() if p.suffix.lower() in
                        (".wav", ".mp3", ".m4a", ".aac", ".ogg", ".opus", ".flac", ".webm", ".mp4")),
                       key=lambda p: [int(s) if s.isdigit() else s.lower() for s in re.split(r"(\d+)", p.name)])
        if len(files) != len(LINES):
            raise SystemExit(f"Found {len(files)} recordings, expected {len(LINES)} (one per line).")
    else:
        files = tts_preview(len(LINES))
    if not a.voice:
        voices = [level(trim_silence(read_audio(f))) for f in files]

    meta = shot_meta()
    timeline, segs, t, prev_shot = [], [], 0.0, None
    sfx_at = []  # (time, name)
    for i, (line, v) in enumerate(zip(LINES, voices)):
        vd = len(v) / SR
        dur = vd + GAP
        new_scene = line["shot"] != prev_shot
        path, hits = render_segment(i, line, in_point(line, meta), dur, meta, new_scene)
        segs.append(path)
        timeline.append((line, t, dur, vd))
        if new_scene and i:
            sfx_at.append((t - 0.18, "whoosh"))
        for ht, kind in hits:
            sfx_at.append((t + ht, "click" if kind == "click" else "tick"))
        if line.get("sfx"):
            sfx_at.append((t + 0.15, line["sfx"]))
        t += dur
        prev_shot = line["shot"]
        print(f"{i + 1:2d}  {timeline[-1][1]:6.2f}s  {dur:5.2f}s  {line['shot']}", flush=True)
    total = t

    ass, pops = build_ass(timeline, word_times)
    (WORK / "captions.ass").write_text(ass, encoding="utf-8")
    sfx_at += [(p, "pop") for p in pops]

    mix = np.zeros(int((total + 1.5) * SR), np.float32)
    for (line, t0, dur, vd), v in zip(timeline, voices):
        s = int(t0 * SR)
        mix[s:s + len(v)] += v
    win = int(0.05 * SR)
    voice_env = np.sqrt(np.convolve(mix ** 2, np.ones(win) / win, mode="same"))
    mix[: int(total * SR)] += music(total, voice_env)
    ticks = 0
    for st, name in sfx_at:
        clip = SFX[name][ticks % len(SFX[name])] if name == "tick" else SFX[name]
        ticks += name == "tick"
        gain = {"whoosh": 0.5, "click": 0.55, "tick": 0.6, "pop": 0.4, "ding": 0.45, "impact": 0.5}[name]
        s = max(0, int(st * SR))
        mix[s:s + len(clip)] += clip[: len(mix) - s] * gain
    peak = np.abs(mix).max()
    if peak > 0.95:  # gentle limiter: scale down only the overshoot
        mix = np.tanh(mix / peak * 1.4) / np.tanh(1.4) * 0.95
    write_wav(WORK / "mix.wav", mix[: int(total * SR)])

    (WORK / "list.txt").write_text("".join(f"file '{p.as_posix()}'\n" for p in segs))
    final = VID / "ember-final.mp4"
    ass_path = (WORK / "captions.ass").as_posix().replace(":", r"\:")
    subprocess.run([FFMPEG, "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(WORK / "list.txt"),
                    "-i", str(WORK / "mix.wav"),
                    "-vf", f"drawbox=x=0:y=0:w='iw*t/{total:.2f}':h=6:color=0xFFA050@0.9:t=fill,ass='{ass_path}':fontsdir='C\\:/Windows/Fonts'",
                    "-map", "0:v", "-map", "1:a", "-c:v", "libx264", "-preset", "slow", "-crf", "18",
                    "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart",
                    "-t", f"{total:.2f}", str(final)], check=True)
    # the timestamps to read from
    (VID / "script-timestamps.txt").write_text("\n".join(
        f"{i:02d}  {int(t0 // 60)}:{t0 % 60:05.2f}  ({dur:.1f}s)  {line['say']}"
        for i, (line, t0, dur, vd) in enumerate(timeline, 1)) + "\n", encoding="utf-8")
    print(f"wrote {final}  {total:.1f}s  {final.stat().st_size / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
