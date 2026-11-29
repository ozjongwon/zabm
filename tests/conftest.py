from __future__ import annotations

import base64
import hashlib
import json
import os
import subprocess
import sys
from collections.abc import Callable, Generator
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from typing import Any, cast

REPO_ROOT = Path(__file__).resolve().parents[1]

FIXTURE_PDF = base64.b64decode(
    "JVBERi0xLjMKJeLjz9MKMSAwIG9iago8PAovUHJvZHVjZXIgKHB5cGRmKQo+PgplbmRvYmoKMiAwIG9iago8PAovVHlwZSAvUGFnZXMKL0NvdW50IDEKL0tpZHMgWyA0IDAgUiBdCj4+CmVuZG9iagozIDAgb2JqCjw8Ci9UeXBlIC9DYXRhbG9nCi9QYWdlcyAyIDAgUgo+PgplbmRvYmoKNCAwIG9iago8PAovVHlwZSAvUGFnZQovUmVzb3VyY2VzIDw8Ci9Gb250IDw8Ci9GMSA1IDAgUgo+Pgo+PgovTWVkaWFCb3ggWyAwLjAgMC4wIDYxMiA3OTIgXQovUGFyZW50IDIgMCBSCi9Db250ZW50cyA2IDAgUgo+PgplbmRvYmoKNSAwIG9iago8PAovVHlwZSAvRm9udAovU3VidHlwZSAvVHlwZTEKL0Jhc2VGb250IC9IZWx2ZXRpY2EKPj4KZW5kb2JqCjYgMCBvYmoKPDwKL0xlbmd0aCAxNDcKPj4Kc3RyZWFtCkJUIC9GMSAxMCBUZiA3MiA3MjAgVGQgKDE3IFRvcnF1ZSB0YWJsZSkgVGogMCAtMTggVGQgKFN0YW5kYXJkIFJlbW90ZTogdGlnaHRlbiB0aGUgY2xhbXAgYm9sdC4pIFRqIDAgLTE4IFRkIChUMjUgMi44LTMuNCBOKm0gXCgyNS0zMCBpbi1sYlwpKSBUaiBFVAplbmRzdHJlYW0KZW5kb2JqCnhyZWYKMCA3CjAwMDAwMDAwMDAgNjU1MzUgZiAKMDAwMDAwMDAxNSAwMDAwMCBuIAowMDAwMDAwMDU0IDAwMDAwIG4gCjAwMDAwMDAxMTMgMDAwMDAgbiAKMDAwMDAwMDE2MiAwMDAwMCBuIAowMDAwMDAwMjk0IDAwMDAwIG4gCjAwMDAwMDAzNjQgMDAwMDAgbiAKdHJhaWxlcgo8PAovU2l6ZSA3Ci9Sb290IDMgMCBSCi9JbmZvIDEgMCBSCj4+CnN0YXJ0eHJlZgo1NjIKJSVFT0YK"
)


def run_cli(*args: str, env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
    effective_env = os.environ.copy()
    effective_env.pop("PYTHONPATH", None)
    if env is not None:
        effective_env.update(env)
    return subprocess.run(
        [sys.executable, "-m", "zabm", *args],
        cwd=REPO_ROOT,
        env=effective_env,
        check=False,
        capture_output=True,
        text=True,
    )


def _pdf_escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def write_fixture_pdf(path: Path, lines: list[str]) -> None:
    commands = [f"({_pdf_escape(line)}) Tj 0 -18 Td" for line in lines]
    stream = f"BT /F1 10 Tf 72 720 Td {' '.join(commands)} ET".encode()
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Count 1 /Kids [3 0 R] >>",
        (
            b"<< /Type /Page /Parent 2 0 R "
            b"/Resources << /Font << /F1 4 0 R >> >> "
            b"/MediaBox [0 0 612 792] /Contents 5 0 R >>"
        ),
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        f"<< /Length {len(stream)} >>\nstream\n".encode() + stream + b"\nendstream",
    ]

    document = bytearray(b"%PDF-1.3\n%\xe2\xe3\xcf\xd3\n")
    offsets = [0]
    for number, body in enumerate(objects, start=1):
        offsets.append(len(document))
        document.extend(f"{number} 0 obj\n".encode())
        document.extend(body)
        document.extend(b"\nendobj\n")

    xref_offset = len(document)
    document.extend(f"xref\n0 {len(objects) + 1}\n".encode())
    document.extend(b"0000000000 65535 f \n")
    for offset in offsets[1:]:
        document.extend(f"{offset:010d} 00000 n \n".encode())
    document.extend(
        (
            f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\n"
            f"startxref\n{xref_offset}\n%%EOF\n"
        ).encode()
    )
    path.write_bytes(document)


def _positioned_text_stream(
    positioned_lines: list[tuple[int, int, int, str]],
) -> bytes:
    commands: list[str] = []
    for x, y, font_size, text in positioned_lines:
        font_name = "F2" if font_size >= 12 else "F1"
        commands.append(f"1 0 0 1 {x} {y} Tm /{font_name} {font_size} Tf ({_pdf_escape(text)}) Tj")
    stream = f"BT {' '.join(commands)} ET".encode()
    return f"<< /Length {len(stream)} >>\nstream\n".encode() + stream + b"\nendstream"


def write_pdf_stream(path: Path, stream: bytes) -> None:
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Count 1 /Kids [3 0 R] >>",
        (
            b"<< /Type /Page /Parent 2 0 R "
            b"/Resources << /Font << /F1 4 0 R >> >> "
            b"/MediaBox [0 0 612 792] /Contents 5 0 R >>"
        ),
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        f"<< /Length {len(stream)} >>\nstream\n".encode() + stream + b"\nendstream",
    ]
    write_pdf_objects(path, objects)


def write_pdf_objects(path: Path, objects: list[bytes]) -> None:
    document = bytearray(b"%PDF-1.3\n%\xe2\xe3\xcf\xd3\n")
    offsets = [0]
    for number, body in enumerate(objects, start=1):
        offsets.append(len(document))
        document.extend(f"{number} 0 obj\n".encode())
        document.extend(body)
        document.extend(b"\nendobj\n")

    xref_offset = len(document)
    document.extend(f"xref\n0 {len(objects) + 1}\n".encode())
    document.extend(b"0000000000 65535 f \n")
    for offset in offsets[1:]:
        document.extend(f"{offset:010d} 00000 n \n".encode())
    document.extend(
        (
            f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\n"
            f"startxref\n{xref_offset}\n%%EOF\n"
        ).encode()
    )
    path.write_bytes(document)


def complete_procedure_lines() -> list[str]:
    return [
        "17 Trail Post spring replacement",
        "Part    Tool    Torque",
        "Spring compressor    4 mm hex    5 N·m",
        "1 Remove the spring cap.",
        "NOTICE",
        "Hold the spring under compression.",
        "2 Replace the spring.",
        "3 Install the spring cap.",
        "This concludes the Trail Post spring replacement procedure.",
    ]


def write_split_step_fixture_pdf(path: Path, lines: list[str]) -> None:
    del lines
    positioned_lines = [
        (72, 720, "Trail Post spring replacement"),
        (48, 690, "1"),
        (66, 690, "Remove the spring cap."),
        (48, 660, "2"),
        (66, 660, "Replace the spring."),
        (
            72,
            625,
            "This concludes the Trail Post spring replacement procedure.",
        ),
        (72, 600, "The system must be bled after installation."),
        (72, 580, "Proceed to Remote System Bleed."),
        (72, 560, "Proceed to Remote System Bleed."),
    ]
    commands = [f"1 0 0 1 {x} {y} Tm ({_pdf_escape(text)}) Tj" for x, y, text in positioned_lines]
    stream = f"BT /F1 10 Tf {' '.join(commands)} ET".encode()
    write_pdf_stream(path, stream)


def write_continued_split_step_fixture_pdf(path: Path, lines: list[str]) -> None:
    del lines
    first_page = _positioned_text_stream(
        [
            (72, 720, 10, "Trail Post spring replacement"),
            (48, 690, 10, "1"),
            (66, 696, 10, "Remove the spring cap."),
        ]
    )
    second_page = _positioned_text_stream(
        [
            (48, 720, 10, "2"),
            (66, 726, 10, "Replace the spring."),
            (
                72,
                690,
                12,
                "This concludes the Trail Post spring replacement procedure for the",
            ),
            (72, 675, 12, "Test Bicycle Manual"),
            (
                72,
                650,
                12,
                "The hydraulic system must be bled after installation",
            ),
            (72, 630, 12, "Proceed to Final Adjustment"),
        ]
    )
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Count 2 /Kids [3 0 R 7 0 R] >>",
        (
            b"<< /Type /Page /Parent 2 0 R "
            b"/Resources << /Font << /F1 4 0 R /F2 6 0 R >> >> "
            b"/MediaBox [0 0 612 792] /Contents 5 0 R >>"
        ),
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        first_page,
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold >>",
        (
            b"<< /Type /Page /Parent 2 0 R "
            b"/Resources << /Font << /F1 4 0 R /F2 6 0 R >> >> "
            b"/MediaBox [0 0 612 792] /Contents 8 0 R >>"
        ),
        second_page,
    ]
    write_pdf_objects(path, objects)


def write_wrapped_step_fixture_pdf(path: Path, lines: list[str]) -> None:
    del lines
    content = _positioned_text_stream(
        [
            (72, 720, 10, "Hose Sizing and Remote Installation"),
            (66, 690, 10, "With the seatpost fully extended and at the desired ride"),
            (48, 687, 10, "1"),
            (66, 684, 10, "height in the frame, route the hose."),
            (343, 680, 10, "Reverb Stealth"),
            (170, 655, 10, "NOTICE"),
            (66, 645, 10, "Do not kink the hydraulic hose."),
            (66, 635, 10, "A kink can prevent fluid flow."),
            (
                72,
                600,
                10,
                "This concludes the Hose Sizing and Remote Installation procedure.",
            ),
        ]
    )
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Count 1 /Kids [3 0 R] >>",
        (
            b"<< /Type /Page /Parent 2 0 R "
            b"/Resources << /Font << /F1 4 0 R >> >> "
            b"/MediaBox [0 0 612 792] /Contents 5 0 R >>"
        ),
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        content,
    ]
    write_pdf_objects(path, objects)


def prepare_source_fixture(tmp_path: Path) -> tuple[Path, Path, Path]:
    source_path = tmp_path / "manual.pdf"
    source_path.write_bytes(FIXTURE_PDF)
    source_hash = hashlib.sha256(FIXTURE_PDF).hexdigest()

    manifest_path = tmp_path / "source-manifest.json"
    manifest_path.write_text(
        json.dumps(
            {
                "manifest_version": "test-1",
                "sources": [
                    {
                        "id": "test-manual",
                        "title": "Test Bicycle Manual",
                        "manufacturer": "Test Manufacturer",
                        "url": source_path.as_uri(),
                        "sha256": source_hash,
                        "retrieval_date": "2026-11-23",
                        "revision": "Rev C",
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    evidence_path = tmp_path / "verified-specifications.json"
    evidence_path.write_text(
        json.dumps(
            {
                "specifications": [
                    {
                        "id": "test-clamp-torque",
                        "manufacturer": "Test Manufacturer",
                        "model": "Trail Post",
                        "component": "remote clamp bolt",
                        "attribute": "torque",
                        "aliases": ["remote clamp fastener torque"],
                        "value": {
                            "minimum": 2.8,
                            "maximum": 3.4,
                            "unit": "N·m",
                            "display": "2.8-3.4 N·m (25-30 in-lb)",
                        },
                        "conditions": [
                            "Remote: Standard Remote",
                            "Fastener: remote clamp bolt",
                            "Tool: T25 TORX wrench",
                        ],
                        "source_id": "test-manual",
                        "citation": {
                            "printed_page": 17,
                            "physical_page": 1,
                            "section": "Torque table",
                        },
                        "evidence_excerpts": [
                            "Standard Remote: tighten the clamp bolt.",
                            "T25 2.8-3.4 N*m (25-30 in-lb)",
                        ],
                        "verification": {
                            "status": "human_verified",
                            "verified_by": "repository-maintainer",
                            "verified_at": "2026-11-23",
                        },
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    return manifest_path, evidence_path, tmp_path / "data"


def prepare_procedure_fixture(
    tmp_path: Path,
    lines: list[str],
    *,
    pdf_writer: Callable[[Path, list[str]], None] = write_fixture_pdf,
    source_title: str = "Test Bicycle Manual",
) -> tuple[Path, Path, Path, Path]:
    source_path = tmp_path / "manual.pdf"
    pdf_writer(source_path, lines)
    source_hash = hashlib.sha256(source_path.read_bytes()).hexdigest()

    manifest_path = tmp_path / "source-manifest.json"
    manifest_path.write_text(
        json.dumps(
            {
                "manifest_version": "test-1",
                "sources": [
                    {
                        "id": "test-manual",
                        "title": source_title,
                        "manufacturer": "Test Manufacturer",
                        "url": source_path.as_uri(),
                        "sha256": source_hash,
                        "retrieval_date": "2026-11-23",
                        "revision": "Rev C",
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    specification_evidence_path = tmp_path / "verified-specifications.json"
    specification_evidence_path.write_text(json.dumps({"specifications": []}), encoding="utf-8")
    compatibility_evidence_path = tmp_path / "verified-compatibility.json"
    compatibility_evidence_path.write_text(
        json.dumps({"compatibility_rules": []}), encoding="utf-8"
    )
    return (
        manifest_path,
        specification_evidence_path,
        compatibility_evidence_path,
        tmp_path / "data",
    )


def download_and_ingest(
    manifest_path: Path,
    specification_evidence_path: Path,
    compatibility_evidence_path: Path,
    data_dir: Path,
) -> None:
    pdf_dir = data_dir.parent / "pdf-doc"
    download = run_cli(
        "download",
        "--manifest",
        str(manifest_path),
        "--pdf-dir",
        str(pdf_dir),
        "--json",
    )
    assert download.returncode == 0, download.stderr

    ingest = run_cli(
        "ingest",
        "--manifest",
        str(manifest_path),
        "--evidence",
        str(specification_evidence_path),
        "--compatibility-evidence",
        str(compatibility_evidence_path),
        "--pdf-dir",
        str(pdf_dir),
        "--data-dir",
        str(data_dir),
        "--json",
    )
    assert ingest.returncode == 0, ingest.stderr


def download_and_ingest_specification_only(
    manifest_path: Path,
    evidence_path: Path,
    data_dir: Path,
) -> dict[str, Any]:
    """Download and ingest a source with only specification evidence."""
    compatibility_evidence_path = evidence_path.with_name("verified-compatibility.json")
    compatibility_evidence_path.write_text(
        json.dumps({"compatibility_rules": []}), encoding="utf-8"
    )
    pdf_dir = data_dir.parent / "pdf-doc"
    download = run_cli(
        "download",
        "--manifest",
        str(manifest_path),
        "--pdf-dir",
        str(pdf_dir),
        "--json",
    )
    assert download.returncode == 0, download.stderr

    ingest = run_cli(
        "ingest",
        "--manifest",
        str(manifest_path),
        "--evidence",
        str(evidence_path),
        "--compatibility-evidence",
        str(compatibility_evidence_path),
        "--pdf-dir",
        str(pdf_dir),
        "--data-dir",
        str(data_dir),
        "--json",
    )
    assert ingest.returncode == 0, ingest.stderr
    return json.loads(download.stdout)


@contextmanager
def provider_server(
    generated: dict[str, Any] | None = None,
    *,
    route_response: dict[str, Any] | None = None,
    translation_response: dict[str, Any] | None = None,
    response_body: bytes | None = None,
    generated_response_body: bytes | None = None,
    embedding_response_body: bytes | None = None,
    embedding_status: int = 200,
) -> Generator[tuple[str, list[dict[str, Any]]]]:
    if generated is None and response_body is None:
        raise ValueError("provider_server requires generated content or a response body")
    requests: list[dict[str, Any]] = []

    class ProviderHandler(BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            length = int(self.headers.get("Content-Length", "0"))
            body: dict[str, Any] = json.loads(self.rfile.read(length))
            requests.append(
                {
                    "path": self.path,
                    "body": body,
                    "authorization": self.headers.get("Authorization"),
                }
            )
            status = 200
            if self.path.endswith("/embeddings"):
                status = embedding_status
                payload = (
                    embedding_response_body
                    if embedding_response_body is not None
                    else json.dumps(
                        {
                            "data": [
                                {
                                    "embedding": [0.1, 0.2, 0.3],
                                }
                            ]
                        }
                    ).encode()
                )
            elif response_body is not None:
                payload = response_body
            elif any(
                "request-routing" in message.get("content", "")
                for message in body.get("messages", [])
            ):
                question = json.loads(body["messages"][-1]["content"])["question"]
                effective_route = route_response or fake_route_for_question(question)
                payload = json.dumps(
                    {
                        "choices": [
                            {
                                "message": {
                                    "role": "assistant",
                                    "content": json.dumps(effective_route),
                                }
                            }
                        ]
                    }
                ).encode()
            elif translation_response is not None and any(
                "korean-translation" in message.get("content", "")
                for message in body.get("messages", [])
            ):
                payload = json.dumps(
                    {
                        "choices": [
                            {
                                "message": {
                                    "role": "assistant",
                                    "content": json.dumps(
                                        translation_response,
                                        ensure_ascii=False,
                                    ),
                                }
                            }
                        ]
                    }
                ).encode()
            elif generated_response_body is not None:
                payload = generated_response_body
            else:
                assert generated is not None
                content = json.dumps(generated)
                payload = json.dumps(
                    {
                        "choices": [
                            {
                                "message": {
                                    "role": "assistant",
                                    "content": content,
                                }
                            }
                        ]
                    }
                ).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def log_message(self, format: str, *args: object) -> None:
            del format, args

    server = ThreadingHTTPServer(("127.0.0.1", 0), ProviderHandler)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    host, port = cast(tuple[str, int], server.server_address)
    try:
        yield f"http://{host}:{port}/v1", requests
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


KOREAN_SAMPLE_SET = REPO_ROOT / "data" / "korean" / "sample-set-v1.json"


def korean_review(
    tmp_path: Path,
    *,
    status: str = "approved",
) -> tuple[Path, dict[str, str]]:
    sample_bytes = KOREAN_SAMPLE_SET.read_bytes()
    review_path = tmp_path / "korean-review.json"
    review_path.write_text(
        json.dumps(
            {
                "artifact_version": "korean-review-v1",
                "review_id": "test-korean-review-v1",
                "language": "ko",
                "sample_set_id": "korean-sample-set-v1",
                "sample_set_sha256": hashlib.sha256(sample_bytes).hexdigest(),
                "status": status,
                "reviewer": "test-reviewer" if status == "approved" else None,
                "reviewed_at": "2026-11-25" if status == "approved" else None,
                "scores": {
                    "correctness": 1.0 if status == "approved" else None,
                    "fluency": 1.0 if status == "approved" else None,
                },
                "checks": {
                    "values_preserved": status == "approved",
                    "units_preserved": status == "approved",
                    "conditions_preserved": status == "approved",
                    "statuses_preserved": status == "approved",
                    "warnings_preserved": status == "approved",
                    "citations_preserved": status == "approved",
                },
            }
        ),
        encoding="utf-8",
    )
    return review_path, {
        "ZABM_KOREAN_OUTPUT": "1",
        "ZABM_KOREAN_SAMPLE_SET": str(KOREAN_SAMPLE_SET),
        "ZABM_KOREAN_REVIEW": str(review_path),
    }


def fake_route_for_question(question: str) -> dict[str, Any]:
    normalized = question.casefold()
    out_of_scope_terms = (
        "buy",
        "capital",
        "choose",
        "commuting",
        "firmware",
        "helmet",
        "photo",
        "sizing",
        "training",
        "upload",
        "web",
        "workout",
    )
    if any(term in normalized for term in out_of_scope_terms):
        intent = "out_of_scope"
    elif any(
        term in normalized
        for term in ("compatible", "compatibility", "paired", "use the", "with the")
    ):
        intent = "compatibility"
    elif any(
        term in normalized
        for term in (
            "how do i ",
            "how to ",
            "procedure",
            "steps",
            "replace the",
            "replace this",
        )
    ):
        intent = "procedure"
    else:
        intent = "specification"
    return {
        "intent": intent,
        "normalized_question": question,
        "entities": [],
        "missing_fields": [],
        "ambiguous_fields": [],
        "candidate_intents": [],
    }
