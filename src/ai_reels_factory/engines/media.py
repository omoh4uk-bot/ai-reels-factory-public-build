"""Read-only inspection of source video files through the local FFprobe binary."""
from __future__ import annotations

import json
import math
import shutil
import subprocess
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any


class MediaProbeError(RuntimeError):
    """Raised when a media file cannot be inspected."""


@dataclass(frozen=True)
class MediaInfo:
    path: str
    duration_seconds: float
    width: int | None
    height: int | None
    frame_rate: float | None
    video_codec: str | None
    audio_codec: str | None
    has_audio: bool
    file_size_bytes: int

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _parse_rate(value: str | None) -> float | None:
    if not value or value in {"0/0", "N/A"}:
        return None
    try:
        numerator, denominator = value.split("/", 1)
        divisor = float(denominator)
        if divisor == 0:
            return None
        rate = float(numerator) / divisor
        return rate if math.isfinite(rate) and rate > 0 else None
    except (ValueError, ZeroDivisionError, OverflowError):
        return None


def find_ffmpeg_tool(
    tool: str,
    explicit_path: str | Path | None = None,
) -> str:
    """Locate a bundled FFmpeg utility, then fall back to the system PATH."""
    if tool not in {"ffmpeg", "ffprobe"}:
        raise ValueError("Поддерживаются только ffmpeg и ffprobe.")
    executable_name = f"{tool}.exe" if sys.platform == "win32" else tool

    if explicit_path is not None:
        candidate = Path(explicit_path)
        if candidate.is_file():
            return str(candidate)
        raise MediaProbeError(f"{tool} не найден: {candidate}")

    executable_dir = Path(sys.executable).resolve().parent
    candidates = [
        executable_dir / "ffmpeg" / "bin" / executable_name,
        executable_dir / "bin" / executable_name,
    ]
    package_root = Path(__file__).resolve().parents[3]
    candidates.append(package_root / "ffmpeg" / "bin" / executable_name)

    for candidate in candidates:
        if candidate.is_file():
            return str(candidate)

    discovered = shutil.which(executable_name) or shutil.which(tool)
    if discovered:
        return discovered
    raise MediaProbeError(
        f"Не найден {tool}. Он должен поставляться вместе с приложением."
    )


def _find_ffprobe(executable: str | Path | None) -> str:
    return find_ffmpeg_tool("ffprobe", executable)


def inspect_video(
    video_path: str | Path,
    ffprobe_path: str | Path | None = None,
    timeout_seconds: int = 30,
) -> MediaInfo:
    """Inspect a video without modifying it."""
    source = Path(video_path).expanduser()
    if not source.is_file():
        raise MediaProbeError(f"Видеофайл не найден: {source}")
    if source.stat().st_size == 0:
        raise MediaProbeError("Выбранный видеофайл пуст.")

    executable = _find_ffprobe(ffprobe_path)
    command = [
        executable,
        "-v", "error",
        "-show_entries",
        "format=duration:stream=codec_type,codec_name,width,height,avg_frame_rate,r_frame_rate:stream_tags=rotate:stream_side_data_list",
        "-of", "json",
        str(source),
    ]
    try:
        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout_seconds,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise MediaProbeError("Проверка видео превысила допустимое время.") from exc
    except OSError as exc:
        raise MediaProbeError(f"Не удалось запустить FFprobe: {exc}") from exc

    if result.returncode != 0:
        details = result.stderr.strip() or "Неизвестная ошибка FFprobe."
        raise MediaProbeError(f"Не удалось прочитать видео: {details}")
    try:
        payload = json.loads(result.stdout)
    except json.JSONDecodeError as exc:
        raise MediaProbeError("FFprobe вернул некорректные данные.") from exc

    streams = payload.get("streams") or []
    video_stream = next(
        (stream for stream in streams if stream.get("codec_type") == "video"),
        None,
    )
    audio_stream = next(
        (stream for stream in streams if stream.get("codec_type") == "audio"),
        None,
    )
    if video_stream is None:
        raise MediaProbeError("В файле не обнаружена видеодорожка.")

    try:
        duration = float((payload.get("format") or {}).get("duration") or 0)
    except (TypeError, ValueError):
        duration = 0.0
    if not math.isfinite(duration) or duration <= 0:
        raise MediaProbeError("Не удалось определить конечную положительную длительность видео.")

    width = video_stream.get("width")
    height = video_stream.get("height")
    # iPhone portrait MOV/HEVC files may store landscape-coded dimensions and
    # express portrait orientation only through a display matrix / rotate tag.
    # FFmpeg auto-rotates during decode, so report display dimensions here too.
    rotation = None
    for side_data in video_stream.get("side_data_list") or []:
        if not isinstance(side_data, dict) or side_data.get("rotation") is None:
            continue
        try:
            candidate_rotation = float(side_data["rotation"])
        except (TypeError, ValueError, OverflowError):
            continue
        if not math.isfinite(candidate_rotation):
            continue
        rotation = candidate_rotation
        break
    if rotation is None:
        tags = video_stream.get("tags")
        try:
            rotation = float(tags.get("rotate")) if isinstance(tags, dict) else 0.0
        except (TypeError, ValueError, OverflowError):
            rotation = 0.0
    if not math.isfinite(rotation):
        rotation = 0.0
    # Only quarter-turn rotations swap display dimensions. Ignore malformed or
    # unusual angles instead of incorrectly accepting/rejecting the source ratio.
    normalized_rotation = round(rotation) % 360
    if (
        width is not None
        and height is not None
        and normalized_rotation in {90, 270}
    ):
        width, height = height, width

    frame_rate = _parse_rate(
        video_stream.get("avg_frame_rate") or video_stream.get("r_frame_rate")
    )
    return MediaInfo(
        path=str(source.resolve()),
        duration_seconds=duration,
        width=width,
        height=height,
        frame_rate=frame_rate,
        video_codec=video_stream.get("codec_name"),
        audio_codec=audio_stream.get("codec_name") if audio_stream else None,
        has_audio=audio_stream is not None,
        file_size_bytes=source.stat().st_size,
    )


def validate_source_video(info: MediaInfo) -> None:
    """Enforce the approved source-video orientation and codec requirements."""
    if info.width is None or info.height is None or info.width <= 0 or info.height <= 0:
        raise MediaProbeError("Не удалось определить разрешение исходного видео.")
    if info.width * 16 != info.height * 9:
        raise MediaProbeError(
            "Поддерживаются только вертикальные видео с соотношением сторон 9:16."
        )
    if info.video_codec not in {"h264", "hevc"}:
        raise MediaProbeError(
            "Поддерживаются исходные видео в форматах H.264 и HEVC (H.265)."
        )


def extract_video_frame(
    video_path: str | Path,
    timestamp_seconds: float,
    output_path: str | Path,
    ffmpeg_path: str | Path | None = None,
    timeout_seconds: int = 30,
) -> Path:
    """Extract one preview frame without changing the source video."""
    source = Path(video_path).expanduser()
    if not source.is_file():
        raise MediaProbeError(f"Видеофайл не найден: {source}")
    if not math.isfinite(timestamp_seconds) or timestamp_seconds < 0:
        raise ValueError("Время кадра должно быть конечным неотрицательным числом.")

    destination = Path(output_path).expanduser()
    destination.parent.mkdir(parents=True, exist_ok=True)
    executable = find_ffmpeg_tool("ffmpeg", ffmpeg_path)
    command = [
        executable,
        "-hide_banner",
        "-loglevel", "error",
        "-ss", f"{timestamp_seconds:.3f}",
        "-i", str(source),
        "-frames:v", "1",
        "-y",
        str(destination),
    ]
    try:
        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout_seconds,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise MediaProbeError("Извлечение кадра превысило допустимое время.") from exc
    except OSError as exc:
        raise MediaProbeError(f"Не удалось запустить FFmpeg: {exc}") from exc

    if result.returncode != 0 or not destination.is_file() or destination.stat().st_size == 0:
        details = result.stderr.strip() or "FFmpeg не создал изображение кадра."
        raise MediaProbeError(f"Не удалось извлечь кадр: {details}")
    return destination
