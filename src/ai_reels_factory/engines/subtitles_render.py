"""Build portable ASS subtitle overlays for rendered Reels variants."""

from __future__ import annotations

from pathlib import Path
import math
import re

from ai_reels_factory.engines.render import TimeRange
from ai_reels_factory.subtitles import SubtitleBlock, SubtitleSettings, SubtitleStyle
from ai_reels_factory.variants import SPEC_BY_KIND, VariantRevision


ASS_HEADER = """[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
ScaledBorderAndShadow: yes
WrapStyle: 2

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
"""


def _ass_time(seconds: float) -> str:
    centiseconds = max(0, round(seconds * 100))
    hours, remainder = divmod(centiseconds, 360000)
    minutes, remainder = divmod(remainder, 6000)
    whole_seconds, fraction = divmod(remainder, 100)
    return f"{hours}:{minutes:02d}:{whole_seconds:02d}.{fraction:02d}"


def _safe_ass_text(value: str) -> str:
    # Prevent user text from injecting ASS override tags or drawing commands.
    clean = value.replace("\\", "／").replace("{", "(").replace("}", ")")
    clean = re.sub(r"[\r\n]+", r"\\N", clean)
    return clean.strip()


def _wrap_subtitle_text(value: str, *, max_chars: int = 24) -> str:
    """Keep subtitle text to at most two balanced lines without splitting words."""
    words = value.split()
    if not words:
        return ""
    if len(" ".join(words)) <= max_chars or len(words) == 1:
        return " ".join(words)
    splits = [
        (" ".join(words[:index]), " ".join(words[index:]))
        for index in range(1, len(words))
    ]
    first, second = min(
        splits,
        key=lambda pair: (max(len(pair[0]), len(pair[1])), abs(len(pair[0]) - len(pair[1]))),
    )
    return first + "\n" + second

def _style_lines(settings: SubtitleSettings) -> list[str]:
    font = re.sub(r"[,\r\n\x00-\x1f]", " ", settings.font_family).strip() or "Arial"
    if settings.style is SubtitleStyle.WHITE_OUTLINE:
        primary, outline, shadow = "&H00FFFFFF", "&H00000000", 2
    elif settings.style is SubtitleStyle.SOFT_YELLOW_OUTLINE:
        primary, outline, shadow = "&H0000D7FF", "&H00101010", 2
    else:
        primary, outline, shadow = "&H00FFFFFF", "&H00000000", 4
    side = round(1080 * settings.safe_side)
    bottom = round(1920 * settings.safe_bottom)
    top = round(1920 * settings.safe_top)
    return [
        f"Style: Subtitle,{font},68,{primary},&H000000FF,{outline},&H80000000,-1,0,0,0,100,100,0,0,1,4,{shadow},2,{side},{side},{bottom},1",
        f"Style: Hook,{font},82,{primary},&H000000FF,{outline},&H80000000,-1,0,0,0,100,100,0,0,1,5,{shadow},8,{side + 20},{side + 20},{top + 80},1",
    ]


def _map_source_time(timestamp: float, ranges: list[TimeRange]) -> float | None:
    elapsed = 0.0
    for item in ranges:
        if item.start <= timestamp <= item.end:
            return elapsed + timestamp - item.start
        elapsed += item.duration
    return None


def build_variant_ass(
    revision: VariantRevision,
    subtitle_blocks: list[SubtitleBlock],
    ranges: list[TimeRange],
    settings: SubtitleSettings | None = None,
    *,
    hook_duration_seconds: float = 2.5,
) -> str:
    """Create ASS events aligned to the post-cut timeline, with an optional opening hook."""
    if not ranges:
        raise ValueError("Для субтитров нужен хотя бы один диапазон монтажа.")
    if not math.isfinite(hook_duration_seconds) or hook_duration_seconds <= 0:
        raise ValueError("Длительность хука должна быть положительным конечным числом.")
    spec = SPEC_BY_KIND[revision.kind]
    settings = settings or SubtitleSettings()
    selected_ids = set(revision.subtitle_block_ids)
    available = {block.id: block for block in subtitle_blocks}
    missing = selected_ids.difference(available)
    if missing:
        raise ValueError("В проекте отсутствуют блоки субтитров выбранной редакции.")
    if spec.subtitles and not selected_ids:
        raise ValueError("Редакция требует блоки субтитров.")
    if spec.hook and not (revision.hook_text or "").strip():
        raise ValueError("Для этой редакции не задан текст хука.")

    lines = [ASS_HEADER, *_style_lines(settings)]
    lines.append(
        "\n[Events]\n"
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
    )
    total_duration = sum(item.duration for item in ranges)
    if spec.hook:
        hook_end = min(total_duration, hook_duration_seconds)
        if hook_end > 0:
            hook = _safe_ass_text(_wrap_subtitle_text(revision.hook_text or "", max_chars=22))
            lines.append(
                f"Dialogue: 1,{_ass_time(0)},{_ass_time(hook_end)},Hook,,0,0,0,,{hook}\n"
            )

    if spec.subtitles:
        elapsed = 0.0
        for item in ranges:
            for block in sorted(
                (available[key] for key in selected_ids),
                key=lambda value: (value.start or 0, value.end or 0),
            ):
                source_start = max(item.start, float(block.start))
                source_end = min(item.end, float(block.end))
                if source_end <= source_start:
                    continue
                start = elapsed + source_start - item.start
                end = elapsed + source_end - item.start
                text = _wrap_subtitle_text(settings.display_text(block))
                lines.append(
                    f"Dialogue: 0,{_ass_time(start)},{_ass_time(end)},Subtitle,,0,0,0,,"
                    f"{_safe_ass_text(text)}\n"
                )
            elapsed += item.duration
    return "".join(lines)


def write_variant_ass(
    destination: str | Path,
    revision: VariantRevision,
    subtitle_blocks: list[SubtitleBlock],
    ranges: list[TimeRange],
    settings: SubtitleSettings | None = None,
) -> Path:
    """Write the generated ASS overlay as UTF-8 for FFmpeg's subtitles filter."""
    path = Path(destination)
    path.parent.mkdir(parents=True, exist_ok=True)
    document = build_variant_ass(revision, subtitle_blocks, ranges, settings)
    path.write_text(document, encoding="utf-8-sig", newline="\n")
    return path
