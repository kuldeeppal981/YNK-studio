"""Karaoke-style burned-in captions as an ASS subtitle file.

Shorts live and die on captions, so every word gets its own highlight
frame rather than a static block of text sitting under the video.
"""
from __future__ import annotations

from pathlib import Path

from tts import Word

ASS_HEADER = """[Script Info]
ScriptType: v4.00+
PlayResX: {w}
PlayResY: {h}
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Cap,{font},{size},{primary},{primary},{outline_c},&H80000000,-1,0,0,0,100,100,0,0,1,{outline},{shadow},2,60,60,{margin_v},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""


def _ts(seconds: float) -> str:
    seconds = max(0.0, seconds)
    h = int(seconds // 3600)
    m = int((seconds % 3600) // 60)
    s = seconds % 60
    return f"{h}:{m:02d}:{s:05.2f}"


def group_words(words: list[Word], per_caption: int) -> list[list[Word]]:
    """Break the word stream into caption chunks, respecting natural pauses."""
    groups: list[list[Word]] = []
    current: list[Word] = []
    for i, word in enumerate(words):
        current.append(word)
        gap_next = words[i + 1].start - word.end if i + 1 < len(words) else 999.0
        ends_clause = word.text.rstrip().endswith(("\u0964", ".", "?", "!", ","))
        if len(current) >= per_caption or gap_next > 0.28 or ends_clause:
            groups.append(current)
            current = []
    if current:
        groups.append(current)
    return groups


def build_ass(words: list[Word], cfg: dict, out_path: Path, total_duration: float) -> Path:
    cap = cfg["captions"]
    vid = cfg["video"]
    groups = group_words(words, cap["words_per_caption"])

    lines = [
        ASS_HEADER.format(
            w=vid["width"],
            h=vid["height"],
            font=cap["font"],
            size=cap["size"],
            primary=cap["primary_color"],
            outline_c=cap["outline_color"],
            outline=cap["outline"],
            shadow=cap["shadow"],
            margin_v=cap["margin_v"],
        )
    ]

    highlight = cap["highlight_color"]
    for gi, group in enumerate(groups):
        # Hold the caption until the next one starts so nothing flickers off.
        g_start = group[0].start
        g_end = groups[gi + 1][0].start if gi + 1 < len(groups) else min(group[-1].end + 0.35, total_duration)
        if g_end <= g_start:
            continue

        for wi, word in enumerate(group):
            seg_start = word.start if wi else g_start
            seg_end = group[wi + 1].start if wi + 1 < len(group) else g_end
            if seg_end <= seg_start:
                continue
            parts = []
            for j, w in enumerate(group):
                text = w.text.strip()
                if j == wi:
                    parts.append("{\\c%s\\fscx108\\fscy108}%s{\\r}" % (highlight, text))
                else:
                    parts.append(text)
            body = " ".join(parts)
            # Tiny pop-in on the first frame of each caption group.
            if wi == 0:
                body = "{\fad(90,0)}" + body
            lines.append(
                f"Dialogue: 0,{_ts(seg_start)},{_ts(seg_end)},Cap,,0,0,0,,{body}"
            )

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return out_path
