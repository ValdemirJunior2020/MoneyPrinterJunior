from dataclasses import dataclass


@dataclass(frozen=True)
class DurationTarget:
    minutes: int
    target_seconds: int
    target_words: int
    min_words: int
    max_words: int
    suggested_scenes: int
    words_per_minute: int


DEFAULT_WORDS_PER_MINUTE = 145
STYLE_WORDS_PER_MINUTE = {
    "Calm": 135,
    "Documentary": 150,
    "Warm": 140,
    "Inspirational": 145,
    "Emotional": 135,
    "Dramatic": 132,
    "Sermon": 125,
}


def duration_target(minutes: int, narration_style: str | None = None) -> DurationTarget:
    if minutes not in range(1, 11):
        raise ValueError("Duration must be one of 1 through 10 minutes")
    wpm = STYLE_WORDS_PER_MINUTE.get(narration_style or "", DEFAULT_WORDS_PER_MINUTE)
    words = minutes * wpm
    tolerance = max(20, int(words * 0.09))
    scenes = max(4, round(minutes * 4.5))
    return DurationTarget(
        minutes=minutes,
        target_seconds=minutes * 60,
        target_words=words,
        min_words=words - tolerance,
        max_words=words + tolerance,
        suggested_scenes=scenes,
        words_per_minute=wpm,
    )


def rebalance_scene_seconds(scene_word_counts: list[int], actual_audio_seconds: float) -> list[float]:
    if not scene_word_counts:
        return []
    total_words = sum(max(1, n) for n in scene_word_counts)
    raw = [actual_audio_seconds * max(1, n) / total_words for n in scene_word_counts]
    # Preserve exact total despite rounding for JSON/FFmpeg use.
    rounded = [round(v, 3) for v in raw]
    drift = round(actual_audio_seconds - sum(rounded), 3)
    rounded[-1] = round(max(0.05, rounded[-1] + drift), 3)
    return rounded


def align_scene_seconds(
    scene_texts: list[str], transcript_words: list[dict], audio_seconds: float,
) -> list[float]:
    """Use confidently aligned words at scene boundaries; estimate missed boundaries."""
    from difflib import SequenceMatcher
    import re
    import unicodedata

    def words(text: str) -> list[str]:
        plain = "".join(
            char for char in unicodedata.normalize("NFKD", text.casefold())
            if not unicodedata.combining(char)
        )
        return re.findall(r"[^\W_]+", plain)

    script_tokens: list[str] = []
    boundaries: list[int] = []
    for scene in scene_texts:
        boundaries.append(len(script_tokens))
        script_tokens.extend(words(scene))

    heard_tokens: list[str] = []
    heard_starts: list[float] = []
    for entry in transcript_words:
        recognized = words(entry["word"])
        heard_tokens.extend(recognized)
        heard_starts.extend([entry["start"]] * len(recognized))

    matches = SequenceMatcher(None, script_tokens, heard_tokens, autojunk=False).get_matching_blocks()
    times_by_token = {
        match.a + offset: heard_starts[match.b + offset]
        for match in matches
        if match.size >= 3
        for offset in range(match.size)
    }

    anchors = [(0, 0.0)]
    for index, boundary in enumerate(boundaries[1:], start=1):
        start = times_by_token.get(boundary)
        previous_index, previous_start = anchors[-1]
        if (
            start is not None
            and start >= previous_start + 0.8 * (index - previous_index)
            and start <= audio_seconds - 0.8 * (len(scene_texts) - index)
        ):
            anchors.append((index, start))
    anchors.append((len(scene_texts), audio_seconds))

    durations: list[float] = []
    for (first, start), (last, end) in zip(anchors, anchors[1:]):
        durations.extend(rebalance_scene_seconds(
            [len(text.split()) for text in scene_texts[first:last]], round(end - start, 3)
        ))
    return durations
