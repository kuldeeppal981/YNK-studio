"""Script JSON schema shared by the script writer and the pipeline.

A "script" is one video: a set of recurring characters plus an ordered
list of narration beats, each beat tied to a visual scene description.
"""
from __future__ import annotations

from dataclasses import dataclass, field


# ElevenLabs is the voice these videos actually ship with: 148 Devanagari
# words came back as 53.4s of audio. (Edge TTS, the fallback, is slower
# at roughly 2.24 w/s - scripts read ~20% longer when it stands in.)
WORDS_PER_SECOND = 2.77


@dataclass
class Character:
    id: str          # short key used to reference this character in beats, e.g. "boss"
    name: str         # display name, for humans reading the script
    description: str  # full visual description fed to the image model


@dataclass
class Beat:
    text: str                 # Hindi narration line(s) for this beat
    scene: str                # visual scene description for the image model
    characters: list[str] = field(default_factory=list)   # who is visible here
    speaker: str = ""         # who says the line; blank means the narrator
    camera: str = ""          # push/pull/pan_l/pan_r/up/down/drift; blank = chosen for you
    palette: str = ""         # colour for this shot, over the style's base


@dataclass
class Script:
    video_id: str              # slug, also the output filename stem
    title: str                 # working title (for the script file, not the YT title)
    niche: str                 # "mystery" | "facts" | "motivational"
    characters: list[Character]
    beats: list[Beat]
    aspect: str = "9:16"       # "9:16" for a Short, "16:9" for a YouTube video
    style: str = ""            # art direction; falls back to the house style
    voices: dict = field(default_factory=dict)   # character id -> TTS voice name
    yt_title: str = ""         # suggested YouTube title
    yt_description: str = ""   # suggested YouTube description
    ig_caption: str = ""       # Instagram caption (hook first, tags last)
    hashtags: list[str] = field(default_factory=list)

    @staticmethod
    def from_dict(d: dict) -> "Script":
        return Script(
            video_id=d["video_id"],
            title=d.get("title", d["video_id"]),
            niche=d.get("niche", "facts"),
            characters=[Character(**c) for c in d.get("characters", [])],
            beats=[Beat(**{k: v for k, v in b.items()
                          if k in Beat.__dataclass_fields__}) for b in d["beats"]],
            style=d.get("style", ""),
            aspect=d.get("aspect", "9:16"),
            voices=d.get("voices", {}),
            yt_title=d.get("yt_title", ""),
            yt_description=d.get("yt_description", ""),
            ig_caption=d.get("ig_caption", ""),
            hashtags=d.get("hashtags", []),
        )

    def full_narration(self) -> str:
        return " ".join(b.text.strip() for b in self.beats)

    def character_map(self) -> dict[str, Character]:
        return {c.id: c for c in self.characters}

    def word_count(self) -> int:
        return len(self.full_narration().split())

    def estimated_seconds(self) -> float:
        """Rough runtime before spending any image generation on it."""
        return round(self.word_count() / WORDS_PER_SECOND, 1)
