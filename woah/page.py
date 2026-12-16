"""Page Object for promocje.woah.com.

All selectors and browser interactions live here, in one place.
When the site's HTML changes, this is the only file to fix.

Note: the site no longer exists, so the selectors were carried over 1:1
from the old script and have not been checked against the live site.
"""
from __future__ import annotations

import enum
from dataclasses import dataclass
from pathlib import Path

from selenium.common.exceptions import StaleElementReferenceException, TimeoutException
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.remote.webdriver import WebDriver
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait

COOKIES_ACCEPT = (By.CSS_SELECTOR, "div.optanon-alert-box-wrapper div.optanon-alert-box-bottom-top a")
SIGN_IN_LINK = (By.ID, "capture_signin_link")
EMAIL_INPUT = (By.ID, "capture_signIn_traditionalSignIn_emailAddress")
PASSWORD_INPUT = (By.ID, "capture_signIn_traditionalSignIn_password")
SIGN_IN_BUTTON = (By.ID, "capture_signIn_traditionalSignIn_signInButton")
ADD_CODE_BUTTON = (By.CLASS_NAME, "js-dodaj-nowy-kod")
# "form-control" is a generic Bootstrap class and the page may have several such fields
# (e.g. a hidden login form). So we take the first VISIBLE one, not the first one in the DOM.
CODE_INPUT = (By.CLASS_NAME, "form-control")
# "o-container" is a generic layout class (BEM), so we scope it to the result popup,
# just like POINTS and POPUP_CLOSE.
RESULT_POPUP = (By.CSS_SELECTOR, "#popupbox .o-container")
POINTS = (By.CSS_SELECTOR, "#popupbox > div > div > p:nth-child(3) > strong")
POPUP_CLOSE = (By.CSS_SELECTOR, "#popupbox > div > div > a")

MSG_ADDED = "Kod dodano prawidłowo."
MSG_BLOCKED = "KONTO CZASOWO ZABLOKOWANE."


class LoginError(RuntimeError):
    pass


class CodeStatus(enum.Enum):
    ADDED = "added"
    REJECTED = "rejected"
    ACCOUNT_BLOCKED = "account_blocked"


@dataclass(frozen=True)
class SubmitResult:
    status: CodeStatus
    message: str
    points: str | None = None


class PromoPage:
    def __init__(self, driver: WebDriver, base_url: str, timeout: float = 15) -> None:
        self._driver = driver
        self._base_url = base_url
        self._wait = WebDriverWait(driver, timeout)

    def open(self) -> None:
        # driver.get() already waits for the page to load. We don't check the URL after redirects,
        # because the site might redirect e.g. to another path, and that is not an error.
        self._driver.get(self._base_url)

    def accept_cookies(self) -> None:
        try:
            self._click(COOKIES_ACCEPT)
        except TimeoutException:
            pass  # no banner (e.g. consent already stored), which is not an error

    def login(self, email: str, password: str) -> None:
        self._click(SIGN_IN_LINK)
        self._visible(EMAIL_INPUT).send_keys(email)
        self._visible(PASSWORD_INPUT).send_keys(password)
        self._click(SIGN_IN_BUTTON)
        try:
            # The only reliable sign of a successful login in the old script:
            # the "add new code" button appears.
            self._wait.until(EC.element_to_be_clickable(ADD_CODE_BUTTON))
        except TimeoutException as e:
            raise LoginError("Logowanie nieudane: nie pojawił się przycisk dodawania kodu") from e

    def open_add_code_form(self) -> None:
        self._click(ADD_CODE_BUTTON)

    def submit_code(self, code: str) -> SubmitResult:
        field = self._first_visible(CODE_INPUT)
        field.clear()
        field.send_keys(code, Keys.ENTER)

        message = self._visible(RESULT_POPUP).text
        if MSG_BLOCKED in message:
            return SubmitResult(CodeStatus.ACCOUNT_BLOCKED, message)
        if MSG_ADDED in message:
            return SubmitResult(CodeStatus.ADDED, message, self._visible(POINTS).text)
        return SubmitResult(CodeStatus.REJECTED, message)

    def dismiss_result(self) -> None:
        # The popup must ALWAYS be closed, not only after a success. Otherwise the next
        # code would read the old message that is still on screen.
        self._click(POPUP_CLOSE)
        self._wait.until(EC.invisibility_of_element_located(RESULT_POPUP))

    def screenshot(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        self._driver.save_screenshot(str(path))

    def _visible(self, locator):
        return self._wait.until(EC.visibility_of_element_located(locator))

    def _first_visible(self, locator):
        def find(driver):
            try:
                return next((e for e in driver.find_elements(*locator) if e.is_displayed()), False)
            except StaleElementReferenceException:
                return False  # the DOM changed meanwhile, try again on the next poll

        return self._wait.until(find, message=f"Brak widocznego elementu {locator}")

    def _click(self, locator) -> None:
        self._wait.until(EC.element_to_be_clickable(locator)).click()
