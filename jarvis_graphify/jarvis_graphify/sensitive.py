"""Sensitive data detector — scans file content for hardcoded secrets, PII, and credentials."""
from __future__ import annotations
import re
from dataclasses import dataclass, field
from pathlib import Path

# ── Pattern registry ───────────────────────────────────────────────────────
# Each entry: (category, severity, compiled_regex)
# Severity: "critical" | "high" | "medium"
# We never store matched values in output — only category + line number.

@dataclass
class Finding:
    category: str
    severity: str   # critical | high | medium
    line: int
    description: str


_PATTERNS: list[tuple[str, str, str, re.Pattern]] = [
    # ── Hardcoded credentials ──────────────────────────────────────────────
    ("hardcoded_password",   "critical",
     "Hardcoded password or secret value",
     re.compile(
         r'(?i)(?:password|passwd|pwd|secret|token|auth_key|auth_token)\s*[:=]\s*["\'](?!.*\{)[^"\']{4,}["\']',
         re.IGNORECASE)),

    ("private_key",          "critical",
     "Private key or certificate material",
     re.compile(r'-----BEGIN (RSA |EC |DSA |OPENSSH )?PRIVATE KEY-----')),

    ("api_key_generic",      "critical",
     "Generic API key or secret assignment",
     re.compile(
         r'(?i)(?:api[_-]?key|apikey|app[_-]?secret|client[_-]?secret)\s*[:=]\s*["\'][A-Za-z0-9+/\-_]{16,}["\']')),

    # ── Cloud provider credentials ─────────────────────────────────────────
    ("aws_access_key",       "critical",
     "AWS Access Key ID",
     re.compile(r'(?<![A-Z0-9])(AKIA|AGPA|AROA|AIPA|ANPA|ANVA|ASIA)[A-Z0-9]{16}(?![A-Z0-9])')),

    ("aws_secret_key",       "critical",
     "AWS Secret Access Key",
     re.compile(r'(?i)aws.{0,20}secret.{0,20}["\'][A-Za-z0-9/+]{40}["\']')),

    ("gcp_service_account",  "high",
     "GCP service account key",
     re.compile(r'"type"\s*:\s*"service_account"')),

    ("azure_client_secret",  "critical",
     "Azure client secret",
     re.compile(r'(?i)azure.{0,20}(?:client|app).{0,20}secret.{0,20}["\'][^"\']{10,}["\']')),

    # ── Token formats ──────────────────────────────────────────────────────
    ("jwt_token",            "high",
     "Hardcoded JWT token",
     re.compile(r'eyJ[A-Za-z0-9_\-]+\.eyJ[A-Za-z0-9_\-]+\.[A-Za-z0-9_\-]+')),

    ("github_token",         "critical",
     "GitHub personal access token",
     re.compile(r'ghp_[A-Za-z0-9]{36}|github_pat_[A-Za-z0-9_]{82}')),

    ("slack_token",          "critical",
     "Slack API token",
     re.compile(r'xox[baprs]-[0-9]{10,13}-[0-9]{10,13}-[A-Za-z0-9]{24,34}')),

    ("stripe_key",           "critical",
     "Stripe API key",
     re.compile(r'(?:sk|pk)_(?:live|test)_[A-Za-z0-9]{24,}')),

    ("openai_key",           "critical",
     "OpenAI API key",
     re.compile(r'sk-[A-Za-z0-9]{32,}')),

    ("google_api_key",       "critical",
     "Google API key",
     re.compile(r'AIza[0-9A-Za-z\-_]{35}')),

    # ── Connection strings ─────────────────────────────────────────────────
    ("db_connection_string", "critical",
     "Database connection string with credentials",
     re.compile(
         r'(?i)(?:mysql|postgres|postgresql|mongodb|mssql|oracle|redis|amqp|jdbc)'
         r'://[^:@\s]+:[^@\s]+@[^\s"\'`]+')),

    ("connection_string_key","high",
     "Connection string / DSN with password",
     re.compile(r'(?i)(?:Password|Pwd)=[^;]{4,}[;"\']')),

    # ── PII patterns ───────────────────────────────────────────────────────
    ("ssn",                  "high",
     "Social Security Number pattern",
     re.compile(r'\b(?!000|666|9\d{2})\d{3}[- ]?(?!00)\d{2}[- ]?(?!0{4})\d{4}\b')),

    ("credit_card",          "high",
     "Credit card number pattern",
     re.compile(r'\b(?:4[0-9]{12}(?:[0-9]{3})?|5[1-5][0-9]{14}|3[47][0-9]{13}|6(?:011|5[0-9]{2})[0-9]{12})\b')),

    ("email_in_code",        "medium",
     "Hardcoded email address",
     re.compile(r'(?<![@\w])[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}(?![@\w])')),

    # ── Env / config leaks ─────────────────────────────────────────────────
    ("hardcoded_ip",         "medium",
     "Hardcoded internal IP address",
     re.compile(r'(?:^|["\'\s=:])(?:10\.\d{1,3}\.\d{1,3}\.\d{1,3}|172\.(?:1[6-9]|2\d|3[01])\.\d{1,3}\.\d{1,3}|192\.168\.\d{1,3}\.\d{1,3})(?:["\'\s,]|$)')),

    ("dotenv_exposure",      "high",
     ".env file or environment variable file with values",
     re.compile(r'^[A-Z_]{2,}=["\']?[^\s"\']{6,}', re.MULTILINE)),
]

# File extensions to skip entirely (binary / irrelevant)
_SKIP_EXTENSIONS = {
    ".png", ".jpg", ".jpeg", ".gif", ".ico", ".svg", ".woff", ".woff2",
    ".ttf", ".eot", ".mp3", ".mp4", ".pdf", ".zip", ".tar", ".gz",
    ".pyc", ".pyo", ".so", ".dylib", ".dll", ".exe", ".bin",
}

# Name fragments that mark a file as a template / example (not a real secrets file)
# Matched against the lowercased filename — if any fragment appears, the file is skipped.
_EXAMPLE_FRAGMENTS = {"example", "sample", "template", "dummy", "fake", "placeholder", "stub"}


def scan_file_for_sensitive(path: Path) -> list[Finding]:
    """Scan a single file for sensitive data patterns.

    Returns a list of Finding objects (never includes matched values).
    Empty list = file is clean.
    """
    if path.suffix.lower() in _SKIP_EXTENSIONS:
        return []

    # Skip example/template/stub env files — they're meant to be committed with fake values
    name_lower = path.name.lower()
    if any(frag in name_lower for frag in _EXAMPLE_FRAGMENTS):
        return []

    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return []

    findings: list[Finding] = []
    lines = text.splitlines()

    for category, severity, description, pattern in _PATTERNS:
        for m in pattern.finditer(text):
            # compute line number from match start
            line_no = text[:m.start()].count("\n") + 1
            # avoid flagging comment lines (crude check)
            line_content = lines[line_no - 1].strip() if line_no <= len(lines) else ""
            if line_content.startswith(("#", "//", "*", "<!--")):
                continue
            findings.append(Finding(
                category=category,
                severity=severity,
                line=line_no,
                description=description,
            ))
            break  # one finding per pattern per file (avoid noise)

    return findings


def summarise_findings(findings: list[Finding]) -> dict:
    """Return a JSON-serialisable summary of findings for a file node."""
    if not findings:
        return {}
    severity_rank = {"critical": 0, "high": 1, "medium": 2}
    worst = min(findings, key=lambda f: severity_rank.get(f.severity, 9))
    return {
        "is_sensitive": True,
        "worst_severity": worst.severity,
        "finding_count": len(findings),
        "findings": [
            {"category": f.category, "severity": f.severity,
             "line": f.line, "description": f.description}
            for f in findings
        ],
    }
