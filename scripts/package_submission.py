"""Package only an explicitly reviewed file manifest, after fail-closed secret scan.

This reduces accidental inclusion; no scanner proves absence of PII/secrets.
Never publishes. Owner must review artifacts before external submission.
"""
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "scripts/release_files.json"
EXCLUDED_PARTS = {".git", ".venv", ".venv-tools", "node_modules", ".next", "__pycache__", ".pytest_cache", ".ruff_cache", "test-results", "playwright-report", "artifacts", ".mypy_cache", "coverage"}
ALLOWED_SUFFIXES = {".py", ".toml", ".lock", ".ts", ".tsx", ".css", ".json", ".jsonl", ".md", ".yml", ".yaml", ".pdf", ".png", ".example"}
ALLOWED_SPECIAL = {"Dockerfile", "Makefile", ".gitignore", ".gitattributes", ".dockerignore", ".editorconfig"}
SENSITIVE_NAME = re.compile(r"(^|[._-])(private|credentials?|secrets?|uploads?|customer|chatlog|passwords?)([._-]|$)", re.I)


def selected_files() -> list[tuple[Path, Path]]:
    if not MANIFEST.exists():
        raise SystemExit("Missing scripts/release_files.json. Lead must explicitly review and list source files first.")
    names = json.loads(MANIFEST.read_text(encoding="utf-8"))
    if not isinstance(names, list) or not names or len(names) != len(set(names)):
        raise SystemExit("Release manifest must be a nonempty unique list of exact relative file paths.")
    files = []
    for name in sorted(names):
        rel = Path(name)
        path = ROOT / rel
        if rel.is_absolute() or ".." in rel.parts or path.is_symlink() or not path.is_file():
            raise SystemExit(f"Unsafe or missing release file: {name}")
        if ROOT not in path.resolve().parents or any(p in EXCLUDED_PARTS for p in rel.parts):
            raise SystemExit(f"Excluded release path: {name}")
        if SENSITIVE_NAME.search(path.name) or (path.name.startswith(".env") and path.name != ".env.example"):
            raise SystemExit(f"Sensitive filename rejected: {name}")
        if path.suffix.lower() not in ALLOWED_SUFFIXES and path.name not in ALLOWED_SPECIAL:
            raise SystemExit(f"Unapproved file type: {name}")
        if path.stat().st_size > 5 * 1024 * 1024:
            raise SystemExit(f"Oversize release file requires separate review: {name}")
        # Data may only be the two reviewed explicitly synthetic fixtures.
        if rel.parts[0] == "data":
            if name == "data/demo_cases.json":
                assert all(c.get("synthetic") is True for c in json.loads(path.read_text()))
            elif name == "data/synthetic_cases.jsonl":
                assert all(json.loads(line).get("provenance") == "synthetic" for line in path.read_text().splitlines() if line)
            else:
                raise SystemExit(f"Unreviewed data file rejected: {name}")
        if path.suffix.lower() in {".png", ".pdf"} and not (
            (rel.parts[0] == "submission" and path.name.startswith("BEFORE_"))
            or name == "frontend/tests/fixtures/synthetic-url-qr.png"
        ):
            raise SystemExit(f"Unreviewed binary rejected: {name}")
        files.append((path, rel))
    required = {"README.md", "backend/pyproject.toml", "frontend/package.json", "data/demo_cases.json", "docs/PROJECT_STATE.md", "scripts/release_files.json"}
    if missing := required - {rel.as_posix() for _, rel in files}:
        raise SystemExit(f"Missing required release files: {sorted(missing)}")
    return files


def main():
    files = selected_files()
    # Unique stage prevents stale files and scan/archive TOCTOU: archive only scanned bytes.
    staging_parent = ROOT / "artifacts"
    staging_parent.mkdir(exist_ok=True)
    stage = Path(tempfile.mkdtemp(prefix="release-scan-", dir=staging_parent))
    for source, rel in files:
        target = stage / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)
    scan = ["docker", "run", "--pull", "never", "--network", "none", "--rm", "-v", f"{stage.resolve()}:/scan:ro", "zricethezav/gitleaks:v8.24.3", "dir", "/scan", "--no-banner", "--redact", "--max-target-megabytes", "6"]
    print("Scanning the exact staged release files with gitleaks; missing scanner or any finding blocks package.", flush=True)
    try:
        subprocess.run(scan, check=True, timeout=120)
    except (subprocess.SubprocessError, FileNotFoundError) as exc:
        raise SystemExit(f"Secret scan did not pass; no new archive written ({type(exc).__name__}).") from exc
    target = ROOT / "submission" / "BEFORE_source.zip"
    target.parent.mkdir(exist_ok=True)
    manifest = [{"path": rel.as_posix(), "sha256": hashlib.sha256((stage / rel).read_bytes()).hexdigest()} for _, rel in files]
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as archive:
        for _, rel in files:
            archive.write(stage / rel, "BEFORE/" + rel.as_posix())
        archive.writestr("BEFORE/source_manifest.json", json.dumps(manifest, indent=2) + "\n")
    with zipfile.ZipFile(target) as archive:
        assert archive.testzip() is None
        assert len(archive.namelist()) == len(files) + 1
    print(f"Created {target}: {len(files)} explicitly reviewed files, {target.stat().st_size} bytes")
    print("sha256:", hashlib.sha256(target.read_bytes()).hexdigest())
    print("No publication performed. Automated scans do not prove PII absence; owner review remains required.")


if __name__ == "__main__":
    main()
