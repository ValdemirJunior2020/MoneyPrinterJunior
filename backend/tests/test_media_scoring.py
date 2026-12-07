from app.services.media.scoring import relevance_score


def test_relevant_historical_result_beats_unrelated_result():
    good = relevance_score('ancient Mesopotamia map Ur Canaan', 'Map of ancient Mesopotamia and Canaan', 'Historical map of Ur', 'wikimedia')
    bad = relevance_score('ancient Mesopotamia map Ur Canaan', 'Celebrity football trailer', 'sports gaming highlights', 'pexels')
    assert good > bad


def test_generic_stock_metadata_does_not_count_as_a_match():
    assert relevance_score(
        "sunrise over mountain landscape", "Landscape photograph", "Ancient castle", "wikimedia"
    ) == 0


def test_stock_scoring_matches_metadata_with_simple_plurals():
    assert relevance_score(
        "river springs forest", "Spring feeding a forest river", "", "pexels"
    ) == 1


def test_waveform_is_not_used_for_a_nature_scene():
    score = relevance_score("rain forest", "Rain Forest - waveform.png", "", "wikimedia")
    assert score == 0
