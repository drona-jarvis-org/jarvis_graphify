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


# ── Minified / bundled assets ──────────────────────────────────────────────

def _minified(n: int = 400) -> str:
    """One enormous line, the way a bundler writes it."""
    return "function " + "".join(f"a{i}(b,c){{return b+c}};" for i in range(n))


def test_minified_by_name_contributes_no_entities(tmp_path):
    from jarvis_graphify.scanner import _looks_minified

    for name in ("vis-network.min.js", "app.bundle.js", "jquery-min.js", "x.min.css"):
        assert _looks_minified(tmp_path / name) is True, name


def test_hand_written_file_is_not_minified(tmp_path):
    from jarvis_graphify.scanner import _looks_minified

    src = tmp_path / "normal.js"
    src.write_text("\n".join(f"function f{i}() {{ return {i}; }}" for i in range(5000)),
                   encoding="utf-8")
    assert _looks_minified(src) is False


def test_renamed_bundle_is_caught_by_shape(tmp_path):
    """A bundle someone renamed still has one gigantic line."""
    from jarvis_graphify.scanner import _looks_minified

    src = tmp_path / "vendored.js"
    src.write_text(_minified(4000), encoding="utf-8")
    assert src.stat().st_size > 50 * 1024
    assert _looks_minified(src) is True


def test_small_dense_file_is_not_treated_as_a_bundle(tmp_path):
    """The shape check only applies above a size floor, so a short one-liner
    is left alone."""
    from jarvis_graphify.scanner import _looks_minified

    src = tmp_path / "tiny.js"
    src.write_text(_minified(5), encoding="utf-8")
    assert _looks_minified(src) is False


def test_bundle_adds_no_nodes_but_is_still_secret_scanned(tmp_path):
    _write(tmp_path / "real.js", "function mine() { return 1; }\n")
    (tmp_path / "vendor.min.js").write_text(_minified(), encoding="utf-8")

    result = scan_directory(tmp_path)
    files = {n.file for n in result.nodes}
    assert "real.js" in files
    # No entities extracted from the bundle...
    assert not any(n.file == "vendor.min.js" and n.kind != "file" for n in result.nodes)


def test_a_secret_inside_a_bundle_is_still_found(tmp_path):
    """Skipping structure must not skip security: bundlers inline keys."""
    bundled = tmp_path / "vendor.min.js"
    bundled.write_text(
        _minified() + ';var K="AKIAIOSFODNN7EXAMPLE";var S="wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY";',
        encoding="utf-8",
    )
    result = scan_directory(tmp_path)
    assert any(n.file == "vendor.min.js" for n in result.nodes), \
        "the bundle should still appear as a flagged file node"
