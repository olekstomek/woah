"""Wczytywanie i walidacja kodów promocyjnych.

Czysta logika, bez Selenium: dzięki temu da się ją przetestować jednostkowo.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

CODE_LENGTH = 12
# Tylko ASCII. str.isalnum() przepuszcza też np. "ą", "ß" czy "²".
_VALID_CODE = re.compile(rf"[A-Za-z0-9]{{{CODE_LENGTH}}}")


@dataclass(frozen=True)
class RejectedCode:
    code: str
    reason: str


@dataclass(frozen=True)
class ParsedCodes:
    valid: list[str]
    rejected: list[RejectedCode]
    duplicates: list[str]


def split_codes(text: str, separator: str = "") -> list[str]:
    """Dzieli tekst na kody: po separatorze ORAZ po dowolnych białych znakach.

    Dzięki temu działa zarówno plik "kod1...kod2", jak i kod w każdej linii,
    a także ich mieszanka i pliki z końcami linii z Windowsa (\\r\\n).
    """
    if separator:
        text = text.replace(separator, " ")
    return text.split()


def validate_code(code: str) -> str | None:
    """Zwraca powód odrzucenia albo None, gdy kod jest poprawny."""
    if len(code) != CODE_LENGTH:
        return f"ma {len(code)} znaków, wymagane {CODE_LENGTH}"
    if not _VALID_CODE.fullmatch(code):
        return "zawiera znaki inne niż litery A-Z i cyfry"
    return None


def parse_codes(text: str, separator: str = "") -> ParsedCodes:
    valid: list[str] = []
    rejected: list[RejectedCode] = []
    duplicates: list[str] = []
    seen: set[str] = set()

    for code in split_codes(text, separator):
        reason = validate_code(code)
        # Nie wiemy, czy serwis rozróżniał wielkość liter w kodach. Bezpieczniej założyć, że nie:
        # wysłanie tego samego kodu drugi raz to tylko odrzucenie, które przybliża blokadę konta.
        # Kod jest już zwalidowany jako ASCII, więc lower() wystarczy (nie trzeba casefold()).
        key = code.lower()
        if reason is not None:
            rejected.append(RejectedCode(code, reason))
        elif key in seen:
            duplicates.append(code)
        else:
            seen.add(key)
            valid.append(code)

    return ParsedCodes(valid, rejected, duplicates)


def load_codes(path: Path, separator: str = "") -> ParsedCodes:
    return parse_codes(path.read_text(encoding="utf-8"), separator)
