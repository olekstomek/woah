# woah
Automatic addition of promotional codes from a file to the website promocje.woah.com.

> The script was written for fun, and the website no longer exists, so the repo is kept for reference.
> See [docs/REVIEW.pl.md](docs/REVIEW.pl.md) for a list of mistakes in the original `script.py` and how they were fixed (in Polish).

## Requirements
- Python 3.10+
- Google Chrome. The matching chromedriver is downloaded automatically by Selenium Manager (Selenium 4.11+).

```sh
pip install -r requirements.txt
```

## Usage
Put your codes into `promotion_codes.txt` (see `promotion_codes.example.txt`). Codes can be separated by new lines, whitespace and/or a separator (default `...`).

```sh
export WOAH_EMAIL='your@mail.com'
export WOAH_PASSWORD='...'        # or leave unset and the script will ask without echoing
python -m woah --dry-run          # only validate the codes file, no browser
python -m woah                    # add the codes
python -m woah --help             # all options
```

Each code must have exactly 12 ASCII letters/digits. Invalid codes and duplicates are skipped before anything is sent, to avoid getting the account blocked. For every rejected code a screenshot is saved to `screenshots/`. If the account gets temporarily blocked, the script stops. Everything is logged to the console and to `woah.log`.

Exit codes: `0` ok, `1` unexpected error, `2` login failed, `3` account blocked.

## Tests
```sh
pip install -r requirements-dev.txt
python -m pytest
```
`tests/test_page_browser.py` runs the page object in headless Chrome against a local fake page (`tests/fixtures/fake_site.html`) and is skipped if Chrome is not available.
