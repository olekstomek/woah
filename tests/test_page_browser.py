"""Test Page Objectu w prawdziwym Chrome na lokalnej atrapie strony.

Lokalnie pomijany, gdy nie ma Chrome/chromedriver. W CI ustawiamy WOAH_REQUIRE_BROWSER=1
i wtedy brak przeglądarki to błąd, a nie cichy skip: zielony build bez tych testów
dawałby fałszywe poczucie, że Page Object działa.
"""
import os
from pathlib import Path

import pytest

webdriver = pytest.importorskip("selenium.webdriver")

from woah.page import CodeStatus, LoginError, PromoPage  # noqa: E402

FAKE_SITE = (Path(__file__).parent / "fixtures" / "fake_site.html").resolve().as_uri()


@pytest.fixture
def driver():
    options = webdriver.ChromeOptions()
    options.add_argument("--headless=new")
    options.add_argument("--no-sandbox")
    try:
        d = webdriver.Chrome(options=options)
    except Exception as e:  # brak przeglądarki lub sterownika
        if os.environ.get("WOAH_REQUIRE_BROWSER") == "1":
            pytest.fail(f"Chrome niedostępny, a WOAH_REQUIRE_BROWSER=1: {e}")
        pytest.skip(f"Chrome niedostępny: {e}")
    yield d
    d.quit()


def test_full_flow(driver, tmp_path):
    page = PromoPage(driver, FAKE_SITE, timeout=3)
    page.open()
    page.accept_cookies()
    page.login("me@example.com", "good")
    page.open_add_code_form()

    added = page.submit_code("good00000001")
    assert added.status is CodeStatus.ADDED and added.points == "15"
    page.dismiss_result()

    rejected = page.submit_code("bad000000001")
    assert rejected.status is CodeStatus.REJECTED
    page.dismiss_result()

    # Regresja: po odrzuconym kodzie popup musi zniknąć, inaczej
    # kolejny kod "dostaje" stary komunikat (błąd w starym script.py).
    added_again = page.submit_code("good00000002")
    assert added_again.status is CodeStatus.ADDED and added_again.points == "16"
    page.dismiss_result()

    blocked = page.submit_code("BLOCK0000001")
    assert blocked.status is CodeStatus.ACCOUNT_BLOCKED

    page.screenshot(tmp_path / "x" / "shot.png")
    assert (tmp_path / "x" / "shot.png").exists()


def test_wrong_password_raises(driver):
    page = PromoPage(driver, FAKE_SITE, timeout=2)
    page.open()
    page.accept_cookies()
    with pytest.raises(LoginError):
        page.login("me@example.com", "wrong")
