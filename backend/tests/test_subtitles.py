from app.schemas import SubtitleSettings
from app.services.subtitles import build_srt_from_words


def test_subtitles_use_spoken_word_timestamps(tmp_path):
    words = [
        {"word": "Faith", "start": 1.0, "end": 1.5},
        {"word": "begins.", "start": 1.5, "end": 2.0},
        {"word": "Continue", "start": 4.0, "end": 4.5},
        {"word": "on.", "start": 4.5, "end": 5.0},
    ]
    output = tmp_path / "subs.srt"
    build_srt_from_words(words, SubtitleSettings(mode="sentence"), output)
    text = output.read_text()
    assert "00:00:01,250 --> 00:00:02,250\nFaith begins." in text
    assert "00:00:04,250 --> 00:00:05,250\nContinue on." in text
