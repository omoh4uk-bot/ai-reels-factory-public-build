"""Local FFmpeg rendering primitives for selected video segments."""

from __future__ import annotations

import math
import os
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

from ai_reels_factory.engines.media import MediaProbeError, find_ffmpeg_tool
from ai_reels_factory.subtitles import TranscriptWord


class RenderError(RuntimeError):
    """A local video render could not be completed."""


@dataclass(frozen=True, slots=True)
class TimeRange:
    start: float
    end: float

    def __post_init__(self) -> None:
        if not math.isfinite(self.start) or not math.isfinite(self.end):
            raise ValueError("Границы монтажа должны быть конечными числами.")
        if self.start < 0 or self.end <= self.start:
            raise ValueError("Некорректный диапазон монтажа.")

    @property
    def duration(self) -> float:
        return self.end - self.start


def shorten_pause_ranges(
    start: float,
    end: float,
    words: Iterable[TranscriptWord],
    *,
    keep_pause_seconds: float = 0.25,
    cut_threshold_seconds: float = 0.8,
) -> list[TimeRange]:
    """Build source ranges while retaining a short slice of long speech gaps."""
    if not math.isfinite(start) or not math.isfinite(end) or start < 0 or end <= start:
        raise ValueError("Некорректные границы фрагмента.")
    if keep_pause_seconds < 0 or cut_threshold_seconds < 0:
        raise ValueError("Параметры пауз не могут быть отрицательными.")
    if keep_pause_seconds >= cut_threshold_seconds:
        raise ValueError("Сохраняемая пауза должна быть короче порога сокращения.")
    clipped = sorted(
        ((max(start, float(w.start)), min(end, float(w.end)))
         for w in words if float(w.end) > start and float(w.start) < end),
        key=lambda item: item[0],
    )
    valid: list[tuple[float, float]] = []
    for word_start, word_end in clipped:
        if word_end <= word_start:
            continue
        if valid and word_start < valid[-1][1]:
            valid[-1] = (valid[-1][0], max(valid[-1][1], word_end))
        else:
            valid.append((word_start, word_end))
    cuts: list[tuple[float, float]] = []
    half_keep = keep_pause_seconds / 2
    for (_, previous_end), (next_start, _) in zip(valid, valid[1:]):
        if next_start - previous_end > cut_threshold_seconds:
            cut_start, cut_end = previous_end + half_keep, next_start - half_keep
            if cut_end > cut_start:
                cuts.append((cut_start, cut_end))
    ranges: list[TimeRange] = []
    cursor = start
    for cut_start, cut_end in cuts:
        if cut_start > cursor:
            ranges.append(TimeRange(cursor, cut_start))
        cursor = max(cursor, cut_end)
    if cursor < end:
        ranges.append(TimeRange(cursor, end))
    if not ranges:
        raise RenderError("После сокращения пауз не осталось материала для экспорта.")
    return ranges


def _escape_filter_path(path: str | Path) -> str:
    """Escape a filesystem path for FFmpeg's subtitles filter on Windows and POSIX."""
    value = Path(path).resolve().as_posix()
    for char in ("\\", ":", "'", ",", "[", "]"):
        value = value.replace(char, "\\" + char)
    return value


def build_ffmpeg_render_command(
    ffmpeg_path: str | Path,
    source_path: str | Path,
    output_path: str | Path,
    ranges: Iterable[TimeRange],
    *,
    has_audio: bool = True,
    crf: int = 20,
    preset: str = "medium",
    subtitle_path: str | Path | None = None,
) -> list[str]:
    """Build H.264/AAC MP4 command; optional ASS overlay is applied after concatenation."""
    source, output, parts = Path(source_path), Path(output_path), list(ranges)
    if not source.is_file():
        raise RenderError(f"Исходное видео не найдено: {source}")
    if not parts:
        raise ValueError("Не задано ни одного диапазона для экспорта.")
    if not 0 <= crf <= 51:
        raise ValueError("CRF должен быть в диапазоне от 0 до 51.")
    if preset not in {"ultrafast", "superfast", "veryfast", "faster", "fast", "medium", "slow"}:
        raise ValueError("Неизвестный пресет кодирования.")
    if subtitle_path is not None and not Path(subtitle_path).is_file():
        raise RenderError(f"Файл субтитров не найден: {subtitle_path}")

    filters: list[str] = []
    for index, item in enumerate(parts):
        filters.append(
            f"[0:v:0]trim=start={item.start:.6f}:end={item.end:.6f},"
            f"setpts=PTS-STARTPTS[v{index}]"
        )
        if has_audio:
            filters.append(
                f"[0:a:0]atrim=start={item.start:.6f}:end={item.end:.6f},"
                f"asetpts=PTS-STARTPTS[a{index}]"
            )
    if has_audio:
        inputs = "".join(f"[v{i}][a{i}]" for i in range(len(parts)))
        filters.append(f"{inputs}concat=n={len(parts)}:v=1:a=1[joinedv][outa]")
    else:
        inputs = "".join(f"[v{i}]" for i in range(len(parts)))
        filters.append(f"{inputs}concat=n={len(parts)}:v=1:a=0[joinedv]")
    video_label = "joinedv"
    if subtitle_path is not None:
        filters.append(
            f"[joinedv]subtitles=filename='{_escape_filter_path(subtitle_path)}'[outv]"
        )
        video_label = "outv"

    command = [
        str(ffmpeg_path), "-nostdin", "-hide_banner", "-y",
        "-i", str(source), "-filter_complex", ";".join(filters),
        "-map", f"[{video_label}]",
    ]
    if has_audio:
        command += ["-map", "[outa]", "-c:a", "aac", "-b:a", "192k"]
    command += [
        "-c:v", "libx264", "-preset", preset, "-crf", str(crf),
        "-pix_fmt", "yuv420p", "-fps_mode", "vfr", "-movflags", "+faststart",
        "-progress", "pipe:1", "-nostats", str(output),
    ]
    return command


def render_video(
    source_path: str | Path,
    output_path: str | Path,
    ranges: Iterable[TimeRange],
    *,
    has_audio: bool = True,
    crf: int = 20,
    preset: str = "medium",
    timeout_seconds: int = 7200,
    subtitle_path: str | Path | None = None,
) -> Path:
    """Render a selected video clip using the bundled local FFmpeg binary."""
    try:
        ffmpeg = find_ffmpeg_tool("ffmpeg")
    except MediaProbeError as exc:
        raise RenderError(str(exc)) from exc
    output = Path(output_path)
    output.parent.mkdir(parents=True, exist_ok=True)
    temporary_output = output.with_name(f"{output.stem}.partial{output.suffix}")
    temporary_output.unlink(missing_ok=True)
    command = build_ffmpeg_render_command(
        ffmpeg, source_path, temporary_output, ranges, has_audio=has_audio,
        crf=crf, preset=preset, subtitle_path=subtitle_path,
    )
    try:
        try:
            completed = subprocess.run(
                command, capture_output=True, text=True, encoding="utf-8",
                errors="replace", timeout=timeout_seconds, check=False,
            )
        except subprocess.TimeoutExpired as exc:
            raise RenderError("Экспорт видео превысил допустимое время.") from exc
        except OSError as exc:
            raise RenderError(f"Не удалось запустить FFmpeg: {exc}") from exc
        if (
            completed.returncode != 0
            or not temporary_output.is_file()
            or temporary_output.stat().st_size == 0
        ):
            detail = (completed.stderr or "FFmpeg не создал MP4.").strip()
            raise RenderError(f"Ошибка экспорта видео: {detail[-2000:]}")
        os.replace(temporary_output, output)
        return output
    finally:
        temporary_output.unlink(missing_ok=True)
