from woah.__main__ import main


def test_dry_run_does_not_need_browser(tmp_path, caplog):
    codes = tmp_path / "codes.txt"
    codes.write_text("h8f4pk911rh1...ShortCode\n183v31j8p7tn\n", encoding="utf-8")
    rc = main(["--codes", str(codes), "--log-file", str(tmp_path / "w.log"), "--dry-run"])
    assert rc == 0
    assert "Do dodania: 2" in caplog.text
