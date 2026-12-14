# Checks that the offline Hindi model in build/assets hears speech and times the script words.
# Run after build.sh. Needs: espeak-ng, playwright with chromium.
import functools, http.server, json, pathlib, shutil, subprocess, tempfile, threading
from playwright.sync_api import sync_playwright

TEXT = 'भारत में एक गाँव है। वहाँ आज कोई नहीं रहता। लोग रात में चले गए।'
site = pathlib.Path(tempfile.mkdtemp())
shutil.copytree(pathlib.Path(__file__).parent / 'build' / 'assets', site, dirs_exist_ok=True)
shutil.copy(site / 'model.bin', site / 'model.tar.gz')
subprocess.run(['espeak-ng', '-v', 'hi', '-s', '130', '-w', str(site / 'say.wav'), TEXT], check=True)

handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(site))
server = http.server.ThreadingHTTPServer(('127.0.0.1', 8765), handler)
threading.Thread(target=server.serve_forever, daemon=True).start()

with sync_playwright() as p:
    browser = p.chromium.launch()
    page = browser.new_page()
    page.on('console', lambda m: print('console:', m.text[:300]))
    page.add_init_script("window.App={history:()=>'[]',copy:()=>true,asset:()=>''}")
    page.goto('http://127.0.0.1:8765/index.html')
    page.set_default_timeout(180000)
    result = page.evaluate("""async text => {
      const ac = new AudioContext();
      const buf = await ac.decodeAudioData(await (await fetch('say.wav')).arrayBuffer());
      const heard = await hear(buf, () => {});
      const found = align(text.split(/\\s+/), heard);
      return {seconds: buf.duration, heard: heard.map(w => w.word), hits: found && found.hits,
              times: found && found.times.map(t => [+t.s.toFixed(2), +t.e.toFixed(2)])};
    }""", TEXT)
    print(json.dumps(result, ensure_ascii=False))
    browser.close()
server.shutdown()
words = len(TEXT.split())
assert len(result['heard']) >= words * 0.4, 'the model heard too few words'
assert not result['times'] or len(result['times']) == words, 'some words have no timing'
assert not result['times'] or all(a[0] <= b[0] for a, b in zip(result['times'], result['times'][1:])), 'timings out of order'
print('OK: model loads and hears speech. Matched', result['hits'], 'of', words, 'words of a synthetic voice.')
