"""Uruchomienie: python -m woah [--codes plik] [--dry-run]

Dane logowania: zmienne środowiskowe WOAH_EMAIL i WOAH_PASSWORD.
Gdy hasła brak, skrypt zapyta o nie bez wyświetlania (getpass).
"""
from __future__ import annotations

import argparse
import getpass
import logging
import os
import sys
from pathlib import Path

from woah.codes import load_codes

DEFAULT_URL = "https://promocje.woah.com/"
log = logging.getLogger("woah")

EXIT_OK = 0
EXIT_ERROR = 1
EXIT_LOGIN_FAILED = 2
EXIT_ACCOUNT_BLOCKED = 3
EXIT_CODES_FILE = 4


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(prog="woah", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--codes", type=Path, default=Path("promotion_codes.txt"), help="plik z kodami")
    p.add_argument("--separator", default="...", help="separator kodów w pliku (oprócz nowych linii)")
    p.add_argument("--url", default=DEFAULT_URL)
    p.add_argument("--log-file", type=Path, default=Path("woah.log"))
    p.add_argument("--screenshots", type=Path, default=Path("screenshots"))
    p.add_argument("--min-pause", type=float, default=5.0)
    p.add_argument("--max-pause", type=float, default=8.0)
    p.add_argument("--max-rejections-in-row", type=int, default=3,
                   help="przerwij po tylu odrzuconych kodach z rzędu (0 = bez limitu)")
    p.add_argument("--headless", action="store_true")
    p.add_argument("--dry-run", action="store_true",
                   help="tylko wczytaj i zwaliduj kody, bez uruchamiania przeglądarki")
    args = p.parse_args(argv)
    if args.min_pause > args.max_pause:
        p.error("--min-pause nie może być większe niż --max-pause")
    if args.max_rejections_in_row < 0:
        p.error("--max-rejections-in-row nie może być ujemne")
    return args


def setup_logging(log_file: Path) -> None:
    """Konfiguruje logger "woah" (nie root), zastępując handlery z poprzedniego wywołania.

    Logger root zostaje nietknięty, więc biblioteki (Selenium, urllib3) nie piszą do woah.log,
    a pytest (caplog) dalej widzi nasze logi, bo rekordy propagują w górę.
    """
    teardown_logging()
    fmt = logging.Formatter("%(asctime)s %(levelname)-7s %(message)s")
    console = logging.StreamHandler()
    console.setFormatter(fmt)
    file = logging.FileHandler(log_file, encoding="utf-8")
    file.setFormatter(fmt)
    log.setLevel(logging.INFO)
    log.addHandler(console)
    log.addHandler(file)


def teardown_logging() -> None:
    for handler in list(log.handlers):
        log.removeHandler(handler)
        handler.close()


def credentials() -> tuple[str, str]:
    email = os.environ.get("WOAH_EMAIL") or input("E-mail: ")
    password = os.environ.get("WOAH_PASSWORD") or getpass.getpass("Hasło: ")
    return email, password


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    setup_logging(args.log_file)
    try:
        return run(args)
    finally:
        teardown_logging()  # zamyka woah.log, także gdy main() woła się kilka razy (testy)


def run(args: argparse.Namespace) -> int:
    try:
        parsed = load_codes(args.codes, args.separator)
    except (OSError, UnicodeDecodeError) as e:
        log.error("Nie mogę wczytać pliku z kodami %s: %s", args.codes, e)
        return EXIT_CODES_FILE
    for r in parsed.rejected:
        log.warning("Pomijam kod %r: %s", r.code, r.reason)
    for d in parsed.duplicates:
        log.warning("Pomijam duplikat %s", d)
    log.info("Do dodania: %d kodów (odrzucone: %d, duplikaty: %d)",
             len(parsed.valid), len(parsed.rejected), len(parsed.duplicates))

    if args.dry_run or not parsed.valid:
        return EXIT_OK

    # Import dopiero tutaj: --dry-run i testy nie potrzebują Selenium.
    from selenium import webdriver

    from woah.page import LoginError, PromoPage
    from woah.runner import add_codes

    email, password = credentials()

    options = webdriver.ChromeOptions()
    if args.headless:
        options.add_argument("--headless=new")
    # Selenium Manager (Selenium >= 4.11) sam pobiera pasujący chromedriver.
    driver = webdriver.Chrome(options=options)
    try:
        page = PromoPage(driver, args.url)
        page.open()
        page.accept_cookies()
        page.login(email, password)
        # add_codes sam łapie błędy w pętli i zwraca częściowe podsumowanie.
        summary = add_codes(page, parsed.valid, args.screenshots,
                            pause_range=(args.min_pause, args.max_pause),
                            max_rejections_in_row=args.max_rejections_in_row)
    except LoginError as e:
        log.error("%s", e)
        return EXIT_LOGIN_FAILED
    except Exception:
        log.exception("Nieoczekiwany błąd przed dodawaniem kodów, przerywam")
        return EXIT_ERROR
    finally:
        driver.quit()

    processed = len(summary.added) + len(summary.rejected) + (1 if summary.blocked_on else 0)
    not_processed = len(parsed.valid) - processed
    log.info("Koniec. Dodane: %d, odrzucone: %d, nieprzetworzone: %d, punkty: %s",
             len(summary.added), len(summary.rejected), not_processed, summary.points or "?")
    if summary.blocked_on:
        return EXIT_ACCOUNT_BLOCKED
    if summary.aborted:
        log.error("Przebieg przerwany (%s)", summary.aborted)
        return EXIT_ERROR
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
