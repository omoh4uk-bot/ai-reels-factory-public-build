from types import SimpleNamespace

import pytest

from ai_reels_factory.storage import (
    MINIMUM_FREE_SPACE_BYTES,
    free_space_bytes,
    has_low_disk_space,
)


def test_reports_low_space_below_ten_gib(tmp_path) -> None:
    usage = lambda _path: SimpleNamespace(free=MINIMUM_FREE_SPACE_BYTES - 1)
    assert has_low_disk_space(tmp_path, disk_usage=usage)


def test_ten_gib_exactly_is_not_below_threshold(tmp_path) -> None:
    usage = lambda _path: SimpleNamespace(free=MINIMUM_FREE_SPACE_BYTES)
    assert not has_low_disk_space(tmp_path, disk_usage=usage)


def test_free_space_bytes_returns_volume_free_bytes(tmp_path) -> None:
    usage = lambda _path: SimpleNamespace(free=123456)
    assert free_space_bytes(tmp_path, disk_usage=usage) == 123456


def test_rejects_negative_threshold(tmp_path) -> None:
    with pytest.raises(ValueError):
        has_low_disk_space(tmp_path, minimum_free_bytes=-1)
