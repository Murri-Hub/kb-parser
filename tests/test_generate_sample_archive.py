"""Tests for ``scripts/generate_sample_archive.py``.

The generator needs Faker, which is not a dependency of the package itself, so
the whole module is skipped when Faker is not installed.
"""

import importlib.util
from pathlib import Path

import pytest

pytest.importorskip("faker")

from kb_parser import KnowledgeBase  # noqa: E402

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "generate_sample_archive.py"


@pytest.fixture(scope="module")
def generator():
    """The generator script, imported from its path (``scripts`` is not a package)."""
    spec = importlib.util.spec_from_file_location("generate_sample_archive", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def snapshot(folder: Path) -> dict:
    """Map every file of ``folder`` (relative path) to its bytes."""
    return {p.relative_to(folder).as_posix(): p.read_bytes() for p in folder.rglob("*") if p.is_file()}


def test_same_seed_gives_identical_files(generator, tmp_path):
    generator.generate(tmp_path / "a", seed=5)
    generator.generate(tmp_path / "b", seed=5)
    assert snapshot(tmp_path / "a") == snapshot(tmp_path / "b")


def test_different_seeds_give_different_content(generator, tmp_path):
    generator.generate(tmp_path / "a", seed=5)
    generator.generate(tmp_path / "b", seed=6)
    first, second = snapshot(tmp_path / "a"), snapshot(tmp_path / "b")
    assert first.keys() == second.keys()
    assert first["procedure/backup_server.txt"] != second["procedure/backup_server.txt"]


@pytest.mark.parametrize("seed", [1, 7, 99, 2024])
def test_problems_are_built_in_whatever_the_seed(generator, tmp_path, seed):
    """The damage is applied by construction, so it does not depend on lucky random values."""
    files = generator.generate(tmp_path, seed=seed)
    assert len(files) == 23

    kb = KnowledgeBase()
    report = kb.ingest_directory(tmp_path)
    assert report.processed == 15
    assert report.skipped_by_category() == {
        "empty_content": 3, "unsupported_format": 3, "corrupted_content": 2,
    }
    reasons = {item.path: item.category for item in report.skipped}
    assert reasons["dati/export_corrotto.csv"] == "corrupted_content"
    assert reasons["varie/dump_corrotto.txt"] == "corrupted_content"
    assert reasons["dati/solo_intestazione.csv"] == "empty_content"

    # one warning each: wrong encoding, irregular CSV rows, front matter never closed
    with_warnings = {doc.path for doc in kb if doc.metadata.get("warnings")}
    assert with_warnings == {
        "schede_tecniche/scheda_stampante_reparto.txt",
        "dati/ordini_irregolari.csv",
        "verbali/bozza_policy_smart_working.md",
    }
    assert kb.get("dati/ordini_irregolari.csv").metadata["irregular_rows"] == 3
    assert kb.get("schede_tecniche/scheda_stampante_reparto.txt").metadata["encoding"] == "cp1252"


@pytest.mark.parametrize("seed", [1, 99])
def test_fixed_dates_and_titles_do_not_depend_on_the_seed(generator, tmp_path, seed):
    generator.generate(tmp_path, seed=seed)
    kb = KnowledgeBase()
    kb.ingest_directory(tmp_path)
    assert kb.get("procedure/backup_server.txt").date == "2024-03-12"
    assert kb.get("procedure/linee_guida_sicurezza.md").date == "2024-01-15"
    assert kb.get("verbali/verbale_riunione_2024-05-20.txt").date == "2024-05-20"
    assert kb.get("verbali/note_release_2024-07-02.md").metadata["date_source"] == "filename"
    assert kb.get("procedure/accesso_vpn_faq.md").date is None
    assert kb.get("verbali/appunti_senza_titolo.md").date is None
    assert kb.get("varie/caratteri_strani.txt").title == "Qualità e perché: note su caratteri speciali"
    assert kb.get("varie/manuale_operativo_lungo.txt").word_count > 40_000
    assert [h.document.path for h in kb.search("valvola di sfiato secondaria")] == [
        "varie/manuale_operativo_lungo.txt"
    ]


def test_generated_addresses_use_the_reserved_example_domain(generator, tmp_path):
    """No generated e-mail address may point to a real domain."""
    import re

    generator.generate(tmp_path, seed=3)
    texts = []
    for path in tmp_path.rglob("*"):
        raw = path.read_bytes() if path.is_file() else b""
        if raw and b"\x00" not in raw:          # skip the random binary file
            texts.append(raw.decode("utf-8", errors="ignore"))
    domains = set(re.findall(r"[\w.+-]+@([\w.-]+)", "\n".join(texts)))
    assert domains and all(d.rstrip(".").endswith(".example") for d in domains)
