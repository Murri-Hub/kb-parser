"""End-to-end checks against the archive shipped with the repository."""

import pytest

from kb_parser import KnowledgeBase


@pytest.fixture(scope="module")
def kb(sample_archive):
    base = KnowledgeBase()
    base.ingest_directory(sample_archive)
    return base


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
    assert doc.title == "Qualità e perché: note su caratteri speciali"
    for bad in ("​", "\x07", " ", "­", "﻿", "\r"):
        assert bad not in doc.content
    assert "riunione" in doc.content and "🚀" in doc.content
    assert [h.document.path for h in kb.search("perche", scope="title")] == ["varie/caratteri_strani.txt"]


def test_long_file_is_handled_and_searchable_deep_inside(kb):
    doc = kb.get("varie/manuale_operativo_lungo.txt")
    assert doc.word_count > 40_000
    assert len(doc.excerpt) < 250
    assert kb.statistics()["longest_documents"][0]["path"] == doc.path
    assert [h.document.path for h in kb.search("valvola di sfiato secondaria")] == [doc.path]


def test_fallback_encoding_and_irregular_csv_are_flagged(kb):
    assert kb.get("schede_tecniche/scheda_stampante_reparto.txt").metadata["encoding"] == "cp1252"
    assert "€" in kb.get("schede_tecniche/scheda_stampante_reparto.txt").content
    assert kb.get("dati/ordini_irregolari.csv").metadata["irregular_rows"] == 3


def test_dates_from_content_front_matter_and_filename(kb):
    assert kb.get("procedure/backup_server.txt").date == "2024-03-12"
    assert kb.get("procedure/linee_guida_sicurezza.md").date == "2024-01-15"
    assert kb.get("verbali/note_release_2024-07-02.md").metadata["date_source"] == "filename"
    assert kb.get("procedure/accesso_vpn_faq.md").date is None


def test_save_reload_gives_identical_behaviour(kb, tmp_path):
    kb.save(tmp_path / "index.json")
    loaded = KnowledgeBase.load(tmp_path / "index.json")
    assert loaded.documents == kb.documents
    assert loaded.skipped == kb.skipped
    assert [h.document.path for h in loaded.search("vpn")] == [h.document.path for h in kb.search("vpn")]
