# ElevenLabs se sound banane ke prompts

Har effect ka prompt neeche hai. ElevenLabs me **Sound Effects** generator
kholein, prompt paste karein, aur jo file mile use **bataye gaye naam se**
save karein.

Naam badalna mat — system usi naam se file dhoondhta hai. Jo file aap
daloge wo lagegi, jo nahi daloge wahan purani synthesized wali chalegi.
Yaani **ek-ek karke** badal sakte hain.

## Kahan rakhna hai

```
assets/library/sfx/<naam>.mp3        ← sound effects
assets/library/music/<video_id>.mp3  ← background music
```

Jaise: `assets/library/sfx/shankh.mp3`,
`assets/library/music/karna-teen-shaap.mp3`

---

# 1. Background music

ElevenLabs me ye **Music** se banega, Sound Effects se nahi. Agar Music
na ho to YouTube Audio Library se le lein.

**File: `assets/library/music/karna-teen-shaap.mp3`**

> Slow cinematic Indian orchestral underscore for an ancient epic. A
> sustained tanpura drone underneath, a solo bansuri flute carrying a
> simple mournful phrase, soft tabla pulse entering and receding, low
> strings swelling slowly. Restrained and spacious, never triumphant,
> never busy. Must sit far behind a narrator's voice. Loopable.

Lambai: **jitni mile** — chhoti hogi to system khud loop kar lega.

---

# 2. Sound effects

Jo sabse zyada farak laayenge wo **upar** hain. Agar sab nahi banana
chahte, to pehle teen bana lein — wahi sabse zyada sunai dete hain.

## `shankh.mp3` — शंख  ·  4-5 second  ·  **sabse zaroori**

> A single conch shell blown in the open air. Breathy and raw at the
> start, swelling into a long sustained note, then fading. Ancient,
> ceremonial, slightly rough and human - not a clean synthesised tone.
> Natural outdoor reverb, no music, no other instruments.

## `bansuri.mp3` — बांसुरी  ·  4 second  ·  **sabse zaroori**

> A single long note on a bamboo bansuri flute, played softly with
> audible breath. Gentle vibrato, warm and hollow wooden tone, fading
> away at the end. Alone in a quiet space with natural reverb. No
> backing music, no percussion.

## `dhol.mp3` — ढोल  ·  2 second  ·  **sabse zaroori**

> One deep war drum struck hard, a large double-headed Indian dhol. A
> heavy low thud with a tight skin snap on top, decaying quickly.
> Recorded in a large open space with natural reverb. A single hit only,
> no rhythm, no music.

## `nagada.mp3` — नगाड़ा  ·  4 second

> A battlefield war drum roll on large Indian nagada kettle drums,
> starting slow and steadily gathering speed and volume, as an army
> approaching. Deep and threatening. Ends without a final crash.

## `sting.mp3` — चौंकाने वाला  ·  2 second

> A short sharp cinematic horror sting. Dissonant metallic strings
> struck together with a deep low impact underneath, cutting off fast.
> Tense and wrong-sounding. No melody, no reverb tail beyond one second.

## `subdrop.mp3` — नीचे गिरता bass  ·  3 second

> A deep cinematic sub-bass drop. A low frequency tone falling slowly
> downward in pitch and fading, felt more than heard. Dark and heavy,
> no melody, no percussion, nothing in the high frequencies.

## `riser.mp3` — उठता हुआ तनाव  ·  3 second

> A cinematic tension riser. A low tone rising steadily in pitch and
> volume over three seconds, building dread, ending abruptly at its
> peak with no crash or impact. Dark and orchestral.

## `drone.mp3` — गहरा ठहराव  ·  5 second

> A low sustained ominous drone, dark and almost still, slowly swelling
> and receding. Deep cinematic atmosphere with no melody, no rhythm, no
> instruments identifiable. Loopable.

## `glass.mp3` — धातु की गूँज  ·  4-5 second

> A large sheet of metal or glass struck once and left to ring out for
> several seconds. Long shimmering inharmonic resonance, cold and
> unsettling, slowly decaying into silence.

## `heartslow.mp3` — धीमी धड़कन  ·  3 second

> A slow human heartbeat heard from inside the chest. Two deep muffled
> thuds close together, then a pause, then two more. Low, dull and
> organic. No music.

## `breath.mp3` — साँस  ·  4 second

> Slow heavy human breathing in a quiet empty room, close to the
> microphone. Tired and uneven. Nothing else audible, no music, no
> words.

## `whisper.mp3` — फुसफुसाहट  ·  3 second

> An indistinct human whisper in a large empty space, words not
> recognisable, slightly reversed and unsettling, fading in and out.
> Cold reverb. No music.

## `roomtone.mp3` — खाली जगह  ·  5 second

> The ambient room tone of a large empty old stone hall. Almost
> silence, just faint air movement and distant low rumble. Nothing
> identifiable. Loopable.

---

# 3. Baaki videos ke liye

Ye effects doosre videos me bhi lagte hain, to ek baar banane par
sab jagah chalenge:

| File | Kahan use hota hai |
|---|---|
| `door.mp3` | Kamra 307, Papa Ki Khamoshi |
| `steps.mp3` | Kamra 307 |
| `wings.mp3` | Khula Darwaza |
| `traffic.mp3` | Papa Ki Khamoshi |
| `keyboard.mp3` | Kabhi Santusht Nahi |
| `notify.mp3` | Kabhi Santusht Nahi |
| `bell.mp3` | Kabhi Santusht Nahi (cycle ki ghanti) |
| `ice.mp3` | Kuldhara, Kamra 307 |
| `gust.mp3` | Kuldhara, Roopkund |
| `engine.mp3` | Kabhi Santusht Nahi |

---

# 4. Daalne ke baad

Jitni files daal do, mujhe bata dena. Main ambience aur SFX dobara bana
ke render kar dunga.

**Images, clips aur narration dobara nahi banenge** - sirf audio ka
hissa badlega, jo 2-3 minute ka kaam hai.
