"""Measure reviewed fiction without counting section headings or editorial comments."""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Callable, Iterator


def body_lines(body: str) -> Iterator[str]:
    prose = re.sub(r"<!--.*?-->", "", body, flags=re.S)
    return (line for line in prose.splitlines() if not re.match(r"^ {0,3}#{1,6}(?:\s|$)", line))


def body_han_count(body: str) -> int:
    return sum(char == "〇" or unicodedata.name(char, "").startswith(("CJK UNIFIED IDEOGRAPH-", "CJK COMPATIBILITY IDEOGRAPH-"))
               for line in body_lines(body) for char in line)


# Count contractions and hyphenated compounds as one. An em dash separates words.
WORD = re.compile(r"[^\W_]+(?:[’'‐‑-][^\W_]+)*")


def body_word_count(body: str) -> int:
    count = 0
    for line in body_lines(unicodedata.normalize("NFC", body)):
        line = re.sub(r"(?<=\d)[.,](?=\d)", "", line)
        # Avoid counting Chinese notes as English words while retaining accented names.
        line = "".join(c if c.isascii() or not c.isalpha() or unicodedata.name(c, "").startswith("LATIN ")
                       else " " for c in line)
        count += sum(1 for _ in WORD.finditer(line))
    return count


def length_metric(novel: dict) -> tuple[str, Callable[[str], int], str]:
    if novel.get("language", "zh") == "en":
        return "body_words", body_word_count, "words"
    return "body_han", body_han_count, "Han characters"
