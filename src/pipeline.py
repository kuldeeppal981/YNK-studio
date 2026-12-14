"""End-to-end: script JSON -> finished YouTube Short.

Usage:
    .venv/Scripts/python.exe src/pipeline.py queue/thief_boss_01.json
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

import gemini_images as gi
import render
from captions import build_ass
from schema import Script
from tts import Word, speak, split_by_segments

ROOT = Path(__file__).parent.parent


def load_env() -> None:
    env_path = ROOT / ".env"
    if not env_path.exists():
        return
    for line in env_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            os.environ.setdefault(k, v)


def load_config() -> dict:
    return json.loads((ROOT / "config.json").read_text(encoding="utf-8"))


VOICE_SUFFIXES = (".mp3", ".wav", ".m4a", ".ogg", ".flac")


def _find_custom_voice(video_id: str) -> Path | None:
    """A file in voiceover/ named after the video wins over generated TTS."""
    folder = ROOT / "voiceover"
    if not folder.exists():
        return None
    for suffix in VOICE_SUFFIXES:
        candidate = folder / f"{video_id}{suffix}"
        if candidate.exists():
            return candidate
    return None


def _words_from_audio(audio_path: Path, work_dir: Path, script_text: str,
                      beat_texts: list[str] | None = None) -> list:
    """Word timings for a supplied recording, carrying the script's own
    spelling rather than the transcript's.

    Whisper mishears plenty of Hindi words ("ऑफिस" comes back as "अफिस"),
    and those misspellings would end up on screen. Only the timings are
    taken from it; the words themselves come from the script, spread
    across the heard timeline in proportion.
    """
    from align import align

    heard = align(audio_path, cache_path=work_dir / "alignment.json")
    if not heard:
        raise RuntimeError("Audio se koi shabd nahi mila.")

    script_words = script_text.split()
    n, m = len(script_words), len(heard)

    # A transcript far shorter than the script, or a long silent stretch
    # inside it, means whole passages went unheard - and the proportional
    # mapping below would smear captions across the hole.
    coverage = m / n if n else 1
    gaps = [
        (b["start"] - a["end"], a["end"])
        for a, b in zip(heard, heard[1:])
        if b["start"] - a["end"] > 4
    ]
    if coverage < 0.85 or gaps:
        print(f"       CHETAVNI: audio se {m} shabd mile, script me {n} hain "
              f"({coverage:.0%} coverage)")
        for g, at in gaps:
            print(f"       {g:.0f}s ki khamoshi {at:.0f}s par - wahan captions atak sakte hain")
        print("       cache/<video>/alignment.json delete karke dobara chalayein")

    # Whisper is used only to find where speech begins and ends. Trying to
    # follow it word-for-word backfires: wherever it goes deaf for a few
    # seconds it reports silence, while the narrator was in fact still
    # talking, and every script word mapped into that hole freezes on
    # screen. A read from ElevenLabs holds a steady pace, so the words are
    # laid out across the spoken span by their own length instead - longer
    # words simply take longer to say.
    def spread(texts: list[str], begin: float, finish: float) -> list:
        """Words laid across a span, each given time by its own length."""
        weights = [len(w) + 1 for w in texts]   # +1 for the pause after
        total = sum(weights) or 1
        width = max(finish - begin, 0.1)
        out, elapsed = [], 0.0
        for text, weight in zip(texts, weights):
            start = begin + width * (elapsed / total)
            elapsed += weight
            end = begin + width * (elapsed / total)
            out.append(Word(text, start, max(end, start + 0.08)))
        return out

    trustworthy = coverage >= 0.85 and not gaps

    # Anchor every beat to where it is actually spoken, and only spread
    # inside it. Stretching one straight line over the whole narration -
    # which is what this did before - lets each change of pace add to the
    # last, so by the end of a three-minute story the captions visibly
    # trail the voice. Anchoring per beat keeps any error inside the beat
    # that caused it.
    #
    # It needs an alignment that can be trusted beat by beat. When the
    # transcript is full of holes that is exactly what is missing, and
    # the single span is the safer guess.
    if trustworthy and beat_texts:
        words = []
        for span_pair, text in zip(_spans_from_words(
                [Word(w["text"], float(w["start"]), float(w["end"]))
                 for w in heard], beat_texts), beat_texts):
            words += spread(text.split(), span_pair[0], span_pair[1])
        return words

    return spread(script_words, float(heard[0]["start"]),
                  float(heard[-1]["end"]))


def _spans_from_words(words: list, beat_texts: list[str]) -> list[tuple[float, float]]:
    """Split the heard words across the beats.

    The transcript rarely matches the script token-for-token - Whisper may
    hear a different script entirely (Devanagari for romanised input) - so
    the beats are apportioned by their share of the total word count
    rather than by matching the words themselves.
    """
    counts = [max(len(t.split()), 1) for t in beat_texts]
    total = sum(counts)
    spans: list[tuple[float, float]] = []

    cursor = 0
    for i, count in enumerate(counts):
        take = round(len(words) * count / total) if i < len(counts) - 1 else len(words) - cursor
        take = max(take, 1)
        start_idx = min(cursor, len(words) - 1)
        end_idx = min(cursor + take, len(words)) - 1
        end_idx = max(end_idx, start_idx)
        spans.append((words[start_idx].start, words[end_idx].end))
        cursor = end_idx + 1
        if cursor >= len(words):
            cursor = len(words) - 1
    return spans

def _find_outro() -> Path | None:
    """One outro clip in assets/ is reused at the end of every video."""
    folder = ROOT / "assets"
    for suffix in (".mp4", ".mov", ".webm", ".m4v"):
        candidate = folder / f"outro{suffix}"
        if candidate.exists():
            return candidate
    return None


MOTION_SUFFIXES = (".mp4", ".mov", ".webm", ".m4v")


def _clip_length(path: Path) -> float:
    """How much footage a dropped-in clip actually has."""
    import subprocess
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "default=nw=1:nk=1", str(path)],
        capture_output=True, text=True,
    ).stdout.strip()
    return float(out) if out else 0.0


def _find_motion_clip(work_dir: Path, index: int) -> Path | None:
    """Motion clips live next to the stills as beat_NNN.mp4 etc."""
    for suffix in MOTION_SUFFIXES:
        candidate = work_dir / "scenes" / f"beat_{index:03d}{suffix}"
        if candidate.exists():
            return candidate
    return None


def _fail_to_manual(script_path: Path, err: Exception) -> None:
    print(f"\nGemini API se image generate nahi ho payi: {err}")
    print("Billing/quota ka masla lag raha hai. Iske bajaye manual route try karein:")
    print(f"  .venv/Scripts/python.exe src/export_prompts.py {script_path}")
    print("Ye gemini.google.com (Pro account) pe copy-paste karne layak prompts")
    print("+ exact save-paths ka manifest bana dega. Images save karne ke baad")
    print("ye pipeline dobara chalayein - already-saved images ko wo use kar lega.")
    sys.exit(2)


def run(script_path: Path) -> Path:
    load_env()
    cfg = load_config()
    script = Script.from_dict(json.loads(script_path.read_text(encoding="utf-8")))

    # The config holds the house format, which is the vertical Short. A
    # script that says otherwise reshapes the render for itself, so both
    # kinds can live in the same queue without a settings change between
    # them. Captions move too: a margin measured for a 1920-tall frame
    # would sit near the middle of a 1080-tall one.
    if script.aspect == "16:9":
        cfg["video"]["width"], cfg["video"]["height"] = 1920, 1080
        cfg["captions"]["margin_v"] = 70
        cfg["captions"]["size"] = 64
        print(f"[0/6] 16:9 video - frame 1920x1080, captions neeche")

    work_dir = ROOT / "cache" / script.video_id
    work_dir.mkdir(parents=True, exist_ok=True)
    beat_texts = [b.text for b in script.beats]
    custom_voice = _find_custom_voice(script.video_id)

    if custom_voice:
        # A voiceover recorded elsewhere (ElevenLabs and the like) carries
        # no word timings, so they are recovered by listening to it.
        print(f"[1/6] {script.video_id}: apni awaaz mili ({custom_voice.name}), "
              "timings nikal rahe hain...")
        voice_path = custom_voice
        words = _words_from_audio(custom_voice, work_dir,
                                  script.full_narration(), beat_texts)
        spans = _spans_from_words(words, beat_texts)
    else:
        print(f"[1/6] {script.video_id}: voiceover generate ho raha hai...")
        voice_path = work_dir / "voice.mp3"
        words = speak(script.full_narration(), voice_path, cfg["voice"])
        spans = split_by_segments(words, beat_texts)

    total_duration = words[-1].end + cfg["pipeline"]["padding_end"]

    # References only exist to keep a face consistent while scenes are
    # being generated. When every beat already has its visual - clips
    # dropped in from Flow, say - there is nothing left to anchor, and
    # generating them would spend image quota on files nobody reads.
    need_refs = any(
        _find_motion_clip(work_dir, i) is None
        and not (work_dir / "scenes" / f"beat_{i:03d}.png").exists()
        for i in range(len(script.beats))
    )
    char_refs: dict[str, Path] = {}
    if not need_refs:
        print("[2/6] saare visuals maujood hain - character reference skip")
    else:
        print(f"[2/6] {len(script.characters)} character reference(s) generate ho rahe hain...")
        for char in script.characters:
            ref_path = work_dir / "characters" / f"{char.id}.png"
            if not ref_path.exists():
                try:
                    gi.generate_character_reference(char.description, script.style or gi.STYLE_GUIDE, ref_path)
                    print(f"       - {char.name} ({char.id}) OK")
                except gi.GeminiImageError as e:
                    _fail_to_manual(script_path, e)
            char_refs[char.id] = ref_path

    print(f"[3/6] {len(script.beats)} scene(s) generate ho rahe hain...")
    beat_images: list[Path] = []
    motion_count = 0
    for i, beat in enumerate(script.beats):
        # A motion clip for this beat (dropped in from Flow/Veo) always
        # wins over the still - it already contains the movement, so the
        # Ken Burns fallback isn't needed.
        motion_path = _find_motion_clip(work_dir, i)
        if motion_path:
            beat_images.append(motion_path)
            motion_count += 1
            print(f"       - beat {i+1}/{len(script.beats)} motion clip ({motion_path.suffix})")
            continue

        scene_path = work_dir / "scenes" / f"beat_{i:03d}.png"
        if not scene_path.exists():
            refs = [char_refs[cid] for cid in beat.characters if cid in char_refs]
            try:
                gi.generate_scene(beat.scene, script.style or gi.STYLE_GUIDE, scene_path, refs or None)
                print(f"       - beat {i+1}/{len(script.beats)} OK")
            except gi.GeminiImageError as e:
                _fail_to_manual(script_path, e)
        beat_images.append(scene_path)

    print("[4/6] captions (ASS) ban rahe hain...")
    ass_path = work_dir / "captions.ass"
    build_ass(words, cfg, ass_path, total_duration)

    print("[5/6] video render ho raha hai (ffmpeg)...")
    # Each beat's image stays on screen from the moment its narration
    # starts until the next beat's narration starts. The first image
    # covers the lead-in from t=0, the last one runs to the end of audio.
    beat_durations = []
    for i in range(len(spans)):
        start = 0.0 if i == 0 else spans[i][0]
        end = spans[i + 1][0] if i + 1 < len(spans) else total_duration
        beat_durations.append(max(end - start, 0.8))

    visuals_total = sum(beat_durations)
    still_count = len(beat_durations) - motion_count
    print(f"       narration {total_duration:.1f}s | visuals {visuals_total:.1f}s "
          f"| {len(beat_durations)} scenes ({motion_count} motion, {still_count} still)")

    # A Flow clip is 8 seconds. A beat that outlasts its clip gets the last
    # frame held for the remainder, which reads on screen as the picture
    # freezing while the narration carries on.
    overruns = [
        (i + 1, dur, _clip_length(src))
        for i, (src, dur) in enumerate(zip(beat_images, beat_durations))
        if src.suffix.lower() in MOTION_SUFFIXES and dur > _clip_length(src) + 0.2
    ]
    for num, dur, clip_len in overruns:
        print(f"       CHETAVNI: beat {num} {dur:.1f}s ka hai par clip sirf "
              f"{clip_len:.1f}s ki - {dur - clip_len:.1f}s tak picture jam jayegi")
    if overruns:
        print("       script me us beat ko chhota karein, ya lambi clip banayein")

    silent_path = work_dir / "silent.mp4"
    render.build_silent_video(beat_images, beat_durations, cfg, silent_path)

    captioned_path = work_dir / "captioned.mp4"
    render.burn_captions(silent_path, ass_path, captioned_path, cfg, ROOT)

    # A bed made for this story wins over whatever else is in the folder;
    # picking the first file would score every video with the first one
    # ever added.
    music_dir = ROOT / "assets" / "music"
    own = music_dir / f"{script.video_id}.mp3"
    if own.exists():
        music_path = own
    else:
        shared = sorted(music_dir.glob("*.mp3"))
        music_path = shared[0] if shared else None

    # One folder per video keeps the mp4, its metadata and its artwork
    # together instead of a flat pile that grows with every render.
    out_dir = ROOT / "output" / script.video_id
    out_dir.mkdir(parents=True, exist_ok=True)
    final_path = out_dir / f"{script.video_id}.mp4"
    # Whatever sound the clips brought with them, laid back on the same
    # timeline as the pictures. Nothing happens for a stills project.
    scene_audio = render.build_scene_audio(
        beat_images, beat_durations, work_dir / "scene_audio.m4a")

    render.mux_audio(captioned_path, voice_path, music_path, cfg, final_path,
                     scene_audio=scene_audio)

    # The channel sign-off, if one has been dropped into assets/.
    outro = _find_outro()
    if outro:
        print(f"OUTRO {outro.name}")
        with_outro = work_dir / "with_outro.mp4"
        render.append_outro(final_path, outro, cfg, with_outro)
        try:
            with_outro.replace(final_path)
        except PermissionError:
            # Windows locks a file that some player still has open, and
            # a finished render shouldn't be thrown away over that.
            spare = final_path.with_name(final_path.stem + "_NEW.mp4")
            with_outro.replace(spare)
            print(f"\n{final_path.name} lock hai (kisi player me khuli hai).")
            print(f"Nayi video yahan rakh di: {spare}")
            print("Purani band karke us file ka naam badal lein.")
            final_path = spare

    print("[6/6] metadata likha ja raha hai...")
    meta_path = out_dir / f"{script.video_id}.txt"
    meta_path.write_text(
        f"TITLE:\n{script.yt_title or script.title}\n\n"
        f"DESCRIPTION:\n{script.yt_description}\n\n"
        f"HASHTAGS:\n{' '.join(script.hashtags)}\n",
        encoding="utf-8",
    )

    print(f"\nDONE -> {final_path}")
    print(f"        {meta_path}")
    return final_path


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print("Usage: python src/pipeline.py queue/<script>.json")
        sys.exit(1)
    run(Path(sys.argv[1]))
