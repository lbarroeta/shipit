# /// script
# requires-python = ">=3.10"
# dependencies = ["playwright==1.64.1"]
# ///
"""shipit qa: each acceptance criterion in its own headless browser session, recorded.

    uv run [--env-file <ignored env file>] qa.py <out-dir> <base-url>

Headless: nothing opens on screen, so the machine stays free while it runs.
Writes <AC>.webm, <AC>-trace.zip, <AC>.png on failure, and results.json.
"""
import json
import os
import subprocess
import sys
from pathlib import Path

from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import Locator, expect, sync_playwright

# --- fill from here: one function per criterion, named by its ID, in order ---
# Every click, fill and the like is centered and outlined in the video on its own.
# After the final expect, show() the element that proves the criterion.


def login(page):
    page.goto("/login")
    page.get_by_label("Email").fill(os.environ["QA_USER"])
    page.get_by_label("Password").fill(os.environ["QA_PASSWORD"])
    page.get_by_role("button", name="Log in").click()


def AC1(page):
    """<the criterion, in the ticket's words>"""
    login(page)
    page.goto("/orders")
    heading = page.get_by_role("heading", name="Orders")
    expect(heading).to_be_visible()
    show(heading)


CHECKS = [AC1]
MANUAL = {}  # "AC3": "why a browser cannot prove it", e.g. "needs a real email inbox"

# --- to here; the runner below stays as is ---

SIZE = {"width": 1280, "height": 720}
HOLD = 1200  # ms the video rests on each step, so a person can follow it


def show(locator):
    """Bring the element to the middle of the video, outline it, and rest there."""
    locator.evaluate("""(el, ms) => {
        el.scrollIntoView({block: 'center', inline: 'center', behavior: 'smooth'});
        el.animate({outline: ['4px solid #e11d48', '4px solid #e11d48'], outlineOffset: ['3px', '3px']}, ms);
    }""", HOLD)  # an animation, so the page's own styles come back untouched
    locator.page.wait_for_timeout(HOLD)


def _shown(action):
    def wrapped(self, *args, **kwargs):
        show(self)
        return action(self, *args, **kwargs)
    return wrapped


for _action in ("click", "dblclick", "fill", "press", "press_sequentially", "check", "uncheck",
                "set_checked", "select_option", "hover"):
    setattr(Locator, _action, _shown(getattr(Locator, _action)))


def shrink(video, browser):
    """Re-encode at constant quality, same size and frame rate: Playwright records at a
    fixed ~1 Mbit/s, so GitHub's 10 MB limit is only ~75 s of video."""
    ffmpeg = sorted(f for parent in Path(browser).parents for f in parent.glob("ffmpeg-*/ffmpeg*"))  # Playwright's own
    small = video.with_suffix(".tmp")
    done = ffmpeg and subprocess.run([ffmpeg[-1], "-y", "-v", "error", "-i", video, "-c:v", "libvpx-vp9", "-crf", "30",
                                      "-b:v", "0", "-row-mt", "1", "-cpu-used", "4", "-f", "webm", small]).returncode == 0
    if done and small.stat().st_size < video.stat().st_size:
        print(f"{video.name}: {video.stat().st_size} -> {small.stat().st_size} bytes", file=sys.stderr)
        small.replace(video)
    else:
        small.unlink(missing_ok=True)  # the recording as Playwright wrote it is still the evidence


def main(out, base_url):
    out.mkdir(parents=True, exist_ok=True)
    results = []
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(slow_mo=300)  # slowed so a person can follow the video
        for check in CHECKS:
            name = check.__name__
            result = {"ac": name, "criterion": (check.__doc__ or "").strip(), "outcome": "pass"}
            context = browser.new_context(base_url=base_url, viewport=SIZE,
                                          record_video_dir=out, record_video_size=SIZE)
            context.tracing.start(screenshots=True, snapshots=True)
            page = context.new_page()
            try:
                check(page)
            except (AssertionError, PlaywrightError) as error:  # anything else is a broken script: let it raise
                # one line with the call log, which names the locator; the page snapshot is in the trace
                message = str(error).split("Aria snapshot:")[0] or type(error).__name__
                result.update(outcome="fail", url=page.url, error=" ".join(message.split())[:500])
                page.screenshot(path=out / f"{name}.png")
                result["screenshot"] = f"{name}.png"
            page.wait_for_timeout(2 * HOLD)  # hold the final state on the last frames of the video
            context.tracing.stop(path=out / f"{name}-trace.zip")
            context.close()
            Path(page.video.path()).replace(out / f"{name}.webm")
            shrink(out / f"{name}.webm", playwright.chromium.executable_path)
            results.append({**result, "video": f"{name}.webm", "trace": f"{name}-trace.zip"})
        browser.close()
    results += [{"ac": ac, "outcome": "manual", "reason": reason} for ac, reason in MANUAL.items()]
    (out / "results.json").write_text(json.dumps(results, indent=2, ensure_ascii=False) + "\n")
    print(json.dumps(results, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve(), sys.argv[2])
