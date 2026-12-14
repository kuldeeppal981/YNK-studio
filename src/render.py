"""Assembles character images + voiceover + captions into the final MP4
using ffmpeg. Pure subprocess calls - no moviepy - so it stays fast and
has no extra Python video-decoding dependency.
"""
from __future__ import annotations

import json
import subprocess
from pathlib import Path


def _run(cmd: list[str]) -> None:
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(
            "ffmpeg command fail hua:\n"
            + " ".join(cmd)
            + f"\n\n--- stderr ---\n{result.stderr[-3000:]}"
        )


def _clip_for_image(
    image_path: Path, duration: float, cfg: dict, out_path: Path, zoom_in: bool
) -> None:
    """Ken Burns clip from a single still image: slow zoom + pan."""
    vid = cfg["video"]
    w, h = vid["width"], vid["height"]
    fps = vid["fps"]
    frames = max(int(duration * fps), 1)

    # zoompan needs an oversized source so the zoom has room to move.
    zoom_expr = (
        f"min(zoom+0.0009,1.18)" if zoom_in else f"if(eq(on,1),1.18,max(zoom-0.0009,1.0))"
    )
    x_expr = "iw/2-(iw/zoom/2)"
    y_expr = "ih/2-(ih/zoom/2)"

    vf = (
        f"scale={w*2}:{h*2}:force_original_aspect_ratio=increase:flags=lanczos,"
        f"crop={w*2}:{h*2},"
        f"zoompan=z='{zoom_expr}':x='{x_expr}':y='{y_expr}':d={frames}:s={w}x{h}:fps={fps},"
        f"format=yuv420p"
    )
    _run([
        "ffmpeg", "-y", "-loop", "1", "-i", str(image_path),
        "-vf", vf, "-t", f"{duration:.3f}",
        "-r", str(fps),
        "-c:v", "libx264", "-preset", cfg["video"]["preset"], "-crf", str(cfg["video"]["crf"]),
        str(out_path),
    ])


VIDEO_SUFFIXES = {".mp4", ".mov", ".webm", ".m4v"}


def _clip_for_video(
    video_path: Path, duration: float, cfg: dict, out_path: Path
) -> None:
    """Normalise an AI-generated motion clip (e.g. Veo/Flow) into the same
    shape as a Ken Burns clip: 9:16, fixed fps, no audio, exact length.

    Veo clips are 8s and carry their own soundtrack; we only want the
    picture, trimmed to this beat's window. tpad holds the last frame in
    case a clip is shorter than the beat needs.
    """
    vid = cfg["video"]
    w, h = vid["width"], vid["height"]
    fps = vid["fps"]

    # Flow/Veo stamps its mark into the bottom-right corner of every clip,
    # so that strip is trimmed before the clip is scaled to fill the frame.
    trim = float(cfg["visuals"].get("motion_crop_bottom_percent", 0))
    pre = f"crop=iw:ih*{1 - trim / 100:.4f}:0:0," if trim > 0 else ""
    sharpen = "unsharp=5:5:0.7:5:5:0.0," if cfg["visuals"].get("sharpen_motion") else ""

    vf = (
        f"{pre}"
        f"scale={w}:{h}:force_original_aspect_ratio=increase:flags=lanczos,"
        f"crop={w}:{h},"
        f"{sharpen}"
        f"fps={fps},"
        f"tpad=stop_mode=clone:stop_duration=30,"
        f"format=yuv420p"
    )
    _run([
        "ffmpeg", "-y", "-i", str(video_path),
        "-vf", vf, "-t", f"{duration:.3f}",
        "-an",
        "-r", str(fps),
        "-c:v", "libx264", "-preset", cfg["video"]["preset"], "-crf", str(cfg["video"]["crf"]),
        str(out_path),
    ])


def _clip_for_source(
    source: Path, duration: float, cfg: dict, out_path: Path, zoom_in: bool
) -> None:
    if source.suffix.lower() in VIDEO_SUFFIXES:
        _clip_for_video(source, duration, cfg, out_path)
    else:
        _clip_for_image(source, duration, cfg, out_path, zoom_in)


def build_silent_video(
    beat_images: list[Path], beat_durations: list[float], cfg: dict, out_path: Path
) -> Path:
    """Turn per-beat still images into one continuous crossfaded clip.

    Each crossfade consumes `trans` seconds of overlap, so every clip is
    rendered `trans` longer than its beat window - otherwise the chain
    would end up shorter than the voiceover and the tail of the story
    would get cut off by -shortest at mux time.
    """
    tmp_dir = out_path.parent / "clips"
    tmp_dir.mkdir(parents=True, exist_ok=True)

    trans = cfg["visuals"]["transition_duration"] if len(beat_images) > 1 else 0.0

    clip_paths = []
    total = len(beat_images)
    for i, (src, dur) in enumerate(zip(beat_images, beat_durations)):
        print(f"CLIP {i + 1}/{total}", flush=True)
        clip_path = tmp_dir / f"clip_{i:03d}.mp4"
        _clip_for_source(src, dur + trans, cfg, clip_path, zoom_in=(i % 2 == 0))
        clip_paths.append(clip_path)

    if len(clip_paths) == 1:
        clip_paths[0].replace(out_path)
        return out_path

    inputs = []
    for c in clip_paths:
        inputs += ["-i", str(c)]

    # xfade offset is measured on the *chain built so far*, and each fade
    # shortens that chain by `trans` - so track the chain length, not the
    # sum of the raw beat durations.
    filter_parts = []
    chain_duration = beat_durations[0] + trans
    last_label = "0:v"
    for i in range(1, len(clip_paths)):
        offset = max(chain_duration - trans, 0.0)
        out_label = f"v{i}"
        filter_parts.append(
            f"[{last_label}][{i}:v]xfade=transition=fade:duration={trans}:offset={offset:.3f}[{out_label}]"
        )
        last_label = out_label
        chain_duration = chain_duration + (beat_durations[i] + trans) - trans

    print("XFADE", flush=True)
    filter_complex = ";".join(filter_parts)
    _run([
        "ffmpeg", "-y", *inputs,
        "-filter_complex", filter_complex,
        "-map", f"[{last_label}]",
        "-c:v", "libx264", "-preset", cfg["video"]["preset"], "-crf", str(cfg["video"]["crf"]),
        str(out_path),
    ])
    return out_path


WATERMARK_ANCHORS = {
    "top-left": ("{m}", "{m}"),
    "top-right": ("W-w-{m}", "{m}"),
    "top-center": ("(W-w)/2", "{m}"),
    "bottom-left": ("{m}", "H-h-{m}"),
    "bottom-right": ("W-w-{m}", "H-h-{m}"),
}


def _watermark_inputs(cfg: dict, root: Path) -> tuple[list[str], str]:
    """Extra ffmpeg input and filter chain for the channel mark, if one
    is configured. Returns empty values when there is nothing to draw."""
    wm = cfg.get("watermark") or {}
    if not wm.get("enabled"):
        return [], ""

    path = root / wm.get("file", "assets/watermark.png")
    if not path.exists():
        return [], ""

    margin = int(wm.get("margin", 46))
    x, y = WATERMARK_ANCHORS.get(
        wm.get("position", "top-right"), WATERMARK_ANCHORS["top-right"]
    )
    chain = (
        f"[1:v]scale={int(wm.get('width', 210))}:-1:flags=lanczos,"
        f"format=rgba,colorchannelmixer=aa={float(wm.get('opacity', 0.55))}[wm];"
        f"[0:v][wm]overlay={x.format(m=margin)}:{y.format(m=margin)}[wmv];"
    )
    return ["-i", str(path)], chain


def burn_captions(video_in: Path, ass_path: Path, video_out: Path,
                  cfg: dict | None = None, root: Path | None = None) -> Path:
    print("CAPTIONS", flush=True)
    # ffmpeg's ass filter needs forward slashes and escaped colons on Windows.
    ass_arg = str(ass_path).replace("\\", "/").replace(":", "\\:")

    wm_input, wm_chain = _watermark_inputs(cfg or {}, root or Path("."))
    if wm_chain:
        # Mark goes on first, captions over it, so text is never obscured.
        filter_complex = wm_chain + f"[wmv]ass='{ass_arg}'[v]"
    else:
        filter_complex = f"[0:v]ass='{ass_arg}'[v]"

    _run([
        "ffmpeg", "-y", "-i", str(video_in), *wm_input,
        "-filter_complex", filter_complex, "-map", "[v]",
        "-c:v", "libx264", "-preset", "medium", "-crf", "16",
        str(video_out),
    ])
    return video_out


def build_scene_audio(clips: list[Path], durations: list[float],
                      out_path: Path) -> Path | None:
    """Collects the sound that came with the clips themselves.

    A Veo clip arrives with its own recording of the place - room tone,
    wind, wings, footsteps - and the composite dropped all of it, which
    left every video sounding like a narrator over a picture. Each
    clip's audio is trimmed to its beat and laid back on the same
    timeline the pictures use.

    Returns None when no clip has a soundtrack, so a project built from
    stills behaves exactly as it did before.
    """
    parts, inputs, chains, labels = [], [], [], []
    start = 0.0
    for i, (clip, secs) in enumerate(zip(clips, durations)):
        if clip.suffix.lower() in (".png", ".jpg", ".jpeg") or not has_audio(clip):
            start += secs
            continue
        idx = len(inputs) // 2
        inputs += ["-i", str(clip)]
        # Short fades at both ends: a clip cut mid-waveform clicks, and
        # a click is louder than anything it was carrying.
        chains.append(
            f"[{idx}:a]atrim=0:{secs:.3f},asetpts=N/SR/TB,"
            f"afade=t=in:st=0:d=0.08,"
            f"afade=t=out:st={max(secs - 0.12, 0.01):.3f}:d=0.12,"
            f"adelay={int(start * 1000)}|{int(start * 1000)},"
            f"aformat=sample_fmts=fltp:sample_rates=44100:channel_layouts=mono[s{idx}]"
        )
        labels.append(f"[s{idx}]")
        start += secs

    if not labels:
        return None

    total = sum(durations)
    filt = (";".join(chains) + ";" + "".join(labels)
            + f"amix=inputs={len(labels)}:duration=longest:normalize=0[mixed];"
            + f"[mixed]atrim=0:{total:.3f},alimiter=limit=0.95[out]")
    _run(["ffmpeg", "-y", "-v", "error", *inputs,
          "-filter_complex", filt, "-map", "[out]",
          "-c:a", "aac", "-b:a", "192k", "-ar", "44100", "-ac", "1",
          str(out_path)])
    return out_path


def mux_audio(
    video_in: Path,
    voice_path: Path,
    music_path: Path | None,
    cfg: dict,
    out_path: Path,
    scene_audio: Path | None = None,
) -> Path:
    print("AUDIO", flush=True)
    music_cfg = cfg["music"]
    if music_path and music_path.exists() and music_cfg.get("enabled", True):
        vol = music_cfg["volume"]
        # The clips' own sound sits above the written bed but under the
        # voice: it is the room, not the subject.
        scene_vol = music_cfg.get("scene_volume", 0.55)

        if scene_audio and scene_audio.exists():
            # The clips brought a real recording of the place, so the
            # written bed is not laid over it - two atmospheres fighting
            # sounds worse than either. Voice plus room, nothing else.
            #
            # The room is ducked against the voice rather than simply
            # turned down: a fixed level either buries a quiet line or
            # leaves the room inaudible between them. sidechaincompress
            # pulls it back only while someone is speaking.
            inputs = ["-i", str(video_in), "-i", str(voice_path),
                      "-i", str(scene_audio)]
            filter_complex = (
                "[1:a]asplit=2[voice][key];"
                f"[2:a]volume={scene_vol}[room];"
                "[room][key]sidechaincompress="
                "threshold=0.03:ratio=9:attack=15:release=350:makeup=1[ducked];"
                "[voice][ducked]amix=inputs=2:duration=first:"
                "dropout_transition=0:normalize=0[aout]"
            )
            print(f"       clips ki apni awaaz rakhi ja rahi hai "
                  f"(volume {scene_vol}, voice ke neeche duck hoti hui)",
                  flush=True)
        else:
            inputs = ["-i", str(video_in), "-i", str(voice_path),
                      "-i", str(music_path)]
            filter_complex = (
                "[1:a]volume=1.0[voice];"
                f"[2:a]volume={vol},aloop=loop=-1:size=2e9[music_loop];"
                "[voice][music_loop]amix=inputs=2:duration=first:"
                "dropout_transition=0[aout]"
            )
        _run([
            "ffmpeg", "-y", *inputs,
            "-filter_complex", filter_complex,
            "-map", "0:v", "-map", "[aout]",
            "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
            "-shortest", "-movflags", "+faststart",
            str(out_path),
        ])
    else:
        _run([
            "ffmpeg", "-y",
            "-i", str(video_in), "-i", str(voice_path),
            "-map", "0:v", "-map", "1:a",
            "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
            "-shortest", "-movflags", "+faststart",
            str(out_path),
        ])
    return out_path


def has_audio(path: Path) -> bool:
    probe = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "a",
         "-show_entries", "stream=index", "-of", "json", str(path)],
        capture_output=True, text=True,
    )
    try:
        return bool(json.loads(probe.stdout).get("streams"))
    except Exception:
        return False


def _dimensions(path: Path) -> tuple[int, int]:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v",
         "-show_entries", "stream=width,height", "-of", "csv=p=0", str(path)],
        capture_output=True, text=True).stdout.strip()
    try:
        w, h = out.split(",")[:2]
        return int(w), int(h)
    except Exception:
        return 0, 0


def append_outro(main_video: Path, outro: Path, cfg: dict, out_path: Path) -> Path:
    """Stick the channel's sign-off clip on the end of a finished video.

    The outro is normalised to the same size, fps and audio layout first,
    because concat refuses to join streams that differ - and a Veo clip
    arrives at whatever shape Flow felt like producing. Its own narration
    is kept if it has one; a silent clip gets silence so the streams still
    line up for concat.
    """
    vid = cfg["video"]
    w, h, fps = vid["width"], vid["height"], vid["fps"]
    tmp = out_path.parent / "outro_norm.mp4"

    # Crop to fill only when the outro is already roughly the right
    # shape. A vertical sign-off dropped into a horizontal video would
    # otherwise lose its top and bottom - which is where the channel
    # name and the face are - so a mismatched one is fitted whole
    # against black instead. Make a matching outro and this never fires.
    src_w, src_h = _dimensions(outro)
    same_shape = (src_w and src_h
                  and abs((src_w / src_h) - (w / h)) < 0.2)
    fit = "increase" if same_shape else "decrease"
    frame = (f"crop={w}:{h}" if same_shape
             else f"pad={w}:{h}:(ow-iw)/2:(oh-ih)/2:black")
    if not same_shape:
        print(f"       outro {src_w}x{src_h} hai, video {w}x{h} - "
              f"kaate bina beech me rakha ja raha hai")
    vf = (
        f"scale={w}:{h}:force_original_aspect_ratio={fit},"
        f"{frame},fps={fps},setsar=1,format=yuv420p"
    )
    if has_audio(outro):
        cmd = ["ffmpeg", "-y", "-i", str(outro), "-vf", vf,
               "-map", "0:v", "-map", "0:a"]
    else:
        cmd = ["ffmpeg", "-y", "-i", str(outro),
               "-f", "lavfi", "-i", "anullsrc=channel_layout=mono:sample_rate=44100",
               "-vf", vf, "-map", "0:v", "-map", "1:a", "-shortest"]

    _run(cmd + [
        "-c:v", "libx264", "-preset", vid["preset"], "-crf", str(vid["crf"]),
        "-c:a", "aac", "-b:a", "192k", "-ar", "44100", "-ac", "1",
        str(tmp),
    ])

    # concat compares pixel aspect ratio as well as size, and the two
    # sides arrive with different ones: scaling leaves the main video at
    # 38400:38399 while the outro reports none at all. Both are square
    # pixels in practice, so both are told to say so.
    _run([
        "ffmpeg", "-y", "-i", str(main_video), "-i", str(tmp),
        "-filter_complex",
        "[0:v]setsar=1[v0];[1:v]setsar=1[v1];"
        "[v0][0:a][v1][1:a]concat=n=2:v=1:a=1[v][a]",
        "-map", "[v]", "-map", "[a]",
        "-c:v", "libx264", "-preset", vid["preset"], "-crf", str(vid["crf"]),
        "-c:a", "aac", "-b:a", "192k",
        "-movflags", "+faststart",
        str(out_path),
    ])
    tmp.unlink(missing_ok=True)
    return out_path
