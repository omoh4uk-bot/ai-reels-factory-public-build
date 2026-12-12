from ai_clip_factory.domain import ClipCandidate


def test_candidate_duration():
    clip = ClipCandidate(start=12.5, end=42.5)
    assert clip.duration == 30
