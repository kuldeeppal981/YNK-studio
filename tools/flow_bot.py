"""Drives Google Flow in a real browser to make the motion clips.

Flow has no API on this account - the key lists no veo models - so the
only way to reach it is the page itself. This opens real Chrome with its
own profile directory, so the sign-in survives between runs and nothing
touches the Chrome profile being used for everyday browsing.

The profile is the whole reason this works: Google blocks sign-in inside
a freshly automated browser, so the human signs in once, by hand, and
every later run reuses that session.

    python tools/flow_bot.py login       # sign in once, by hand
    python tools/flow_bot.py inspect     # dump what the page offers
"""
from __future__ import annotations

import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).parent.parent
FLOW_URL = "https://flow.google.com/"


def profile_dir() -> Path:
    """Which signed-in Chrome profile to drive.

    One directory per Google account, chosen with --profile=<name>, so a
    second account's credits can be used without signing the first one
    out - a shared profile would have to re-authenticate on every switch.
    """
    name = next((a.split("=", 1)[1] for a in sys.argv
                 if a.startswith("--profile=")), "default")
    return ROOT / "cache" / f"flow_profile_{name}"


PROFILE = ROOT / "cache" / "flow_profile"       # the original account


def browser(p, headless: bool = False):
    """Real Chrome, not bundled Chromium - Google treats them differently
    at sign-in, and the bundled build gets refused."""
    # The original account keeps its existing folder so its login
    # survives; any other name gets its own.
    chosen = profile_dir()
    if chosen.name.endswith("_default") and PROFILE.exists():
        chosen = PROFILE
    chosen.mkdir(parents=True, exist_ok=True)
    return p.chromium.launch_persistent_context(
        user_data_dir=str(chosen),
        channel="chrome",
        headless=headless,
        viewport={"width": 1500, "height": 950},
        args=["--disable-blink-features=AutomationControlled"],
    )


def signed_in(page) -> bool:
    """The marketing page is what an unauthenticated visitor is served, so
    being anywhere else - with a prompt box on it - means we are in."""
    if "/about" in page.url or "accounts.google" in page.url:
        return False
    return bool(page.query_selector("textarea")
                or page.query_selector("[contenteditable='true']"))


def cmd_login(minutes: int = 15) -> None:
    """Waits by watching the page rather than for a keypress - this runs
    with no terminal attached, so there is nobody here to press a key."""
    with sync_playwright() as p:
        ctx = browser(p)
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        page.goto(FLOW_URL, wait_until="domcontentloaded", timeout=120_000)

        print("Chrome khul gaya hai. Ab aap:")
        print("")
        print("  1. Google se sign in karein")
        print("  2. Flow ka project kholein (jahan prompt box dikhe)")
        print("")
        print(f"Main {minutes} minute tak khud dekhta rahunga - kuch dabane")
        print("ki zaroorat nahi. Window band mat karein.")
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
                pass          # mid-navigation; look again next tick
            if elapsed and elapsed % 30 == 0:
                print(f"   ...{elapsed // 60}m {elapsed % 60}s  ({page.url[:60]})",
                      flush=True)
            page.wait_for_timeout(5000)

        print("Timeout. Dobara chalayein: python tools/flow_bot.py login")
        ctx.close()


def cmd_inspect() -> None:
    """What the page actually offers, so the automation targets real
    elements instead of guessed ones."""
    with sync_playwright() as p:
        ctx = browser(p)
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        page.goto(FLOW_URL, wait_until="domcontentloaded", timeout=120_000)
        page.wait_for_timeout(6000)

        print("URL:  ", page.url)
        print("Title:", page.title())
        print("")

        if "accounts.google" in page.url or "signin" in page.url.lower():
            print("Login nahi hai. Pehle: python tools/flow_bot.py login")
            ctx.close()
            return

        for label, selector in [
            ("textarea", "textarea"),
            ("contenteditable", "[contenteditable='true']"),
            ("button", "button"),
            ("video", "video"),
        ]:
            items = page.query_selector_all(selector)
            print(f"--- {label}  ({len(items)}) ---")
            for el in items[:25]:
                bits = []
                for attr in ("aria-label", "placeholder", "data-testid", "type"):
                    v = el.get_attribute(attr)
                    if v:
                        bits.append(f"{attr}={v!r}")
                txt = (el.inner_text() or "").strip().replace("\n", " ")[:50]
                if txt:
                    bits.append(f"text={txt!r}")
                if bits:
                    print("   ", "  ".join(bits))
            print("")

        shot = ROOT / "cache" / "flow_page.png"
        page.screenshot(path=str(shot), full_page=False)
        print("screenshot ->", shot)
        ctx.close()


def cmd_editor() -> None:
    """Opens a new project and dumps the editor, which is where the real
    controls live - the home page only lists projects."""
    with sync_playwright() as p:
        ctx = browser(p)
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        page.goto(FLOW_URL, wait_until="domcontentloaded", timeout=120_000)
        page.wait_for_timeout(5000)

        url = next((a for a in sys.argv[2:] if a.startswith("http")), "")
        if url:
            page.goto(url, wait_until="domcontentloaded", timeout=120_000)
            page.wait_for_timeout(9000)
        else:
            page.get_by_text("New project", exact=False).first.click(timeout=30_000)
            page.wait_for_timeout(9000)

        print("URL:  ", page.url)
        print("")
        for label, selector in [
            ("textarea", "textarea"),
            ("contenteditable", "[contenteditable='true']"),
            ("input", "input"),
            ("button", "button"),
            ("combobox", "[role='combobox'], select"),
        ]:
            items = page.query_selector_all(selector)
            print(f"--- {label}  ({len(items)}) ---")
            for el in items[:30]:
                bits = []
                for attr in ("aria-label", "placeholder", "data-testid",
                             "type", "value"):
                    v = el.get_attribute(attr)
                    if v:
                        bits.append(f"{attr}={v!r}")
                txt = (el.inner_text() or "").strip().replace(chr(10), " ")[:45]
                if txt:
                    bits.append(f"text={txt!r}")
                if bits:
                    print("   ", "  ".join(bits))
            print("")

        shot = ROOT / "cache" / "flow_editor.png"
        page.screenshot(path=str(shot))
        print("screenshot ->", shot)
        print("URL yaad rakhein:", page.url)
        ctx.close()


def cmd_settings() -> None:
    """Opens the settings popover and lists every choice in it. The model
    and the aspect ratio live here, and both default to the wrong thing
    for a vertical Short."""
    with sync_playwright() as p:
        ctx = browser(p)
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        url = next((a for a in sys.argv[2:] if a.startswith("http")), FLOW_URL)
        page.goto(url, wait_until="domcontentloaded", timeout=120_000)
        page.wait_for_timeout(8000)

        open_settings(page)

        for sel in ["[role='dialog']", "[role='menu']", "[role='listbox']"]:
            for box in page.query_selector_all(sel):
                txt = (box.inner_text() or "").strip()
                if txt:
                    print(f"--- {sel} ---")
                    print(txt[:1500])
                    print("")

        print("--- clickable inside popover ---")
        for el in page.query_selector_all(
                "[role='dialog'] button, [role='menu'] [role='menuitem'], "
                "[role='dialog'] [role='option'], [role='dialog'] [role='radio'], "
                "[role='dialog'] [role='combobox']"):
            bits = []
            for attr in ("aria-label", "role", "aria-checked", "data-testid"):
                v = el.get_attribute(attr)
                if v:
                    bits.append(f"{attr}={v!r}")
            txt = (el.inner_text() or "").strip().replace(chr(10), " ")[:45]
            if txt:
                bits.append(f"text={txt!r}")
            if bits:
                print("   ", "  ".join(bits))

        shot = ROOT / "cache" / "flow_settings.png"
        page.screenshot(path=str(shot))
        print("")
        print("screenshot ->", shot)
        ctx.close()


def cmd_configure() -> None:
    """Switches the prompt box to vertical video, one clip per run.

    Flow remembers these per project, so this runs once and every later
    generation inherits it. x1 matters: the default x2 spends twice the
    credits for a second take nobody asked for.
    """
    with sync_playwright() as p:
        ctx = browser(p)
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        url = next((a for a in sys.argv[2:] if a.startswith("http")), FLOW_URL)
        page.goto(url, wait_until="domcontentloaded", timeout=120_000)
        page.wait_for_timeout(8000)

        open_settings(page)

        for label in ["Video", "9:16", "x1"]:
            page.get_by_text(label, exact=True).last.click(timeout=20_000)
            page.wait_for_timeout(2500)
            print("clicked", label, flush=True)

        print("")
        print("--- model dropdown ---")
        for el in page.query_selector_all("button, [role='combobox'], [role='option']"):
            txt = (el.inner_text() or "").strip().replace(chr(10), " ")
            if any(k in txt for k in ("Veo", "Banana", "Model", "credits")):
                print("   ", repr(txt[:70]))

        shot = ROOT / "cache" / "flow_settings.png"
        page.screenshot(path=str(shot))
        print("screenshot ->", shot)
        ctx.close()


def open_settings(page) -> None:
    """Flow reopens the settings popover by itself on load, and its
    backdrop swallows clicks - so dismiss whatever is open, then open it
    deliberately."""
    page.keyboard.press("Escape")
    page.wait_for_timeout(1200)
    if page.query_selector("text=/Generating will use/"):
        return
    # The prompt bar mounts after the media grid, so on a project with
    # artwork in it the trigger is not there on first look.
    for _ in range(12):
        trigger = page.query_selector("[aria-label='Settings trigger']")
        if trigger:
            trigger.click()
            page.wait_for_timeout(2500)
            return
        page.wait_for_timeout(2500)
    raise RuntimeError("settings trigger nahi mila - page load nahi hua")


def cmd_models() -> None:
    """Lists the video models and what each setting costs, so the credit
    budget is a known number before any of it is spent."""
    with sync_playwright() as p:
        ctx = browser(p)
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        url = next((a for a in sys.argv[2:] if a.startswith("http")), FLOW_URL)
        page.goto(url, wait_until="domcontentloaded", timeout=120_000)
        page.wait_for_timeout(8000)

        open_settings(page)

        def cost() -> str:
            el = page.query_selector("text=/Generating will use/")
            return (el.inner_text() if el else "?").strip()

        print("abhi:", cost())
        print("")

        # the model picker
        page.get_by_text("Omni 1.1 Flash", exact=False).last.click(timeout=20_000)
        page.wait_for_timeout(2500)
        print("--- video models ---")
        seen = set()
        for el in page.query_selector_all("[role='option'], [role='menuitem'], li, button"):
            txt = (el.inner_text() or "").strip().replace(chr(10), " | ")
            if txt and len(txt) < 90 and txt not in seen:
                if any(k in txt for k in ("Veo", "Omni", "Flash", "Quality", "Fast")):
                    seen.add(txt)
                    print("   ", txt)
        page.screenshot(path=str(ROOT / "cache" / "flow_models.png"))
        page.keyboard.press("Escape")
        page.wait_for_timeout(1500)

        print("")
        print("--- cost per setting ---")
        for group in (["4s", "6s", "8s", "10s"], ["360p", "720p"]):
            for label in group:
                try:
                    page.get_by_text(label, exact=True).last.click(timeout=8000)
                    page.wait_for_timeout(2000)
                    print(f"   {label:6} -> {cost()}")
                except Exception as e:
                    print(f"   {label:6} -> nahi mila")

        ctx.close()


def cmd_credits() -> None:
    """Whatever the page will tell us about the credit balance."""
    with sync_playwright() as p:
        ctx = browser(p)
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        url = next((a for a in sys.argv[2:] if a.startswith("http")), FLOW_URL)
        page.goto(url, wait_until="domcontentloaded", timeout=120_000)
        page.wait_for_timeout(8000)
        page.keyboard.press("Escape")
        page.wait_for_timeout(1000)

        page.query_selector("[aria-label='Settings']").click()
        page.wait_for_timeout(3500)
        body = page.inner_text("body")
        for line in body.splitlines():
            t = line.strip()
            if t and any(k in t.lower() for k in
                         ("credit", "plan", "pro", "remaining", "left", "renew")):
                print("   ", t[:100])
        page.screenshot(path=str(ROOT / "cache" / "flow_credits.png"))
        print("screenshot -> cache/flow_credits.png")
        ctx.close()


def main() -> None:
    cmds = {"login": cmd_login, "inspect": cmd_inspect, "editor": cmd_editor, "settings": cmd_settings, "configure": cmd_configure, "models": cmd_models, "credits": cmd_credits}
    if len(sys.argv) < 2 or sys.argv[1] not in cmds:
        raise SystemExit(__doc__)
    cmds[sys.argv[1]]()


if __name__ == "__main__":
    main()
