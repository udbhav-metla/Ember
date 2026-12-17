"""Records the 3-minute demo video on a fixed timeline that matches the narration, second by second.

Writes docs/video/ember-demo.mp4 (1920x1080, silent) and ember-demo.srt (your lines at the right seconds).
Play the MP4 with the SRT beside it, read the captions aloud, record your voice, then merge:
    .venv\\Scripts\\python scripts\\record_demo.py --voice path\\to\\voice.m4a

Before recording, draft the demo question both ways so the run never waits on the model:
    POST /api/items/<ID>/draft {"memory": false} and {"memory": true}
"""
import argparse
import shutil
import subprocess
import sys
import time
from pathlib import Path

import imageio_ffmpeg
from playwright.sync_api import sync_playwright

BASE = "http://localhost:8765"
ITEM = "github:d5de12e44c9f"   # [Bug]: OLLAMA_HOST with uppercase scheme gets the wrong default port
QUESTION = "How do I let other machines on my network use Ollama?"
OUT = Path(__file__).resolve().parents[1] / "docs" / "video"
FFMPEG = imageio_ffmpeg.get_ffmpeg_exe()

# (start, end, line): what you say, timed to what's on screen
LINES = [
    (0, 9, "Hi, I'm Udbhav. I built Ember, an inbox for open-source maintainers."),
    (9, 21, "It drafts replies from your past answers, learns your style from your edits, and lets the public ask your past answers directly."),
    (21, 30, "The memory runs on Hindsight."),
    (30, 42, "Maintainers answer the same question every week, across GitHub, YouTube and forums."),
    (42, 50, "Without memory, an AI draft is generic."),
    (50, 60, "Here's the draft without memory: long, a greeting, a sign-off, no real fix. I'd rewrite most of it."),
    (60, 68, "Now with memory. Before writing, Ember recalls related answers from Hindsight."),
    (68, 80, "These are the ones it pulled, and these are the ones it actually used."),
    (80, 90, "Every command and link is checked against my past answers. Anything I never said is underlined in red."),
    (90, 104, "When I mark it answered, Ember saves two memories: my reply for the public, and the asker's question kept private."),
    (104, 115, "Then it learns a lesson from my edit, and the voice model updates. You can see it here."),
    (115, 128, "This is the public page. It only recalls approved answers, by tag."),
    (128, 140, "Here's the answer, built from three past replies."),
    (140, 150, "And the measurement: with memory, drafts needed almost no changes. Without it, most of the reply was rewritten."),
    (150, 163, "What surprised me: the hard part of agent memory isn't recall, it's trust."),
    (163, 175, "Once I tagged every memory by who it came from, the public page could safely answer for me."),
    (175, 180, "The code's on GitHub, link below."),
]

# a visible cursor: Playwright's recordings don't show the real one
CURSOR = """
addEventListener('DOMContentLoaded', () => {
  const c = document.createElement('div');
  c.style.cssText = 'position:fixed;z-index:2147483647;width:22px;height:22px;margin:-11px 0 0 -11px;border-radius:50%;' +
    'border:2.5px solid #fff;background:rgba(255,160,80,.45);pointer-events:none;transition:transform .12s;left:-40px;top:-40px';
  document.body.appendChild(c);
  addEventListener('mousemove', e => { c.style.left = e.clientX + 'px'; c.style.top = e.clientY + 'px'; }, true);
  addEventListener('mousedown', () => c.style.transform = 'scale(.7)', true);
  addEventListener('mouseup', () => c.style.transform = '', true);
});
"""


class Run:
    def __init__(self, page):
        self.page, self.t0, self.mouse = page, None, (960, 540)

    def start(self):
        self.t0 = time.time()

    def at(self, t):  # wait until second t of the timeline
        delay = self.t0 + t - time.time()
        if delay > 0:
            time.sleep(delay)
        elif delay < -1.5:
            print(f"  late by {-delay:.1f}s at {t}s")
        print(f"  at {t}s", flush=True)

    def move(self, selector, steps=25):
        box = self.page.locator(selector).first.bounding_box(timeout=6000)
        x, y = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
        self.page.mouse.move(x, y, steps=steps)
        self.mouse = (x, y)

    def click(self, selector):
        self.page.locator(selector).first.scroll_into_view_if_needed(timeout=6000)
        self.move(selector)
        time.sleep(0.25)
        try:
            self.page.locator(selector).first.click(timeout=6000)
        except Exception as e:  # a missed click shouldn't stall the whole timeline
            print(f"  click {selector} failed: {str(e)[:80]}")

    def scroll(self, to_y, seconds):  # smooth scroll to an absolute position
        start = self.page.evaluate("scrollY")
        n = max(1, int(seconds * 30))
        for i in range(1, n + 1):
            f = i / n
            f = f * f * (3 - 2 * f)
            self.page.evaluate(f"scrollTo(0, {start + (to_y - start) * f})")
            time.sleep(seconds / n)

    def scroll_to(self, selector, seconds=1.2, block=0.3):
        y = self.page.evaluate(f"(() => {{ const e = document.querySelector({selector!r}); "
                               f"return e.getBoundingClientRect().top + scrollY - innerHeight * {block}; }})()")
        self.scroll(max(0, y), seconds)

    def goto(self, path, zoom=None):
        self.page.goto(BASE + path)
        if zoom:
            self.page.evaluate(f"document.documentElement.style.zoom = '{zoom}'")
        self.page.mouse.move(*self.mouse)


def timeline(r):
    p = r.page
    # 0:00 intro: the home page hero, the walkthrough boiling behind it
    r.at(14)
    r.scroll(260, 6)
    r.at(22)
    r.scroll(0, 4)
    # 0:30 the problem: chapters 1 and 2 of the walkthrough
    r.at(30)
    r.scroll_to("[data-chapter='1']", 4, 0.25)
    r.at(36)
    r.scroll_to("[data-chapter='2']", 4, 0.25)
    # 0:42 the inbox, the demo question, the draft without memory
    r.at(42)
    r.goto("/app", 1.2)
    p.wait_for_timeout(1800)
    r.click(f".item[data-id='{ITEM}']")
    r.at(50)
    r.click("#compare-btn")
    p.wait_for_selector(".compare")
    p.wait_for_timeout(400)
    r.scroll_to(".compare", 1.4, 0.1)
    r.at(55)
    r.page.mouse.move(700, 600, steps=20)
    r.scroll(p.evaluate("scrollY") + 260, 3)
    # 1:00 the draft with memory and what it recalled
    r.at(60)
    r.click("#compare-btn")  # hide the comparison
    r.scroll_to("#editor", 1.4, 0.15)
    r.at(68)
    r.click(".recalled summary")
    p.wait_for_timeout(300)
    r.scroll_to(".recalled", 1.6, 0.2)
    r.at(74)
    r.move(".fact.used", 30)
    # 1:20 the command check
    r.at(80)
    r.scroll_to(".checks", 1.4, 0.3)
    r.move(".checks li.unverified", 30)
    # 1:30 edit a line, mark it answered, the memory drawer
    r.at(90)
    r.scroll_to("#editor", 1.2, 0.15)
    r.click("#editor")
    p.keyboard.press("Control+Home")
    p.keyboard.type("Short version: ", delay=70)
    r.at(98)
    r.click("#answer-btn")
    r.at(104)
    r.click("#memory-btn")
    p.wait_for_timeout(1500)
    r.move("#mem-view", 30)
    # 1:55 the public Ask page
    r.at(115)
    r.goto("/ask/ollama/ollama", 1.2)
    p.wait_for_timeout(1500)
    r.click("#q")
    p.keyboard.type(QUESTION, delay=55)
    r.at(124)
    r.click("#ask-btn")
    p.wait_for_selector("#result:not([hidden]) .result-head", timeout=25000)
    r.scroll_to("#result", 1.4, 0.15)
    r.at(132)
    if p.locator("#result details summary").count():
        r.click("#result details summary")
    # 2:20 the memory report
    r.at(140)
    r.goto("/app", 1.2)
    p.wait_for_timeout(1500)
    r.click("#memory-btn")
    p.wait_for_timeout(1200)
    r.click("#report-btn")
    p.wait_for_selector(".report-chart")
    r.move(".report-figs", 40)
    # 2:30 takeaway: back to the walkthrough's last chapter
    r.at(150)
    r.goto("/")
    p.wait_for_timeout(1500)
    r.scroll_to("[data-chapter='5']", 6, 0.25)
    r.at(166)
    r.scroll_to("#try", 5, 0.2)
    r.at(180)


def srt():
    def ts(s):
        return f"00:{int(s) // 60:02d}:{int(s) % 60:02d},000"
    return "\n".join(f"{i}\n{ts(a)} --> {ts(b)}\n{line}\n" for i, (a, b, line) in enumerate(LINES, 1))


def reset():
    """Retakes: put the demo question back to open, keeping its two prepared drafts."""
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from app import db
    with db.conn() as c:
        c.execute("DELETE FROM replies WHERE item_id=?", (ITEM,))
        c.execute("UPDATE items SET status='new' WHERE id=?", (ITEM,))


def record():
    reset()
    OUT.mkdir(parents=True, exist_ok=True)
    raw = OUT / "raw"
    shutil.rmtree(raw, ignore_errors=True)
    with sync_playwright() as pw:
        browser = pw.chromium.launch(args=["--use-angle=swiftshader", "--enable-unsafe-swiftshader"])
        ctx = browser.new_context(viewport={"width": 1920, "height": 1080},
                                  record_video_dir=str(raw), record_video_size={"width": 1920, "height": 1080})
        ctx.add_init_script(CURSOR)
        page = ctx.new_page()
        made = time.time()
        page.goto(BASE + "/")
        page.wait_for_timeout(3000)  # fonts and the 3D scene settle before second 0
        r = Run(page)
        r.start()
        offset = r.t0 - made
        timeline(r)
        video = page.video.path()
        ctx.close()
        browser.close()
    mp4 = OUT / "ember-demo.mp4"
    subprocess.run([FFMPEG, "-y", "-loglevel", "error", "-ss", f"{offset:.2f}", "-i", str(video), "-t", "180",
                    "-c:v", "libx264", "-preset", "slow", "-crf", "18", "-pix_fmt", "yuv420p", "-r", "30",
                    str(mp4)], check=True)
    (OUT / "ember-demo.srt").write_text(srt(), encoding="utf-8")
    shutil.rmtree(raw, ignore_errors=True)
    print("wrote", mp4, f"{mp4.stat().st_size / 1e6:.1f} MB")


def merge(voice):
    out = OUT / "ember-demo-final.mp4"
    subprocess.run([FFMPEG, "-y", "-loglevel", "error", "-i", str(OUT / "ember-demo.mp4"), "-i", voice,
                    "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-shortest",
                    str(out)], check=True)
    print("wrote", out)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--voice", help="your recorded narration, to merge onto the video")
    a = ap.parse_args()
    merge(a.voice) if a.voice else record()
    sys.exit(0)
