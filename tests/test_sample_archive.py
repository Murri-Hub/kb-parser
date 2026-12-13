"""End-to-end checks against the archive shipped with the repository.

The archive is generated (see ``scripts/generate_sample_archive.py``), so these
tests never mention a word or a date of its documents: they check structure and
properties, and take any word they need from the archive itself.
"""

import re
import unicodedata
from pathlib import Path

import pytest

from kb_parser import KnowledgeBase
from kb_parser.text_utils import fold_text

ISO_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")


@pytest.fixture(scope="module")
def kb(sample_archive):
    base = KnowledgeBase()
    base.ingest_directory(sample_archive)
    return base


def document_starting_with(kb, prefix):
    """The only document whose path starts with ``prefix`` (names containing a date vary)."""
    matches = [doc for doc in kb if doc.path.startswith(prefix)]
    assert len(matches) == 1
    return matches[0]


def a_word_of(text):
    """The first word of at least four letters in ``text``."""
    return re.search(r"[^\W\d_]{4,}", text).group()


def test_counts(kb):
    report = kb.ingestion_report()
    assert report.processed == 15
    assert report.skipped_count == 8
    assert report.skipped_by_category() == {
        "empty_content": 3, "unsupported_format": 3, "corrupted_content": 2,
    }
    assert kb.statistics()["documents_by_format"] == {"txt": 6, "md": 5, "csv": 4}


def test_every_problem_file_has_the_expected_reason(kb):
    reasons = {s.path: s.category for s in kb.skipped}
    assert reasons["varie/vuoto.txt"] == "empty_content"
    assert reasons["varie/solo_spazi.txt"] == "empty_content"
    assert reasons["dati/solo_intestazione.csv"] == "empty_content"
    assert reasons["varie/dump_corrotto.txt"] == "corrupted_content"
    assert reasons["dati/export_corrotto.csv"] == "corrupted_content"
    assert reasons["varie/scheda_prodotto.pdf"] == "unsupported_format"
    assert reasons["varie/backup_vecchio.xyz"] == "unsupported_format"
    assert reasons["varie/promemoria_senza_estensione"] == "unsupported_format"


def test_weird_characters_are_normalized(kb):
    doc = kb.get("varie/caratteri_strani.txt")
    for bad in ("​", "\x07", " ", "­", "﻿", "\r"):
        assert bad not in doc.content
    assert unicodedata.is_normalized("NFC", doc.content)
    assert "🚀" in doc.content and "日本語のメモ" in doc.content

    # an accent-insensitive search must find the document through one of its accented words
    accented = next(w for w in doc.content.split()
                    if fold_text(w).isascii() and fold_text(w) != w.casefold())
    plain = re.sub(r"\W", "", fold_text(accented))
    assert doc.path in [hit.document.path for hit in kb.search(plain, scope="content")]


def test_long_file_is_handled_and_searchable_to_the_end(kb):
    doc = kb.get("varie/manuale_operativo_lungo.txt")
    assert doc.word_count > 40_000
    assert len(doc.excerpt) < 250
    assert kb.statistics()["longest_documents"][0]["path"] == doc.path
    last_word = re.sub(r"\W", "", fold_text(doc.content.split()[-1]))
    assert doc.path in [hit.document.path for hit in kb.search(last_word, scope="content")]


def test_fallback_encoding_and_irregular_csv_are_flagged(kb):
    printer = kb.get("schede_tecniche/scheda_stampante_reparto.txt")
    assert printer.metadata["encoding"] == "cp1252" and printer.metadata["warnings"]
    assert "€" in printer.content
    orders = kb.get("dati/ordini_irregolari.csv")
    assert orders.metadata["irregular_rows"] == 3 and orders.metadata["warnings"]
    draft = kb.get("verbali/bozza_policy_smart_working.md")
    assert "never closed" in draft.metadata["warnings"][0]
    assert {d.path for d in kb if d.metadata.get("warnings")} == {printer.path, orders.path, draft.path}


def test_dates_come_from_the_expected_place(kb):
    for path in ("procedure/backup_server.txt", "procedure/linee_guida_sicurezza.md",
                 "verbali/nota_ferie_estive.txt", "varie/caratteri_strani.txt",
                 "dati/registro_interventi.csv", "schede_tecniche/inventario_hardware.csv"):
        doc = kb.get(path)
        assert doc.metadata["date_source"] == "content", path
        assert ISO_DATE.fullmatch(doc.date), path

    release = document_starting_with(kb, "verbali/note_release_")
    assert release.metadata["date_source"] == "filename"
    assert release.date == ISO_DATE.search(release.path).group()

    # The minutes also have a date in their name, but the date written inside wins.
    minutes = document_starting_with(kb, "verbali/verbale_riunione_")
    assert minutes.metadata["date_source"] == "content"

    for path in ("procedure/accesso_vpn_faq.md", "verbali/appunti_senza_titolo.md",
                 "schede_tecniche/contatti_fornitori.csv"):
        assert kb.get(path).date is None, path


def test_save_reload_gives_identical_behaviour(kb, tmp_path):
    kb.save(tmp_path / "index.json")
    loaded = KnowledgeBase.load(tmp_path / "index.json")
    assert loaded.documents == kb.documents
    assert loaded.skipped == kb.skipped
    word = a_word_of(kb.get("procedure/backup_server.txt").title)
    assert [h.document.path for h in loaded.search(word)] == [h.document.path for h in kb.search(word)]
