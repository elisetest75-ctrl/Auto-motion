from __future__ import annotations

from typing import Any


MOJIBAKE_HINTS = ("Р", "С", "Ð", "Ñ")


def repair_text(value: Any) -> Any:
    if isinstance(value, str):
        return _repair_string(value)
    if isinstance(value, list):
        return [repair_text(item) for item in value]
    if isinstance(value, dict):
        return {key: repair_text(item) for key, item in value.items()}
    return value


def _repair_string(text: str) -> str:
    if not text or not _looks_like_mojibake(text):
        return text

    candidates = [text]
    for source_encoding in ("cp1251", "latin1"):
        try:
            repaired = text.encode(source_encoding).decode("utf-8")
        except (UnicodeEncodeError, UnicodeDecodeError):
            continue
        candidates.append(repaired)

    return max(candidates, key=_cyrillic_score)


def _looks_like_mojibake(text: str) -> bool:
    return any(marker in text for marker in MOJIBAKE_HINTS)


def _cyrillic_score(text: str) -> int:
    score = 0
    for char in text:
        if "А" <= char <= "я" or char in "Ёё":
            score += 2
        if char in MOJIBAKE_HINTS:
            score -= 1
    return score
