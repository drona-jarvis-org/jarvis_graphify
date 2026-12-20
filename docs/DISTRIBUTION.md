# Distribution and packaging

How `jarvis-graphify` is turned from a source tree into something that installs
onto a machine and answers to `jarvis-graphify` on the command line.

Read this if you want to build the artifacts yourself, cut a release, ship a
fork under your own name, or distribute the tool inside a company that cannot
reach GitHub.

- [The artifacts](#the-artifacts)
- [What gets installed, and where](#what-gets-installed-and-where)
- [Building each artifact by hand](#building-each-artifact-by-hand)
- [How the installers work](#how-the-installers-work)
- [The Homebrew tap](#the-homebrew-tap)
- [Cutting a release](#cutting-a-release)
- [Shipping your own distribution](#shipping-your-own-distribution)
- [Air-gapped and corporate installs](#air-gapped-and-corporate-installs)
- [Platform support and known gaps](#platform-support-and-known-gaps)
- [Verifying what you built](#verifying-what-you-built)

---

## The artifacts

Every release publishes five files. They are two different ways of shipping the
same program, and which one a user gets depends on how they install.

| Artifact | Built by | Needs Python on the target? | Who gets it |
|---|---|---|---|
| `jarvis_graphify-<version>-py3-none-any.whl` | `python -m build` | Yes, 3.9+ | `pip install`, Windows installer, Intel Mac via Homebrew |
| `jarvis-graphify-macos-arm64` | PyInstaller on `macos-latest` | No | Apple Silicon — `install.sh`, Homebrew |
| `jarvis-graphify-linux-x86_64` | PyInstaller on `ubuntu-22.04` | No | Linux x86_64 — `install.sh` |
| `jarvis-graphify-linux-arm64` | PyInstaller on `ubuntu-22.04-arm` | No | Linux aarch64 — `install.sh` |
| `jarvis-graphify-windows-x86_64.exe` | PyInstaller on `windows-latest` | No | Windows, for people who do not want a venv |

**The wheel is the real package.** It is the thing `pyproject.toml` describes,
the thing tests run against, and the only artifact that carries proper metadata
(version, licence, classifiers, entry point). The binaries are a convenience
wrapper around the same code for people who should not have to care that this
is written in Python.

The binaries are not cross-compiled. Each one is built on a runner of its own
architecture, because PyInstaller freezes the interpreter it is running under —
there is no way to produce a Linux arm64 binary from an x86_64 machine.

## What gets installed, and where

Whichever path a user takes, the end state is a `jarvis-graphify` command on
`PATH`. What sits behind that name differs:

| Install path | What lands on disk | Binary location |
|---|---|---|
| `install.sh` (macOS / Linux, user) | one frozen executable | `~/.local/bin/jarvis-graphify` |
| `install.sh` run as root | same, system-wide | `/usr/local/bin/jarvis-graphify` |
| `install.ps1` (Windows) | a private venv with the wheel in it | `%USERPROFILE%\.jarvis-graphify\venv`, shimmed into `%USERPROFILE%\.local\bin` |
| `install.ps1 -Global` | same venv, machine-wide shim | `C:\Program Files\jarvis-graphify` |
| `brew install` (Apple Silicon) | the frozen executable | Homebrew prefix, symlinked to `~/.local/bin` |
| `brew install` (Intel Mac) | wheel in `libexec/venv` + a shell shim | Homebrew prefix |
| `pip install jarvis-graphify` | wheel into the active environment | that environment's `bin/` |

Nothing is written outside those locations at install time. Configuration is
created later, on first `jarvis-graphify configure`, and lives in
`jarvis-graphify-in/settings.json` (per project) or the global settings path —
see [CONFIGURATION.md](CONFIGURATION.md).

The `~/.local/bin` symlink that Homebrew creates in `post_install` exists so
that AI coding tools, which usually search a fixed set of paths and do not
inherit a shell's `PATH`, can find the binary. It fails silently if it cannot
be created; that is deliberate.

## Building each artifact by hand

Everything below runs from the repository root.

### The wheel

```bash
bash release/build_release.sh
```

That script detects a Python 3.9+, creates a throwaway build venv at
`.build-venv/` (so it never fights a system-managed Python), and writes the
wheel to `release/dist/`. On Windows, `.\release\build_release.ps1` does the
same thing.

The underlying command, if you would rather run it yourself:

```bash
python -m pip install build
python -m build --wheel --outdir release/dist jarvis_graphify
```

Note the argument is `jarvis_graphify` — the *directory containing
`pyproject.toml`*, not the repo root and not the inner source package of the
same name. The repo has three nested things called `jarvis_graphify`; this is
the middle one.

### A standalone binary

```bash
python -m pip install pyinstaller
python -m pip install -r jarvis_graphify/requirements.txt

pyinstaller \
  --onefile \
  --name "jarvis-graphify-$(uname -s | tr A-Z a-z)-$(uname -m)" \
  --distpath dist \
  --specpath /tmp \
  --paths jarvis_graphify \
  --add-data "$PWD/jarvis_graphify/jarvis_graphify/vis-network.min.js:jarvis_graphify" \
  jarvis_graphify/entrypoint.py
```

On Windows the `--add-data` separator is `;` rather than `:`, which is the only
difference between the two build steps in the workflow.

Three parts of that command are load-bearing:

- **`jarvis_graphify/entrypoint.py`**, not `__main__.py`. The entry point
  exists purely so PyInstaller can resolve the package's relative imports: it
  puts `sys._MEIPASS` on `sys.path` when frozen, then calls `main()`. Point
  PyInstaller at the module directly and the imports break at run time, not
  build time.
- **`--add-data` for `vis-network.min.js`.** The generated `graph.html`
  inlines this library so the graph opens with no network access. PyInstaller
  does not follow data files it cannot see in an `import`, so omitting this
  silently degrades: `renderer._vis_lib_tag()` falls back to a `unpkg.com`
  `<script src>` tag. The scan succeeds, the page looks right on a connected
  machine, and the offline guarantee is gone.
- **`--paths jarvis_graphify`** so the package is importable during analysis.

### Everything at once, the way CI does it

[`.github/workflows/release.yml`](../.github/workflows/release.yml) is the
reference implementation. Four build jobs produce the binaries in parallel, a
publish job builds the wheel and attaches all five files to the release. If
this document and that workflow ever disagree, the workflow is right.

## How the installers work

### `install.sh` — macOS and Linux

1. Detects OS and architecture with `uname` and maps them to an asset name.
2. Downloads from `releases/latest/download/<asset>` — a GitHub redirect that
   always resolves to the newest release, so the script carries no version
   number and never goes stale.
3. Installs to `/usr/local/bin` when run as root, otherwise `~/.local/bin`,
   appending that directory to `.zshrc` / `.bashrc` / `.bash_profile` if it is
   not already on `PATH`.
4. Offers to run `jarvis-graphify configure --global` interactively.

Step 4 is the fiddly one. The script is normally piped from `curl`, which means
stdin is the script itself, not a terminal — so the prompts read from
`/dev/tty` explicitly. If there is no tty, it prints the equivalent commands
and exits cleanly rather than hanging.

Intel Macs are rejected with a pointer to `pip install`, because no x86_64
macOS binary is built.

### `install.ps1` — Windows

Windows takes the wheel route instead of the `.exe`, because a venv gives a
cleaner uninstall and a `jarvis-graphify.exe` shim that Windows treats as a
normal console program.

1. Resolves the version. With no `-Version`, it asks
   `api.github.com/repos/<repo>/releases/latest` for the newest tag. It cannot
   use the `releases/latest/download/` redirect the way `install.sh` does,
   because pip validates wheel filenames and the filename contains the version
   — so the version has to be known before the URL can be built.
2. Finds Python 3.9+, creates a venv at `%USERPROFILE%\.jarvis-graphify\venv`.
3. Prefers a wheel in a local `dist\` folder if one exists — that is the
   offline path, for an unzipped release folder.
4. Otherwise downloads the wheel into a temp directory *under its real
   filename*, because pip rejects a wheel that has been renamed.
5. Installs it and shims the executable onto `PATH`.

The file is deliberately ASCII-only: Windows PowerShell 5.1 mis-parses
UTF-8-without-BOM scripts containing non-ASCII characters, and box-drawing
characters in a banner are not worth a syntax error on the most common Windows
shell. Keep it that way.

Pass `-Version 1.4.0` to pin a release, or `-Global` for a machine-wide
install (needs an elevated prompt).

## The Homebrew tap

[`homebrew_jarvis_graphify/Formula/jarvis_graphify.rb`](../homebrew_jarvis_graphify/Formula/jarvis_graphify.rb)
is the tap formula. It branches on architecture: Apple Silicon takes the frozen
binary, Intel builds a venv from the wheel and writes a shell shim.

The formula pins a `sha256` for each URL, so **it can only be updated after the
release exists**. Bumping the version in the formula before the artifacts are
published breaks `brew install` for everyone until the checksums match.

To publish the tap, the `Formula/` directory needs to live in a repository
named `homebrew-<tap>`; users then `brew tap <owner>/<tap>` and
`brew install jarvis-graphify`. Until it is pushed to such a repository, the
formula can still be installed directly from a local path:

```bash
brew install --formula ./homebrew_jarvis_graphify/Formula/jarvis_graphify.rb
```

## Cutting a release

The short version, for maintainers:

```bash
# 1. CHANGELOG.md — move [Unreleased] entries under the new version
# 2. Bump both version strings (they must match)
#      jarvis_graphify/pyproject.toml
#      jarvis_graphify/jarvis_graphify/__init__.py
# 3. Tag and push
git tag v1.4.0
git push origin v1.4.0
```

The tag push triggers `release.yml`, which builds the four binaries, builds the
wheel, generates notes, and publishes the release on this repository.

The release notes are assembled rather than written: a fixed reference section
(install commands, configuration tables, the command list) lives in the
workflow, and the per-version "What's new" is extracted from the `CHANGELOG.md`
section matching the tag. Relative links in that section are rewritten to
absolute, tag-pinned URLs, because a release body does not resolve
repo-relative links the way a rendered README does. Nothing version-specific
needs editing in the workflow — an earlier version of it carried a frozen
"What's new" block that spent three releases describing the wrong one.

The publish job uses the built-in `GITHUB_TOKEN`. There is no secret to rotate.

After the release is live, update the Homebrew formula:

```bash
gh release download v1.4.0 --pattern 'jarvis-graphify-macos-arm64' --dir /tmp
gh release download v1.4.0 --pattern '*.whl' --dir /tmp
shasum -a 256 /tmp/jarvis-graphify-macos-arm64 /tmp/*.whl
```

`gh release create` is idempotent — the workflow deletes an existing release of
the same tag first — so a failed publish can be re-run on the same tag without
cleaning up by hand.

### Publishing to PyPI

The project is not currently on PyPI; `pip install jarvis-graphify` resolves
only if you point pip at the release URL. To publish it:

```bash
python -m pip install twine
python -m twine upload release/dist/jarvis_graphify-*.whl
```

Do this from a clean build of a tagged commit, never from a working tree with
local edits — the wheel's version comes from `pyproject.toml` and PyPI refuses
to overwrite a version that already exists.

## Shipping your own distribution

If you are forking this to ship inside your own organisation, under your own
name, these are the places the upstream identity is written down. There are
fewer than you would expect, because the installers resolve versions at run
time rather than hardcoding them.

| What to change | Where |
|---|---|
| Package name, author, URLs | `jarvis_graphify/pyproject.toml` |
| Version | `pyproject.toml` **and** `jarvis_graphify/jarvis_graphify/__init__.py` |
| CLI command name | `[project.scripts]` in `pyproject.toml` |
| Download repo | `REPO=` in `install.sh`, `$Repo` in `install.ps1` |
| Binary asset names | the `asset_name` matrix entries in `release.yml`, and the `BINARY` mapping in `install.sh` — these two must agree |
| Homebrew formula | class name, `desc`, `homepage`, both URLs, both `sha256` |
| Licence and attribution | `LICENSE`, both `README.md` files |

Renaming the CLI command means renaming the asset files too, since
`install.sh` installs the downloaded binary under `$TOOL`. Keep the asset name
and the matrix entry in step or the download 404s — that mismatch is exactly
how the Linux arm64 download stayed broken for several releases.

Two things worth preserving in any fork:

- **The single runtime dependency.** The tool depends on `requests` and nothing
  else so it installs behind restrictive proxies and survives procurement
  review. Adding a dependency is a decision, not a detail.
- **The offline renderer.** `vis-network.min.js` is vendored and inlined so
  `graph.html` opens on a machine with no internet. Swapping it for a CDN link
  breaks the air-gapped case.

## Air-gapped and corporate installs

None of the install paths require the target machine to reach GitHub, as long
as you carry the artifact in yourself.

**With Python available** — carry the wheel:

```bash
pip install ./jarvis_graphify-1.4.0-py3-none-any.whl
```

**Without Python** — carry the matching binary, `chmod +x`, drop it anywhere on
`PATH`. It is self-contained; there is nothing to install.

**Windows, offline** — put the wheel in a `dist\` folder next to `install.ps1`
and run the script. It prefers a local wheel over downloading, which is what
that branch exists for.

At run time the tool still needs to reach whatever LLM backend you configure.
For a fully offline setup, point it at a local Ollama and add
`--offline` to skip live dependency intelligence:

```bash
jarvis-graphify configure --global --mode ollama --url http://127.0.0.1:11434 --model_name qwen3:4b
jarvis-graphify . --offline
```

`JARVIS_GRAPHIFY_OFFLINE=1` does the same thing permanently. See
[CONFIGURATION.md](CONFIGURATION.md) for the full variable list, including how
to repoint the PyPI, npm and OSV endpoints at an internal mirror.

## Platform support and known gaps

| Platform | Binary | Wheel | Notes |
|---|---|---|---|
| macOS arm64 | ✅ | ✅ | unsigned — see below |
| macOS x86_64 | ❌ | ✅ | no Intel runner in the matrix; `pip install` works |
| Linux x86_64 | ✅ | ✅ | built on glibc 2.35 (Ubuntu 22.04) |
| Linux aarch64 | ✅ | ✅ | |
| Linux musl (Alpine) | ❌ | ✅ | the glibc binary will not run; use the wheel |
| Windows x86_64 | ✅ | ✅ | unsigned — see below |
| Windows arm64 | ❌ | ✅ | |

**The binaries are not code-signed.** On macOS, Gatekeeper will refuse a
downloaded `jarvis-graphify-macos-arm64` on first run; the user has to clear
the quarantine attribute (`xattr -d com.apple.quarantine <path>`) or approve it
in System Settings. On Windows, SmartScreen shows an unrecognised-publisher
warning. Signing and notarising both require paid developer certificates that
cannot live in a public repository's secrets without care. Anyone shipping this
to non-technical users inside a company should sign the binaries with their own
certificate as part of their own build.

**The glibc floor is Ubuntu 22.04's.** Building the Linux binaries on a newer
runner would silently drop support for older distributions, which is why the
matrix pins `ubuntu-22.04` rather than `ubuntu-latest`.

## Verifying what you built

```bash
# the binary reports the version you expect
./dist/jarvis-graphify-macos-arm64 --version

# the wheel installs clean and exposes the entry point
python -m venv /tmp/verify && /tmp/verify/bin/pip install -q release/dist/*.whl
/tmp/verify/bin/jarvis-graphify --version
/tmp/verify/bin/python -c "import jarvis_graphify; print(jarvis_graphify.__version__)"

# the bundled renderer actually made it into the binary
./dist/jarvis-graphify-macos-arm64 . --no-enrich --offline
grep -q 'unpkg.com' jarvis-graphify-out/graph.html \
  && echo "FAIL: fell back to the CDN — --add-data did not take" \
  || echo "OK: vis-network is inlined"
```

The last check is the one worth keeping, and note that it tests for the
*absence* of the CDN tag rather than the presence of the library name — both
the bundled and the fallback page mention `vis-network`. A missing
`--add-data` produces a binary that passes `--version`, completes a scan, and
writes a graph page that renders perfectly on the machine you test it on.
It only fails for the user who is offline.
