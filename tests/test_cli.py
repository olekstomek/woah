import logging

from woah.__main__ import main


def test_dry_run_does_not_need_browser(tmp_path, caplog):
    codes = tmp_path / "codes.txt"
    codes.write_text("h8f4pk911rh1...ShortCode\n183v31j8p7tn\n", encoding="utf-8")
    rc = main(["--codes", str(codes), "--log-file", str(tmp_path / "w.log"), "--dry-run"])
    assert rc == 0
    assert "Do dodania: 2" in caplog.text


def test_missing_codes_file_gives_clear_error(tmp_path, caplog):
    rc = main(["--codes", str(tmp_path / "nope.txt"), "--log-file", str(tmp_path / "w.log"), "--dry-run"])
    assert rc == 4
    assert "Nie mogę wczytać pliku z kodami" in caplog.text


def test_logging_handlers_do_not_leak_between_runs(tmp_path):
    codes = tmp_path / "codes.txt"
    codes.write_text("183v31j8p7tn\n", encoding="utf-8")
    for i in range(3):
        main(["--codes", str(codes), "--log-file", str(tmp_path / f"w{i}.log"), "--dry-run"])
    assert logging.getLogger("woah").handlers == []
    # Each run writes only to its own file, without duplicated lines from earlier runs.
    assert (tmp_path / "w2.log").read_text(encoding="utf-8").count("Do dodania") == 1
