"""Directory pruning in the scanner.

A scan that walks a virtual environment is not merely slow — it is minutes
instead of seconds on any repo where someone has run `pip install -e .`, and
it fills the graph with third-party nodes nobody asked about. These tests pin
both halves: the names we prune, and the structural `pyvenv.cfg` check that
catches the ones we cannot name.
"""
from __future__ import annotations

from pathlib import Path

from jarvis_graphify.scanner import _is_virtualenv, _walk_source_files, scan_directory


def _write(path: Path, text: str = "x = 1\n") -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def test_named_ignore_dirs_are_pruned(tmp_path):
    _write(tmp_path / "app.py")
    for junk in ("node_modules", "__pycache__", ".git", ".venv", "dist", ".ruff_cache"):
        _write(tmp_path / junk / "noise.py")

    found = {p.name for p in _walk_source_files(tmp_path)}
    assert found == {"app.py"}


def test_egg_info_is_pruned(tmp_path):
    _write(tmp_path / "app.py")
    _write(tmp_path / "mypkg.egg-info" / "noise.py")

    assert {p.name for p in _walk_source_files(tmp_path)} == {"app.py"}


def test_virtualenv_is_pruned_whatever_it_is_called(tmp_path):
    """The name list cannot cover every convention.

    This project's own build script creates `.build-venv`, which no name list
    had — and the scanner walked every installed package inside it.
    """
    _write(tmp_path / "app.py")
    for name in (".build-venv", "my-weird-env", "tools/nested-env"):
        env_dir = tmp_path / name
        _write(env_dir / "lib" / "site_pkg.py")
        (env_dir / "pyvenv.cfg").write_text("home = /usr\n", encoding="utf-8")

    assert {p.name for p in _walk_source_files(tmp_path)} == {"app.py"}


def test_is_virtualenv_only_matches_a_real_one(tmp_path):
    plain = tmp_path / "plain"
    plain.mkdir()
    assert _is_virtualenv(plain) is False

    venv = tmp_path / "venvish"
    venv.mkdir()
    (venv / "pyvenv.cfg").write_text("home = /usr\n", encoding="utf-8")
    assert _is_virtualenv(venv) is True

    # A *file* called pyvenv.cfg is required, not a directory of that name.
    decoy = tmp_path / "decoy"
    (decoy / "pyvenv.cfg").mkdir(parents=True)
    assert _is_virtualenv(decoy) is False


def test_missing_directory_does_not_raise(tmp_path):
    assert _is_virtualenv(tmp_path / "does-not-exist") is False


def test_scan_ignores_code_inside_a_virtualenv(tmp_path):
    """End-to-end: pruned files must not reach the graph."""
    _write(tmp_path / "real.py", "def mine():\n    return 1\n")
    venv = tmp_path / ".build-venv"
    _write(venv / "lib" / "vendored.py", "def theirs():\n    return 2\n")
    (venv / "pyvenv.cfg").write_text("home = /usr\n", encoding="utf-8")

    result = scan_directory(tmp_path)
    # Function nodes are labelled "name()", so match on the file they came from
    # as well — that is what actually distinguishes ours from the vendored one.
    files = {n.file for n in result.nodes}
    labels = {n.label for n in result.nodes}
    assert "real.py" in files
    assert "mine()" in labels
    assert not any("build-venv" in f for f in files)
    assert "theirs()" not in labels


def test_walk_is_sorted(tmp_path):
    """Node dedup keeps the first of a duplicate id, so ordering is behaviour."""
    for name in ("c.py", "a.py", "b.py"):
        _write(tmp_path / name)
    _write(tmp_path / "sub" / "d.py")

    found = _walk_source_files(tmp_path)
    assert found == sorted(found)
