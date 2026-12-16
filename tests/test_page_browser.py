"""Tests the Page Object in a real Chrome against a local fake of the site.

Skipped locally when Chrome/chromedriver is missing. CI sets WOAH_REQUIRE_BROWSER=1,
and then a missing browser is a failure, not a silent skip: a green build without these
tests would give a false sense that the Page Object works.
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
    except Exception as e:  # no browser or driver
        if os.environ.get("WOAH_REQUIRE_BROWSER") == "1":
            pytest.fail(f"Chrome unavailable but WOAH_REQUIRE_BROWSER=1: {e}")
        pytest.skip(f"Chrome unavailable: {e}")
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

    # Regression: after a rejected code the popup must disappear, otherwise
    # the next code "gets" the old message (a bug in the old script.py).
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
