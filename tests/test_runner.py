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
    # zrzut przed zamknięciem popupu, popup zamykany po każdym kodzie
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
