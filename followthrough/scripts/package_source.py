"""Package only reviewed FOLLOWTHROUGH source; no legacy pipeline or private data.

Explicit manifest, fail-closed staged secret scan. Local artifact only, no publishing.
"""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[2]
PROJECT = ROOT / "followthrough"
MANIFEST = PROJECT / "scripts/release_files.json"
FORBIDDEN = {".git", ".env", "node_modules", ".venv", ".next", "__pycache__", "artifacts", "test-results", "playwright-report", ".pytest_cache", ".ruff_cache"}


def main():
    names = json.loads(MANIFEST.read_text())
    if len(names) != len(set(names)) or not names:
        raise SystemExit("Invalid explicit release manifest")
    target_dir = PROJECT / "submission"
    target_dir.mkdir(exist_ok=True)
    staging_parent = ROOT / "artifacts"
    staging_parent.mkdir(exist_ok=True)
    stage = Path(tempfile.mkdtemp(prefix="followthrough-release-", dir=staging_parent))
    entries = []
    for name in names:
        rel = Path(name)
        source = ROOT / rel
        if rel.is_absolute() or ".." in rel.parts or any(part in FORBIDDEN for part in rel.parts):
            raise SystemExit(f"Forbidden release path: {name}")
        if not (
            name.startswith("followthrough/")
            or name.startswith(".github/")
            or name
            in {
                "README.md",
                "AGENTS.md",
                "LICENSE",
                "CONTRIBUTING.md",
                "CODE_OF_CONDUCT.md",
                "SECURITY.md",
                "CHANGELOG.md",
                "THIRD_PARTY_NOTICES.md",
                "Makefile",
                ".gitignore",
                ".gitattributes",
                ".dockerignore",
            }
        ):
            raise SystemExit(f"Legacy/unreviewed release scope: {name}")
        if source.is_symlink() or not source.is_file() or ROOT not in source.resolve().parents:
            raise SystemExit(f"Unsafe source: {name}")
        if source.name.startswith('.env') and source.name != '.env.example':
            raise SystemExit("Real dotenv rejected")
        if source.suffix in {".zip", ".log", ".sqlite", ".db", ".pem", ".key", ".tsbuildinfo"}:
            raise SystemExit(f"Private/generated file rejected: {name}")
        destination = stage / rel
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, destination)
        entries.append({"path": name, "sha256": hashlib.sha256(destination.read_bytes()).hexdigest()})
    scan = ["docker", "run", "--rm", "--pull", "never", "--network", "none", "-v", f"{stage.resolve()}:/scan:ro", "zricethezav/gitleaks:v8.24.3", "dir", "/scan", "--no-banner", "--redact", "--max-target-megabytes", "6"]
    subprocess.run(scan, check=True, timeout=120)
    target = target_dir / "FOLLOWTHROUGH_source.zip"
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as archive:
        for entry in entries:
            archive.write(stage / entry["path"], "FOLLOWTHROUGH/" + entry["path"])
        archive.writestr("FOLLOWTHROUGH/source_manifest.json", json.dumps(entries,indent=2)+"\n")
    with zipfile.ZipFile(target) as archive:
        assert archive.testzip() is None
        assert len(archive.namelist()) == len(entries)+1
    print(json.dumps({"artifact":str(target),"reviewed_files":len(entries),"bytes":target.stat().st_size,"sha256":hashlib.sha256(target.read_bytes()).hexdigest(),"published":False},indent=2))


if __name__ == "__main__": main()
