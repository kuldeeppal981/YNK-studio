"""Generates one beat's clip in Flow and learns how the result is served.

Run against a single beat first. Flow's result DOM is the one part that
cannot be guessed from the outside, so this prints everything it finds
around the finished clip - that is what the batch runner is built from.

    python tools/flow_gen.py <project-url> <video_id> <beat-number>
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
import ui_server as u                                # noqa: E402
from schema import Script                            # noqa: E402

WORDS_PER_SEC = 391 / 147.0


def pick_duration(beat) -> int:
    """The shortest clip the narration still fits inside. Flow charges by
    length, so rounding up everywhere would waste a third of the budget."""
    est = len(beat.text.split()) / WORDS_PER_SEC
    return next((d for d in (4, 6, 8, 10) if d >= est + 0.3), 10)


def configure(page, seconds: int) -> str:
    open_settings(page)
    for label in ["Video", "9:16", "720p", f"{seconds}s", "x1"]:
        try:
            page.get_by_text(label, exact=True).last.click(timeout=12_000)
            page.wait_for_timeout(1500)
        except Exception:
            print(f"      ({label} set nahi hua - shayad pehle se hai)")
    el = page.query_selector("text=/Generating will use/")
    cost = (el.inner_text() if el else "?").strip()
    page.keyboard.press("Escape")
    page.wait_for_timeout(1200)
    return cost


def write_prompt(page, prompt: str) -> None:
    """Flow keeps a hidden textarea next to the box people actually type
    in, so the visible one is the only safe target."""
    for sel in ("[contenteditable='true']", "textarea"):
        for el in page.query_selector_all(sel):
            if not el.is_visible():
                continue
            el.click()
            page.wait_for_timeout(600)
            if sel == "textarea":
                el.fill(prompt)
            else:
                page.keyboard.insert_text(prompt)
            page.wait_for_timeout(1500)
            return
    raise SystemExit("prompt box nahi mila - cache/flow_result.png dekhein")


def main() -> None:
    url, video_id, which = sys.argv[1], sys.argv[2], int(sys.argv[3])
    script = Script.from_dict(json.loads(
        (ROOT / "queue" / f"{video_id}.json").read_text(encoding="utf-8")))
    beat = script.beats[which - 1]
    names = {c.id: c.name for c in script.characters}
    chars = [names[c] for c in beat.characters if c in names]
    prompt = u.flow_prompt(beat, chars, script.style)
    seconds = pick_duration(beat)

    print(f"beat {which}: {seconds}s clip")
    print(f"prompt {len(prompt)} chars")
    print("")

    with sync_playwright() as p:
        ctx = browser(p)
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        page.goto(url, wait_until="domcontentloaded", timeout=120_000)
        page.wait_for_timeout(8000)

        print("  settings:", configure(page, seconds), flush=True)

        write_prompt(page, prompt)
        print("  prompt bhar diya", flush=True)

        page.query_selector("[aria-label='Start generation']").click()
        print("  bheja. ab intezaar...", flush=True)

        # Flow takes minutes; watch for a <video> rather than guessing.
        found = None
        for elapsed in range(0, 15 * 60, 10):
            page.wait_for_timeout(10_000)
            vids = page.query_selector_all("video")
            if vids:
                found = vids[-1]
                src = found.get_attribute("src") or ""
                if src:
                    print(f"  video mila ({elapsed}s): {src[:90]}", flush=True)
                    break
            if elapsed % 60 == 0 and elapsed:
                print(f"     ...{elapsed // 60}m", flush=True)

        print("")
        print("--- video elements ---")
        for v in page.query_selector_all("video"):
            print("   src:", (v.get_attribute("src") or "")[:120])
            print("   poster:", (v.get_attribute("poster") or "")[:100])

        print("")
        print("--- buttons after generation ---")
        for b in page.query_selector_all("button"):
            lab = b.get_attribute("aria-label") or ""
            txt = (b.inner_text() or "").strip().replace(chr(10), " ")[:40]
            if any(k in (lab + txt).lower()
                   for k in ("download", "save", "export", "more", "menu", "option")):
                print(f"   aria={lab!r} text={txt!r}")

        page.screenshot(path=str(ROOT / "cache" / "flow_result.png"))
        print("")
        print("screenshot -> cache/flow_result.png")
        input_left = page.query_selector("text=/credits/")
        if input_left:
            print("credits line:", input_left.inner_text().strip()[:80])
        ctx.close()


if __name__ == "__main__":
    main()
