# YNK — Hindi Shorts Auto-Pipeline

Ek script JSON doh, ek caption-burnt, voice-over ki hui, character-consistent
9:16 YouTube Short bahar aati hai.

## Setup (ek baar)

1. `.env` file me apni Gemini key daalein (`.env.example` dekhein):
   `GEMINI_API_KEY=...`
2. Dependencies already `.venv` (Python 3.12) me install hain.
3. Image generation ke do raaste hain (billing ke bina bhi chalta hai):
   - **API route**: agar us key ke Google Cloud project pe billing linked
     hai, pipeline khud images generate kar leta hai.
   - **Manual route (free, Pro subscription se)**: billing nahi hai to
     `export_prompts.py` se ek manifest banao, prompts ko gemini.google.com
     (apne Pro account) pe paste karke images download/save karo. Neeche
     "Image generation — manual route" section dekhein.

## UI se chalana (sabse aasaan tareeka)

`Shorts Studio.bat` par double-click karein — browser me control panel khul
jayega (http://localhost:8765). Wahan:

- saari scripts ki list + progress dikhti hai
- **➕ Naya script → 📸 Instagram Reel se**: Reel ka link paste karo (ya video
  file chuno) → Groq Whisper se ~5-10 sec me transcript script box me aa jaata
  hai → edit karke "Hindi text se banao". `.env` me `GROQ_API_KEY` chahiye.
- har image ka step-by-step card hota hai: prompt **copy** karo, Gemini pe
  paste karo, image wapas **drag-drop / Ctrl+V** kar do — wo khud sahi
  folder me save ho jaati hai (path copy karne ki zaroorat nahi)
- jis scene me characters hain, unki reference image wahin dikhti hai taaki
  Gemini me attach karna yaad rahe
- saari images ho jaane par **Render video** button enable ho jaata hai,
  live log ke saath
- render ke baad video wahin play karke dekh sakte hain + YouTube ka
  title/description copy kar sakte hain

Terminal se chalana ho to: `.venv/Scripts/python.exe src/ui_server.py`

## Ek video banana (terminal se)

1. `queue/example_thief_boss.json` jaisi ek script file likhein (ya Claude se
   bulwayein) — format `src/schema.py` me hai:
   - `characters`: har recurring character ka id + visual description
   - `beats`: har beat ki Hindi narration line + scene description +
     us scene me kaun se characters hain (id se)
2. Run karein:
   ```
   .venv/Scripts/python.exe src/pipeline.py queue/<file>.json
   ```
   Agar Gemini API billing nahi hai, ye yahin ruk kar manual route ka
   instruction de dega (step 3 dekhein).
3. Output: `output/<video_id>.mp4` + `output/<video_id>.txt` (title/description/hashtags)

## Image generation — manual route (free, koi billing nahi)

Agar Gemini Pro subscription hai (API billing nahi), ye workflow use karein:

1. Manifest banao:
   ```
   .venv/Scripts/python.exe src/export_prompts.py queue/<file>.json
   ```
   Ye `cache/<video_id>/manual_prompts.txt` me har character + har scene ka
   ready prompt aur exact save-path likh dega.
2. gemini.google.com kholo (apne Pro account se login).
3. Pehle **PART A** ke characters generate karo — prompt paste karo, image
   download karo, manifest me diye exact path/filename par save karo.
4. Phir **PART B** ke scenes generate karo — har scene ke prompt ke saath
   us scene wale character(s) ki PART A image bhi **usi chat me attach/upload**
   karo, taaki Gemini face/outfit consistent rakhe. Download karke bataye
   gaye path par save karo.
5. Sab images save hone ke baad pipeline dobara chalao — wo already-saved
   images dekh ke unhi ko use karega, dobara generate nahi karega:
   ```
   .venv/Scripts/python.exe src/pipeline.py queue/<file>.json
   ```

## Consistency kaise milti hai

- **Voice**: `config.json` me ek hi voice (`hi-IN-MadhurNeural`) + rate/pitch
  lock hai — har video me bilkul same awaaz.
- **Characters**: har character ka ek "reference sheet" pehli baar generate
  hota hai (`cache/<video_id>/characters/<id>.png`), fir har scene banate
  waqt wahi reference image Gemini ko input ke roop me di jaati hai, taaki
  face/outfit/colours video bhar consistent rahein.
- Agar do videos me same character reuse karna ho, us character ka reference
  PNG doosre video ke `cache/<new_id>/characters/` me copy kar dein — pipeline
  usse dobara generate nahi karega (already-exists check hai).

## Pipeline steps (`src/pipeline.py`)

1. Poori narration ek saath TTS ho ke word-level timings deti hai (`tts.py`)
2. Har beat ka time-span un word timings se nikala jaata hai
3. Character references (ek baar) + per-beat scenes Gemini se generate
4. Karaoke-style ASS captions ban ke (`captions.py`)
5. ffmpeg: har scene image → Ken Burns clip → crossfade jod ke → captions
   burn → voice + background music mix (`render.py`)
6. YouTube title/description/hashtags `.txt` me likh diye jaate hain

## Background music (optional)

`assets/music/` me koi bhi royalty-free `.mp3` daal dein — pipeline pehli
file automatically 10% volume pe loop karke mix kar degi. Khaali chhod dein
to sirf voice-over rahega.

## Known limits

- Har video manual review ke baad khud upload karna hai (auto-upload
  jaanbujh kar off hai)
- Gemini free tier: `gemini-2.5-flash-image` billing-linked project pe
  ~500 images/din free — ek 45-60s Short me ~7-10 images lagti hain
