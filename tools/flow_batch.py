"""Generates every missing clip for a script in Flow, one beat at a time.

Resumable by design: a beat whose mp4 already sits in cache/<id>/scenes/
is skipped, so when the daily credits run out the next run picks up where
this one stopped. Nothing is ever regenerated for a beat already done.

    python tools/flow_batch.py <project-url> <video_id>
    python tools/flow_batch.py <project-url> <video_id> --only=3,4,5
    python tools/flow_batch.py <project-url> <video_id> --grab

--grab downloads whatever finished clip is already on the page, for the
beat named by --only, without spending anything.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

from playwright.sync_api import Error, sync_playwright

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tools"))

from flow_bot import browser, open_settings          # noqa: E402
import ui_server as u                                # noqa: E402
from schema import Script                            # noqa: E402

WORDS_PER_SEC = 391 / 147.0
GEN_TIMEOUT = 12 * 60          # a clip that has not arrived by now has failed
# Veo 3.1 Lite, 720p. Measured at 8s; the rest scale with length. Only
# used to print a budget up front - the page reports the real number.
MODEL = "Veo 3.1 - Lite"
COST = {4: 6, 6: 8, 8: 10, 10: 13}


def pick_duration(beat, seconds: float = 0.0) -> int:
    """The shortest clip the narration still fits inside. Flow charges by
    length, so rounding everything up would waste a third of the budget.

    Pass `seconds` once the narration has been aligned and the beat's
    real length is known. The words-per-second estimate assumes this
    project's own reading pace, and a voiceover recorded elsewhere does
    not have to share it - one read at four words a second had a six
    second beat estimated at three, which buys a four second clip and
    leaves two seconds of frozen picture on screen.
    """
    est = seconds if seconds > 0 else len(beat.text.split()) / WORDS_PER_SEC
    return next((d for d in (4, 6, 8, 10) if d >= est + 0.3), 10)


def choose_model(page, name: str) -> None:
    """The picker's trigger is labelled with whatever model is active, so
    it is found by its dropdown arrow rather than by the current name."""
    for btn in page.query_selector_all("button"):
        txt = (btn.inner_text() or "")
        if "arrow_drop_down" in txt:
            if name in txt:
                return                       # already selected
            btn.click(force=True)
            page.wait_for_timeout(2000)
            page.get_by_text(name, exact=True).last.click(timeout=10_000, force=True)
            page.wait_for_timeout(2000)
            return


def configure(page, seconds: int) -> str:
    open_settings(page)
    # "Ingredients" is the non-Frames half of that toggle. A previous
    # image-to-video run leaves Frames selected, and Frames with no
    # start image does not behave like plain text-to-video.
    for label in ["Video", "Ingredients", "9:16", "720p", f"{seconds}s", "x1"]:
        try:
            page.get_by_text(label, exact=True).last.click(timeout=10_000, force=True)
            page.wait_for_timeout(1200)
        except Exception:
            pass          # already set; Flow renders the active one plain
    try:
        choose_model(page, MODEL)
    except Exception:
        pass
    el = page.query_selector("text=/Generating will use/")
    cost = (el.inner_text() if el else "?").replace("Generating will use ", "").strip()
    page.keyboard.press("Escape")
    page.wait_for_timeout(1200)
    return cost


def dismiss(page) -> None:
    """Closes the settings popover. Its backdrop covers the prompt bar,
    and Escape alone does not always take it down."""
    for _ in range(4):
        if not page.query_selector("text=/Generating will use/"):
            return
        page.keyboard.press("Escape")
        page.wait_for_timeout(700)
        page.mouse.click(120, 480)          # empty canvas, left of the bar
        page.wait_for_timeout(700)


def _type_prompt(page, prompt: str) -> bool:
    """One attempt at filling the visible prompt box."""
    dismiss(page)
    for sel in ("[contenteditable='true']", "textarea"):
        for el in page.query_selector_all(sel):
            if not el.is_visible():
                continue
            el.click(force=True)
            page.wait_for_timeout(500)
            page.keyboard.press("Control+A")
            page.keyboard.press("Delete")
            page.wait_for_timeout(300)
            if sel == "textarea":
                el.fill(prompt)
            else:
                page.keyboard.insert_text(prompt)
            page.wait_for_timeout(1200)
            return True
    return False


def write_prompt(page, prompt: str, tries: int = 4) -> None:
    """Flow keeps a hidden textarea beside the box people actually type
    in, so the visible one is the only safe target.

    Flow re-renders its own editor while a run is going - a clip
    finishes, the grid repaints - and an element found a moment earlier
    is then gone from the page. Playwright calls that "not attached to
    the DOM", and it killed a nineteen shot run on its second shot. The
    page is fine; only the handle is stale. So the box is found again
    and retried rather than the whole run being thrown away.
    """
    for attempt in range(tries):
        try:
            if _type_prompt(page, prompt):
                return
        except Error as e:
            if "not attached" not in str(e) and "detached" not in str(e):
                raise
        page.wait_for_timeout(1500 * (attempt + 1))
    raise SystemExit("prompt box nahi mila")


def submit(page) -> None:
    """The settings popover's backdrop sits over the send button, so it
    is dismissed first - and the click is forced as a last resort, since
    an invisible overlay can linger a frame after Escape."""
    # If the button is already there, click it and stop. The dismiss
    # routine below exists for the settings popover's backdrop, but on a
    # freshly loaded page it is the thing that closes the prompt bar -
    # Escape collapses the very bar holding the button we want.
    btn = page.query_selector("[aria-label='Start generation']")
    if btn is not None:
        try:
            btn.click(timeout=8000)
            return
        except Exception:
            pass

    for _ in range(6):
        page.keyboard.press("Escape")
        page.wait_for_timeout(900)
        page.mouse.click(120, 500)          # empty canvas, left of the bar
        page.wait_for_timeout(900)
        # The bar remounts after a reload or after the frame picker
        # closes, so the button is not always there the moment we look.
        btn = page.query_selector("[aria-label='Start generation']")
        if btn is None:
            page.wait_for_timeout(2500)
            continue
        try:
            btn.click(timeout=8000)
            return
        except Exception:
            continue
    btn = page.query_selector("[aria-label='Start generation']")
    if btn is None:
        raise RuntimeError("Start generation button nahi mila")
    btn.click(force=True)


def tile_count(page) -> int:
    """How many media tiles the grid is showing.

    A finished clip arrives in the grid as a poster image with a play
    badge, not as a <video> element - that only exists once a tile is
    opened. Watching for <video> therefore missed clips that had in
    fact been generated, and they timed out after the credits had
    already been spent.
    """
    try:
        return len(page.query_selector_all("img[src*='/asb/']"))
    except Exception:
        return -1


def newest_clip_src(page) -> str:
    """Opens the newest tile and reads the video URL out of the player."""
    tiles = page.query_selector_all("img[src*='/asb/']")
    if not tiles:
        return ""
    try:
        tiles[0].click()
    except Exception:
        return ""
    for _ in range(20):
        page.wait_for_timeout(1500)
        for v in page.query_selector_all("video"):
            src = v.get_attribute("src") or ""
            if src:
                return src
    return ""


def video_srcs(page) -> list[str]:
    """Flow navigates itself during a long run, which destroys the
    execution context mid-query. That is a moment to wait out, not a
    failure, so it reads as "nothing yet" and the caller looks again.
    Three separate runs died on this before it was caught."""
    try:
        return [v.get_attribute("src") or ""
                for v in page.query_selector_all("video")]
    except Exception:
        return []


def download(ctx, src: str, dest: Path) -> int:
    """The clip is behind a signed URL that expires, so it is fetched
    through the browser context - same cookies, same session - the moment
    it appears."""
    resp = ctx.request.get(src, timeout=180_000)
    if not resp.ok:
        raise RuntimeError(f"download {resp.status}")
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(resp.body())
    return dest.stat().st_size


def out_of_credits(page) -> bool:
    try:
        body = page.inner_text("body").lower()
    except Exception:
        return False
    return any(k in body for k in ("out of credits", "no credits",
                                   "run out of credits", "not enough credits"))


def main() -> None:
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    url, video_id = args[0], args[1]
    grab = "--grab" in sys.argv
    only = next((a.split("=", 1)[1] for a in sys.argv if a.startswith("--only=")), "")
    wanted = {int(x) for x in only.split(",") if x.strip()} if only else None

    script = Script.from_dict(json.loads(
        (ROOT / "queue" / f"{video_id}.json").read_text(encoding="utf-8")))
    names = {c.id: c.name for c in script.characters}
    scenes = ROOT / "cache" / video_id / "scenes"
    scenes.mkdir(parents=True, exist_ok=True)

    todo = []
    for i, beat in enumerate(script.beats):
        if wanted and (i + 1) not in wanted:
            continue
        if (scenes / f"beat_{i:03d}.mp4").exists():
            continue
        todo.append((i, beat))

    if not todo:
        print("sab clips pehle se maujood hain.")
        return

    budget = sum(COST[pick_duration(b)] for _, b in todo)
    print(f"{script.title}")
    print(f"{len(todo)} clips banane hain, approx {budget} credits")
    print("")

    with sync_playwright() as p:
        ctx = browser(p)
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        page.goto(url, wait_until="domcontentloaded", timeout=120_000)
        page.wait_for_timeout(8000)
        page.keyboard.press("Escape")

        if grab:
            # The grid shows posters, not players - the <video> only exists
            # once a tile is opened.
            page.query_selector_all("img[src*='/asb/']")[-1].click()
            for _ in range(20):
                page.wait_for_timeout(1500)
                srcs = [s for s in video_srcs(page) if s]
                if srcs:
                    break
            else:
                raise SystemExit("video element nahi aaya")
            i = todo[0][0]
            dest = scenes / f"beat_{i:03d}.mp4"
            kb = download(ctx, srcs[-1], dest) // 1024
            print(f"grab -> {dest.name}  {kb} KB")
            ctx.close()
            return

        seen = {s for s in video_srcs(page) if s}
        done = 0
        for i, beat in todo:
            n = i + 1
            secs = pick_duration(beat)
            chars = [names[c] for c in beat.characters if c in names]
            prompt = u.flow_prompt(beat, chars, script.style,
                                   cast={c.name: c.description
                                         for c in script.characters})
            print(f"  beat {n:2}/{len(script.beats)}  {secs:2}s ...", flush=True)

            real = configure(page, secs)
            write_prompt(page, prompt)
            print(f"       {real}", flush=True)
            submit(page)
            page.wait_for_timeout(5000)

            before = tile_count(page)
            fresh = None
            for elapsed in range(0, GEN_TIMEOUT, 10):
                try:
                    page.wait_for_timeout(10_000)
                except Exception:
                    continue
                now = tile_count(page)
                if now > before >= 0:
                    page.wait_for_timeout(3000)      # let it settle
                    fresh = newest_clip_src(page)
                    page.keyboard.press("Escape")
                    page.wait_for_timeout(1500)
                    if fresh:
                        break
                if out_of_credits(page):
                    print("")
                    print("Credits khatam. Jitna bana wo save ho gaya.")
                    print(f"Kal dobara chalayein - {done} clips ho chuke hain.")
                    ctx.close()
                    return
                if elapsed and elapsed % 120 == 0:
                    print(f"       ...{elapsed // 60}m", flush=True)

            if not fresh:
                print(f"       beat {n} timeout - chhod ke aage badh rahe hain")
                continue

            seen.add(fresh)
            dest = scenes / f"beat_{i:03d}.mp4"
            try:
                kb = download(ctx, fresh, dest) // 1024
                done += 1
                print(f"       -> {dest.name}  {kb} KB", flush=True)
            except Exception as e:
                print(f"       download fail: {e}")

        print("")
        print(f"{done} clips ban gaye -> {scenes}")
        left = [i for i in range(len(script.beats))
                if not (scenes / f"beat_{i:03d}.mp4").exists()]
        if left:
            print(f"baaki {len(left)} beats: {[i + 1 for i in left]}")
        else:
            print("saare clips ho gaye. ab render kar sakte hain.")
        ctx.close()


if __name__ == "__main__":
    main()
