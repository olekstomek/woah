# Review of the old `script.py` (2018) and what was fixed

_Wersja polska: [REVIEW.pl.md](REVIEW.pl.md)_

The promocje.woah.com site no longer exists, so the new code can't be checked against the real site.
Instead, `tests/fixtures/fake_site.html` is a fake page with the same selectors, and the tests run
a real headless Chrome against it. That fake page is what caught bug A.4.

An analogy for the whole refactor: the old script was one big `@Controller` that opened its own database
connection, parsed the request, ran the business logic and logged with `System.out.println`. The new code
is split into layers, like a Spring application:

| File | Spring equivalent | What it does |
|---|---|---|
| `woah/codes.py` | domain service / validator | pure logic: splitting and validating codes |
| `woah/page.py` | adapter / HTTP client (e.g. `RestTemplate` + DTOs) | the only place that knows the site's HTML |
| `woah/runner.py` | application service | the code-adding loop, depends on an interface, not on Selenium |
| `woah/__main__.py` | `main` + configuration | CLI arguments, logging, creating the browser |

---

## A. Bugs that actually broke things

### 1. `logs.print(...)` instead of `logs.write(...)` (line 110)
A file object has no `print` method, so a blocked account raised `AttributeError`.
The `except Exception` at the bottom caught it and printed "Incorrect login or blocked account or 'TextIOWrapper' object has no attribute 'print'".
In other words, the exact path meant to protect the account ended in an exception.

Analogy: in Kotlin this wouldn't compile. Python only checks it when that line runs,
and that line only runs in a rare case (account blocked), so nobody ever exercised it.
Lesson: in dynamic languages, rare error paths need a test (`test_blocked_account_stops_with_single_screenshot`).

### 2. `NameError` in error handling and cleanup
`file` and `logs` were opened inside the `try`, after logging in. If an exception was raised earlier
(e.g. the sign-in link wasn't found), the `except` called `logs.write(...)` on a variable that didn't exist,
and `file.close()` would have failed too. As a result `driver.quit()` never ran and Chrome was left hanging.

Analogy: it's like closing a `Connection` in `catch` before it was ever opened. In Java we use
`try-with-resources`, in Kotlin `.use {}`, and in Python `with` or `try/finally`. Now `driver.quit()` is in `finally`,
and logging goes through the `logging` module, which doesn't need a file opened by hand.

### 3. An unsupported OS ended in `NameError`
On anything other than Windows/Linux/macOS the script printed "System not supportet" and carried on,
and one line later `driver.maximize_window()` crashed because `driver` didn't exist.
The problem is now gone entirely, because the driver is no longer picked by hand (see C.3).

### 4. The popup wasn't closed after a rejected code, so the next code read the old message
The popup was only closed after a success. After a bad code it stayed on screen, so for the next code
`wait.until(visibility_of_element_located('o-container'))` immediately returned that old popup with the old text.
Result: a valid code after a bad one could be logged as bad, and an account block could be missed.
On the fake page the old flow did exactly that: `good00000002` and `BLOCK0000001` were treated as "rejected",
and the script kept going despite the block.

Analogy: it's like reading a response from a buffer nobody cleared after the previous request.
You get an answer, just not to your question. Now `dismiss_result()` closes the popup after every code
and waits for it to disappear. The screenshot is taken before closing, so the error message is visible.

### 5. File parsing glued codes from different lines together
```python
file.read().replace('\n', '').split('...')
```
When the file had codes on separate lines with no `...` between them, `replace` glued them into one 24-character code,
which was then rejected as too long. The README promised that both newlines and the separator worked, but only one worked at a time.
On top of that, a file saved on Windows has `\r\n`, so `\r` stayed at the end of the code and the code had 13 characters.

Now `split_codes()` treats the separator and any whitespace as boundaries, so every variant works.

### 6. The URL check only printed a message
`if 'https://promocje.woah.com/' in url: ... else: print('The website address is not valid.')`
and the script carried on, logging in to a page that could have been anything. A check that stops nothing
is dead code. In the end (after review, see F.6) `open()` doesn't check the URL at all, because a redirect is not an error,
and whether we're on the right site is verified by the login anyway (A.7): without the add-code button the script stops with `LoginError`.

### 7. No check that the login succeeded
After clicking "sign in" the script went straight for the add-code button. A wrong password ended in a generic exception
with a misleading message. Now `login()` raises `LoginError` with a clear description, and the program exits with code `2`.

---

## B. Security

### 1. Credentials in the source code
`emailLogin` and `password` were hard-coded in `script.py`. A single `git commit -a` is enough to put the password in the repo history forever.
Banking analogy: it's like keeping the database password in `application.yml` in the repo instead of in Vault or an environment variable.
Now: `WOAH_EMAIL` / `WOAH_PASSWORD` come from the environment, and if the password is missing, `getpass` asks for it without echoing it.

### 2. `--ignore-certificate-errors` on a login page
This flag turns off TLS verification, which is exactly the protection that says "this really is the woah server and not someone in between".
Analogy: a trust-all `TrustManager` in an `SSLContext`, which would never pass code review in a payments system.
When typing a password, it's an open door for a man-in-the-middle attack (e.g. on public Wi-Fi).
(In the old code the options were never passed to Chrome anyway, see C.2, so this particular flag did nothing. Removed.)

### 3. Screenshots and logs with real codes in the repo
`logs.txt` and the `screenshots/` folder were in the repository. Screenshots can show account details, and the logs contained real codes.
They are now in `.gitignore` and removed from the repo. The real `promotion_codes.txt` is ignored too; only `promotion_codes.example.txt` stays in the repo.

---

## C. Selenium and reliability

### 1. Old Selenium 3 API
`find_element_by_id`, `find_element_by_xpath` etc. were removed in Selenium 4.3, and `webdriver.Chrome("path")` in Selenium 4.10.
On a current version the old script wouldn't even start. Now: `find_element(By.ID, ...)` and locators as constants.

### 2. `options` created but never passed
`ChromeOptions` was configured (including `binary_location = "/usr/bin/chromium"`), but `webdriver.Chrome(...)` only received the driver path.
The whole configuration was dead code. Had it been passed, `/usr/bin/chromium` would have broken startup on Windows and macOS.

### 3. chromedriver binaries in the repo
Three executables for three systems, each working with only one Chrome version. After a browser update
(i.e. within a few weeks) the script stopped working. Selenium Manager (since 4.11) picks and downloads the right driver itself.
Analogy: instead of committing JARs to the repo, you declare the dependency in `build.gradle.kts`.

### 4. Mixing `implicitly_wait(15)` with explicit `WebDriverWait`
The Selenium documentation explicitly advises against mixing the two: wait times can add up unpredictably.
Now there are only explicit waits for specific conditions.

### 5. `time.sleep(2)`, `time.sleep(2.5)` as "waiting for the page"
A fixed sleep is either too short (slow connection, flaky run) or too long (wasted time).
Replaced with `wait.until(...)` for a specific element. The only sleep left is the deliberate random pause between codes,
so as not to look like a bot. It's injected into the runner (`sleep=`), so tests don't actually wait.

### 6. Brittle selectors
`body > div.optanon-alert-box-wrapper > div.optanon-alert-box-bottom-top > div > a` breaks as soon as someone adds one `div`.
Shortened where possible without knowing the current HTML. All selectors are now in one place (`page.py`).

### 7. A missing cookie banner crashed the script
If the banner didn't show up (because consent was already stored), `wait.until(...)` raised `TimeoutException` outside the `try`
and the script died without cleaning up. Now a missing banner is ignored.

---

## D. Validation logic

### 1. `str.isalnum()` accepted more than ASCII
`"ążźćęółśńxyz".isalnum()` returns `True`, and so does `"²"`. Now it's the regex `[A-Za-z0-9]{12}`.
Analogy: Java's `Character.isLetterOrDigit()` also accepts Unicode. An explicit pattern is better for format validation.

### 2. Duplicates were sent
The same code could appear in `promotion_codes.txt` several times. Every repeated code is a rejection on the server side,
and rejections bring the account closer to the block the script was trying to avoid. Now duplicates are skipped before sending.

### 3. The "code 5 of 9" counter also counted skipped codes
Validation now happens before the loop, so the numbering only covers codes that are actually sent.

---

## E. Structure and style

1. **Everything at module level, no functions and no `if __name__ == "__main__"`.** A plain `import script` opened the browser.
   Nothing could be tested. Now the logic lives in functions and classes, and the runner depends on a `Protocol`
   (the equivalent of a Kotlin interface), so tests pass in a `FakeSite`, just like a mocked repository in a service test.
2. **Every message written twice:** `print(...)` and `logs.write(...)` with the same text. The `logging` module with two handlers
   (console and file) does it once. It's like SLF4J with two appenders in Logback.
3. **A generic `except Exception` with a misleading message.** "Incorrect login or blocked account or ..." suggested a cause that often wasn't the real one.
   Now `LoginError` and the account block are handled separately, and unexpected errors are logged with a full stack trace (`log.exception`).
4. **Exit codes.** The old script always exited with 0. Now `0/1/2/3/4` says what happened, which helps e.g. in cron.
5. **camelCase instead of snake_case.** `emailLogin`, `numberOfCodes` is a Java/Kotlin habit. The Python convention (PEP 8) is `email_login`.
6. **Typos in messages and names:** `supportet`, `ommited`, `numer`, `adressPage`, `poup`.
7. **No `requirements.txt`**, so there was no telling which Selenium version the script worked with. Now `selenium>=4.11,<5`.
8. **Hard-coded configuration** (file, separator, pauses). Now CLI arguments (`python -m woah --help`) plus `--dry-run`,
   which only checks the codes file without starting a browser.

---

## F. Fixes after the refactor's code review

These were not bugs in the old script, but weaknesses of the first version of the refactor.

1. **Selectors that were too generic.** `o-container` (BEM) and `form-control` (Bootstrap) are classes that on the real
   site could also mean layout or hidden login fields. The popup is now located as `#popupbox .o-container`,
   and the code field is the first *visible* `.form-control`. The fake page has traps for both cases: with the old selectors
   the browser test fails.
2. **Partial result on error.** An exception in the middle of the loop no longer loses the summary: `add_codes` returns
   a `RunSummary` with an `aborted` field, and `main` logs how many codes were added, rejected and left unprocessed.
   Analogy: a partial commit in a batch job instead of rolling back the whole report.
3. **Circuit breaker.** After 3 rejections in a row the script stops (`--max-rejections-in-row`).
   We don't know every message the site shows, so e.g. an expired session would look like "code rejected",
   and the script would keep sending and could get the account blocked. A separate "unknown message" status wouldn't help here,
   because we don't know the exact rejection text either.
4. **Logging.** The `woah` logger is configured, not root, and its handlers are closed at the end of `main()`.
   Before, each call added more handlers (duplicated lines, `woah.log` left open).
5. **A missing codes file** gives a clear message and exit code `4` instead of a traceback.
6. **`open()`** no longer checks the URL after redirects, since `driver.get()` waits for the page anyway.
7. **Case-insensitive duplicates**, in case the site treated `ABC…` and `abc…` as the same code.
8. **CI doesn't silently skip the Chrome tests.** With `WOAH_REQUIRE_BROWSER=1` a missing browser is a failure, not a skip.

---

## Tests

- `tests/test_codes.py`: splitting the file, validation, duplicates (including ones differing only in case), no browser.
- `tests/test_runner.py`: the adding loop against a `FakeSite`, including the account block, the "screenshot, then close the popup" order,
  the rejections-in-a-row limit and the partial summary after an error.
- `tests/test_cli.py`: `--dry-run`, a missing codes file, no leaking logging handlers.
- `tests/test_page_browser.py`: the Page Object in a real headless Chrome against `fake_site.html`. Skipped locally if Chrome is missing;
  in CI (`WOAH_REQUIRE_BROWSER=1`) it fails instead.
- GitHub Actions runs everything on every push.

What can't be checked: whether the selectors and message texts matched the real site. They were carried over from the old script,
with the narrowing described in F.1.
