"""Small, predictable clean-up of raw transcripts. No AI model involved."""

from __future__ import annotations

import re

_FILLERS = re.compile(r"(?<![\w'])(?:u+m+|u+h+m*|e+r+m+|h+m+|mm+)(?![\w'])[,.]?\s*", re.IGNORECASE)
_SPACE_BEFORE_PUNCT = re.compile(r"\s+([,.;:!?])")
_MULTI_SPACE = re.compile(r"[ \t]{2,}")
_DOUBLE_COMMA = re.compile(r",\s*,+")
_LEADING_PUNCT = re.compile(r"^[\s,.;:]+")
# Parakeet writes clock times European-style ("at 2.30"). Only convert when it is clearly a
# time: after "at"/"by"/"until"/"from"/"around" or before am/pm, so prices and decimals stay.
_TIME_AFTER_WORD = re.compile(
    r"(?i)\b(at|by|until|till|from|around|before|after)\s+(\d{1,2})\.([0-5]\d)\b(?!\.\d)"
)
_TIME_BEFORE_AMPM = re.compile(r"(?i)(?<![\d.$])\b(\d{1,2})\.([0-5]\d)\s?([ap])\.?m\.?(?![a-z])")


def fix_times(text: str) -> str:
    text = _TIME_AFTER_WORD.sub(lambda m: f"{m.group(1)} {m.group(2)}:{m.group(3)}", text)
    return _TIME_BEFORE_AMPM.sub(lambda m: f"{m.group(1)}:{m.group(2)} {m.group(3).lower()}m", text)


def apply_dictionary(text: str, words: list[tuple[str, str]]) -> str:
    """Replace whole words/phrases the user listed as "heard -> write"."""
    for heard, write in sorted(words, key=lambda w: -len(w[0])):
        if not heard.strip():
            continue
        pattern = re.compile(r"(?<![\w])" + re.escape(heard.strip()) + r"(?![\w])", re.IGNORECASE)
        text = pattern.sub(lambda _m, w=write: w, text)
    return text


def clean_text(text: str, *, remove_fillers: bool = True, dictionary: list[tuple[str, str]] | None = None) -> str:
    text = " ".join(text.split())
    if not text:
        return ""
    if remove_fillers:
        text = _FILLERS.sub("", text)
    text = fix_times(text)
    if dictionary:
        text = apply_dictionary(text, dictionary)
    text = _DOUBLE_COMMA.sub(",", text)
    text = _SPACE_BEFORE_PUNCT.sub(r"\1", text)
    text = _MULTI_SPACE.sub(" ", text)
    text = _LEADING_PUNCT.sub("", text).strip()
    if not text:
        return ""

    words = text.split()
    if len(words) == 1:
        # A single dictated word is usually meant inline ("yes", "okay"), not as a sentence.
        word = text.rstrip(".,!?;:")
        if word[:1].isupper() and word[1:].islower() and not (dictionary and any(w == word for _, w in dictionary)):
            word = word.lower()
        return word

    if text[0].islower():
        text = text[0].upper() + text[1:]
    return text
