# SPDX-License-Identifier: CC0-1.0
"""spaCy lemmatization with the en_core_web_sm model.

Input: document text and the character spans of its word tokens.
Output: one lowercase lemma per span. Depends on tokenization (apostrophe
normalization) and spaCy.
"""

from __future__ import annotations

from bisect import bisect_right
from typing import Any

from .tokenization import normalize_apostrophes

DEFAULT_SPACY_MODEL = "en_core_web_sm"
_NLP: Any = None


def get_nlp() -> Any:
    """Return the cached spaCy pipeline for lemmatization."""
    global _NLP
    if _NLP is None:
        import spacy

        _NLP = spacy.load(DEFAULT_SPACY_MODEL, disable=["parser", "ner"])
    return _NLP



def lemmatize_tokens(text: str, spans: list[tuple[int, int]]) -> list[str]:
    """Lemmatize regex word tokens with spaCy from the surrounding text.

    Each regex token receives the lemma of the spaCy token that covers its
    start. If no spaCy token covers it, the lowercase token is returned.
    """
    normalized = normalize_apostrophes(text)
    doc = get_nlp()(normalized)
    spacy_spans = [(token.idx, token.idx + len(token.text), token.lemma_) for token in doc]
    spacy_spans.sort(key=lambda item: item[0])
    starts = [item[0] for item in spacy_spans]
    lemmas: list[str] = []
    for start, end in spans:
        position = bisect_right(starts, start) - 1
        lemma = ""
        if position >= 0 and spacy_spans[position][1] > start:
            lemma = spacy_spans[position][2]
        if not lemma or lemma == "-PRON-":
            lemma = normalized[start:end]
        lemmas.append(normalize_apostrophes(lemma).lower())
    return lemmas

