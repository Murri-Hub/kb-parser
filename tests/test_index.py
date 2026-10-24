import json
from pathlib import Path

import pytest

from kb_parser import (
    Document, DocumentNotFoundError, IndexFileError, IndexFormatError, KnowledgeBase,
    UnreadableFileError,
)


def test_ingest_reports_processed_and_skipped_without_stopping(messy_dir):
    kb = KnowledgeBase()
    report = kb.ingest_directory(messy_dir)
    assert report.processed == 4  # good, notes, table, sub/deep
    assert report.skipped_by_category() == {
        "empty_content": 1, "corrupted_content": 1, "unsupported_format": 1,
    }
    assert report.total_files == 7
    assert ".hidden.txt" not in kb and not any(".hidden" in s.path for s in kb.skipped)
    assert "sub/deep.txt" in kb


def test_non_recursive_ingestion_ignores_subfolders(messy_dir):
    kb = KnowledgeBase()
    kb.ingest_directory(messy_dir, recursive=False)
    assert "sub/deep.txt" not in kb


def test_ingest_missing_directory_raises(tmp_path):
    with pytest.raises(UnreadableFileError):
        KnowledgeBase().ingest_directory(tmp_path / "nope")


def test_unexpected_reader_bug_is_contained(messy_dir, monkeypatch):
    from kb_parser import readers

    original = readers.TextReader.read

    def flaky(self, path, root=None):
        if path.name == "good.txt":
            raise RuntimeError("boom")
        return original(self, path, root)

    monkeypatch.setattr(readers.TextReader, "read", flaky)
    kb = KnowledgeBase()
    report = kb.ingest_directory(messy_dir)
    assert any(s.category == "unexpected_error" and s.path == "good.txt" for s in report.skipped)
    assert "sub/deep.txt" in kb


def test_search_is_case_and_accent_insensitive_and_ranks_title_first(messy_dir):
    kb = KnowledgeBase()
    kb.ingest_directory(messy_dir)
    kb.add_document(Document.create("x/backup.txt", "Backup procedure", "txt", "Perché serve."))
    paths = [h.document.path for h in kb.search("BACKUP")]
    assert paths[0] == "x/backup.txt"  # title match outranks content matches
    assert {"good.txt", "notes.md", "sub/deep.txt"} <= set(paths)
    assert [h.document.path for h in kb.search("perche", scope="content")] == ["x/backup.txt"]


def test_search_scopes_and_multiple_terms(messy_dir):
    kb = KnowledgeBase()
    kb.ingest_directory(messy_dir)
    assert [h.document.path for h in kb.search("notes", scope="title")] == ["notes.md"]
    assert kb.search("discuss", scope="title") == []
    assert [h.document.path for h in kb.search("discuss", scope="content")] == ["notes.md"]
    assert [h.document.path for h in kb.search("deep backups")] == ["sub/deep.txt"]
    assert kb.search("backups", source_format="md")[0].document.path == "notes.md"
    assert len(kb.search("backups", limit=1)) == 1


def test_search_validates_input(messy_dir):
    kb = KnowledgeBase()
    with pytest.raises(ValueError):
        kb.search("   ")
    with pytest.raises(ValueError):
        kb.search("x", scope="nowhere")


def test_filter_list_and_get(messy_dir):
    kb = KnowledgeBase()
    kb.ingest_directory(messy_dir)
    assert [d.path for d in kb.filter_by_format("TXT")] == ["good.txt", "sub/deep.txt"]
    assert [d.path for d in kb.filter_by_format(".csv")] == ["table.csv"]
    assert kb.filter_by_format("pdf") == []
    assert kb.formats() == ["csv", "md", "txt"]
    assert kb.get("notes.md").title == "Notes"
    with pytest.raises(DocumentNotFoundError):
        kb.get("missing.txt")
    by_words = kb.list_documents(sort_by="words", reverse=True)
    assert by_words[0].word_count >= by_words[-1].word_count
    dated = kb.list_documents(sort_by="date")
    assert dated[0].date == "2024-03-04" and dated[-1].date is None
    with pytest.raises(ValueError):
        kb.list_documents(sort_by="colour")


def test_statistics(messy_dir):
    kb = KnowledgeBase()
    kb.ingest_directory(messy_dir)
    stats = kb.statistics(top=2)
    assert stats["total_documents"] == 4
    assert stats["documents_by_format"] == {"txt": 2, "md": 1, "csv": 1}
    assert len(stats["longest_documents"]) == 2
    assert stats["documents_with_date"] == 1 and stats["date_range"] == ["2024-03-04", "2024-03-04"]
    assert stats["skipped_files"] == 3
    assert KnowledgeBase().statistics()["total_documents"] == 0


def test_save_and_load_roundtrip_behaves_the_same(messy_dir, tmp_path):
    kb = KnowledgeBase()
    kb.ingest_directory(messy_dir)
    target = tmp_path / "out" / "index.json"
    kb.save(target)
    assert not target.with_name("index.json.tmp").exists()

    data = json.loads(target.read_text(encoding="utf-8"))  # readable JSON
    assert data["format_version"] == 1 and len(data["documents"]) == 4

    loaded = KnowledgeBase.load(target)
    assert loaded.documents == kb.documents
    assert loaded.skipped == kb.skipped
    assert loaded.root == kb.root
    assert [h.document.path for h in loaded.search("backups")] == [h.document.path for h in kb.search("backups")]
    assert loaded.statistics() == kb.statistics()
    assert loaded.ingestion_report().format_summary() == kb.ingestion_report().format_summary()


def test_load_rejects_bad_files(tmp_path):
    with pytest.raises(IndexFileError):
        KnowledgeBase.load(tmp_path / "missing.json")
    broken = tmp_path / "broken.json"
    broken.write_text("{not json", encoding="utf-8")
    with pytest.raises(IndexFormatError):
        KnowledgeBase.load(broken)
    for payload in ([], {"format_version": 99, "documents": []}, {"format_version": 1, "documents": [{}]},
                    {"format_version": 1, "documents": "x"}):
        broken.write_text(json.dumps(payload), encoding="utf-8")
        with pytest.raises(IndexFormatError):
            KnowledgeBase.load(broken)


def test_reingesting_replaces_instead_of_duplicating(messy_dir):
    kb = KnowledgeBase()
    kb.ingest_directory(messy_dir)
    kb.ingest_directory(messy_dir)
    assert len(kb) == 4 and len(kb.skipped) == 3
