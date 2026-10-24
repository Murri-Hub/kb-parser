"""Shared pytest fixtures."""

from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture(scope="session")
def sample_archive() -> Path:
    """Path of the sample archive shipped with the repository."""
    return REPO_ROOT / "sample_archive"


@pytest.fixture()
def messy_dir(tmp_path: Path) -> Path:
    """A small archive built on the fly, mixing good and bad files."""
    (tmp_path / "good.txt").write_text("Title line\nSome useful text about backups.\n", encoding="utf-8")
    (tmp_path / "notes.md").write_text("# Notes\n\nWe discuss **backups** too.\n", encoding="utf-8")
    (tmp_path / "table.csv").write_text("name,date\nAnna,2024-01-02\nLuca,2024-03-04\n", encoding="utf-8")
    (tmp_path / "empty.txt").write_bytes(b"")
    (tmp_path / "binary.txt").write_bytes(b"\x00\x01\x02\xff" * 50)
    (tmp_path / "image.png").write_bytes(b"\x89PNG")
    (tmp_path / "sub").mkdir()
    (tmp_path / "sub" / "deep.txt").write_text("Deep note\nDocument with the word backups.", encoding="utf-8")
    (tmp_path / ".hidden.txt").write_text("should be ignored", encoding="utf-8")
    return tmp_path
