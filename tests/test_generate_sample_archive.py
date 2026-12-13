"""Tests for ``scripts/generate_sample_archive.py``.

The generator needs Faker, which is not a dependency of the package itself, so
the whole module is skipped when Faker is not installed.

The generator returns a *manifest*: for every file, what the parser is expected
to find (title, date and where it comes from) or why the file must be skipped.
These tests run the real parser on freshly generated archives and compare it
with that manifest, for several seeds.  No word of any document is hard-coded.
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
    sys.modules[spec.name] = module        # dataclasses look their own module up here
    try:
        spec.loader.exec_module(module)
        yield module
    finally:
        sys.modules.pop(spec.name, None)


def snapshot(folder: Path) -> dict:
    """Map every file of ``folder`` (relative path) to its bytes."""
    return {p.relative_to(folder).as_posix(): p.read_bytes() for p in folder.rglob("*") if p.is_file()}


@pytest.fixture(params=SEEDS)
def built(request, generator, tmp_path):
    """A freshly generated archive, its manifest and the index the parser builds from it."""
    manifest = generator.generate(tmp_path, seed=request.param)
    kb = KnowledgeBase()
    report = kb.ingest_directory(tmp_path)
    return manifest, kb, report


def test_same_seed_gives_identical_files(generator, tmp_path):
    generator.generate(tmp_path / "a", seed=5)
    generator.generate(tmp_path / "b", seed=5)
    assert snapshot(tmp_path / "a") == snapshot(tmp_path / "b")


def test_different_seeds_give_different_content(generator, tmp_path):
    generator.generate(tmp_path / "a", seed=5)
    generator.generate(tmp_path / "b", seed=6)
    first, second = snapshot(tmp_path / "a"), snapshot(tmp_path / "b")
    assert first["procedure/backup_server.txt"] != second["procedure/backup_server.txt"]


def test_the_table_of_specs_describes_every_file(generator, tmp_path):
    manifest = generator.generate(tmp_path)
    assert len(manifest) == len(generator.SPECS) == 23
    assert {entry.path for entry in manifest} == set(snapshot(tmp_path))
    assert sum(1 for entry in manifest if entry.category is None) == 15


def test_parser_agrees_with_the_manifest(built):
    """Every file is skipped or indexed exactly as the generator intended, whatever the seed."""
    manifest, kb, report = built
    assert report.processed == 15
    assert report.skipped_by_category() == {
        "empty_content": 3, "unsupported_format": 3, "corrupted_content": 2,
    }
    skipped = {item.path: item.category for item in report.skipped}
    for entry in manifest:
        if entry.category:
            assert skipped[entry.path] == entry.category, entry.path
            continue
        doc = kb.get(entry.path)
        if entry.title:
            assert doc.title == entry.title, entry.path
        assert doc.date == entry.date, entry.path
        assert doc.metadata.get("date_source") == entry.date_source, entry.path


def test_defects_are_built_in_whatever_the_seed(built):
    """Encoding, irregular rows and an unclosed front matter are warnings, never errors."""
    _, kb, _ = built
    assert {doc.path for doc in kb if doc.metadata.get("warnings")} == {
        "schede_tecniche/scheda_stampante_reparto.txt",
        "dati/ordini_irregolari.csv",
        "verbali/bozza_policy_smart_working.md",
    }
    assert kb.get("dati/ordini_irregolari.csv").metadata["irregular_rows"] == 3
    assert kb.get("schede_tecniche/scheda_stampante_reparto.txt").metadata["encoding"] == "cp1252"
    assert kb.get("dati/registro_interventi.csv").metadata["rows"] == 8    # quoted line breaks stay in one row


def test_weird_characters_are_removed_and_accents_still_match(built):
    _, kb, _ = built
    doc = kb.get("varie/caratteri_strani.txt")
    for invisible in ("​", "­", " ", "\x07", "﻿", "\r"):
        assert invisible not in doc.content
    assert unicodedata.is_normalized("NFC", doc.content)
    accented = next(w for w in doc.content.split()
                    if fold_text(w).isascii() and fold_text(w) != w.casefold())
    plain = re.sub(r"\W", "", fold_text(accented))
    assert doc.path in [hit.document.path for hit in kb.search(plain, scope="content")]


def test_long_file_is_long_and_searchable_to_the_end(built):
    _, kb, _ = built
    doc = kb.get("varie/manuale_operativo_lungo.txt")
    assert doc.word_count > 40_000
    last_word = re.sub(r"\W", "", fold_text(doc.content.split()[-1]))
    assert doc.path in [hit.document.path for hit in kb.search(last_word, scope="content")]


def test_generated_addresses_use_the_reserved_example_domain(generator, tmp_path):
    """No generated e-mail address may point to a real domain."""
    generator.generate(tmp_path, seed=3)
    texts = []
    for path in tmp_path.rglob("*"):
        raw = path.read_bytes() if path.is_file() else b""
        if raw and b"\x00" not in raw:          # skip the random binary files
            texts.append(raw.decode("utf-8", errors="ignore"))
    domains = set(re.findall(r"[\w.+-]+@([\w.-]+)", "\n".join(texts)))
    assert domains and all(d.rstrip(".").endswith(".example") for d in domains)
