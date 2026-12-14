"""Generates every scene still for a script in Flow, which costs nothing.

Flow charges credits for video and nothing at all for images, so a whole
story's artwork can be made in one sitting while the same story as video
clips would take days of daily credit grants. The stills are then given
their movement by tools/motion.py.

Resumable: a beat whose png already exists is skipped.

    python tools/flow_images.py <project-url> <video_id>
    python tools/flow_images.py <project-url> <video_id> --only=3,4
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tools"))

from flow_bot import browser, open_settings          # noqa: E402
from flow_batch import write_prompt, choose_model, submit  # noqa: E402
import ui_server as u                                # noqa: E402
from schema import Script                            # noqa: E402

MODEL = "Nano Banana Pro"
GEN_TIMEOUT = 6 * 60


def configure(page, aspect: str = "9:16") -> str:
    open_settings(page)
    for label in ["Image", aspect, "x1"]:
        try:
            page.get_by_text(label, exact=True).last.click(timeout=10_000, force=True)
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


def describe(beat, script, cast: dict) -> str:
    """Style, then whoever is in this shot, then the shot itself."""
    parts = [script.style]
    # A story that runs from childhood to middle age should not hold one
    # colour the whole way. The style fixes the drawing; the palette
    # moves underneath it, so the look stays one film while the mood
    # travels.
    palette = (getattr(beat, "palette", "") or "").strip()
    if palette:
        parts.append("Colour for this shot, overriding the base palette: "
                     + palette)
    who = [cast[c] for c in beat.characters if c in cast]
    if who:
        parts.append("The character(s) in this image, drawn exactly to "
                     "this description every time:" + chr(10)
                     + chr(10).join(f"- {w}" for w in who))
    parts.append("Scene: " + beat.scene)
    return (chr(10) + chr(10)).join(parts)


def art_srcs(page) -> list[str]:
    """Only the generated artwork, not avatars or interface icons.

    Flow navigates itself now and then, which destroys the execution
    context mid-query. That is a moment to wait out, not a failure, so
    it comes back as "nothing yet" and the caller looks again.
    """
    try:
        out = []
        for im in page.query_selector_all("img"):
            src = im.get_attribute("src") or ""
            if "/asb/" in src or "flow-content.google/image" in src:
                out.append(src)
        return out
    except Exception:
        return []


def download(ctx, src: str, dest: Path) -> int:
    resp = ctx.request.get(src, timeout=180_000)
    if not resp.ok:
        raise RuntimeError(f"download {resp.status}")
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(resp.body())
    return dest.stat().st_size


def main() -> None:
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    url, video_id = args[0], args[1]
    only = next((a.split("=", 1)[1] for a in sys.argv if a.startswith("--only=")), "")
    wanted = {int(x) for x in only.split(",") if x.strip()} if only else None

    script = Script.from_dict(json.loads(
        (ROOT / "queue" / f"{video_id}.json").read_text(encoding="utf-8")))
    cast = {c.id: f"{c.name}: {c.description}" for c in script.characters}
    stills = ROOT / "cache" / video_id / "stills"
    stills.mkdir(parents=True, exist_ok=True)

    todo = [(i, b) for i, b in enumerate(script.beats)
            if not (wanted and (i + 1) not in wanted)
            and not (stills / f"beat_{i:03d}.png").exists()]
    if not todo:
        print("saari stills pehle se hain.")
        return

    print(f"{script.title}")
    print(f"{len(todo)} stills banani hain")
    print("")

    with sync_playwright() as p:
        ctx = browser(p)
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        page.goto(url, wait_until="domcontentloaded", timeout=120_000)
        page.wait_for_timeout(8000)

        aspect = getattr(script, "aspect", "9:16")
        print(f"  settings: {configure(page, aspect)}  [{aspect}]", flush=True)
        print("")
        seen = set(art_srcs(page))
        done = 0

        for i, beat in todo:
            n = i + 1
            # Not scene_prompt: that one tells the model to match an
            # attached reference image, and nothing is attached here -
            # Flow is being typed into, not called with files. Without the
            # descriptions the character comes out as a different person
            # in every shot, so they are spelled out in the text instead.
            prompt = describe(beat, script, cast)
            print(f"  beat {n:2}/{len(script.beats)} ...", flush=True)

            write_prompt(page, prompt)
            submit(page)
            page.wait_for_timeout(4000)

            # Over a long run Flow's page stops reporting finished work -
            # the picture is made, the grid never updates. Reloading
            # brings it back, so a beat is reloaded and retried once
            # before being given up on.
            fresh = None
            for attempt in range(2):
                for elapsed in range(0, GEN_TIMEOUT, 5):
                    try:
                        page.wait_for_timeout(5000)
                    except Exception:
                        continue
                    new = [s for s in art_srcs(page) if s not in seen]
                    if new:
                        fresh = new[-1]
                        break
                    if elapsed and elapsed % 60 == 0:
                        print(f"       ...{elapsed // 60}m", flush=True)
                if fresh or attempt:
                    break
                print("       page atka - reload karke dekhte hain", flush=True)
                page.reload(wait_until="domcontentloaded", timeout=120_000)
                page.wait_for_timeout(9000)
                page.keyboard.press("Escape")
                # The picture may have finished while the page was stale.
                new = [s for s in art_srcs(page) if s not in seen]
                if new:
                    fresh = new[-1]
                    break
                print("       dobara bhej rahe hain", flush=True)
                write_prompt(page, prompt)
                submit(page)
                page.wait_for_timeout(4000)

            if not fresh:
                print(f"       beat {n} timeout - aage badh rahe hain")
                continue

            seen.add(fresh)
            dest = stills / f"beat_{i:03d}.png"
            try:
                kb = download(ctx, fresh, dest) // 1024
                done += 1
                print(f"       -> {dest.name}  {kb} KB", flush=True)
            except Exception as e:
                print(f"       download fail: {e}")

        print("")
        print(f"{done} stills ban gayi -> {stills}")
        left = [i + 1 for i in range(len(script.beats))
                if not (stills / f"beat_{i:03d}.png").exists()]
        if left:
            print(f"baaki {len(left)}: {left}")
        ctx.close()


if __name__ == "__main__":
    main()
