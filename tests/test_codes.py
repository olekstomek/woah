from woah.codes import parse_codes, split_codes, validate_code


def test_split_mixes_separator_and_newlines():
    text = "aaaaaaaaaaaa...bbbbbbbbbbbb\r\ncccccccccccc\n...dddddddddddd...\n"
    assert split_codes(text, "...") == ["aaaaaaaaaaaa", "bbbbbbbbbbbb", "cccccccccccc", "dddddddddddd"]


def test_old_script_glued_lines_without_separator():
    # The old script did replace('\n', '') before split, so two codes got glued into one 24-character code.
    assert split_codes("aaaaaaaaaaaa\nbbbbbbbbbbbb", "...") == ["aaaaaaaaaaaa", "bbbbbbbbbbbb"]


def test_validate():
    assert validate_code("h8f4pk911rh1") is None
    assert "13" in validate_code("9rx817173m11e")
    assert "characters other than" in validate_code("abdfew@#$%ba")
    # isalnum() in the old script accepted non-ASCII letters
    assert "ążźćęółśńxyz".isalnum()
    assert validate_code("ążźćęółśńxyz") is not None


def test_parse_dedupes_and_keeps_order():
    parsed = parse_codes("h8f4pk911rh1...ShortCode...h8f4pk911rh1...183v31j8p7tn", "...")
    assert parsed.valid == ["h8f4pk911rh1", "183v31j8p7tn"]
    assert parsed.duplicates == ["h8f4pk911rh1"]
    assert [r.code for r in parsed.rejected] == ["ShortCode"]


def test_duplicates_ignore_case():
    parsed = parse_codes("h8f4pk911rh1 H8F4PK911RH1", "...")
    assert parsed.valid == ["h8f4pk911rh1"]
    assert parsed.duplicates == ["H8F4PK911RH1"]
