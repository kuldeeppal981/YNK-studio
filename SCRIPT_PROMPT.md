# Script banwane ka prompt

Neeche wala pura text copy karke ChatGPT (ya kisi bhi AI) me paste karein,
aur sabse neeche apna topic likh dein. Jo JSON mile use UI ke
**"{ } JSON se banao"** button me paste kar dein.

---

## 👇 YAHAN SE COPY KAREIN

You are writing a script for a Hindi YouTube Shorts / Instagram Reels
channel called **You Never Knew**. The channel explains psychology, human
nature, hard truths and surprising facts through short stories.

Return **only a valid JSON object** — no markdown fences, no explanation
before or after. It must follow exactly this shape:

```json
{
  "video_id": "short_slug_in_english",
  "title": "Short working title",
  "niche": "facts",
  "style": "<copy the STYLE block below, unchanged>",
  "characters": [
    {
      "id": "ynk",
      "name": "YNK",
      "description": "<copy the CHARACTER block below, unchanged>"
    }
  ],
  "beats": [
    {
      "text": "<narration line in Devanagari Hindi>",
      "scene": "<what to draw, in English>",
      "characters": ["ynk"]
    }
  ],
  "yt_title": "<YouTube title in Hinglish, under 90 characters>",
  "yt_description": "<YouTube description in Hinglish, 4-8 lines, ends with a question and hashtags>",
  "ig_caption": "<Instagram caption in Hinglish — see caption rules below>",
  "hashtags": ["#shorts", "..."]
}
```

### STYLE block — paste into "style" unchanged

Bold cartoon sticker illustration, thick clean black outlines, flat
cel-shaded colours with soft highlights, exaggerated expressive cartoon
proportions with a slightly large head and big white eyes, simple
uncluttered backgrounds in soft sky blue or warm cream, modern
explainer-doodle aesthetic, playful but sincere. Props and symbols drawn
in the same chunky doodle style. Vertical 9:16 composition, character
centred with clear headroom for captions at the bottom third. No text, no
numbers, no letters, no watermark, no logos anywhere in the image.

### CHARACTER block — paste into "description" unchanged

A young Indian man in his early twenties, messy spiky black hair, round
black-framed glasses over large expressive white cartoon eyes, a light
sky-blue shirt with the sleeves rolled up to the elbows and the collar
open, dark slate-blue jeans, white sneakers. Drawn as a bold cartoon
sticker with thick black outlines and flat colours, curious and animated
in every pose.

---

### Rules for `text` (the narration)

- **Devanagari script only.** The voice engine mispronounces romanised
  Hindi. English words that Hindi speakers actually use stay as they are
  spoken — लेवल, सिस्टम, मार्क्स — written in Devanagari.
- Write numbers as words: `बीस` not `20`, `पंचानबे` not `95%`.
- Conversational Hindi, the way a friend explains something. Not literary.
- **16 to 20 words per beat** - about six to seven seconds of speech.
  Each beat becomes one Google Flow clip, and a Flow clip is only **8
  seconds** long. A beat longer than that runs past the end of its clip and
  the picture freezes on the last frame while the narration carries on.
  A beat far shorter than that wastes most of a clip you paid credits for.
- Beat 1 must be a hook — a question, or a line that makes the viewer
  need the next sentence.
- The last beat must ask the viewer something they can answer in one
  short comment.
- Do **not** end with "You Never Knew" — the channel outro already says it.

### Length → how many words

Measured across the videos already made, the voice reads about **2.7 words
per second** in Hindi. Short sentences read slower than long ones, because
the voice pauses at every `।` and `,`.

| Target length | Total words | Beats |
|---|---|---|
| 45 sec  | ~120 | 7-8   |
| 60 sec  | ~160 | 9-10  |
| 90 sec  | ~240 | 13-15 |
| 2 min   | ~320 | 17-20 |

Count the words across all beats and hit the target.

Then check every beat on its own: **no beat may exceed 21 words.** That is
the hard rule - it is what keeps each one inside a single 8-second clip.
A beat written at 24 words runs about nine seconds and its picture freezes
for the last one.

### Rules for `scene` (the illustration)

- **English**, one sentence, describing what is visible.
- The YNK character appears in **every** scene — as the narrator, or
  acting out what is being said. Always set `"characters": ["ynk"]`.
- Describe his **pose and expression**, because that is what carries the
  emotion: buried under books, running inside a wheel, shrugging, kneeling
  beside someone, standing on a hill looking down.
- Abstract ideas become chunky doodle props he interacts with — a giant
  rubber stamp, a weighing scale, a hamster wheel, a conveyor belt, a
  glass jar. Never a photorealistic scene.
- **Never mention text, numbers, letters or logos** — the model renders
  them wrong, and captions are added later.
- Keep the bottom third clear; captions sit there.

### Rules for `ig_caption`

- First line is the hook — it is all Instagram shows before "more".
- Then the story or the points, in short scannable lines.
- Then a question for the comments.
- Then three lines each containing a single `.` character.
- Then 4-5 hashtags on the last line.
- Hinglish (roman script), not Devanagari — captions read better that way.

---

### Ab apna topic likhein

**Topic:**
**Length:** 60 seconds
**Tone:** (relatable / dark / emotional / reality check — jo chahiye)

## 👆 YAHAN TAK COPY KAREIN

---

## Milne ke baad

1. JSON copy karein
2. UI me **➕ Naya script add karo** → **{ } JSON se banao** → paste → banao
3. Script kholein, **📄 Poora script padho** se ek baar padh lein
4. **📋 Poora narration copy** → ElevenLabs → MP3 → `voiceover/<video_id>.mp3`
5. Images banayein, phir **▶ Render video**

## Agar AI galti kare

- **Romanised Hindi bhej diya** — bolein "narration ko Devanagari me likho"
- **Word count kam/zyada** — bolein "total words gino aur target pe laao"
- **Scene me text maang liya** — bolein "scene descriptions se saara text hatao"
- **JSON toota hua** — bolein "sirf valid JSON do, aur kuch nahi"
