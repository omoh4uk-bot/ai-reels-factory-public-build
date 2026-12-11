import pytest

from ai_reels_factory.engines.local_qwen import (
    QwenRuntimeError,
    _chat_content,
    build_server_command,
)


def test_llama_server_command_is_loopback_cpu_only() -> None:
    command = build_server_command(
        "llama-server.exe",
        "qwen.gguf",
        host="127.0.0.1",
        port=12345,
        threads=4,
        context_size=8192,
    )

    assert command[command.index("--host") + 1] == "127.0.0.1"
    assert command[command.index("--port") + 1] == "12345"
    assert command[command.index("--n-gpu-layers") + 1] == "0"
    assert "--no-webui" in command
    assert "--model" in command


def test_llama_server_chat_response_is_extracted() -> None:
    assert _chat_content(
        {"choices": [{"message": {"content": '{"candidates":[]}'}}]}
    ) == '{"candidates":[]}'


@pytest.mark.parametrize(
    "payload",
    [{}, {"choices": []}, {"choices": [{"message": {"content": ""}}]}],
)
def test_invalid_llama_server_chat_response_is_rejected(payload) -> None:
    with pytest.raises(QwenRuntimeError):
        _chat_content(payload)
