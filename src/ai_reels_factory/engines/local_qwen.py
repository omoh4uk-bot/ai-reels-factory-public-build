"""Local-only Qwen inference through the bundled llama.cpp HTTP server."""

from __future__ import annotations

import json
import socket
import subprocess
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any


class QwenRuntimeError(RuntimeError):
    """The local Qwen runtime could not start or return a completion."""


def build_server_command(
    executable: str | Path,
    model_path: str | Path,
    *,
    host: str,
    port: int,
    threads: int,
    context_size: int,
) -> list[str]:
    """Build a CPU-only loopback command; no remote listener or GPU is enabled."""
    return [
        str(executable),
        "--model",
        str(model_path),
        "--host",
        host,
        "--port",
        str(port),
        "--threads",
        str(threads),
        "--threads-batch",
        str(threads),
        "--ctx-size",
        str(context_size),
        "--batch-size",
        "512",
        "--ubatch-size",
        "128",
        "--parallel",
        "1",
        "--n-gpu-layers",
        "0",
        "--no-webui",
        "--log-disable",
    ]


def _free_loopback_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
        listener.bind(("127.0.0.1", 0))
        return int(listener.getsockname()[1])


def _chat_content(payload: dict[str, Any]) -> str:
    try:
        content = payload["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError) as exc:
        raise QwenRuntimeError("Локальная модель вернула ответ неизвестного формата.") from exc
    if not isinstance(content, str) or not content.strip():
        raise QwenRuntimeError("Локальная модель вернула пустой ответ.")
    return content.strip()


class LocalQwenRunner:
    """Start one local llama-server process and reuse it for sequential prompts."""

    def __init__(
        self,
        executable: str | Path,
        model_path: str | Path,
        *,
        threads: int = 4,
        context_size: int = 8192,
        startup_timeout_seconds: float = 300.0,
        request_timeout_seconds: float = 1800.0,
    ) -> None:
        self.executable = Path(executable)
        self.model_path = Path(model_path)
        self.threads = max(1, int(threads))
        self.context_size = max(1024, int(context_size))
        self.startup_timeout_seconds = startup_timeout_seconds
        self.request_timeout_seconds = request_timeout_seconds
        self._process: subprocess.Popen | None = None
        self._base_url: str | None = None

    def start(self) -> "LocalQwenRunner":
        if self._process is not None and self._process.poll() is None:
            return self
        if not self.executable.is_file():
            raise QwenRuntimeError(f"Не найден локальный llama-server: {self.executable}")
        if not self.model_path.is_file() or self.model_path.suffix.lower() != ".gguf":
            raise QwenRuntimeError(f"Не найдена GGUF-модель Qwen: {self.model_path}")

        port = _free_loopback_port()
        host = "127.0.0.1"
        command = build_server_command(
            self.executable,
            self.model_path,
            host=host,
            port=port,
            threads=self.threads,
            context_size=self.context_size,
        )
        try:
            self._process = subprocess.Popen(
                command,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        except OSError as exc:
            raise QwenRuntimeError(f"Не удалось запустить локальный llama-server: {exc}") from exc

        self._base_url = f"http://{host}:{port}"
        deadline = time.monotonic() + self.startup_timeout_seconds
        while time.monotonic() < deadline:
            if self._process.poll() is not None:
                self.close()
                raise QwenRuntimeError(
                    "Локальный llama-server завершился во время загрузки модели. "
                    "Проверьте совместимость модели и комплекта runtime."
                )
            try:
                request = urllib.request.Request(f"{self._base_url}/health", method="GET")
                with urllib.request.urlopen(request, timeout=1.5) as response:
                    if response.status == 200:
                        return self
            except (OSError, urllib.error.URLError):
                time.sleep(0.25)
        self.close()
        raise QwenRuntimeError(
            "Локальная модель не успела загрузиться. На этом компьютере загрузка может занять больше времени."
        )

    def __call__(self, prompt: str) -> str:
        if self._process is None or self._process.poll() is not None or not self._base_url:
            raise QwenRuntimeError("Локальная модель Qwen не запущена.")
        payload = {
            "model": "local-qwen",
            "messages": [{"role": "user", "content": prompt}],
            "temperature": 0.1,
            "top_p": 0.9,
            "max_tokens": 3072,
            "response_format": {"type": "json_object"},
        }
        request = urllib.request.Request(
            f"{self._base_url}/v1/chat/completions",
            data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(
                request, timeout=self.request_timeout_seconds
            ) as response:
                result = json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")[:1200]
            raise QwenRuntimeError(f"Локальный Qwen вернул ошибку HTTP: {detail}") from exc
        except (OSError, urllib.error.URLError, json.JSONDecodeError) as exc:
            raise QwenRuntimeError(f"Не удалось получить ответ от локального Qwen: {exc}") from exc
        if not isinstance(result, dict):
            raise QwenRuntimeError("Локальный Qwen вернул ответ неизвестного формата.")
        return _chat_content(result)

    def close(self) -> None:
        process, self._process = self._process, None
        self._base_url = None
        if process is None or process.poll() is not None:
            return
        process.terminate()
        try:
            process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=5)

    def __enter__(self) -> "LocalQwenRunner":
        return self.start()

    def __exit__(self, _exc_type, _exc, _traceback) -> None:
        self.close()
