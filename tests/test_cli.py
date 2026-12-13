import re
from pathlib import Path

import pytest

from kb_parser import KnowledgeBase
from kb_parser.cli import main


@pytest.fixture()
def built_index(sample_archive, tmp_path, capsys):
    index = tmp_path / "idx.json"
    assert main(["build", str(sample_archive), "-o", str(index), "-q"]) == 0
    capsys.readouterr()
    return str(index)


def test_build_prints_summary_and_saves_index(sample_archive, tmp_path, capsys):
    index = tmp_path / "idx.json"
    assert main(["build", str(sample_archive), "-o", str(index)]) == 0
    captured = capsys.readouterr()
    assert "Documents processed: 15" in captured.out and "Documents skipped  : 8" in captured.out
    assert "[SKIP] Skipped varie/vuoto.txt" in captured.err
    assert index.exists()


def test_list_filter_search_stats_skipped_show(built_index, capsys):
    assert main(["list", "-i", built_index, "--sort", "words", "--reverse"]) == 0
    assert "manuale_operativo_lungo" in capsys.readouterr().out.splitlines()[2]
    assert main(["filter", "csv", "-i", built_index]) == 0
    assert "4 document(s)" in capsys.readouterr().out
    faq = KnowledgeBase.load(Path(built_index)).get("procedure/accesso_vpn_faq.md")
    word = re.search(r"[^\W\d_]{4,}", faq.title).group()       # a word taken from the generated title
    assert main(["search", word, "-i", built_index, "--scope", "title"]) == 0
    assert "accesso_vpn_faq.md" in capsys.readouterr().out
    assert main(["search", "zzzzzz", "-i", built_index]) == 0
    assert "No documents match" in capsys.readouterr().out
    assert main(["stats", "-i", built_index]) == 0
    assert "Documents by format" in capsys.readouterr().out
    assert main(["skipped", "-i", built_index]) == 0
    assert "varie/dump_corrotto.txt" in capsys.readouterr().out
    backup = KnowledgeBase.load(Path(built_index)).get("procedure/backup_server.txt")
    assert main(["show", "procedure/backup_server.txt", "-i", built_index]) == 0
    assert backup.title in capsys.readouterr().out


def test_errors_give_exit_code_1_and_a_message(built_index, tmp_path, capsys):
    assert main(["list", "-i", str(tmp_path / "missing.json")]) == 1
    assert "not found" in capsys.readouterr().err
    assert main(["show", "nope.txt", "-i", built_index]) == 1
    assert "No document" in capsys.readouterr().err
    assert main(["search", "   ", "-i", built_index]) == 1
    assert main(["build", str(tmp_path / "ghost"), "-o", str(tmp_path / "x.json")]) == 1
    capsys.readouterr()
