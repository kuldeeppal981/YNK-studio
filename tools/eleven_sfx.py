"""Generates sound effects on ElevenLabs and files them for the pipeline.

Synthesised effects have a ceiling - a drone is honest maths, but a
flute or a conch is breath and wood, and a sum of sine waves only gets
the shape. A generator trained on real recordings clears that ceiling.

Whatever is made here lands in assets/library/sfx/, where make_sfx picks
it up in place of the formula automatically.

    python tools/eleven_sfx.py login
    python tools/eleven_sfx.py inspect
    python tools/eleven_sfx.py make shankh
    python tools/eleven_sfx.py make all
"""
from __future__ import annotations

import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).parent.parent
PROFILE = ROOT / "cache" / "eleven_profile"
LIB = ROOT / "assets" / "library" / "sfx"
URL = "https://elevenlabs.io/app/sound-effects"

# Each prompt asks for one sound alone. The generator will happily add
# music underneath, and that music then fights the bed this project
# already lays down - so every prompt says not to.
PROMPTS: dict[str, tuple[str, float]] = {
    "shankh": (
        "A single conch shell blown in the open air. Breathy and raw at "
        "the start, swelling into a long sustained note, then fading. "
        "Ancient and ceremonial, slightly rough and human. Natural "
        "outdoor reverb. No music, no other instruments.", 5.0),
    "bansuri": (
        "A single long note on a bamboo bansuri flute played softly with "
        "audible breath. Gentle vibrato, warm hollow wooden tone, fading "
        "at the end. Alone in a quiet space with natural reverb. No "
        "backing music, no percussion.", 4.0),
    "dhol": (
        "One deep war drum struck hard, a large double-headed Indian "
        "dhol. A heavy low thud with a tight skin snap on top, decaying "
        "quickly. Large open space, natural reverb. A single hit only, "
        "no rhythm, no music.", 2.0),
    "nagada": (
        "A battlefield war drum roll on large Indian nagada kettle "
        "drums, starting slow and steadily gathering speed and volume, "
        "like an army approaching. Deep and threatening. No final "
        "crash, no music.", 4.0),
    "sting": (
        "A short sharp cinematic horror sting. Dissonant metallic "
        "strings struck together with a deep low impact underneath, "
        "cutting off fast. Tense and wrong-sounding. No melody.", 2.0),
    "subdrop": (
        "A deep cinematic sub-bass drop. A low frequency tone falling "
        "slowly downward in pitch and fading away, felt more than "
        "heard. Dark and heavy. Nothing in the high frequencies, no "
        "melody, no percussion.", 3.0),
    "riser": (
        "A cinematic tension riser. A low tone rising steadily in pitch "
        "and volume over three seconds, building dread, ending abruptly "
        "at its peak with no crash or impact. Dark and orchestral.", 3.0),
    "drone": (
        "A low sustained ominous drone, dark and almost still, slowly "
        "swelling and receding. Deep cinematic atmosphere. No melody, "
        "no rhythm, no identifiable instruments.", 5.0),
    "glass": (
        "A large sheet of metal struck once and left to ring out for "
        "several seconds. Long shimmering inharmonic resonance, cold "
        "and unsettling, slowly decaying into silence.", 5.0),
    "heartslow": (
        "A slow human heartbeat heard from inside the chest. Two deep "
        "muffled thuds close together, a pause, then two more. Low, "
        "dull and organic. No music.", 3.0),
    "breath": (
        "Slow heavy human breathing in a quiet empty room, close to the "
        "microphone. Tired and uneven. Nothing else audible, no music, "
        "no words.", 4.0),
    "whisper": (
        "An indistinct human whisper in a large empty space, the words "
        "not recognisable, slightly reversed and unsettling, fading in "
        "and out. Cold reverb. No music.", 3.0),
    "roomtone": (
        "The ambient room tone of a large empty old stone hall. Almost "
        "silence, just faint air movement and a distant low rumble. "
        "Nothing identifiable.", 5.0),
}


def browser(p, headless: bool = False):
    PROFILE.mkdir(parents=True, exist_ok=True)
    return p.chromium.launch_persistent_context(
        user_data_dir=str(PROFILE),
        channel="chrome",
        headless=headless,
        accept_downloads=True,
        viewport={"width": 1500, "height": 950},
        args=["--disable-blink-features=AutomationControlled"],
    )


def signed_in(page) -> bool:
    if "sign-in" in page.url or "login" in page.url:
        return False
    return bool(page.query_selector("textarea")
                or page.query_selector("[contenteditable='true']"))


def cmd_login(minutes: int = 15) -> None:
    """Waits by watching the page - nothing here can press a key."""
    with sync_playwright() as p:
        ctx = browser(p)
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        page.goto(URL, wait_until="domcontentloaded", timeout=120_000)
        print("Chrome khul gaya hai.")
        print("")
        print("  1. ElevenLabs me sign in karein")
        print("  2. Sound Effects ka page khulne dein")
        print("")
        print(f"Main {minutes} minute tak khud dekhta rahunga.")
        print("")
        for elapsed in range(0, minutes * 60, 5):
            try:
                if signed_in(page):
                    print(f"Login ho gaya ({elapsed}s) -> {page.url}")
                    page.wait_for_timeout(3000)
                    ctx.close()
                    print("Session save ho gaya.")
                    return
            except Exception:
                pass
            if elapsed and elapsed % 30 == 0:
                print(f"   ...{elapsed // 60}m {elapsed % 60}s", flush=True)
            page.wait_for_timeout(5000)
        print("Timeout. Dobara: python tools/eleven_sfx.py login")
        ctx.close()


def cmd_inspect() -> None:
    """What the page offers, so the generator targets real elements."""
    with sync_playwright() as p:
        ctx = browser(p)
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        page.goto(URL, wait_until="domcontentloaded", timeout=120_000)
        page.wait_for_timeout(10_000)
        print("URL:  ", page.url)
        print("Title:", page.title())
        print("")
        if not signed_in(page):
            print("Login nahi hai. Pehle: python tools/eleven_sfx.py login")
            ctx.close()
            return
        for label, sel in [("textarea", "textarea"),
                           ("editable", "[contenteditable='true']"),
                           ("button", "button"),
                           ("slider", "input[type=range], [role='slider']")]:
            items = page.query_selector_all(sel)
            print(f"--- {label} ({len(items)}) ---")
            for el in items[:18]:
                bits = []
                for attr in ("aria-label", "placeholder", "title"):
                    v = el.get_attribute(attr)
                    if v:
                        bits.append(f"{attr}={v!r}")
                txt = (el.inner_text() or "").strip().replace(chr(10), " ")[:45]
                if txt:
                    bits.append(f"text={txt!r}")
                if bits:
                    print("   ", "  ".join(bits))
            print("")
        page.screenshot(path=str(ROOT / "cache" / "eleven.png"))
        print("screenshot -> cache/eleven.png")
        ctx.close()


def main() -> None:
    cmds = {"login": cmd_login, "inspect": cmd_inspect}
    if len(sys.argv) < 2 or sys.argv[1] not in cmds:
        raise SystemExit(__doc__)
    LIB.mkdir(parents=True, exist_ok=True)
    cmds[sys.argv[1]]()


if __name__ == "__main__":
    main()
