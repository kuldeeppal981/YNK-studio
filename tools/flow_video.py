"""Makes each beat's Flow video clip from that beat's own still.

Flow's Frames mode animates a picture you give it instead of inventing
one from the prompt, and it costs the same credits either way. Starting
from our own still is therefore free quality: the character keeps the
exact face, clothes and colours across every shot, which text-to-video
cannot do - it redraws the person each time.

Resumable: a beat whose clip is already downloaded is skipped, so when
the day's credits run out the next run carries on from there.

    python tools/flow_video.py <project-url> <video_id>
    python tools/flow_video.py <project-url> <video_id> --only=1,2,3
    python tools/flow_video.py <project-url> <video_id> --budget=4
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tools"))

from flow_bot import browser, open_settings                      # noqa: E402
from flow_batch import write_prompt, choose_model, submit        # noqa: E402
from flow_batch import video_srcs, download, pick_duration       # noqa: E402
from animate import beat_spans                                   # noqa: E402
from schema import Script                                        # noqa: E402

MODEL = "Veo 3.1 - Lite"
GEN_TIMEOUT = 12 * 60
CREDITS_EACH = 12          # what the page quotes for 720p video


def configure(page, seconds: int) -> str:
    """Video, vertical, Frames mode - Frames is what accepts a start image."""
    open_settings(page)
    for label in ["Video", "Frames", "9:16", "720p", f"{seconds}s", "x1"]:
        try:
            page.get_by_text(label, exact=True).last.click(timeout=10_000,
                                                           force=True)
            page.wait_for_timeout(1200)
        except Exception:
            pass          # already active; Flow renders the current one plain
    try:
        choose_model(page, MODEL)
    except Exception:
        pass
    el = page.query_selector("text=/Generating will use/")
    cost = (el.inner_text() if el else "?").replace("Generating will use ", "").strip()
    page.keyboard.press("Escape")
    page.wait_for_timeout(1200)
    return cost


def _picker_rows(page) -> list:
    """The selectable pictures in the frame picker, newest first."""
    skip = ("", "close", "upload Upload media", "Add to prompt")
    return [b for b in page.query_selector_all(".cdk-overlay-pane button")
            if (b.inner_text() or "").strip() not in skip
            and "Upload media" not in (b.inner_text() or "")]


def set_start_frame(page, still: Path) -> bool:
    """Puts this beat's own still into the Start slot, by uploading it.

    The picker also lists the project's existing artwork, but that list
    is newest-first and virtualised - it renders only the rows in view,
    so indexing into it picks the wrong picture as soon as the list is
    longer than the window. Uploading the exact file leaves nothing to
    guess at, and costs one extra second per clip.
    """
    try:
        page.get_by_text("Start", exact=True).last.click(timeout=15_000,
                                                         force=True)
        page.wait_for_timeout(3500)
    except Exception:
        return False

    # The button's label runs the icon's own word into the visible one,
    # so a text locator matches the icon node and clicks the wrong thing.
    # Find the button element itself.
    ups = [b for b in page.query_selector_all("button")
           if "upload" in ((b.get_attribute("aria-label") or "") + " "
                           + (b.inner_text() or "")).lower()]
    if not ups:
        return False
    try:
        with page.expect_file_chooser(timeout=25_000) as fc:
            ups[-1].click(force=True)
        fc.value.set_files(str(still))
    except Exception:
        return False

    # Uploading is not choosing. "Add to prompt" adds whatever row is
    # selected, and that starts out as the newest picture already in the
    # project - which is how a clip ended up animated from another
    # beat's artwork. The rows carry filenames, so the uploaded file is
    # found by its own name rather than by position: the list is
    # virtualised, so counting rows or indexing into them is not safe.
    wanted = still.name
    chosen = False
    for _ in range(40):
        page.wait_for_timeout(1500)
        for row in _picker_rows(page):
            label = (row.inner_text() or "").strip()
            if wanted in label and "Uploading" not in label:
                row.click()
                page.wait_for_timeout(1800)
                chosen = True
                break
        if chosen:
            break
    if not chosen:
        print(f"       {wanted} picker me nahi mila")
        return False

    for _ in range(20):
        btn = page.query_selector("button:has-text('Add to prompt')")
        if btn and btn.is_visible() and btn.is_enabled():
            btn.click(force=True)
            page.wait_for_timeout(2500)
            return True
        page.wait_for_timeout(1000)
    return False


def motion_prompt(beat) -> str:
    """What should move. The picture already carries the look, so this
    only asks for motion - repeating the art direction here would invite
    the model to redraw what it was handed."""
    return (
        "Animate this exact image. Keep the character's face, hair, clothes, "
        "colours and art style identical - do not redraw or restyle anything. "
        "Add gentle natural motion: the character breathes, blinks and makes "
        "small gestures, and the props move as the action suggests. "
        # Asked for a cinematic push, it pushed until the head left the
        # frame by the eighth second - and the captions sit across the
        # bottom third, so a crop there costs the shot twice.
        "Hold the framing almost still: keep the whole character including "
        "their feet visible for the entire shot, and keep the lower third "
        "of the frame clear. Do not zoom in, do not crop into the "
        "character, do not push the camera forward. The character moves, "
        "the camera stays put. "
        "One continuous shot, no cuts, no new scene, no text anywhere.\n\n"
        f"The action in this shot: {beat.scene}"
    )


def main() -> None:
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    url, video_id = args[0], args[1]
    only = next((a.split("=", 1)[1] for a in sys.argv if a.startswith("--only=")), "")
    wanted = {int(x) for x in only.split(",") if x.strip()} if only else None
    budget = int(next((a.split("=", 1)[1] for a in sys.argv
                       if a.startswith("--budget=")), "0"))

    script = Script.from_dict(json.loads(
        (ROOT / "queue" / f"{video_id}.json").read_text(encoding="utf-8")))
    work = ROOT / "cache" / video_id
    stills = work / "stills"
    flow_dir = work / "flow_clips"
    flow_dir.mkdir(parents=True, exist_ok=True)

    todo = [(i, b) for i, b in enumerate(script.beats)
            if not (wanted and (i + 1) not in wanted)
            and not (flow_dir / f"beat_{i:03d}.mp4").exists()]
    if budget:
        todo = todo[:budget]
    if not todo:
        print("saare Flow clips pehle se maujood hain.")
        return

    # Clip length is bought per second, so it is taken from the aligned
    # narration rather than guessed from a reading rate this voiceover
    # may not share.
    spans = beat_spans(video_id, script)
    print(f"{script.title}")
    if not spans:
        print("  (alignment nahi mila - lambai andaaze se)")
    print(f"{len(todo)} clips, approx {len(todo) * CREDITS_EACH} credits")
    print("")

    with sync_playwright() as p:
        ctx = browser(p)
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        page.goto(url, wait_until="domcontentloaded", timeout=120_000)
        page.wait_for_timeout(9000)
        page.keyboard.press("Escape")

        seen = {s for s in video_srcs(page) if s}
        done = 0
        _ = seen          # refreshed per beat below, after each reload
        for i, beat in todo:
            n = i + 1
            secs = pick_duration(beat, spans[i] if spans else 0.0)
            print(f"  beat {n:2}/{len(script.beats)}  {secs}s ...", flush=True)

            # Start the beat on a fresh page. The Start slot keeps
            # whatever frame was last put in it - "Clear prompt on
            # submit" is already on and clears only the text - so
            # without this, beat two is animated from beat one's
            # picture. A reload is the one thing that reliably empties
            # it, and ten seconds a clip is cheap against a wrong clip.
            page.goto(url, wait_until="domcontentloaded", timeout=120_000)
            page.wait_for_timeout(8000)
            page.keyboard.press("Escape")

            # A cost the page will not state means the settings panel
            # never took, and a submit made in that state never starts a
            # clip - so the wait that follows is twelve minutes spent
            # watching a clip that was never asked for. One reload
            # usually fixes it; twice means move on and come back on the
            # next pass, which costs seconds instead of a quarter hour.
            cost = configure(page, secs)
            if cost.startswith("?"):
                page.goto(url, wait_until="domcontentloaded", timeout=120_000)
                page.wait_for_timeout(8000)
                page.keyboard.press("Escape")
                cost = configure(page, secs)
            print(f"       {cost}", flush=True)
            if cost.startswith("?"):
                print("       settings nahi lage - chhoda", flush=True)
                continue
            if not set_start_frame(page, stills / f"beat_{i:03d}.png"):
                print(f"       start frame set nahi hua - chhoda")
                continue
            seen |= {s for s in video_srcs(page) if s}
            write_prompt(page, motion_prompt(beat))
            submit(page)
            page.wait_for_timeout(5000)

            fresh = None
            for elapsed in range(0, GEN_TIMEOUT, 10):
                try:
                    page.wait_for_timeout(10_000)
                except Exception:
                    continue
                new = [s for s in video_srcs(page) if s and s not in seen]
                if new:
                    fresh = new[-1]
                    break
                if elapsed and elapsed % 120 == 0:
                    print(f"       ...{elapsed // 60}m", flush=True)

            if not fresh:
                print(f"       beat {n} timeout - aage badh rahe hain")
                continue

            seen.add(fresh)
            dest = flow_dir / f"beat_{i:03d}.mp4"
            try:
                kb = download(ctx, fresh, dest) // 1024
                done += 1
                print(f"       -> {dest.name}  {kb} KB", flush=True)
            except Exception as e:
                print(f"       download fail: {e}")

        print("")
        print(f"{done} Flow clips ban gaye -> {flow_dir}")
        left = [i + 1 for i in range(len(script.beats))
                if not (flow_dir / f"beat_{i:03d}.mp4").exists()]
        if left:
            print(f"baaki {len(left)} beats: {left}")
            print("kal credits aane par dobara chalayein.")
        else:
            print("saare beats ho gaye.")
        ctx.close()


if __name__ == "__main__":
    main()
