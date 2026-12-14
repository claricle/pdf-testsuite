#!/usr/bin/env python3
"""Validate the suite: corpus integrity against the expectations manifest.

Language-neutral and dependency-free: any consumer can run it before
running its own codec checks.  Run from the repository root:
python3 script/validate.py
"""
import hashlib
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent


def main() -> int:
    manifest_path = ROOT / "expectations" / "manifest.json"
    if not manifest_path.exists():
        print(f"FAIL: {manifest_path.relative_to(ROOT)} is missing")
        return 1
    manifest = json.loads(manifest_path.read_text())
    if manifest.get("schema") != 1:
        print("FAIL: manifest schema must be 1")
        return 1

    corpus = ROOT / "corpus"
    actual = sorted(
        str(path.relative_to(corpus))
        for path in corpus.rglob("*.pdf")
    )
    expected = sorted(manifest["corpus"])
    if actual != expected:
        missing = sorted(set(actual) - set(expected))
        extra = sorted(set(expected) - set(actual))
        print(f"FAIL: corpus and manifest disagree; missing={missing} extra={extra}")
        return 1

    failures = []
    for relative, entry in sorted(manifest["corpus"].items()):
        path = corpus / relative
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        if digest != entry["sha256"]:
            failures.append(f"{relative}: sha256 mismatch")
        if entry["status"] == "ok" and "version" not in entry:
            failures.append(f"{relative}: ok entries must carry a version")
        if entry["status"] == "error" and "error_class" not in entry:
            failures.append(f"{relative}: error entries must name the error class")

    if failures:
        for failure in failures:
            print(f"FAIL: {failure}")
        return 1
    print(f"ok: {len(actual)} fixtures validated against the manifest")
    return 0


if __name__ == "__main__":
    sys.exit(main())
