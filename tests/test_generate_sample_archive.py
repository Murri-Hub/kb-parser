"""Tests for ``scripts/generate_sample_archive.py``.

The generator needs Faker, which the package itself does not use, so these tests
are skipped when Faker is not installed.  They generate fresh archives with
several seeds and check that the parser always behaves as designed.  No word of
any document is written here.
"""

import importlib.util
import re
import sys
import unicodedata
from pathlib import Path

import pytest

pytest.importorskip("faker")

from kb_parser import KnowledgeBase  # noqa: E402
from kb_parser.text_utils import fold_text  # noqa: E402

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "generate_sample_archive.py"
SEEDS = [1, 7, 99, 2024]


@pytest.fixture(scope="module")
def generator():
    """The generator script, imported from its path (``scripts`` is not a package)."""
    spec = importlib.util.spec_from_file_location("generate_sample_archive", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    yield module
    sys.modules.pop(spec.name, None)


def read_all(folder: Path) -> dict:
    """Map every file of ``folder`` (relative path) to its bytes."""
    return {p.relative_to(folder).as_posix(): p.read_bytes() for p in folder.rglob("*") if p.is_file()}


@pytest.fixture(params=SEEDS)
def built(request, generator, tmp_path):
    """A freshly generated archive and the index the parser builds from it."""
    generator.generate(tmp_path, seed=request.param)
    kb = KnowledgeBase()
    report = kb.ingest_directory(tmp_path)
    return kb, report


def test_same_seed_gives_identical_files(generator, tmp_path):
    generator.generate(tmp_path / "a", seed=5)
    generator.generate(tmp_path / "b", seed=5)
    assert read_all(tmp_path / "a") == read_all(tmp_path / "b")


def test_different_seeds_give_different_content(generator, tmp_path):
    generator.generate(tmp_path / "a", seed=5)
    generator.generate(tmp_path / "b", seed=6)
    first, second = read_all(tmp_path / "a"), read_all(tmp_path / "b")
    assert first.keys() == second.keys()
    assert first["procedure/backup_server.txt"] != second["procedure/backup_server.txt"]


def test_counts_and_reasons_are_the_same_for_every_seed(built):
    kb, report = built
    assert report.total_files == 23
    assert report.processed == 15
    assert report.skipped_by_category() == {
        "empty_content": 3, "unsupported_format": 3, "corrupted_content": 2,
    }


def test_dates_are_found_where_they_are_expected(built):
    kb, _ = built
    for path in ("procedure/backup_server.txt", "procedure/linee_guida_sicurezza.md",
                 "verbali/verbale_riunione_2024-05-20.txt", "verbali/nota_ferie_estive.txt",
                 "schede_tecniche/inventario_hardware.csv", "dati/registro_interventi.csv",
                 "varie/caratteri_strani.txt"):
        doc = kb.get(path)
        assert doc.date is not None and doc.metadata["date_source"] == "content", path
    release = kb.get("verbali/note_release_2024-07-02.md")
    assert (release.date, release.metadata["date_source"]) == ("2024-07-02", "filename")
    for path in ("procedure/accesso_vpn_faq.md", "verbali/appunti_senza_titolo.md",
                 "schede_tecniche/contatti_fornitori.csv"):
        assert kb.get(path).date is None, path


def test_defects_are_reported_as_warnings_not_errors(built):
    kb, _ = built
    assert {doc.path for doc in kb if doc.metadata.get("warnings")} == {
        "schede_tecniche/scheda_stampante_reparto.txt",
        "dati/ordini_irregolari.csv",
        "verbali/bozza_policy_smart_working.md",
    }
    assert kb.get("dati/ordini_irregolari.csv").metadata["irregular_rows"] == 3
    assert kb.get("schede_tecniche/scheda_stampante_reparto.txt").metadata["encoding"] == "cp1252"


def test_weird_characters_are_removed_and_accents_still_match(built):
    kb, _ = built
    doc = kb.get("varie/caratteri_strani.txt")
    for invisible in ("​", "­", " ", "\x07", "﻿", "\r"):
        assert invisible not in doc.content
    assert unicodedata.is_normalized("NFC", doc.content)
    accented = next(w for w in doc.content.split() if w.isalpha() and not w.isascii())
    plain = fold_text(accented)
    assert doc.path in [hit.document.path for hit in kb.search(plain)]


def test_long_file_is_long_and_searchable_to_the_end(built):
    kb, _ = built
    doc = kb.get("varie/manuale_operativo_lungo.txt")
    assert doc.word_count > 40_000
    last_word = re.findall(r"[^\W\d_]+", doc.content)[-1]
    assert doc.path in [hit.document.path for hit in kb.search(last_word)]


def test_generated_addresses_use_the_reserved_example_domain(generator, tmp_path):
    generator.generate(tmp_path, seed=3)
    text = (tmp_path / "schede_tecniche" / "contatti_fornitori.csv").read_text(encoding="utf-8")
    domains = re.findall(r"@([\w.-]+)", text)
    assert domains and all(domain.endswith(".example") for domain in domains)
