import re

BANNED_DEFAULT = {
    "sports", "football", "basketball", "casino", "gambling", "porn", "pornography",
    "celebrity", "trailer", "gaming", "gameplay", "election", "campaign rally",
}


ADULT_METADATA = re.compile(
    r"\b(?:nudity|nud[ei]s?|naked|buttocks|bare[ -]bottom|lingerie|erotic\w*|"
    r"sexually explicit|nsfw|porn\w*|nudez|nádegas|bunda|erótic[oa]s?|pelad[oa]s?)\b",
    re.IGNORECASE,
)


NON_SCENE_VISUALS = {"waveform", "spectrogram", "book cover", "title page"}


GENERIC_WORDS = {
    "and", "the", "with", "from", "into", "over", "through", "for",
    "ancient", "historical", "biblical", "painting", "illustration", "photograph",
    "photo", "artwork", "image", "video", "cinematic", "closeup", "landscape",
}


def tokens(value: str) -> set[str]:
    words = re.findall(r"[^\W_]+", value.casefold())
    return {word.removesuffix("s") if len(word) > 4 and not word.endswith("ss") else word
            for word in words if len(word) > 2 and not word.isdigit()
            and word not in GENERIC_WORDS}


def relevance_score(query: str, title: str, description: str, source: str, subject: str = "") -> float:
    query_text = query.casefold()
    title_text = title.casefold().replace("_", " ").replace("-", " ")
    if any(term in title_text and term not in query_text for term in NON_SCENE_VISUALS):
        return 0.0

    q = tokens(query)
    combined = " ".join([title, description, subject]).lower()
    if ADULT_METADATA.search(combined.replace("_", " ")):
        return 0.0
    matches = q & tokens(combined)
    if not matches:
        return 0.0
    overlap = len(matches) / len(q)
    source_bonus = {"wikimedia": 0.12, "internet_archive": 0.08, "pexels": 0.05}.get(source, 0)
    penalty = 0.65 if any(term in combined and term not in query.lower() for term in BANNED_DEFAULT) else 0.0
    return max(0.0, min(1.0, overlap + source_bonus - penalty))
