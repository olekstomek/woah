"""Loading and validating promotional codes.

Pure logic with no Selenium, so it can be unit tested.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

CODE_LENGTH = 12
# ASCII only. str.isalnum() also accepts e.g. "ą", "ß" or "²".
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
    """Split text into codes on the separator AND on any whitespace.

    This handles a "code1...code2" file, one code per line, a mix of both,
    and files with Windows line endings (\\r\\n).
    """
    if separator:
        text = text.replace(separator, " ")
    return text.split()


def validate_code(code: str) -> str | None:
    """Return the reason for rejecting the code, or None if it is valid."""
    if len(code) != CODE_LENGTH:
        return f"has {len(code)} characters, {CODE_LENGTH} required"
    if not _VALID_CODE.fullmatch(code):
        return "contains characters other than letters A-Z and digits"
    return None


def parse_codes(text: str, separator: str = "") -> ParsedCodes:
    valid: list[str] = []
    rejected: list[RejectedCode] = []
    duplicates: list[str] = []
    seen: set[str] = set()

    for code in split_codes(text, separator):
        reason = validate_code(code)
        # We don't know whether the site treated codes as case-sensitive. It's safer to assume not:
        # sending the same code twice only earns a rejection, which brings an account block closer.
        # The code is already validated as ASCII, so lower() is enough (no need for casefold()).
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
