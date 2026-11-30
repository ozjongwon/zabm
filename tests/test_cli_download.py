from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import pytest
from conftest import run_cli, write_fixture_pdf


def write_download_manifest(tmp_path: Path) -> tuple[Path, Path, Path]:
    """Create a one-source manifest whose URL is a local file URI."""
    source_path = tmp_path / "manual.pdf"
    write_fixture_pdf(
        source_path,
        ["17 Torque table", "Standard Remote: tighten the clamp bolt."],
    )
    manifest_path = tmp_path / "source-manifest.json"
    manifest_path.write_text(
        json.dumps(
            {
                "manifest_version": "download-1",
                "sources": [
                    {
                        "id": "download-manual",
                        "title": "Download Fixture Manual",
                        "manufacturer": "Test Manufacturer",
                        "url": source_path.as_uri(),
                        "sha256": hashlib.sha256(source_path.read_bytes()).hexdigest(),
                        "retrieval_date": "2026-11-23",
                        "revision": "Rev C",
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    return manifest_path, tmp_path / "pdf-doc", source_path


def manifest_source(manifest_path: Path) -> dict[str, Any]:
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    source: dict[str, Any] = manifest["sources"][0]
    return source


def download(tmp_path: Path, manifest_path: Path) -> dict[str, Any]:
    pdf_dir = tmp_path / "pdf-doc"
    result = run_cli(
        "download",
        "--manifest",
        str(manifest_path),
        "--pdf-dir",
        str(pdf_dir),
        "--json",
    )
    assert result.returncode == 0, result.stderr
    report: dict[str, Any] = json.loads(result.stdout)
    return report


@pytest.mark.slow
def test_download_verifies_existing_sources_without_refetching(tmp_path: Path) -> None:
    """A source whose local copy matches the manifest hash must not be refetched.

    Issue #20: `make verify` (and the installer smoke check) re-run the download
    on every pass. Removing the origin before the second run makes a re-fetch
    impossible, so the run can only succeed by trusting the verified local copy.
    """
    manifest_path, pdf_dir, source_path = write_download_manifest(tmp_path)

    first = download(tmp_path, manifest_path)
    assert first["sources"][0]["status"] == "downloaded"
    assert (pdf_dir / "download-manual.pdf").is_file()

    source_path.unlink()

    second = download(tmp_path, manifest_path)
    assert second["sources"][0]["status"] == "verified"
    assert (pdf_dir / "download-manual.pdf").is_file()


@pytest.mark.slow
def test_download_refetches_a_corrupted_local_source(tmp_path: Path) -> None:
    """A local copy that does not match the manifest hash is replaced."""
    manifest_path, pdf_dir, _ = write_download_manifest(tmp_path)
    destination = pdf_dir / "download-manual.pdf"

    download(tmp_path, manifest_path)
    destination.write_bytes(b"corrupted contents")

    report = download(tmp_path, manifest_path)
    assert report["sources"][0]["status"] == "downloaded"
    expected = manifest_source(manifest_path)["sha256"]
    assert hashlib.sha256(destination.read_bytes()).hexdigest() == expected
