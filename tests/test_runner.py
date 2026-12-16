import random
from pathlib import Path

from woah.page import CodeStatus, SubmitResult
from woah.runner import add_codes


class FakeSite:
    def __init__(self, results):
        self.results = results
        self.submitted, self.screenshots, self.events = [], [], []

    def open_add_code_form(self):
        pass

    def submit_code(self, code):
        self.submitted.append(code)
        self.events.append(f"submit:{code}")
        return self.results[code]

    def dismiss_result(self):
        self.events.append("dismiss")

    def screenshot(self, path: Path):
        self.screenshots.append(path.name)
        self.events.append(f"shot:{path.name}")


def run(site, codes):
    sleeps = []
    summary = add_codes(site, codes, Path("shots"), sleep=sleeps.append, rng=random.Random(1))
    return summary, sleeps


def test_happy_path_and_rejection():
    site = FakeSite({
        "a": SubmitResult(CodeStatus.ADDED, "ok", "15"),
        "b": SubmitResult(CodeStatus.REJECTED, "zły kod"),
        "c": SubmitResult(CodeStatus.ADDED, "ok", "16"),
    })
    summary, sleeps = run(site, ["a", "b", "c"])
    assert summary.added == ["a", "c"]
    assert summary.rejected == ["b"]
    assert summary.points == "16"
    assert site.screenshots == ["b_screenshot.png"]
    assert len(sleeps) == 2 and all(5 <= s <= 8 for s in sleeps)
    # screenshot before closing the popup, popup closed after every code
    assert site.events == [
        "submit:a", "dismiss",
        "submit:b", "shot:b_screenshot.png", "dismiss",
        "submit:c", "dismiss",
    ]


def test_blocked_account_stops_with_single_screenshot():
    site = FakeSite({
        "a": SubmitResult(CodeStatus.ACCOUNT_BLOCKED, "KONTO CZASOWO ZABLOKOWANE."),
        "b": SubmitResult(CodeStatus.ADDED, "ok", "1"),
    })
    summary, _ = run(site, ["a", "b"])
    assert summary.blocked_on == "a"
    assert site.submitted == ["a"]
    assert site.screenshots == ["a_screenshot.png"]


def test_stops_after_too_many_rejections_in_row():
    site = FakeSite({c: SubmitResult(CodeStatus.REJECTED, "?") for c in "abcde"})
    summary = add_codes(site, list("abcde"), Path("shots"), sleep=lambda s: None,
                        rng=random.Random(1), max_rejections_in_row=3)
    assert site.submitted == ["a", "b", "c"]
    assert summary.rejected == ["a", "b", "c"]
    assert summary.aborted is not None


def test_added_code_resets_rejection_counter():
    results = {"a": SubmitResult(CodeStatus.REJECTED, "?"), "b": SubmitResult(CodeStatus.REJECTED, "?"),
               "c": SubmitResult(CodeStatus.ADDED, "ok", "1"),
               "d": SubmitResult(CodeStatus.REJECTED, "?"), "e": SubmitResult(CodeStatus.REJECTED, "?")}
    site = FakeSite(results)
    summary = add_codes(site, list("abcde"), Path("shots"), sleep=lambda s: None,
                        rng=random.Random(1), max_rejections_in_row=3)
    assert site.submitted == list("abcde")
    assert summary.aborted is None


def test_zero_disables_rejection_limit():
    site = FakeSite({c: SubmitResult(CodeStatus.REJECTED, "?") for c in "abcde"})
    summary = add_codes(site, list("abcde"), Path("shots"), sleep=lambda s: None,
                        rng=random.Random(1), max_rejections_in_row=0)
    assert site.submitted == list("abcde")
    assert summary.aborted is None


def test_browser_error_keeps_partial_summary():
    class BrokenSite(FakeSite):
        def submit_code(self, code):
            if code == "b":
                raise TimeoutError("popup się nie pojawił")
            return super().submit_code(code)

    site = BrokenSite({"a": SubmitResult(CodeStatus.ADDED, "ok", "15")})
    summary, _ = run(site, ["a", "b", "c"])
    assert summary.added == ["a"]
    assert summary.points == "15"
    assert summary.aborted is not None and "TimeoutError" in summary.aborted
