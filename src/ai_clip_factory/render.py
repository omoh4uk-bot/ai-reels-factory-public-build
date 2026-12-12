"""MP4 clip export with temporary files and cancellation safety."""
from __future__ import annotations

import subprocess
import threading
from pathlib import Path
from uuid import uuid4

from ai_clip_factory.media import probe_video
from ai_clip_factory.runtime import bundled_executable


QUALITY_CRF = {
    "Высокое": "20",
    "Максимальное": "17",
    "Баланс размера и качества": "24",
}


class RenderError(RuntimeError):
    pass


def export_clip(
    source: Path,
    destination: Path,
    start: float,
    end: float,
    quality: str = "Высокое",
    ffmpeg: str | None = None,
    cancel: threading.Event | None = None,
) -> Path:
    if quality not in QUALITY_CRF:
        raise ValueError("Неизвестный профиль качества.")
    if start < 0 or end <= start:
        raise ValueError("Некорректные границы фрагмента.")

    source = Path(source).resolve()
    destination = Path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    if source == destination.resolve():
        raise ValueError("Нельзя перезаписывать исходное видео.")
    if destination.exists():
        stem, suffix = destination.stem, destination.suffix
        index = 2
        while destination.with_name(f"{stem}_{index}{suffix}").exists():
            index += 1
        destination = destination.with_name(f"{stem}_{index}{suffix}")
    ffmpeg = ffmpeg or bundled_executable("ffmpeg")
    info = probe_video(source)
    temporary = destination.with_name(f".{destination.stem}.{uuid4().hex}.partial.mp4")
    command = [
        ffmpeg, "-hide_banner", "-y", "-ss", f"{start:.3f}", "-i", str(source),
        "-t", f"{end - start:.3f}", "-map", "0:v:0", "-map", "0:a?",
        "-c:v", "libx264", "-preset", "medium", "-crf", QUALITY_CRF[quality],
        "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k",
    ]
    if info.audio_sample_rate:
        command += ["-ar", str(info.audio_sample_rate)]
    if info.audio_channels:
        command += ["-ac", str(info.audio_channels)]
    if info.fps > 0:
        command += ["-r", f"{info.fps:.6f}"]
    command += ["-movflags", "+faststart", str(temporary)]

    process = None
    try:
        process = subprocess.Popen(command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        while process.poll() is None:
            if cancel is not None and cancel.is_set():
                process.terminate()
                try:
                    process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    process.kill()
                raise RenderError("Экспорт остановлен пользователем.")
            threading.Event().wait(0.2)
        if process.returncode != 0:
            raise RenderError(f"FFmpeg завершился с кодом ошибки {process.returncode}. Проверьте исходный файл и доступное место.")
        if not temporary.exists() or temporary.stat().st_size == 0:
            raise RenderError("FFmpeg не создал выходной файл.")
        try:
            output_info = probe_video(temporary)
        except Exception as exc:
            raise RenderError(f"FFmpeg создал некорректный MP4: {exc}") from exc
        expected_duration = end - start
        if output_info.video_codec != "h264" or output_info.duration <= 0:
            raise RenderError("Проверка выходного MP4 не пройдена: отсутствует корректная дорожка H.264.")
        if (output_info.width, output_info.height) != (info.width, info.height):
            raise RenderError("Разрешение выходного MP4 отличается от исходного видео.")
        if info.fps > 0 and abs(output_info.fps - info.fps) > max(0.1, info.fps * 0.01):
            raise RenderError("Частота кадров выходного MP4 отличается от исходного видео.")
        if info.audio_codec and not output_info.audio_codec:
            raise RenderError("В выходном MP4 отсутствует исходная аудиодорожка.")
        if info.audio_sample_rate and output_info.audio_sample_rate != info.audio_sample_rate:
            raise RenderError("Частота дискретизации звука не сохранена.")
        if info.audio_channels and output_info.audio_channels != info.audio_channels:
            raise RenderError("Количество аудиоканалов не сохранено.")
        if abs(output_info.duration - expected_duration) > max(2.0, expected_duration * 0.05):
            raise RenderError("Длительность выходного MP4 не совпадает с заданным фрагментом.")
        temporary.replace(destination)
        return Path(destination)
    except Exception:
        if temporary.exists():
            temporary.unlink()
        raise
    finally:
        if process and process.poll() is None:
            process.kill()
