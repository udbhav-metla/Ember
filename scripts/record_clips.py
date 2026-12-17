"""Records the README clips from a running Ember (http://localhost:8765) into docs/media/*.gif.

    .venv\\Scripts\\python scripts\\record_clips.py            # all clips
    .venv\\Scripts\\python scripts\\record_clips.py walkthrough

Needs: pip install playwright pillow; python -m playwright install chromium
"""
import io
import sys
import time
from pathlib import Path

from PIL import Image
from playwright.sync_api import sync_playwright

BASE = "http://localhost:8765"
OUT = Path(__file__).resolve().parents[1] / "docs" / "media"
W, H = 1280, 720


class Clip:
    def __init__(self, page, width=800):
        self.page, self.width, self.frames, self.durations = page, width, [], []

    def snap(self, ms=70):
        img = Image.open(io.BytesIO(self.page.screenshot(type="png"))).convert("RGB")
        img = img.resize((self.width, round(img.height * self.width / img.width)), Image.Resampling.LANCZOS)
        self.frames.append(img)
        self.durations.append(ms)

    def hold(self, seconds, every=0.1):
        end = time.time() + seconds
        while time.time() < end:
            self.snap(int(every * 1000))
            time.sleep(max(0, every - 0.12))  # a screenshot takes ~0.1s itself

    def save(self, name):
        # animated WebP: a fraction of a GIF's size, full colour, plays inline on GitHub
        OUT.mkdir(parents=True, exist_ok=True)
        path = OUT / f"{name}.webp"
        self.frames[0].save(path, save_all=True, append_images=self.frames[1:], duration=self.durations, loop=0,
                            quality=62, method=6)
        print(f"{path.name}  {len(self.frames)} frames  {path.stat().st_size / 1e6:.1f} MB")


def walkthrough(page):
    page.goto(BASE + "/")
    page.wait_for_timeout(2500)
    c = Clip(page)
    c.hold(1.6)
    end = page.evaluate("document.querySelector('#try').offsetTop - innerHeight * 0.6")
    steps = 110
    for i in range(1, steps + 1):
        page.evaluate(f"scrollTo(0, {end * i / steps})")
        c.snap(80)
    c.hold(1.2)
    c.save("walkthrough")


def ask(page):
    page.goto(BASE + "/ask/ollama/ollama")
    page.wait_for_timeout(1500)
    c = Clip(page, 800)
    c.hold(0.8)
    box = page.locator("#q")
    box.click()
    for k, ch in enumerate("How do I let other machines on my network use Ollama?"):
        box.type(ch)
        if k % 2:
            c.snap(45)
    c.hold(0.6)
    page.locator("#ask-btn").click()
    for _ in range(60):  # wait for the answer, a frame a second
        c.snap(200)
        if page.locator("#result:not([hidden])").count() and not page.locator("#result .spinner").count():
            break
        time.sleep(0.8)
    page.wait_for_timeout(800)
    page.evaluate("document.querySelector('#result').scrollIntoView({block: 'center'})")
    c.hold(3, 0.25)
    c.save("ask")


def inbox(page):
    page.goto(BASE + "/app")
    page.wait_for_timeout(2500)
    c = Clip(page)
    c.hold(1)
    for i in range(1, 12):  # a question with no draft yet, so the clip shows one being written
        page.locator(".item").nth(i).click()
        page.wait_for_timeout(1500)
        if page.locator("#draft-btn").count():
            break
    c.hold(1.2)
    page.locator("#draft-btn").click()
    for _ in range(40):
        c.snap(250)
        if page.locator("#editor").count():
            break
        time.sleep(0.6)
    page.evaluate("document.querySelector('.checks, .editor-actions')?.scrollIntoView({block: 'center'})")
    c.hold(2.4, 0.2)
    page.locator("#memory-btn").click()
    c.hold(1.8, 0.15)
    page.locator("#report-btn").click()
    page.wait_for_timeout(1200)
    c.hold(3, 0.25)
    c.save("inbox")


CLIPS = {"walkthrough": walkthrough, "ask": ask, "inbox": inbox}

if __name__ == "__main__":
    names = sys.argv[1:] or list(CLIPS)
    with sync_playwright() as p:
        browser = p.chromium.launch(args=["--use-angle=swiftshader", "--enable-unsafe-swiftshader"])
        for n in names:
            page = browser.new_page(viewport={"width": W, "height": H}, device_scale_factor=1)
            CLIPS[n](page)
            page.close()
        browser.close()
