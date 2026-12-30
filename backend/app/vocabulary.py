"""Makes transcripts spell the user's names, acronyms and product terms (ADR 0018)."""

import re
from functools import lru_cache
from typing import Any

# Capitalizing every one of these because a term looks like it would spoil more
# lines than it fixes, such as "it" for the department "IT".
_ORDINARY = {
    "a", "all", "am", "an", "and", "are", "art", "as", "at", "be", "bill", "can",
    "do", "go", "he", "her", "his", "if", "in", "is", "it", "mark", "may", "me",
    "my", "no", "of", "on", "or", "our", "she", "so", "the", "to", "up", "us", "we",
    "who", "will",
}

# How strongly Parakeet is nudged towards a term, in log-probability.
BOOST_WEIGHT = 4.0
# Narrower than the default of 5, which takes almost twice as long.
BEAM_SIZE = 3
# Searching longer than the default of 1 keeps more of the full stops.
PATIENCE = 3.5


def respell(text: str, terms: list[str]) -> str:
    """Gives each term the user's capitals and spacing wherever it was heard."""
    for term in sorted(terms, key=len, reverse=True):
        if term.lower() in _ORDINARY:
            continue
        pattern = rf"(?<!\w){re.escape(term)}(?!\w)"
        text = re.sub(pattern, lambda _, term=term: term, text, flags=re.IGNORECASE)
    return text


@lru_cache(maxsize=4)
def booster(terms: tuple[str, ...], vocabulary: tuple[str, ...]) -> Any:
    """Parakeet's beam search favours the terms. Kept between calls, since
    live transcription decodes many short clips."""
    # Only installed on Apple Silicon (see pyproject.toml).
    from parakeet_mlx import boost

    words = boost.words({term.lower(): BOOST_WEIGHT for term in terms})
    return boost.lift(boost.prebind(str.lower, words), list(vocabulary))
