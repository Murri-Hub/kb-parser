from kb_parser.text_utils import (
    count_words, fold_text, make_excerpt, normalize_text, parse_date,
)


def test_normalize_removes_invisible_and_control_characters():
    raw = "ri​unione\x07 con spazi\t\ttab\r\nfine"
    assert normalize_text(raw) == "riunione con spazi tab\nfine"


def test_normalize_composes_accents_and_collapses_blank_lines():
    assert normalize_text("perché\n\n\n\n\nok") == "perché\n\nok"


def test_normalize_is_idempotent():
    once = normalize_text("  a ​ b \r\n\r\n\r\n\r\n c  ")
    assert normalize_text(once) == once


def test_count_words_treats_apostrophes_and_hyphens_as_inside_words():
    assert count_words("l'azienda usa l'e-mail, non il fax") == 6
    assert count_words("") == 0


def test_excerpt_is_cut_on_word_boundary():
    text = "parola " * 100
    excerpt = make_excerpt(text, 30)
    assert excerpt.endswith("...") and len(excerpt) <= 33
    assert make_excerpt("short text") == "short text"


def test_fold_text_ignores_case_and_accents():
    assert fold_text("Perché PIÙ") == "perche piu"


def test_parse_date_formats():
    assert parse_date("2024-03-12") == "2024-03-12"
    assert parse_date("12/03/2024") == "2024-03-12"
    assert parse_date("3 giugno 2024") == "2024-06-03"
    assert parse_date("March 5, 2024") is None  # month-first prose is not supported
    assert parse_date("5 March 2024") == "2024-03-05"


def test_parse_date_rejects_impossible_dates():
    assert parse_date("31/02/2024") is None
    assert parse_date("0000-00-00") is None
    assert parse_date("nessuna data qui") is None
