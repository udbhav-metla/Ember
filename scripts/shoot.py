"""Records the demo footage as separate shots, logging every click (time and position) for the editor.

    .venv\\Scripts\\python scripts\\shoot.py            # all shots
    .venv\\Scripts\\python scripts\\shoot.py ask inbox  # some

Writes docs/video/shots/<name>.mp4 and shots.json. Ember must be running on :8765.
"""
import json
import shutil
import subprocess
import sys
import time
from pathlib import Path

import imageio_ffmpeg
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
BASE = "http://localhost:8765"
ITEM = "github:d5de12e44c9f"  # drafted both ways beforehand, so nothing waits on the model
QUESTION = "How do I let other machines on my network use Ollama?"
OUT = ROOT / "docs" / "video" / "shots"
FFMPEG = imageio_ffmpeg.get_ffmpeg_exe()
CURSOR = """
addEventListener('DOMContentLoaded', () => {
  const c = document.createElement('div');
  c.style.cssText = 'position:fixed;z-index:2147483647;width:24px;height:24px;margin:-12px 0 0 -12px;border-radius:50%;' +
    'border:3px solid #fff;background:rgba(255,160,80,.5);box-shadow:0 0 0 2px rgba(0,0,0,.25);pointer-events:none;' +
    'transition:transform .12s;left:-40px;top:-40px';
  document.body.appendChild(c);
  addEventListener('mousemove', e => { c.style.left = e.clientX + 'px'; c.style.top = e.clientY + 'px'; }, true);
  addEventListener('mousedown', () => c.style.transform = 'scale(.6)', true);
  addEventListener('mouseup', () => c.style.transform = '', true);
});
"""


class Retake(Exception):
    pass


class Shot:
    def __init__(self, page):
        self.page, self.t0, self.events, self.mouse = page, time.time(), [], (1200, 700)

    def t(self):
        return round(time.time() - self.t0, 2)

    def mark(self, kind, x=None, y=None):
        self.events.append({"t": self.t(), "kind": kind, "x": x, "y": y})

    def wait(self, s):
        time.sleep(s)

    def box(self, sel):
        loc = self.page.locator(sel).first
        loc.scroll_into_view_if_needed(timeout=8000)
        b = loc.bounding_box(timeout=8000)
        return b["x"] + b["width"] / 2, b["y"] + b["height"] / 2

    def hover(self, sel, steps=28):
        x, y = self.box(sel)
        self.page.mouse.move(x, y, steps=steps)
        self.mouse = (x, y)
        return x, y

    def click(self, sel):
        x, y = self.hover(sel)
        time.sleep(0.2)
        self.mark("click", x, y)
        self.page.locator(sel).first.click(timeout=8000, delay=80)  # one real click, at the cursor

    def type(self, text, delay=0.055):
        for ch in text:
            self.page.keyboard.type(ch)
            if ch != " ":
                self.mark("key")
            time.sleep(delay)

    def scroll(self, to_y, seconds):
        start = self.page.evaluate("scrollY")
        n = max(1, int(seconds * 30))
        for i in range(1, n + 1):
            f = i / n
            f = f * f * (3 - 2 * f)
            self.page.evaluate(f"scrollTo(0, {start + (to_y - start) * f})")
            time.sleep(seconds / n)

    def scroll_to(self, sel, seconds=1.2, block=0.25):
        y = self.page.evaluate(f"(() => {{ const e = document.querySelector({sel!r}); "
                               f"return e.getBoundingClientRect().top + scrollY - innerHeight * {block}; }})()")
        self.scroll(max(0, y), seconds)


def zoom(page, z=1.2):
    page.evaluate(f"document.documentElement.style.zoom = '{z}'")


# ---------- shots: setup(page) runs before the clock starts, act(shot) is what's filmed ----------
def open_app(page):
    page.goto(BASE + "/app")
    page.wait_for_selector(".item")
    zoom(page)
    page.wait_for_timeout(800)


def open_item(page):
    open_app(page)
    page.locator(f".item[data-id='{ITEM}']").click()
    page.wait_for_selector("#editor")
    page.wait_for_timeout(600)


def hero_setup(page):
    page.goto(BASE + "/")
    page.wait_for_timeout(3500)


def hero(s):
    s.wait(1.5)
    s.page.mouse.move(1300, 520, steps=40)
    s.scroll(220, 7)
    s.scroll(0, 3)


def chapters(s):
    s.scroll_to("[data-chapter='1']", 5)
    s.wait(1.5)
    s.scroll_to("[data-chapter='2']", 5)
    s.wait(1.5)


def finale(s):
    s.scroll_to("[data-chapter='4']", 0.01)
    s.wait(1)
    s.scroll_to("[data-chapter='5']", 6)
    s.wait(2)
    s.scroll_to("#try", 4, 0.15)
    s.wait(2)


def inbox(s):
    s.wait(0.8)
    s.hover(".item:nth-child(3)")
    s.wait(0.4)
    s.click(f".item[data-id='{ITEM}']")
    s.wait(3)


def compare(s):
    s.wait(0.5)
    s.click("#compare-btn")
    s.page.wait_for_selector(".compare")
    s.wait(0.6)
    s.scroll_to(".compare", 1.2, 0.08)
    s.wait(1.5)
    s.page.mouse.move(600, 640, steps=30)
    s.scroll(s.page.evaluate("scrollY") + 320, 4)
    s.wait(1.5)


def draft(s):
    s.scroll_to("#editor", 0.01, 0.1)
    s.wait(0.8)
    s.hover("#editor", 30)
    s.wait(2)
    s.click(".recalled summary")
    s.wait(0.4)
    s.scroll_to(".recalled", 1.4, 0.15)
    s.wait(0.6)
    s.hover(".fact.used", 30)
    s.wait(3)


def checks(s):
    s.scroll_to(".checks", 1.4, 0.3)
    s.wait(0.6)
    s.hover(".checks li.unverified", 30)
    s.wait(3.5)


def answer(s):
    s.scroll_to("#editor", 0.01, 0.12)
    s.wait(0.6)
    s.click("#editor")
    s.page.keyboard.press("Control+Home")
    s.type("Short version: ", 0.07)
    s.wait(0.6)
    s.click("#answer-btn")
    s.wait(3)


def memory(s):
    s.wait(0.6)
    s.click("#memory-btn")
    s.wait(1.4)
    s.hover("#mem-view", 30)
    s.wait(1.5)
    s.click("#tab-playbook")
    s.wait(3)


def ask_setup(page):
    page.goto(BASE + "/ask/ollama/ollama")
    page.wait_for_selector("#q")
    zoom(page)
    page.wait_for_timeout(1200)


def ask(s):
    s.wait(0.6)
    s.click("#q")
    s.type(QUESTION)
    s.wait(0.5)
    s.click("#ask-btn")
    s.page.wait_for_selector("#result:not([hidden]) .result-head", timeout=30000)
    if s.page.locator("#result.queued").count():
        raise Retake("the answer went to the inbox this time")
    s.mark("reveal")
    s.wait(0.4)
    s.scroll_to("#result", 1.2, 0.12)
    s.wait(2.5)
    if s.page.locator("#result details summary").count():
        s.click("#result details summary")
        s.wait(3)


def report(s):
    s.wait(0.5)
    s.click("#memory-btn")
    s.wait(1.2)
    s.click("#report-btn")
    s.page.wait_for_selector(".report-chart")
    s.mark("reveal")
    s.wait(1)
    s.hover(".report-figs", 40)
    s.wait(4)


def repeats(s):
    s.wait(0.6)
    s.hover(".item .repeat", 30)
    s.wait(0.8)
    s.click(".item:has(.repeat)")
    s.page.wait_for_selector(".repeat-note")
    s.wait(0.6)
    s.hover(".repeat-note", 30)
    s.wait(3)


def band(s):
    s.wait(0.6)
    s.click("#band-btn")
    s.page.wait_for_selector(".band-preview", timeout=60000)  # the Band CLI check takes a few seconds
    s.mark("reveal")
    s.wait(0.6)
    s.hover(".band-preview", 35)
    s.wait(8)


SHOTS = {
    "hero": (hero_setup, hero),
    "chapters": (hero_setup, chapters),
    "finale": (hero_setup, finale),
    "inbox": (open_app, inbox),
    "compare": (open_item, compare),
    "draft": (open_item, draft),
    "checks": (open_item, checks),
    "answer": (open_item, answer),
    "memory": (open_app, memory),
    "ask": (ask_setup, ask),
    "report": (open_app, report),
    "repeats": (open_app, repeats),
    "band": (open_app, band),
}


def reset():
    """The 'answer' shot marks the demo question answered; put it back so shots can be retaken."""
    sys.path.insert(0, str(ROOT))
    from app import db
    with db.conn() as c:
        c.execute("DELETE FROM replies WHERE item_id=?", (ITEM,))
        c.execute("UPDATE items SET status='new' WHERE id=?", (ITEM,))


def main(names):
    OUT.mkdir(parents=True, exist_ok=True)
    index_path = OUT / "shots.json"
    index = json.loads(index_path.read_text()) if index_path.exists() else {}
    with sync_playwright() as pw:
        browser = pw.chromium.launch(args=["--use-angle=swiftshader", "--enable-unsafe-swiftshader"])
        for name in names:
            reset()
            setup, act = SHOTS[name]
            raw = OUT / "raw"
            shutil.rmtree(raw, ignore_errors=True)
            ctx = browser.new_context(viewport={"width": 1920, "height": 1080}, record_video_dir=str(raw),
                                      record_video_size={"width": 1920, "height": 1080})
            ctx.add_init_script(CURSOR)
            page = ctx.new_page()
            setup(page)
            page.mouse.move(1200, 700)
            s = Shot(page)
            try:
                act(s)
            except Retake as e:
                print(f"{name}: retake ({e})", flush=True)
                ctx.close()
                names.append(name) if names.count(name) < 3 else None
                continue
            length = s.t() + 0.3
            time.sleep(0.3)
            video = page.video.path()
            ctx.close()
            # the recorder starts filming a moment after the page opens, so count back from the end instead
            subprocess.run([FFMPEG, "-y", "-loglevel", "error", "-sseof", f"-{length + 0.3:.2f}", "-i", str(video),
                            "-t", f"{length:.2f}", "-c:v", "libx264", "-preset", "fast", "-crf", "16",
                            "-pix_fmt", "yuv420p", "-r", "30", str(OUT / f"{name}.mp4")], check=True)
            index[name] = {"duration": length, "events": s.events}
            index_path.write_text(json.dumps(index, indent=1))
            print(f"{name:9} {length:5.1f}s  {sum(e['kind'] == 'click' for e in s.events)} clicks", flush=True)
            shutil.rmtree(raw, ignore_errors=True)
        browser.close()
    reset()


if __name__ == "__main__":
    main(sys.argv[1:] or list(SHOTS))
