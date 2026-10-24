import pytest

from kb_parser import Document, EmptyDocumentError, IndexFormatError


def test_create_computes_derived_fields():
    doc = Document.create("a/b.txt", "  My\ntitle ", "txt", "one two  three\n\n\n\nfour", date="2024-01-02")
    assert doc.title == "My title"
    assert doc.word_count == 4
    assert doc.excerpt.startswith("one two three")
    assert doc.file_name == "b.txt"


def test_create_rejects_empty_content():
    with pytest.raises(EmptyDocumentError):
        Document.create("x.txt", "t", "txt", " \n\t ")


def test_invalid_date_is_dropped_instead_of_stored():
    doc = Document.create("x.txt", "t", "txt", "hello", date="not-a-date")
    assert doc.date is None


def test_to_dict_from_dict_roundtrip():
    doc = Document.create("x.md", "T", "md", "hello world", date="2024-05-06", metadata={"k": [1, 2]})
    assert Document.from_dict(doc.to_dict()) == doc


@pytest.mark.parametrize("broken", [
    {},
    {"path": "p", "title": "t", "source_format": "txt", "content": "c", "excerpt": "e", "word_count": "3"},
    {"path": "p", "title": "t", "source_format": "txt", "content": "c", "excerpt": "e", "word_count": 1, "date": "xx"},
    "not a dict",
])
def test_from_dict_rejects_malformed_entries(broken):
    with pytest.raises(IndexFormatError):
        Document.from_dict(broken)
