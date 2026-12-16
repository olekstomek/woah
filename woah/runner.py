"""Main code-adding loop, independent of Selenium.

The runner talks to the site through an interface (Protocol), so tests
can pass in a fake instead of a real browser.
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
    # Stopped for a reason other than an account block: a browser error or too many rejections in a row.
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
    """Add the codes one by one and always return a summary, even if the run was cut short.

    max_rejections_in_row works as a circuit breaker: that many rejections in a row and we stop
    (0 disables the limit). We don't know every message the site shows, so any unrecognised
    message (e.g. an expired session, a captcha) counts as a rejection. Without the limit the
    script would keep sending code after code and could get the account blocked.
    """
    rng = rng or random.Random()
    summary = RunSummary()
    try:
        _add_codes(site, codes, screenshots_dir, pause_range, sleep, rng, max_rejections_in_row, summary)
    except Exception as e:
        # The partial result is valuable (which codes already went through), so keep it.
        log.exception("Browser error, stopping")
        summary.aborted = f"error: {e.__class__.__name__}"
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
            log.info("Waiting %.2f s before the next code", pause)
            sleep(pause)

        log.info("Adding code %d of %d: %s", number, total, code)
        result = site.submit_code(code)

        if result.status is CodeStatus.ADDED:
            rejections_in_row = 0
            summary.added.append(code)
            summary.points = result.points
            log.info("Code %s added. You now have %s points.", code, result.points)
            site.dismiss_result()
            continue

        # Screenshot BEFORE closing the popup, so the error message is visible.
        shot = screenshots_dir / f"{code}_screenshot.png"
        site.screenshot(shot)

        if result.status is CodeStatus.ACCOUNT_BLOCKED:
            summary.blocked_on = code
            log.error("Account temporarily blocked at code %s. Stopping. Screenshot: %s", code, shot)
            break

        summary.rejected.append(code)
        rejections_in_row += 1
        log.warning("Code %s rejected: %r. Screenshot: %s", code, result.message, shot)
        site.dismiss_result()

        if max_rejections_in_row and rejections_in_row >= max_rejections_in_row:
            summary.aborted = f"{rejections_in_row} rejections in a row"
            log.error("%d codes rejected in a row, stopping to avoid an account block. "
                      "Check the screenshots.", rejections_in_row)
            break
