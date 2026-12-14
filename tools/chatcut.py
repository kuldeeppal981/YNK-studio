"""Opens ChatCut in a browser this project can drive.

ChatCut ships an official Claude Code plugin, and that is the supported
way for an agent to talk to it - a plugin's tools keep working when the
web app's buttons move. This file exists only because the plugin's tools
load when a session starts, so a session that installed the plugin
cannot use it.

Treat this as a stopgap. A new session with the plugin beats anything
here.

    python tools/chatcut.py login
    python tools/chatcut.py inspect
"""
from __future__ import annotations

import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).parent.parent
PROFILE = ROOT / "cache" / "chatcut_profile"
URL = "https://chatcut.io/"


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
    """Signed in means past the marketing page and into the app."""
    url = page.url
    if any(bit in url for bit in ("/login", "/signin", "/sign-in")):
        return False
    return "/app" in url or "/project" in url or "/editor" in url


def cmd_login(minutes: int = 15) -> None:
    """Waits by watching the page - nothing here can press a key."""
    with sync_playwright() as p:
        ctx = browser(p)
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        page.goto(URL, wait_until="domcontentloaded", timeout=120_000)
        print("Chrome khul gaya hai.")
        print("")
        print("  1. ChatCut me sign in karein")
        print("  2. Editor ya project ka page khulne dein")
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
        print("Timeout. Dobara: python tools/chatcut.py login")
        ctx.close()


def cmd_inspect() -> None:
    """What the page actually offers, so nothing here is guessed."""
    with sync_playwright() as p:
        ctx = browser(p)
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        page.goto(URL, wait_until="domcontentloaded", timeout=120_000)
        page.wait_for_timeout(9000)
        print("URL:  ", page.url)
        print("Title:", page.title())
        print("")
        print("signed in:", signed_in(page))
        print("")
        for label, sel in [("input", "input"),
                           ("button", "button"),
                           ("links", "a[href]")]:
            items = page.query_selector_all(sel)
            print(f"--- {label} ({len(items)}) ---")
            seen = set()
            for el in items[:40]:
                bits = []
                for attr in ("aria-label", "placeholder", "href"):
                    v = el.get_attribute(attr)
                    if v:
                        bits.append(f"{attr}={v[:60]!r}")
                txt = (el.inner_text() or "").strip().replace(chr(10), " ")[:45]
                if txt:
                    bits.append(f"text={txt!r}")
                line = "  ".join(bits)
                if line and line not in seen:
                    seen.add(line)
                    print("   ", line)
            print("")
        page.screenshot(path=str(ROOT / "cache" / "chatcut.png"))
        print("screenshot -> cache/chatcut.png")
        ctx.close()


def main() -> None:
    cmds = {"login": cmd_login, "inspect": cmd_inspect}
    if len(sys.argv) < 2 or sys.argv[1] not in cmds:
        raise SystemExit(__doc__)
    cmds[sys.argv[1]]()


if __name__ == "__main__":
    main()
