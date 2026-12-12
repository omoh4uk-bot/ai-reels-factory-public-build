from ai_clip_factory.semantic import transcript_chunks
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
