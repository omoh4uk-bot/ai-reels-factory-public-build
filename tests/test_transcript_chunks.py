from ai_clip_factory.semantic import align_candidate_to_segments, transcript_chunks
from ai_clip_factory.speech import TranscriptSegment


def test_chunks_keep_global_timestamps_and_overlap():
    segments = [
        TranscriptSegment(i * 10, i * 10 + 5, "слова " * 10)
        for i in range(5)
    ]
    chunks = list(transcript_chunks(segments, max_chars=300, overlap_seconds=8))
    assert len(chunks) >= 2
    assert all(chunk[0].start >= 0 for chunk in chunks)
    assert any(
        set((s.start, s.end) for s in chunks[i]) &
        set((s.start, s.end) for s in chunks[i + 1])
        for i in range(len(chunks) - 1)
    )



def test_candidate_boundaries_snap_to_complete_segments():
    chunk = [
        TranscriptSegment(10.0, 12.0, "первая фраза"),
        TranscriptSegment(12.1, 15.0, "вторая фраза"),
        TranscriptSegment(15.1, 18.0, "третья фраза"),
    ]
    assert align_candidate_to_segments(11.0, 16.0, chunk) == (9.0, 19.0)


def test_candidate_outside_chunk_is_rejected():
    chunk = [TranscriptSegment(10.0, 12.0, "фраза")]
    assert align_candidate_to_segments(30.0, 32.0, chunk) is None
    assert align_candidate_to_segments(9.0, 15.0, chunk) is None



def test_candidate_uses_word_timestamps_when_available():
    chunk = [
        TranscriptSegment(
            10.0, 14.0, "привет мир",
            words=[
                {"start": 10.2, "end": 11.0, "text": "привет"},
                {"start": 11.1, "end": 12.0, "text": "мир"},
            ],
        )
    ]
    assert align_candidate_to_segments(10.8, 11.5, chunk) == (9.2, 13.0)
