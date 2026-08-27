"""
Regex / keyword fast-path filter.

This module is intentionally pure (no Redis, no network calls) so it's
directly unit-testable, matches the logic prototyped in the notebook, and
runs in microseconds.

It returns a FastPathResult with `confidence`:
  - "high": the rules are confident this is either clean, profane, spam,
    or harassment. The pipeline returns this result directly.
  - "low": the rules found nothing decisive. The pipeline escalates to
    Gemini.
"""

import json
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Optional

WORDLIST_PATH = Path(__file__).resolve().parent.parent / "data" / "profanity_wordlist.json"


@dataclass
class FastPathResult:
    is_flagged: bool
    category: str  # clean | profanity | spam | harassment | other
    cleaned_text: str
    explanation: str
    confidence: str  # high | low


@lru_cache
def _load_wordlist() -> dict:
    with open(WORDLIST_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


def _normalize(text: str) -> str:
    return text.strip().lower()


def _mask_word(text: str, word: str) -> str:
    """Case-insensitive whole-phrase mask, preserving length with asterisks."""
    pattern = re.compile(re.escape(word), re.IGNORECASE)
    return pattern.sub("*" * len(word), text)


def check_message(text: str) -> FastPathResult:
    data = _load_wordlist()
    normalized = _normalize(text)

    url_pattern = re.compile(data["url_pattern"], re.IGNORECASE)
    has_url = bool(url_pattern.search(text))

    spam_keyword_hit = next(
        (kw for kw in data["spam_keywords"] if kw in normalized), None
    )

    harassment_hit = next(
        (w for w in data["harassment"]["en"] + data["harassment"]["hinglish"] if w in normalized),
        None,
    )

    profanity_hit = next(
        (w for w in data["profanity"]["en"] + data["profanity"]["hinglish"] if w in normalized),
        None,
    )

    # --- High-confidence: harassment (most severe, checked first) ---
    if harassment_hit:
        cleaned = _mask_word(text, harassment_hit)
        return FastPathResult(
            is_flagged=True,
            category="harassment",
            cleaned_text=cleaned,
            explanation=f"Contains a harassment/threat phrase ('{harassment_hit}')",
            confidence="high",
        )

    # --- High-confidence: spam (URL + spammy keyword, or URL + profanity) ---
    if has_url and (spam_keyword_hit or profanity_hit):
        cleaned = text
        if profanity_hit:
            cleaned = _mask_word(cleaned, profanity_hit)
        return FastPathResult(
            is_flagged=True,
            category="spam",
            cleaned_text=cleaned,
            explanation="Contains a URL combined with spam-like content",
            confidence="high",
        )

    # A bare URL with no other signal is ambiguous, not auto-spam.
    if has_url and not spam_keyword_hit and not profanity_hit:
        return FastPathResult(
            is_flagged=False,
            category="other",
            cleaned_text=text,
            explanation="Contains a URL with no other spam signal",
            confidence="low",
        )

    # --- High-confidence: spam keyword alone ---
    if spam_keyword_hit:
        return FastPathResult(
            is_flagged=True,
            category="spam",
            cleaned_text=text,
            explanation=f"Contains a spam phrase ('{spam_keyword_hit}')",
            confidence="high",
        )

    # --- High-confidence: profanity ---
    if profanity_hit:
        cleaned = _mask_word(text, profanity_hit)
        return FastPathResult(
            is_flagged=True,
            category="profanity",
            cleaned_text=cleaned,
            explanation=f"Contains a Hinglish/English profanity term ('{profanity_hit}')",
            confidence="high",
        )

    # --- High-confidence clean: short, no code-mixing signal, no hits ---
    if _looks_clearly_clean(normalized):
        return FastPathResult(
            is_flagged=False,
            category="clean",
            cleaned_text=text,
            explanation="No spam, profanity, or harassment patterns found",
            confidence="high",
        )

    # --- Otherwise: genuinely ambiguous, escalate to Gemini ---
    return FastPathResult(
        is_flagged=False,
        category="other",
        cleaned_text=text,
        explanation="No dictionary hit, but message is code-mixed/ambiguous",
        confidence="low",
    )


# A very small set of common Hinglish tokens that, on their own, signal
# code-mixing worth sending to the LLM rather than auto-clearing, even
# though they aren't profane themselves.
_CODE_MIX_HINTS = {
    "yaar", "bhai", "kya", "kabhi", "bilkul", "chill", "matlab", "achha",
    "theek", "abhi", "sahi", "nahi", "haan", "arre", "bas", "toh",
}


def _looks_clearly_clean(normalized_text: str) -> bool:
    tokens = re.findall(r"[a-z']+", normalized_text)
    if not tokens:
        return True
    hint_hits = sum(1 for t in tokens if t in _CODE_MIX_HINTS)
    # If more than one Hinglish hint token appears, treat it as ambiguous
    # code-mixed text rather than confidently clean, and let Gemini decide.
    return hint_hits <= 1
