"""Pulls music and sound effects out of the YouTube Audio Library.

The library is free and already cleared for use on YouTube, which is
where these videos go - so a track taken from here cannot be claimed
against the channel later. That is the whole reason to prefer it over
anything else free on the web.

Whatever is downloaded lands in assets/library/, where make_ambience and
make_sfx pick it up automatically in place of the synthesised version.

    python tools/ytaudio.py login
    python tools/ytaudio.py search "epic indian"
    python tools/ytaudio.py get "conch" --as=shankh --kind=sfx
"""
from __future__ import annotations

import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "tools"))

from flow_bot import browser                              # noqa: E402

MUSIC_URL = "https://studio.youtube.com/channel/UC/music"
PROFILE = ROOT / "cache" / "yt_profile"
LIB = ROOT / "assets" / "library"


def open_library(p, headless: bool = False):
    """Chrome on its own profile, so this sign-in is separate from Flow's."""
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
    if "accounts.google" in page.url or "signin" in page.url.lower():
        return False
    return bool(page.query_selector("input") or
                page.query_selector("ytcp-searchbox"))


def cmd_login(minutes: int = 15) -> None:
    """Waits by watching the page - nobody is here to press a key."""
    with sync_playwright() as p:
        ctx = open_library(p)
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        page.goto(MUSIC_URL, wait_until="domcontentloaded", timeout=120_000)
        print("Chrome khul gaya hai.")
        print("")
        print("  1. Apne channel wale account se sign in karein")
        print("  2. Audio Library ka page khulne dein")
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
        print("Timeout. Dobara: python tools/ytaudio.py login")
        ctx.close()


def cmd_inspect() -> None:
    """What the page offers, so the search and download target real
    elements rather than guessed ones."""
    with sync_playwright() as p:
        ctx = open_library(p)
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        page.goto(MUSIC_URL, wait_until="domcontentloaded", timeout=120_000)
        page.wait_for_timeout(9000)
        print("URL:  ", page.url)
        print("Title:", page.title())
        print("")
        if not signed_in(page):
            print("Login nahi hai. Pehle: python tools/ytaudio.py login")
            ctx.close()
            return
        for label, sel in [("input", "input"),
                           ("tabs", "tp-yt-paper-tab"),
                           ("rows", "ytcp-music-row, tr"),
                           ("buttons", "button")]:
            items = page.query_selector_all(sel)
            print(f"--- {label} ({len(items)}) ---")
            for el in items[:14]:
                bits = []
                for attr in ("aria-label", "placeholder", "title"):
                    v = el.get_attribute(attr)
                    if v:
                        bits.append(f"{attr}={v!r}")
                txt = (el.inner_text() or "").strip().replace(chr(10), " | ")[:55]
                if txt:
                    bits.append(f"text={txt!r}")
                if bits:
                    print("   ", "  ".join(bits))
            print("")
        page.screenshot(path=str(ROOT / "cache" / "ytaudio.png"))
        print("screenshot -> cache/ytaudio.png")
        ctx.close()


def _search(page, query: str, tab: str, field: str = "search") -> None:
    """Switches tab and filters the library down to one query."""
    if tab == "sfx":
        page.get_by_text("Sound effects", exact=True).first.click(timeout=20_000)
        page.wait_for_timeout(4000)
    # The box is a filter builder, not a search field. Clicking it opens
    # a list of what to filter on - Search, Genre, Mood, Artist - and
    # typing before choosing one does nothing at all, which is why every
    # query came back with the same unfiltered list.
    box = page.query_selector("input[placeholder='Search or filter library']")
    box.click()
    page.wait_for_timeout(2500)

    wanted = "Genre" if field == "genre" else ("Mood" if field == "mood"
                                               else "Search")
    for opt in page.query_selector_all("[role='option']"):
        if (opt.inner_text() or "").strip() == wanted:
            opt.click()
            page.wait_for_timeout(2000)
            break

    page.keyboard.insert_text(query)
    page.wait_for_timeout(2000)
    # Genre and Mood offer their own list; take the first match.
    picks = [o for o in page.query_selector_all("[role='option']")
             if query.lower() in (o.inner_text() or "").lower()]
    if picks and field in ("genre", "mood"):
        picks[0].click()
    else:
        page.keyboard.press("Enter")
    page.wait_for_timeout(6000)


def _titles(page) -> list[str]:
    """One line per result, read upward from each Download button.

    The table's rows have no stable tag of their own, but every result
    has exactly one Download button - so the row is whichever ancestor
    of that button first carries the track's text.
    """
    return page.evaluate("""() => {
        const out = [];
        for (const b of document.querySelectorAll(
                "button[aria-label='Download']")) {
            let n = b, text = "";
            for (let i = 0; i < 12 && n; i++) {
                n = n.parentElement;
                const t = (n && n.innerText || "").trim();
                if (t.length > 45) { text = t; break; }
            }
            const nl = String.fromCharCode(10);
            out.push(text.split(nl).filter(Boolean).slice(0, 4).join(" | "));
        }
        return out;
    }""")


def cmd_search() -> None:
    query = sys.argv[2] if len(sys.argv) > 2 else ""
    tab = "sfx" if "--kind=sfx" in sys.argv else "music"
    field = next((a.split("=", 1)[1] for a in sys.argv
                  if a.startswith("--by=")), "search")
    with sync_playwright() as p:
        ctx = open_library(p)
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        page.goto(MUSIC_URL, wait_until="domcontentloaded", timeout=120_000)
        page.wait_for_timeout(9000)
        _search(page, query, tab, field)
        found = page.query_selector_all("button[aria-label='Download']")
        print(f"'{query}' ({tab}) -> {len(found)} results")
        print("")
        for i, line in enumerate(_titles(page)[:25]):
            print(f"  [{i}] {line}")
        print("")
        print("Download karne ke liye: python tools/ytaudio.py get "
              f'"{query}" --index=0 --as=<naam>' +
              (" --kind=sfx" if tab == "sfx" else ""))
        ctx.close()


def cmd_get() -> None:
    query = sys.argv[2] if len(sys.argv) > 2 else ""
    tab = "sfx" if "--kind=sfx" in sys.argv else "music"
    field = next((a.split("=", 1)[1] for a in sys.argv
                  if a.startswith("--by=")), "search")
    idx = int(next((a.split("=", 1)[1] for a in sys.argv
                    if a.startswith("--index=")), "0"))
    name = next((a.split("=", 1)[1] for a in sys.argv
                 if a.startswith("--as=")), None)
    if not name:
        raise SystemExit("--as=<naam> dena zaroori hai (jaise --as=shankh)")

    dest_dir = LIB / ("sfx" if tab == "sfx" else "music")
    dest_dir.mkdir(parents=True, exist_ok=True)

    with sync_playwright() as p:
        ctx = open_library(p)
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        page.goto(MUSIC_URL, wait_until="domcontentloaded", timeout=120_000)
        page.wait_for_timeout(9000)
        _search(page, query, tab, field)

        buttons = page.query_selector_all("button[aria-label='Download']")
        if idx >= len(buttons):
            raise SystemExit(f"index {idx} nahi hai - sirf {len(buttons)} mile")

        with page.expect_download(timeout=120_000) as dl:
            buttons[idx].click()
        got = dl.value
        suffix = Path(got.suggested_filename).suffix or ".mp3"
        target = dest_dir / f"{name}{suffix}"
        got.save_as(str(target))
        kb = target.stat().st_size // 1024
        print(f"-> {target}  ({kb} KB)")
        print("ab make_ambience / make_sfx ise apne aap uthayenge.")
        ctx.close()


def cmd_starred() -> None:
    """Downloads everything starred in the library.

    Which track suits a scene is a listening decision, and listening is
    the one thing this cannot do. So the choice stays with the person
    and only the fetching is automated: star what you want in the
    browser, run this, and it lands where the pipeline looks.
    """
    tab = "sfx" if "--kind=sfx" in sys.argv else "music"
    prefix = next((a.split("=", 1)[1] for a in sys.argv
                   if a.startswith("--as=")), "")
    dest_dir = LIB / ("sfx" if tab == "sfx" else "music")
    dest_dir.mkdir(parents=True, exist_ok=True)

    with sync_playwright() as p:
        ctx = open_library(p)
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        page.goto(MUSIC_URL, wait_until="domcontentloaded", timeout=120_000)
        page.wait_for_timeout(9000)
        page.get_by_text("Starred", exact=True).first.click(timeout=20_000)
        page.wait_for_timeout(6000)

        titles = _titles(page)
        buttons = page.query_selector_all("button[aria-label='Download']")
        print(f"Starred me {len(buttons)} tracks hain")
        print("")

        for i in range(len(buttons)):
            buttons = page.query_selector_all("button[aria-label='Download']")
            label = titles[i] if i < len(titles) else f"track {i}"
            try:
                with page.expect_download(timeout=120_000) as dl:
                    buttons[i].click()
                got = dl.value
                suffix = Path(got.suggested_filename).suffix or ".mp3"
                stem = f"{prefix}{i:02d}" if prefix else Path(
                    got.suggested_filename).stem
                target = dest_dir / f"{stem}{suffix}"
                got.save_as(str(target))
                print(f"  [{i}] {label[:50]}")
                print(f"      -> {target.name}  ({target.stat().st_size//1024} KB)")
            except Exception as e:
                print(f"  [{i}] download fail: {str(e)[:60]}")
            page.wait_for_timeout(2000)

        print("")
        print(f"-> {dest_dir}")
        ctx.close()


def main() -> None:
    cmds = {"login": cmd_login, "inspect": cmd_inspect,
            "search": cmd_search, "get": cmd_get,
            "starred": cmd_starred}
    if len(sys.argv) < 2 or sys.argv[1] not in cmds:
        raise SystemExit(__doc__)
    LIB.joinpath("music").mkdir(parents=True, exist_ok=True)
    LIB.joinpath("sfx").mkdir(parents=True, exist_ok=True)
    cmds[sys.argv[1]]()


if __name__ == "__main__":
    main()
