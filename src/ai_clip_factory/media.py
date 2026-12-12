"""Source-video probing and validation via FFprobe."""
from __future__ import annotations

import json
import subprocess
from dataclasses import dataclass
from pathlib import Path

from ai_clip_factory.runtime import bundled_executable

from ai_clip_factory.runtime import bundled_executable


class MediaError(RuntimeError):
    pass


@dataclass(frozen=True)
class VideoInfo:
    width: int
    height: int
    fps: float
    duration: float
    video_codec: str
    audio_codec: str | None
    audio_sample_rate: int | None = None
    audio_channels: int | None = None

    @property
    def is_vertical_9_16(self) -> bool:
        return self.width > 0 and self.height > 0 and abs((self.width / self.height) - (9 / 16)) <= 0.015


def probe_video(path: Path, ffprobe: str | None = None) -> VideoInfo:
    ffprobe = ffprobe or bundled_executable("ffprobe")
    command = [
        ffprobe, "-v", "error", "-show_streams", "-show_format",
        "-of", "json", str(Path(path)),
    ]
    try:
        result = subprocess.run(command, capture_output=True, text=True, check=True, timeout=60)
        payload = json.loads(result.stdout)
    except (OSError, subprocess.SubprocessError, json.JSONDecodeError) as exc:
        raise MediaError(f"Не удалось прочитать видео: {exc}") from exc

    streams = payload.get("streams", [])
    video = next((s for s in streams if s.get("codec_type") == "video"), None)
    audio = next((s for s in streams if s.get("codec_type") == "audio"), None)
    if not video:
        raise MediaError("В файле не обнаружена видеодорожка.")

    rate = video.get("avg_frame_rate") or video.get("r_frame_rate") or "0/1"
    try:
        numerator, denominator = rate.split("/")
        fps = float(numerator) / float(denominator)
    except (ValueError, ZeroDivisionError):
        fps = 0.0

    return VideoInfo(
        width=int(video.get("width", 0)),
        height=int(video.get("height", 0)),
        fps=fps,
        duration=float(payload.get("format", {}).get("duration", video.get("duration", 0))),
        video_codec=str(video.get("codec_name", "")),
        audio_codec=str(audio.get("codec_name")) if audio else None,
        audio_sample_rate=int(audio["sample_rate"]) if audio and audio.get("sample_rate") else None,
        audio_channels=int(audio["channels"]) if audio and audio.get("channels") else None,
    )


def validate_source(info: VideoInfo) -> None:
    if not info.is_vertical_9_16:
        raise MediaError(
            f"Неподходящий формат кадра: {info.width}×{info.height}. "
            "Поддерживаются вертикальные видео 9:16."
        )
    if info.video_codec not in {"h264", "hevc"}:
        raise MediaError(f"Кодек {info.video_codec or 'неизвестен'} не поддерживается. Нужен H.264 или HEVC.")
