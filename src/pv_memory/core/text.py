# SPDX-FileCopyrightText: 2026 Happy Cynic Software LLC
# SPDX-License-Identifier: Apache-2.0

"""Words for matching queries to memory: lowercase tokens, a light suffix stemmer and a stopword list.

Lexical relevance is the recall signal that works with no embedding model; vector similarity joins it when an
embedder is configured (ADR-004).
"""
from __future__ import annotations

import re

_WORD = re.compile(r"[a-z0-9]+")
_POSSESSIVE = re.compile(r"['\u2019]s\b|['\u2019]")
_STOPWORDS = """
a about am an and any are as at be been being but by can could did do does doing for from had has have
having he her here hers him his how i if in into is it its just me my of on or our ours she should so some
than that the their them then there these they this those to up us was we were what whats when where which
who whom why will with would you your yours s t ve ll re d m
"""
STOPWORDS = frozenset(_STOPWORDS.split())


def stem(word: str) -> str:
    """A light suffix stemmer, enough for works/worked/working to meet."""
    if word.endswith("ss") or len(word) < 4:
        return word
    if word.endswith("ies") and len(word) > 4:
        return word[:-3] + "y"
    if word.endswith(("ches", "shes", "sses", "xes", "zes")):
        return word[:-2]
    for suffix in ("ing", "ed", "s"):
        if word.endswith(suffix) and len(word) - len(suffix) >= 3:
            return word[: -len(suffix)]
    return word


def _tokens(text: str) -> list[str]:
    """Lowercase tokens, with possessives dropped ("Carlos's" is "carlos") and other apostrophes removed."""
    return _WORD.findall(_POSSESSIVE.sub("", text.lower()))


def words(text: str) -> list[str]:
    """Stemmed content words, in order, without stopwords."""
    return [stem(w) for w in _tokens(text) if w not in STOPWORDS]


def fts_query(text: str) -> str | None:
    """An FTS5 query that matches any content word of `text`, or None when it has none."""
    terms = sorted({w for w in _tokens(text) if w not in STOPWORDS})
    return " OR ".join(f'"{t}"' for t in terms) or None
