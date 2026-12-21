"""Code entity scanner — extracts functions, classes, methods, and imports from source files."""
from __future__ import annotations

import ast
import fnmatch
import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

from .sensitive import scan_file_for_sensitive, summarise_findings

NodeKind = Literal["function", "class", "method", "import", "file", "package", "project"]

_IGNORE_DIRS = {
    # VCS / editors
    ".git", ".hg", ".svn", ".idea", ".vscode",
    # Python environments and caches
    ".venv", "venv", ".virtualenv", ".direnv", "site-packages",
    "__pycache__", ".mypy_cache", ".pytest_cache", ".ruff_cache", ".tox",
    ".eggs", "*.egg-info",
    # Build output
    "dist", "build", "target", "out", ".next", ".nuxt",
    # Dependency trees
    "node_modules", "bower_components", "vendor",
    # Coverage / misc caches
    "htmlcov", ".coverage", ".cache", ".gradle",
    # Our own output
    "jarvis-graphify-out", "graphify-out",
}


def _is_virtualenv(d: Path) -> bool:
    """True when d is a Python virtual environment, whatever it is called.

    The name list above cannot cover every convention — this repo's own build
    script creates `.build-venv`, and `.rglob` happily walked every package in
    it, turning a seconds-long scan into a multi-minute one. `pyvenv.cfg` is
    written by `venv` and `virtualenv` alike, so it identifies one by structure
    rather than by name."""
    try:
        return (d / "pyvenv.cfg").is_file()
    except OSError:
        return False


def _walk_source_files(root: Path) -> list[Path]:
    """Every file under root, with ignored directories pruned before descent.

    Filtering paths after the fact (the previous `rglob` + skip approach) still
    pays to walk the whole tree; pruning `dirnames` in place means os.walk never
    enters it at all. The result is sorted so node ordering — and therefore
    which duplicate survives deduplication — is unchanged."""
    found: list[Path] = []
    for dirpath, dirnames, filenames in os.walk(root):
        here = Path(dirpath)
        dirnames[:] = [
            d for d in dirnames
            if d not in _IGNORE_DIRS
            and not d.endswith(".egg-info")
            and not _is_virtualenv(here / d)
        ]
        found.extend(here / f for f in filenames)
    return sorted(found)

_CODE_EXTENSIONS = {
    ".py", ".js", ".ts", ".tsx", ".jsx", ".java", ".go", ".rb", ".rs",
    ".cs", ".cpp", ".c", ".h", ".hpp", ".kt", ".swift", ".php", ".scala",
}

# Non-code file types that must still be scanned for secrets / credentials.
# These get a "file" node only when a finding is detected — no code structure extracted.
_SENSITIVE_ONLY_EXTENSIONS = {
    ".env",                          # standard .env files
    ".json",                         # service-account keys, CI configs
    ".yaml", ".yml",                 # k8s configs, GitHub Actions, secrets files
    ".toml",                         # Rust / Python project configs
    ".ini", ".cfg", ".conf",         # classic config files
    ".properties",                   # Java / Spring application config
    ".plist",                        # macOS plist (often contains tokens)
    ".pem", ".key", ".cer", ".crt",  # certificates and private keys
    ".p12", ".pfx",                  # PKCS bundles
    ".xml",                          # Spring XML beans, Android manifests
}

# Minified / bundled assets. These are vendored third-party code, and running
# entity extraction over them is actively harmful: this project vendors a
# single `vis-network.min.js`, and it alone produced 347 of the 647 nodes in a
# scan of this repository — 54% of the graph, every one a meaningless
# single-letter symbol, and every one sent to the LLM to be summarised.
_MINIFIED_SUFFIXES = (
    ".min.js", ".min.mjs", ".min.css", ".bundle.js", "-min.js", ".pack.js",
)

# Average line length above which a source file is treated as generated rather
# than written. Minifiers emit everything on one or two enormous lines; hand
# -written code with a 110-column limit does not come close.
_MINIFIED_AVG_LINE_LEN = 300


def _looks_minified(path: Path) -> bool:
    """True for bundled or generated assets that carry no readable structure.

    Checked by name first, which covers the conventions, then by shape, which
    covers a bundle someone renamed. Minified files are still scanned for
    secrets — a bundler can inline an API key — they just do not contribute
    code entities.
    """
    if path.name.lower().endswith(_MINIFIED_SUFFIXES):
        return True
    try:
        size = path.stat().st_size
    except OSError:
        return False
    # Nothing small is worth the read; real modules are also rarely this big.
    if size < 50 * 1024:
        return False
    try:
        with path.open("r", encoding="utf-8", errors="ignore") as fh:
            head = fh.read(200 * 1024)
    except OSError:
        return False
    if not head:
        return False
    lines = head.count("\n") + 1
    return (len(head) / lines) > _MINIFIED_AVG_LINE_LEN


# Maximum file size (bytes) to scan for sensitivity — avoids reading huge lock files
_MAX_SENSITIVE_FILE_BYTES = 512 * 1024  # 512 KB


@dataclass
class CodeNode:
    id: str
    label: str
    kind: NodeKind
    file: str
    line: int = 0
    source_snippet: str = ""
    docstring: str = ""
    # enriched later
    summary: str = ""
    enrich_error: str = ""
    # entry point detection
    is_entry_point: bool = False
    entry_point_type: str = ""   # "main" | "cli" | "route" | "entrypoint"
    # sensitive data detection (file nodes only)
    sensitive_meta: dict = field(default_factory=dict)
    # names invoked inside this entity's body (resolved to call edges post-scan)
    raw_calls: list = field(default_factory=list)


@dataclass
class CodeEdge:
    source: str
    target: str
    relation: str  # calls | imports | contains | inherits


@dataclass
class ScanResult:
    nodes: list[CodeNode] = field(default_factory=list)
    edges: list[CodeEdge] = field(default_factory=list)


def _safe_id(*parts: str) -> str:
    combined = "_".join(p.strip("_.") for p in parts if p)
    return re.sub(r"[^a-zA-Z0-9_]", "_", combined).strip("_").lower()


def _rel(path: Path, root: Path) -> str:
    # Always use forward slashes so paths are portable and the folder hierarchy
    # builds correctly on Windows (where relative_to yields backslashes).
    try:
        return str(path.relative_to(root)).replace("\\", "/")
    except ValueError:
        return str(path).replace("\\", "/")


# ── Exclusion helpers ──────────────────────────────────────────────────────

def _skip_sensitivity(rel: str, exclusions: dict | None) -> bool:
    """Return True if this file path should be excluded from sensitivity scanning."""
    if not exclusions:
        return False
    patterns = exclusions.get("sensitivity_files", [])
    if not patterns:
        return False
    filename = rel.split("/")[-1]
    for pattern in patterns:
        # Direct fnmatch against full relative path
        if fnmatch.fnmatch(rel, pattern):
            return True
        # Filename-only match (e.g. "*.example" should match "tests/foo.example")
        if fnmatch.fnmatch(filename, pattern):
            return True
        # Strip leading **/ to support patterns like "**/foo.sample"
        stripped = pattern.lstrip("*").lstrip("/")
        if stripped and fnmatch.fnmatch(rel, stripped):
            return True
    return False


# ── Python scanner ─────────────────────────────────────────────────────────

# Decorator names that signal an entry point
_ROUTE_DECORATORS = {
    "route", "get", "post", "put", "delete", "patch", "head", "options",
    "api_route", "app.route", "router.get", "router.post", "router.put",
    "router.delete", "router.patch", "router.head",
}
_CLI_DECORATORS = {"command", "cli.command", "main.command", "group", "click.command"}
_EP_NAMES = {"main", "run", "start", "serve", "execute", "entrypoint", "entry_point"}


def _decorator_names(node: ast.FunctionDef | ast.AsyncFunctionDef) -> list[str]:
    names: list[str] = []
    for dec in node.decorator_list:
        if isinstance(dec, ast.Name):
            names.append(dec.id.lower())
        elif isinstance(dec, ast.Attribute):
            names.append(dec.attr.lower())
            names.append(f"{getattr(dec.value, 'id', '')}.{dec.attr}".lower())
        elif isinstance(dec, ast.Call):
            func = dec.func
            if isinstance(func, ast.Name):
                names.append(func.id.lower())
            elif isinstance(func, ast.Attribute):
                names.append(func.attr.lower())
    return names


def _detect_entry_point(node: ast.FunctionDef | ast.AsyncFunctionDef) -> tuple[bool, str]:
    """Return (is_entry_point, type_label) for a function node."""
    decs = _decorator_names(node)
    if any(d in _ROUTE_DECORATORS for d in decs):
        return True, "route"
    if any(d in _CLI_DECORATORS for d in decs):
        return True, "cli"
    if node.name.lower() in _EP_NAMES:
        return True, "entrypoint"
    return False, ""


def _called_names(scope: ast.AST) -> list[str]:
    """Collect names invoked inside a scope: foo() → foo, obj.bar() → bar,
    requests.get() → requests + get. Resolved to edges after the full scan."""
    names: set[str] = set()
    for sub in ast.walk(scope):
        if isinstance(sub, ast.Call):
            f = sub.func
            if isinstance(f, ast.Name):
                names.add(f.id)
            elif isinstance(f, ast.Attribute):
                names.add(f.attr)
                root = f.value
                while isinstance(root, ast.Attribute):
                    root = root.value
                if isinstance(root, ast.Name):
                    names.add(root.id)
    return sorted(names)


def _get_docstring(node: ast.AST) -> str:
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
        if (node.body and isinstance(node.body[0], ast.Expr)
                and isinstance(node.body[0].value, ast.Constant)
                and isinstance(node.body[0].value.value, str)):
            return node.body[0].value.value.strip()[:300]
    return ""


def _scan_python(path: Path, root: Path, result: ScanResult, exclusions: dict | None = None) -> None:
    rel = _rel(path, root)
    stem = path.stem
    source = path.read_text(encoding="utf-8", errors="replace")

    try:
        tree = ast.parse(source, filename=str(path))
    except SyntaxError:
        return

    file_id = _safe_id(rel.replace("/", "_").replace(".", "_"))
    if _skip_sensitivity(rel, exclusions):
        sensitive_meta: dict = {}
    else:
        sensitive_meta = summarise_findings(scan_file_for_sensitive(path))
    result.nodes.append(CodeNode(
        id=file_id, label=rel, kind="file", file=rel, line=0,
        source_snippet="", sensitive_meta=sensitive_meta,
    ))

    for node in ast.walk(tree):
        # imports
        if isinstance(node, ast.Import):
            for alias in node.names:
                pkg = alias.name.split(".")[0]
                imp_id = _safe_id("import", pkg)
                if not any(n.id == imp_id for n in result.nodes):
                    result.nodes.append(CodeNode(
                        id=imp_id, label=pkg, kind="import", file=rel,
                        line=node.lineno,
                    ))
                result.edges.append(CodeEdge(file_id, imp_id, "imports"))

        elif isinstance(node, ast.ImportFrom):
            if node.module:
                pkg = node.module.split(".")[0]
                imp_id = _safe_id("import", pkg)
                if not any(n.id == imp_id for n in result.nodes):
                    result.nodes.append(CodeNode(
                        id=imp_id, label=pkg, kind="import", file=rel,
                        line=node.lineno,
                    ))
                result.edges.append(CodeEdge(file_id, imp_id, "imports"))

    # classes and their methods
    for node in ast.walk(tree):
        if isinstance(node, ast.ClassDef):
            cls_id = _safe_id(stem, node.name)
            snippet = source.splitlines()[node.lineno - 1] if node.lineno <= len(source.splitlines()) else ""
            result.nodes.append(CodeNode(
                id=cls_id, label=node.name, kind="class", file=rel,
                line=node.lineno, source_snippet=snippet.strip(),
                docstring=_get_docstring(node),
            ))
            result.edges.append(CodeEdge(file_id, cls_id, "contains"))

            for base in node.bases:
                base_name = getattr(base, "id", None) or getattr(base, "attr", None)
                if base_name:
                    base_id = _safe_id(stem, base_name)
                    result.edges.append(CodeEdge(cls_id, base_id, "inherits"))

            for item in node.body:
                if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    meth_id = _safe_id(stem, node.name, item.name)
                    msnippet = source.splitlines()[item.lineno - 1] if item.lineno <= len(source.splitlines()) else ""
                    result.nodes.append(CodeNode(
                        id=meth_id, label=f"{node.name}.{item.name}()",
                        kind="method", file=rel, line=item.lineno,
                        source_snippet=msnippet.strip(),
                        docstring=_get_docstring(item),
                        raw_calls=_called_names(item),
                    ))
                    result.edges.append(CodeEdge(cls_id, meth_id, "contains"))

    # top-level functions
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            fn_id = _safe_id(stem, node.name)
            snippet = source.splitlines()[node.lineno - 1] if node.lineno <= len(source.splitlines()) else ""
            is_ep, ep_type = _detect_entry_point(node)
            fn_node = CodeNode(
                id=fn_id, label=f"{node.name}()", kind="function", file=rel,
                line=node.lineno, source_snippet=snippet.strip(),
                docstring=_get_docstring(node),
                is_entry_point=is_ep, entry_point_type=ep_type,
                raw_calls=_called_names(node),
            )
            result.nodes.append(fn_node)
            result.edges.append(CodeEdge(file_id, fn_id, "contains"))

    # detect `if __name__ == "__main__"` block — mark file as entry point and
    # attribute the calls made inside it (e.g. main()) to the file node
    for node in tree.body:
        if isinstance(node, ast.If):
            test = node.test
            if (isinstance(test, ast.Compare)
                    and isinstance(test.left, ast.Name) and test.left.id == "__name__"
                    and any(isinstance(c, ast.Constant) and c.value == "__main__"
                            for c in test.comparators)):
                for n in result.nodes:
                    if n.id == file_id:
                        n.is_entry_point = True
                        n.entry_point_type = "main"
                        n.raw_calls = sorted(set(n.raw_calls) | set(_called_names(node)))
                        break


# ── Generic regex scanner (JS/TS/Java/Go/etc.) ─────────────────────────────

_JS_IMPORT = re.compile(r"""(?:import\s+.*?\s+from\s+['"]([^'"]+)['"]|require\s*\(\s*['"]([^'"]+)['"]\s*\))""")
_JS_FUNC = re.compile(r"""(?:function\s+(\w+)\s*\(|(?:const|let|var)\s+(\w+)\s*=\s*(?:async\s+)?\(.*?\)\s*=>|(\w+)\s*:\s*(?:async\s+)?function)""")
_JS_CLASS = re.compile(r"""class\s+(\w+)(?:\s+extends\s+(\w+))?""")
_JAVA_IMPORT = re.compile(r"""import\s+([\w.]+);""")
_JAVA_CLASS = re.compile(r"""(?:public|private|protected)?\s*class\s+(\w+)""")
_JAVA_METHOD = re.compile(r"""(?:public|private|protected|static|\s)+[\w<>\[\]]+\s+(\w+)\s*\([^)]*\)\s*(?:throws\s+[\w,\s]+)?\{""")
_GO_FUNC = re.compile(r"""func\s+(?:\(\w+\s+\*?\w+\)\s+)?(\w+)\s*\(""")
_GO_IMPORT = re.compile(r'"([\w./]+)"')


def _scan_generic(path: Path, root: Path, result: ScanResult, exclusions: dict | None = None) -> None:
    rel = _rel(path, root)
    ext = path.suffix.lower()
    source = path.read_text(encoding="utf-8", errors="replace")
    lines = source.splitlines()
    stem = re.sub(r"[^a-zA-Z0-9]", "_", path.stem)

    file_id = _safe_id(rel.replace("/", "_").replace(".", "_"))
    if _skip_sensitivity(rel, exclusions):
        sensitive_meta: dict = {}
    else:
        sensitive_meta = summarise_findings(scan_file_for_sensitive(path))
    result.nodes.append(CodeNode(id=file_id, label=rel, kind="file", file=rel,
                                 sensitive_meta=sensitive_meta))

    # imports
    import_patterns: list[re.Pattern] = []
    if ext in (".js", ".ts", ".tsx", ".jsx"):
        import_patterns = [_JS_IMPORT]
    elif ext in (".java", ".kt"):
        import_patterns = [_JAVA_IMPORT]
    elif ext == ".go":
        import_patterns = [_GO_IMPORT]

    seen_imports: set[str] = set()
    for pat in import_patterns:
        for m in pat.finditer(source):
            raw = next(g for g in m.groups() if g)
            pkg = raw.split("/")[0].split(".")[0]
            if pkg and pkg not in seen_imports:
                seen_imports.add(pkg)
                imp_id = _safe_id("import", pkg)
                if not any(n.id == imp_id for n in result.nodes):
                    result.nodes.append(CodeNode(
                        id=imp_id, label=pkg, kind="import", file=rel,
                    ))
                result.edges.append(CodeEdge(file_id, imp_id, "imports"))

    # classes
    if ext in (".js", ".ts", ".tsx", ".jsx", ".java", ".kt", ".cs"):
        cls_pat = _JS_CLASS if ext in (".js", ".ts", ".tsx", ".jsx") else _JAVA_CLASS
        for m in cls_pat.finditer(source):
            name = m.group(1)
            lineno = source[:m.start()].count("\n") + 1
            cls_id = _safe_id(stem, name)
            snippet = lines[lineno - 1].strip() if lineno <= len(lines) else ""
            result.nodes.append(CodeNode(
                id=cls_id, label=name, kind="class", file=rel,
                line=lineno, source_snippet=snippet,
            ))
            result.edges.append(CodeEdge(file_id, cls_id, "contains"))
            if ext in (".js", ".ts", ".tsx", ".jsx") and m.lastindex and m.lastindex >= 2 and m.group(2):
                result.edges.append(CodeEdge(cls_id, _safe_id(stem, m.group(2)), "inherits"))

    # functions / methods
    fn_pat = None
    if ext in (".js", ".ts", ".tsx", ".jsx"):
        fn_pat = _JS_FUNC
    elif ext in (".java", ".kt"):
        fn_pat = _JAVA_METHOD
    elif ext == ".go":
        fn_pat = _GO_FUNC

    if fn_pat:
        for m in fn_pat.finditer(source):
            name = next((g for g in m.groups() if g), None)
            if not name or name in ("if", "for", "while", "switch", "catch"):
                continue
            lineno = source[:m.start()].count("\n") + 1
            fn_id = _safe_id(stem, name)
            snippet = lines[lineno - 1].strip() if lineno <= len(lines) else ""
            result.nodes.append(CodeNode(
                id=fn_id, label=f"{name}()", kind="function", file=rel,
                line=lineno, source_snippet=snippet,
            ))
            result.edges.append(CodeEdge(file_id, fn_id, "contains"))


# ── Sensitive-only scanner (non-code files: .env, .json, .yaml, certs…) ───

def _is_env_file(path: Path) -> bool:
    """Return True for .env, .env.local, .env.production, .env.* variants."""
    name = path.name.lower()
    return name == ".env" or name.startswith(".env.")


def _scan_sensitive_only(path: Path, root: Path, result: ScanResult,
                          exclusions: dict | None = None) -> None:
    """Scan a non-code file for credentials/secrets and add as a red node if found.

    No code structure (functions/classes) is extracted — only sensitive findings.
    The node is added only when at least one finding is detected.
    """
    rel = _rel(path, root)

    # Respect sensitivity_files exclusions
    if _skip_sensitivity(rel, exclusions):
        return

    # Skip files over the size limit (e.g. package-lock.json, yarn.lock)
    try:
        if path.stat().st_size > _MAX_SENSITIVE_FILE_BYTES:
            return
    except OSError:
        return

    sensitive_meta = summarise_findings(scan_file_for_sensitive(path))
    if not sensitive_meta.get("is_sensitive"):
        if _is_env_file(path):
            # Env files are sensitive BY NATURE — they exist to hold runtime
            # credentials/config. Flag them even when no pattern matches.
            sensitive_meta = {
                "is_sensitive": True,
                "worst_severity": "high",
                "finding_count": 1,
                "findings": [{
                    "category": "environment_file", "severity": "high", "line": 0,
                    "description": ("Environment file — stores runtime configuration and "
                                    "credentials by design. Never commit, log, or expose it."),
                }],
            }
        else:
            return  # clean file — no node added, keeps graph uncluttered

    file_id = _safe_id(rel.replace("/", "_").replace(".", "_"))
    # Don't overwrite a node already created by the code scanner
    if any(n.id == file_id for n in result.nodes):
        return

    result.nodes.append(CodeNode(
        id=file_id, label=rel, kind="file", file=rel, line=0,
        source_snippet="", sensitive_meta=sensitive_meta,
    ))


# ── Public API ─────────────────────────────────────────────────────────────

def scan_directory(root: Path, exclusions: dict | None = None) -> ScanResult:
    """Recursively scan root for code files and return a ScanResult."""
    result = ScanResult()

    for path in _walk_source_files(root):
        if not path.is_file():
            continue

        ext = path.suffix.lower()

        # ── Code files: full structure + sensitivity scan ──
        if ext in _CODE_EXTENSIONS:
            # A bundle has no structure worth extracting, but it can still have
            # a key baked into it, so it keeps the sensitivity scan.
            if _looks_minified(path):
                _scan_sensitive_only(path, root, result, exclusions=exclusions)
            elif ext == ".py":
                _scan_python(path, root, result, exclusions=exclusions)
            else:
                _scan_generic(path, root, result, exclusions=exclusions)

        # ── Config / env / cert files: sensitivity-only scan ──
        # Also catches .env.local, .env.production (name starts with ".env")
        elif ext in _SENSITIVE_ONLY_EXTENSIONS or _is_env_file(path):
            _scan_sensitive_only(path, root, result, exclusions=exclusions)

    # deduplicate nodes by id (keep first)
    seen: set[str] = set()
    unique_nodes: list[CodeNode] = []
    for n in result.nodes:
        if n.id not in seen:
            seen.add(n.id)
            unique_nodes.append(n)
    result.nodes = unique_nodes

    _drop_local_imports(result)
    _resolve_calls(result)
    _add_hierarchy(result, root.name)
    return result


def _add_hierarchy(result: ScanResult, project_name: str) -> None:
    """Create project + package (folder) nodes mirroring the directory layout.

    They are first-class CodeNodes so they flow through LLM/AI enrichment and
    get the same WHAT/WHY/IMPACT/VULNERABILITIES sections as every other node."""
    root_id = "__project__"
    result.nodes.append(CodeNode(
        id=root_id, label=project_name, kind="project", file="", line=0,
    ))

    seen_pkgs: set[str] = set()
    for fn in [n for n in result.nodes if n.kind == "file"]:
        parts = fn.file.split("/")
        parent = root_id
        for depth in range(len(parts) - 1):
            pkg_path = "/".join(parts[:depth + 1])
            pkg_id = "__pkg__" + pkg_path.replace("/", "_").replace(".", "_").lower()
            if pkg_id not in seen_pkgs:
                seen_pkgs.add(pkg_id)
                result.nodes.append(CodeNode(
                    id=pkg_id, label=parts[depth] + "/", kind="package",
                    file=pkg_path, line=0,
                ))
            result.edges.append(CodeEdge(parent, pkg_id, "contains"))
            parent = pkg_id
        result.edges.append(CodeEdge(parent, fn.id, "contains"))


def _drop_local_imports(result: ScanResult) -> None:
    """Remove 'import' nodes that are actually the project's own packages/modules
    (e.g. `from app.services import …` must not list `app` as a third-party lib)."""
    local_names: set[str] = set()
    for n in result.nodes:
        if n.kind == "file" and n.file:
            parts = n.file.split("/")
            local_names.add(parts[0].lower())                      # top-level package/dir
            local_names.add(parts[-1].rsplit(".", 1)[0].lower())   # module stem

    doomed = {n.id for n in result.nodes
              if n.kind == "import" and n.label.lower() in local_names}
    if not doomed:
        return
    result.nodes = [n for n in result.nodes if n.id not in doomed]
    result.edges = [e for e in result.edges
                    if e.source not in doomed and e.target not in doomed]


def _resolve_calls(result: ScanResult) -> None:
    """Turn raw invoked names into 'calls' edges by matching them against the
    scanned entities (functions, methods, classes) and imported libraries.

    Name-based resolution: `fetch` → node labelled `fetch()`; `get_user` →
    `UserService.get_user()`; `UserService` → the class node (constructor);
    `requests` → the requests import node."""
    by_name: dict[str, list[str]] = {}
    for n in result.nodes:
        if n.kind in ("function", "method"):
            bare = n.label.rstrip("()").split(".")[-1]
            by_name.setdefault(bare, []).append(n.id)
        elif n.kind == "class":
            by_name.setdefault(n.label, []).append(n.id)
        elif n.kind == "import":
            by_name.setdefault(n.label, []).append(n.id)

    existing = {(e.source, e.target, e.relation) for e in result.edges}
    for n in result.nodes:
        for name in getattr(n, "raw_calls", []) or []:
            for target_id in by_name.get(name, []):
                if target_id == n.id:
                    continue
                key = (n.id, target_id, "calls")
                if key not in existing:
                    existing.add(key)
                    result.edges.append(CodeEdge(n.id, target_id, "calls"))
