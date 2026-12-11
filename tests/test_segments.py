import pytest

from ai_reels_factory.segments import SegmentCandidate, SegmentCollection


def test_candidate_keeps_suggested_bounds_when_user_adjusts_them() -> None:
    candidate = SegmentCandidate(
        source_duration_seconds=600,
        suggested_start_seconds=30,
        suggested_end_seconds=75,
    )

    candidate.adjust_boundaries(28.5, 81)

    assert candidate.suggested_start_seconds == 30
    assert candidate.suggested_end_seconds == 75
    assert candidate.start_seconds == 28.5
    assert candidate.end_seconds == 81
    assert candidate.duration_seconds == 52.5
    assert candidate.boundaries_changed is True


def test_candidate_can_reset_to_original_suggestion() -> None:
    candidate = SegmentCandidate(
        source_duration_seconds=600,
        suggested_start_seconds=30,
        suggested_end_seconds=75,
    )
    candidate.adjust_boundaries(32, 70)

    candidate.reset_to_suggestion()

    assert candidate.start_seconds == 30
    assert candidate.end_seconds == 75
    assert candidate.boundaries_changed is False


@pytest.mark.parametrize(
    ("start", "end"),
    [(-1, 5), (5, 5), (8, 5), (5, 601)],
)
def test_candidate_rejects_invalid_boundaries(start: float, end: float) -> None:
    with pytest.raises(ValueError):
        SegmentCandidate(
            source_duration_seconds=600,
            suggested_start_seconds=start,
            suggested_end_seconds=end,
        )


def test_adjustment_rejects_invalid_boundaries_without_changing_previous_values() -> None:
    candidate = SegmentCandidate(
        source_duration_seconds=600,
        suggested_start_seconds=30,
        suggested_end_seconds=75,
    )

    with pytest.raises(ValueError):
        candidate.adjust_boundaries(80, 70)

    assert candidate.start_seconds == 30
    assert candidate.end_seconds == 75


def test_collection_adds_candidates_and_tracks_export_selection() -> None:
    collection = SegmentCollection(source_duration_seconds=600)
    first = collection.add(10, 30, title="Первый", origin="manual")
    second = collection.add(50, 90, title="Второй", origin="semantic", score=0.8)

    collection.set_selected(second.id, False)

    assert collection.get(first.id).title == "Первый"
    assert collection.selected() == [first]
    assert second.score == 0.8


def test_collection_rejects_duplicate_ids() -> None:
    one = SegmentCandidate(
        id="same",
        source_duration_seconds=600,
        suggested_start_seconds=10,
        suggested_end_seconds=30,
    )
    two = SegmentCandidate(
        id="same",
        source_duration_seconds=600,
        suggested_start_seconds=40,
        suggested_end_seconds=60,
    )

    with pytest.raises(ValueError, match="уникальными"):
        SegmentCollection(source_duration_seconds=600, segments=[one, two])


def test_candidate_collection_round_trip() -> None:
    collection = SegmentCollection(source_duration_seconds=600)
    candidate = collection.add(10.25, 30.75, title="Проверка", origin="whisper")
    candidate.adjust_boundaries(9.5, 32)
    candidate.selected = False

    restored = SegmentCollection.from_dict(collection.to_dict())

    assert restored.source_duration_seconds == 600
    assert restored.segments[0].id == candidate.id
    assert restored.segments[0].start_seconds == 9.5
    assert restored.segments[0].end_seconds == 32
    assert restored.segments[0].suggested_start_seconds == 10.25
    assert restored.segments[0].selected is False
    assert restored.segments[0].origin == "whisper"


def test_candidate_score_must_be_between_zero_and_one() -> None:
    with pytest.raises(ValueError, match="диапазоне"):
        SegmentCandidate(
            source_duration_seconds=600,
            suggested_start_seconds=10,
            suggested_end_seconds=30,
            score=1.1,
        )


def test_candidate_rejects_non_finite_timestamps_and_scores() -> None:
    with pytest.raises(ValueError, match="конечными"):
        SegmentCandidate(
            source_duration_seconds=600,
            suggested_start_seconds=float("nan"),
            suggested_end_seconds=30,
        )
    with pytest.raises(ValueError, match="диапазоне"):
        SegmentCandidate(
            source_duration_seconds=600,
            suggested_start_seconds=10,
            suggested_end_seconds=30,
            score=float("nan"),
        )



def test_candidate_semantic_metadata_survives_round_trip() -> None:
    candidate = SegmentCandidate(
        source_duration_seconds=600,
        suggested_start_seconds=30,
        suggested_end_seconds=75,
        title="Полезный совет",
        origin="semantic",
        explanation="Здесь есть законченная и содержательная рекомендация.",
        recommended=True,
        duration_warning=True,
    )

    restored = SegmentCandidate.from_dict(candidate.to_dict())

    assert restored.title == "Полезный совет"
    assert restored.origin == "semantic"
    assert restored.explanation == candidate.explanation
    assert restored.recommended is True
    assert restored.duration_warning is True
