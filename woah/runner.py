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
    # Przerwanie z innego powodu niż blokada konta: błąd przeglądarki albo za dużo odrzuceń z rzędu.
    aborted: str | None = None


def add_codes(
    site: PromoSite,
    codes: list[str],
    screenshots_dir: Path,
    pause_range: tuple[float, float] = (5.0, 8.0),
    sleep: Callable[[float], None] = time.sleep,
    rng: random.Random | None = None,
    max_rejections_in_row: int = 3,
) -> RunSummary:
    """Dodaje kody po kolei i zawsze zwraca podsumowanie, także gdy przebieg się przerwał.

    max_rejections_in_row działa jak circuit breaker: tyle odrzuceń z rzędu i stop
    (0 wyłącza limit). Nie znamy wszystkich komunikatów strony, więc każdy nierozpoznany
    komunikat (np. wygasła sesja, captcha) liczy się jako odrzucenie. Bez limitu skrypt
    wysyłałby dalej kod za kodem i mógł doprowadzić do blokady konta.
    """
    rng = rng or random.Random()
    summary = RunSummary()
    try:
        _add_codes(site, codes, screenshots_dir, pause_range, sleep, rng, max_rejections_in_row, summary)
    except Exception as e:
        # Częściowy wynik jest cenny (które kody już poszły), więc go nie gubimy.
        log.exception("Błąd przeglądarki, przerywam")
        summary.aborted = f"błąd: {e.__class__.__name__}"
    return summary


def _add_codes(
    site: PromoSite,
    codes: list[str],
    screenshots_dir: Path,
    pause_range: tuple[float, float],
    sleep: Callable[[float], None],
    rng: random.Random,
    max_rejections_in_row: int,
    summary: RunSummary,
) -> None:
    total = len(codes)
    rejections_in_row = 0

    site.open_add_code_form()
    for number, code in enumerate(codes, start=1):
        if number > 1:
            pause = rng.uniform(*pause_range)
            log.info("Czekam %.2f s przed kolejnym kodem", pause)
            sleep(pause)

        log.info("Dodaję kod %d z %d: %s", number, total, code)
        result = site.submit_code(code)

        if result.status is CodeStatus.ADDED:
            rejections_in_row = 0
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
        rejections_in_row += 1
        log.warning("Kod %s odrzucony: %r. Zrzut: %s", code, result.message, shot)
        site.dismiss_result()

        if max_rejections_in_row and rejections_in_row >= max_rejections_in_row:
            summary.aborted = f"{rejections_in_row} odrzucenia z rzędu"
            log.error("%d kody z rzędu odrzucone, przerywam, żeby nie zablokować konta. "
                      "Sprawdź zrzuty ekranu.", rejections_in_row)
            break
