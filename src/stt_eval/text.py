"""Albanian text as the scorer compares it: words, word edit distance, and the words that flip meaning."""
from __future__ import annotations

import re
import unicodedata

# "jo", "nuk", "s'", "mos": a negation heard that was not said (or missed) reverses the line.
NEGATION = re.compile(r"\b(jo|nuk|mos|asnjë)\b|\bs['\u2019]", re.IGNORECASE)
NUMBER_WORDS = [
    "një", "dy", "tre", "katër", "pesë", "gjashtë", "shtatë", "tetë", "nëntë", "dhjetë",
    "njëmbëdhjetë", "dymbëdhjetë", "njëzet", "tridhjetë", "dyzet", "pesëdhjetë", "gjashtëdhjetë",
    "njëqind", "dyqind", "treqind", "katërqind", "pesëqind", "gjashtëqind", "mijë",
]
NUMBER = re.compile(r"\d+|\b(" + "|".join(NUMBER_WORDS) + r")\w*", re.IGNORECASE)


def words(text: str) -> list[str]:
    """Lowercase words with ë/ç folded to e/c and punctuation dropped.

    Reference lines get typed on any keyboard: an "e" typed for "ë" is not a word the
    speech-to-text got wrong, so it must not count as an error.
    """
    text = unicodedata.normalize("NFD", text.lower()).replace("\u2019", "'")
    text = "".join(c for c in text if not unicodedata.combining(c))
    return re.findall(r"[\w']+", text)


def edit_distance(a: list[str], b: list[str]) -> int:
    """Word-level Levenshtein distance: substitutions + insertions + deletions."""
    row = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        prev, row[0] = row[0], i
        for j, y in enumerate(b, 1):
            prev, row[j] = row[j], min(row[j] + 1, row[j - 1] + 1, prev + (x != y))
    return row[-1]


def negated(text: str) -> bool:
    return bool(NEGATION.search(text))


def flipped(said: str, heard: str) -> bool:
    """A negation in one and not the other: the line means the opposite."""
    return negated(said) != negated(heard)


def yes_no(text: str) -> str:
    """'jo', 'po' or '' : the answer the line gives, if it is a yes/no answer."""
    w = words(text)
    return "jo" if "jo" in w else "po" if "po" in w else ""


def numbers(text: str) -> list[str]:
    return sorted(m.group(0).lower() for m in NUMBER.finditer(text))
