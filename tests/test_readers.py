from pathlib import Path

import pytest

from kb_parser import (
    BaseReader, CorruptedDocumentError, CsvReader, EmptyDocumentError, FileTooLargeError,
    MarkdownReader, ParsedContent, TextReader, UnreadableFileError, UnsupportedFormatError,
)


def write(tmp_path: Path, name: str, content, encoding="utf-8") -> Path:
    path = tmp_path / name
    path.write_bytes(content if isinstance(content, bytes) else content.encode(encoding))
    return path


# -- registry ---------------------------------------------------------------

def test_reader_is_chosen_by_extension_case_insensitively(tmp_path):
    assert isinstance(BaseReader.for_path(Path("a.TXT")), TextReader)
    assert isinstance(BaseReader.for_path(Path("a.markdown")), MarkdownReader)
    assert isinstance(BaseReader.for_path(Path("a.csv")), CsvReader)


@pytest.mark.parametrize("name", ["a.pdf", "noextension", "archive.tar.gz"])
def test_unsupported_extensions_raise(name):
    with pytest.raises(UnsupportedFormatError):
        BaseReader.for_path(Path(name))


def test_adding_a_format_needs_only_one_new_class(tmp_path):
    class LogReader(BaseReader):
        format_name = "log"
        extensions = (".log",)

        def parse(self, text, path):
            return ParsedContent(title="Log file", body=text)

    try:
        doc = BaseReader.for_path(Path("x.log")).read(write(tmp_path, "x.log", "line one\nline two"))
        assert doc.source_format == "log" and doc.word_count == 4
    finally:
        BaseReader.unregister(LogReader)
    with pytest.raises(UnsupportedFormatError):
        BaseReader.for_path(Path("x.log"))


def test_duplicate_extension_is_refused():
    with pytest.raises(ValueError):
        class Clash(BaseReader):
            format_name = "clash"
            extensions = (".txt",)

            def parse(self, text, path):
                return ParsedContent(body=text)


# -- common behaviour ---------------------------------------------------------

def test_missing_file_is_unreadable(tmp_path):
    with pytest.raises(UnreadableFileError):
        TextReader().read(tmp_path / "ghost.txt")


def test_directory_named_like_a_file_is_unreadable(tmp_path):
    (tmp_path / "folder.txt").mkdir()
    with pytest.raises(UnreadableFileError):
        TextReader().read(tmp_path / "folder.txt")


def test_oversized_file_is_refused(tmp_path):
    class TinyReader(TextReader):
        max_file_size = 10

    with pytest.raises(FileTooLargeError):
        TinyReader().read(write(tmp_path, "big.txt", "x" * 100))


def test_binary_and_empty_files(tmp_path):
    with pytest.raises(CorruptedDocumentError):
        TextReader().read(write(tmp_path, "bin.txt", b"\x00\x01\x02" * 30))
    with pytest.raises(EmptyDocumentError):
        TextReader().read(write(tmp_path, "empty.txt", b""))
    with pytest.raises(EmptyDocumentError):
        TextReader().read(write(tmp_path, "blank.txt", "  \n\t\n"))


def test_cp1252_fallback_is_flagged(tmp_path):
    doc = TextReader().read(write(tmp_path, "old.txt", "Prezzo: 5 € — è già così", encoding="cp1252"))
    assert "è già così" in doc.content
    assert doc.metadata["encoding"] == "cp1252"
    assert doc.metadata["warnings"]


def test_utf16_with_bom_is_decoded(tmp_path):
    doc = TextReader().read(write(tmp_path, "u16.txt", "Titolo con accento è".encode("utf-16")))
    assert doc.metadata["encoding"] == "utf-16" and "è" in doc.content


def test_document_path_is_relative_to_root(tmp_path):
    sub = tmp_path / "a" / "b"
    sub.mkdir(parents=True)
    doc = TextReader().read(write(sub, "n.txt", "hello"), root=tmp_path)
    assert doc.path == "a/b/n.txt"


# -- txt ------------------------------------------------------------------------

def test_txt_labelled_title_and_date(tmp_path):
    doc = TextReader().read(write(tmp_path, "x.txt", "Titolo: Verbale\nData: 20 maggio 2024\n\nCorpo"))
    assert (doc.title, doc.date, doc.metadata["date_source"]) == ("Verbale", "2024-05-20", "content")


def test_txt_first_line_title_and_filename_date(tmp_path):
    doc = TextReader().read(write(tmp_path, "report_2023-11-30.txt", "Prima riga\naltro testo"))
    assert doc.title == "Prima riga"
    assert (doc.date, doc.metadata["date_source"]) == ("2023-11-30", "filename")


def test_txt_long_first_line_falls_back_on_file_name(tmp_path):
    doc = TextReader().read(write(tmp_path, "mio_file_di_prova.txt", "parola " * 60))
    assert doc.title == "Mio file di prova"


# -- markdown ----------------------------------------------------------------------

def test_markdown_front_matter_and_syntax_stripping(tmp_path):
    text = '---\ntitle: "Guida"\ndate: 2024-01-15\n---\n# Altro titolo\n\nTesto **forte**, [link](http://x.y) e `codice`.\n'
    doc = MarkdownReader().read(write(tmp_path, "g.md", text))
    assert doc.title == "Guida" and doc.date == "2024-01-15"
    assert "Testo forte, link e codice." in doc.content
    assert "http://x.y" not in doc.content and "**" not in doc.content


def test_markdown_heading_title_without_front_matter(tmp_path):
    doc = MarkdownReader().read(write(tmp_path, "h.md", "intro\n\n## Il vero titolo\n\ntesto"))
    assert doc.title == "Il vero titolo"


def test_markdown_unclosed_front_matter_is_kept_with_warning(tmp_path):
    doc = MarkdownReader().read(write(tmp_path, "b.md", "---\ntitle: X\n\n# Heading\n\ntext"))
    assert "never closed" in doc.metadata["warnings"][0]
    assert "text" in doc.content


def test_markdown_horizontal_rule_is_not_front_matter(tmp_path):
    doc = MarkdownReader().read(write(tmp_path, "r.md", "---\nUna frase normale.\n---\nAltro testo."))
    assert "Una frase normale." in doc.content and "warnings" not in doc.metadata


# -- csv ---------------------------------------------------------------------------

def test_csv_semicolon_delimiter_and_date_column(tmp_path):
    doc = CsvReader().read(write(tmp_path, "d.csv", "nome;data_nascita\nAnna;01/02/2000\nLuca;03/04/1999\n"))
    assert doc.metadata["delimiter"] == ";" and doc.metadata["rows"] == 2
    assert doc.date == "2000-02-01"
    assert "nome: Anna" in doc.content


def test_csv_irregular_rows_are_kept_and_counted(tmp_path):
    doc = CsvReader().read(write(tmp_path, "i.csv", "a,b,c\n1,2\n1,2,3,4\n5,6,7\n"))
    assert doc.metadata["irregular_rows"] == 2
    assert "column_4: 4" in doc.content


def test_csv_header_only_and_unbalanced_quotes_are_rejected(tmp_path):
    with pytest.raises(EmptyDocumentError):
        CsvReader().read(write(tmp_path, "h.csv", "a,b,c\n"))
    with pytest.raises(CorruptedDocumentError):
        CsvReader().read(write(tmp_path, "q.csv", 'a,b\n1,"never closed\n2,3\n'))


def test_csv_quoted_newlines_stay_in_one_row(tmp_path):
    doc = CsvReader().read(write(tmp_path, "n.csv", 'a,b\n1,"two\nlines"\n'))
    assert doc.metadata["rows"] == 1


def test_redefining_the_same_class_replaces_it():
    """Re-running a notebook cell must not fail with 'extension already handled'."""
    def define():
        class NotebookReader(BaseReader):
            format_name = "nb"
            extensions = (".nbx",)

            def parse(self, text, path):
                return ParsedContent(body=text)
        return NotebookReader

    first = define()
    second = define()
    try:
        assert type(BaseReader.for_path(Path("a.nbx"))) is second
    finally:
        BaseReader.unregister(first)
        BaseReader.unregister(second)
