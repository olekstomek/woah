"""Główna pętla dodawania kodów, niezależna od Selenium.

Runner rozmawia ze stroną przez interfejs (Protocol), więc w testach
podstawiamy atrapę zamiast prawdziwej przeglądarki.
"""
from __future__ import annotations

import logging
import random
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol

from woah.page import CodeStatus, SubmitResult

log = logging.getLogger(__name__)


class PromoSite(Protocol):
    def open_add_code_form(self) -> None: ...
    def submit_code(self, code: str) -> SubmitResult: ...
    def dismiss_result(self) -> None: ...
    def screenshot(self, path: Path) -> None: ...


@dataclass
class RunSummary:
    added: list[str] = field(default_factory=list)
    rejected: list[str] = field(default_factory=list)
    blocked_on: str | None = None
    points: str | None = None


def add_codes(
    site: PromoSite,
    codes: list[str],
    screenshots_dir: Path,
    pause_range: tuple[float, float] = (5.0, 8.0),
    sleep: Callable[[float], None] = time.sleep,
    rng: random.Random | None = None,
) -> RunSummary:
    rng = rng or random.Random()
    summary = RunSummary()
    total = len(codes)

    site.open_add_code_form()
    for number, code in enumerate(codes, start=1):
        if number > 1:
            pause = rng.uniform(*pause_range)
            log.info("Czekam %.2f s przed kolejnym kodem", pause)
            sleep(pause)

        log.info("Dodaję kod %d z %d: %s", number, total, code)
        result = site.submit_code(code)

        if result.status is CodeStatus.ADDED:
            summary.added.append(code)
            summary.points = result.points
            log.info("Kod %s dodany. Masz teraz %s pkt.", code, result.points)
            site.dismiss_result()
            continue

        # Zrzut PRZED zamknięciem popupu, żeby było widać komunikat błędu.
        shot = screenshots_dir / f"{code}_screenshot.png"
        site.screenshot(shot)

        if result.status is CodeStatus.ACCOUNT_BLOCKED:
            summary.blocked_on = code
            log.error("Konto czasowo zablokowane przy kodzie %s. Przerywam. Zrzut: %s", code, shot)
            break

        summary.rejected.append(code)
        log.warning("Kod %s odrzucony: %r. Zrzut: %s", code, result.message, shot)
        site.dismiss_result()

    return summary
