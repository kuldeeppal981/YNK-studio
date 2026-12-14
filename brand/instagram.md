# Instagram setup — You Never Knew

## Handle

Pehli choice jo mile wo le lena, YouTube ke naam ke jitna kareeb ho utna accha:

1. `youneverknew.hindi`
2. `youneverknewhindi`
3. `ynk.hindi`

Dot wala version aksar available mil jaata hai jab plain naam nahi milta.

## Name field (30 characters)

Instagram search me **Name field bhi search hota hai**, username ke saath.
Isliye usme sirf channel ka naam nahi, ek keyword bhi daalna faayda deta hai.

```
You Never Knew · Psychology
```
27/30 characters

## Bio (150 characters)

YouTube channel ka naam "YOU NEVER KNEW" hai — bio ki pehli line usi
naam ko samjhaye, to naam aur content dono ek saath baith jaate hain.

**A — naam ko explain karta hai (recommended)**
```
जो आप नहीं जानते — वही सबसे दिलचस्प है
Psychology · Insaan ka nature · Kadwe sach
Naya reel har Mon & Thu
```
105/150

**B — content ke format pe**
```
Choti kahaniyan, bade sach
Psychology jo school me nahi padhayi jaati — Hindi me
Naya reel har Mon & Thu
```
104/150

**C — sabse seedha**
```
Insaan ke dimaag ke kadwe sach, 60 second me
Jo aap nahi jante, wahi sabse dilchasp hai
Naya reel har Mon & Thu
```
111/150

Bio me posting din likhna zaroori hai — isse naye log follow karte waqt
jaante hain ki unhe kya aur kab milega.

## Profile picture

`brand/profile.png` (800x800) — Instagram bhi circle crop karta hai aur
comments me chhota dikhata hai, isliye stacked wala version hi behtar
rahega. Lockup wala (`profile_lockup.png`) grid pe accha lagta hai par
chhote size pe padha nahi jaata.

## Category

Settings → Account type → **Creator** karna.
Category: **Digital Creator** ya **Education**.

Creator account se Reels ke insights milte hain (reach, retention, shares)
— wahi batayega ki kaunsa topic chal raha hai.

## Grid cover — ye sabse zaroori baat hai

YouTube Shorts poora 9:16 dikhata hai. **Instagram grid me Reel ka cover
center se crop hota hai** (lagbhag 4:5). Matlab upar aur neeche ka hissa
kat jaata hai.

Iska seedha asar:
- Neeche wale captions grid me **nahi dikhenge**
- Upar wala watermark bhi kat sakta hai

Isliye Instagram ke liye cover alag chunna behtar hai — aisa frame jisme
**beech me** chehra ya main visual ho, kinare pe kuch zaroori na ho.

```
tools/make_thumbnail.py <video_id> <beat> "BADA TEXT" "chhota text"
```
Is tool se banaya cover Instagram ke liye bhi chalega, bas text beech me
rakhna (wo already upar-beech me aata hai).

## Hashtags — YouTube se alag

YouTube pe 5-8 hashtag theek hain. Instagram pe **3 se 5 relevant**
hashtag zyada kaam karte hain, 30 bhar dene se nahi.

```
#psychologyfacts #hindi #reelsindia #kadwasach #mindtricks
```

Caption me pehli line hook honi chahiye (grid aur feed me wahi dikhti
hai), hashtags sabse neeche.

## Caption format

```
<Hook — ek line, sawaal ya chaunkane wali baat>

<2-3 line me video ka saar>

<Sawaal — comment ke liye>

.
.
#hashtag #hashtag #hashtag
```

Teen dots isliye taaki hashtags "…more" ke peeche chale jaayein aur
caption saaf dikhe.

## Ek baat dhyan me rakhna

Instagram un videos ko kam reach deta hai jinme kisi doosre platform ka
watermark ho (TikTok ka to pakka, YouTube ka bhi shak hai). Aapka apna
channel watermark hai, wo theek hai — par video me kahin "Shorts" ya
YouTube ka logo na aaye.
