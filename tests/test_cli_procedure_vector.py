"""Vector-tier fallback tests for `answer_procedure` (issue #25).

All vector-tier behavior is exercised through the CLI seam with a fake
OpenAI-compatible provider whose embeddings are deterministic hash-based
bag-of-tokens vectors, so the tests stay offline and hermetic.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
from collections.abc import Generator
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from typing import Any, cast

import pytest
from conftest import (
    download_and_ingest,
    fake_route_for_question,
    prepare_procedure_fixture,
    run_cli,
)

FAKE_EMBEDDING_DIMENSIONS = 64


def _fake_embedding(text: str) -> list[float]:
    vector = [0.0] * FAKE_EMBEDDING_DIMENSIONS
    for token in re.findall(r"[a-z0-9]+", text.casefold()):
        digest = hashlib.blake2b(token.encode(), digest_size=8).digest()
        index = int.from_bytes(digest[:4], "big") % FAKE_EMBEDDING_DIMENSIONS
        sign = 1.0 if digest[4] % 2 == 0 else -1.0
        vector[index] += sign
    magnitude = math.sqrt(sum(value * value for value in vector))
    if magnitude == 0:
        return vector
    return [value / magnitude for value in vector]


@contextmanager
def vector_provider_server(
    generated: dict[str, Any] | None = None,
    *,
    embedding_status: int = 200,
    malformed_embeddings: bool = False,
) -> Generator[tuple[str, list[dict[str, Any]]]]:
    requests: list[dict[str, Any]] = []

    class VectorProviderHandler(BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            length = int(self.headers.get("Content-Length", "0"))
            body: dict[str, Any] = json.loads(self.rfile.read(length))
            requests.append({"path": self.path, "body": body})
            status = 200
            if self.path.endswith("/embeddings"):
                status = embedding_status
                if malformed_embeddings:
                    # Malformed (ragged) vectors: valid JSON response shape,
                    # but the vectors are not mutually comparable.
                    payload = json.dumps(
                        {
                            "data": [
                                {"embedding": [0.1, 0.2]},
                                {"embedding": [0.1, 0.2, 0.3]},
                            ]
                        }
                    ).encode()
                else:
                    payload = json.dumps(
                        {
                            "data": [
                                {"embedding": _fake_embedding(text)}
                                for text in body.get("input", [])
                            ]
                        }
                    ).encode()
            elif any(
                "request-routing" in message.get("content", "")
                for message in body.get("messages", [])
            ):
                question = json.loads(body["messages"][-1]["content"])["question"]
                payload = json.dumps(
                    {
                        "choices": [
                            {
                                "message": {
                                    "role": "assistant",
                                    "content": json.dumps(fake_route_for_question(question)),
                                }
                            }
                        ]
                    }
                ).encode()
            else:
                # Phrasing call; absent generated prose validates as empty and
                # rejects the generated answer.
                payload = json.dumps(
                    {
                        "choices": [
                            {
                                "message": {
                                    "role": "assistant",
                                    "content": json.dumps(generated or {"sentences": []}),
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

    server = ThreadingHTTPServer(("127.0.0.1", 0), VectorProviderHandler)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    host, port = cast(tuple[str, int], server.server_address)
    try:
        yield f"http://{host}:{port}/v1", requests
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


BRAKE_BLEED_LINES = [
    "17 Brake bleed",
    "1 Open the bleed valve at the caliper.",
    "2 Close the bleed valve.",
    "This concludes the Brake bleed procedure.",
]

# procedure_id follows the "{document_id}#{slug(title)}-p{first_page}" pattern.
BRAKE_BLEED_PROCEDURE_ID = "test-manual#brake-bleed-p1"

PARAPHRASED_QUERY = "How do I remove air from the brake system?"
PARAPHRASED_NOT_FOUND_MESSAGE = "No complete source-defined service procedure matches this task."


def _brake_bleed_generated() -> dict[str, Any]:
    return {
        "sentences": [
            {
                "claim_id": f"{BRAKE_BLEED_PROCEDURE_ID}#step-1",
                "text": "Step 1: Open the bleed valve at the caliper.",
            },
            {
                "claim_id": f"{BRAKE_BLEED_PROCEDURE_ID}#step-2",
                "text": "Step 2: Close the bleed valve.",
            },
        ]
    }


def _ask(question: str, data_dir: Path, *extra: str) -> Any:
    result = run_cli(
        "ask",
        question,
        "--data-dir",
        str(data_dir),
        *extra,
        "--json",
    )
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)


def _prepare_brake_bleed_fixture(tmp_path: Path, lines: list[str] | None = None):
    return prepare_procedure_fixture(
        tmp_path,
        BRAKE_BLEED_LINES if lines is None else lines,
        source_title="Test Bicycle Manual",
    )


@pytest.mark.slow
def test_cli_vector_tier_answers_a_paraphrased_procedure_query(tmp_path: Path) -> None:
    manifest_path, specification_evidence_path, compatibility_evidence_path, data_dir = (
        _prepare_brake_bleed_fixture(tmp_path)
    )
    download_and_ingest(
        manifest_path,
        specification_evidence_path,
        compatibility_evidence_path,
        data_dir,
    )

    with vector_provider_server(_brake_bleed_generated()) as (provider_url, requests):
        result = run_cli(
            "ask",
            PARAPHRASED_QUERY,
            "--data-dir",
            str(data_dir),
            "--provider-url",
            provider_url,
            "--model",
            "local-open-weight-model",
            "--embedding-model",
            "local-embedding-model",
            "--provider-configuration",
            "local-test-v1",
            "--debug",
            "--json",
        )

    assert result.returncode == 0, result.stderr
    response: dict[str, Any] = json.loads(result.stdout)
    assert response["status"] == "supported"
    assert response["response_type"] == "procedure"
    assert response["procedure"]["title"] == "Brake bleed"
    assert [step["number"] for step in response["procedure"]["steps"]] == [1, 2]
    assert response["procedure"]["match"] is None
    assert response["claims"] == [
        {
            "claim_id": f"{BRAKE_BLEED_PROCEDURE_ID}#step-1",
            "evidence_ids": [f"{BRAKE_BLEED_PROCEDURE_ID}#step-1"],
            "text": "Step 1: Open the bleed valve at the caliper.",
        },
        {
            "claim_id": f"{BRAKE_BLEED_PROCEDURE_ID}#step-2",
            "evidence_ids": [f"{BRAKE_BLEED_PROCEDURE_ID}#step-2"],
            "text": "Step 2: Close the bleed valve.",
        },
    ]
    assert {citation["document_id"] for citation in response["citations"]} == {"test-manual"}
    assert all(step["citation"]["physical_page"] == 1 for step in response["procedure"]["steps"])
    assert "tier=vector" in result.stderr
    assert any(request["path"].endswith("/embeddings") for request in requests)


@pytest.mark.slow
def test_cli_deterministic_match_skips_the_vector_tier(tmp_path: Path) -> None:
    manifest_path, specification_evidence_path, compatibility_evidence_path, data_dir = (
        _prepare_brake_bleed_fixture(tmp_path)
    )
    download_and_ingest(
        manifest_path,
        specification_evidence_path,
        compatibility_evidence_path,
        data_dir,
    )

    with vector_provider_server(_brake_bleed_generated()) as (provider_url, requests):
        result = run_cli(
            "ask",
            "What are the steps for the Brake bleed?",
            "--data-dir",
            str(data_dir),
            "--provider-url",
            provider_url,
            "--model",
            "local-open-weight-model",
            "--embedding-model",
            "local-embedding-model",
            "--provider-configuration",
            "local-test-v1",
            "--debug",
            "--json",
        )

    assert result.returncode == 0, result.stderr
    response: dict[str, Any] = json.loads(result.stdout)
    assert response["status"] == "supported"
    assert response["procedure"]["title"] == "Brake bleed"
    assert "tier=deterministic" in result.stderr
    assert not any(request["path"].endswith("/embeddings") for request in requests), (
        "the vector tier must not run when the deterministic tier produced matches"
    )


@pytest.mark.slow
def test_cli_vector_tier_is_skipped_without_a_provider(tmp_path: Path) -> None:
    manifest_path, specification_evidence_path, compatibility_evidence_path, data_dir = (
        _prepare_brake_bleed_fixture(tmp_path)
    )
    download_and_ingest(
        manifest_path,
        specification_evidence_path,
        compatibility_evidence_path,
        data_dir,
    )

    response = _ask(PARAPHRASED_QUERY, data_dir)

    assert response["status"] == "not_found"
    assert response["failure"]["message"] == PARAPHRASED_NOT_FOUND_MESSAGE
    assert response["procedure"] is None
    assert response["claims"] == []
    assert response["citations"] == []


@pytest.mark.slow
def test_cli_vector_tier_is_skipped_when_embedding_is_not_configured(tmp_path: Path) -> None:
    manifest_path, specification_evidence_path, compatibility_evidence_path, data_dir = (
        _prepare_brake_bleed_fixture(tmp_path)
    )
    download_and_ingest(
        manifest_path,
        specification_evidence_path,
        compatibility_evidence_path,
        data_dir,
    )

    with vector_provider_server() as (provider_url, requests):
        result = run_cli(
            "ask",
            PARAPHRASED_QUERY,
            "--data-dir",
            str(data_dir),
            "--provider-url",
            provider_url,
            "--model",
            "local-open-weight-model",
            "--embedding-model",
            "not-configured",
            "--provider-configuration",
            "local-test-v1",
            "--json",
        )

    assert result.returncode == 0, result.stderr
    response: dict[str, Any] = json.loads(result.stdout)
    assert response["status"] == "not_found"
    assert response["failure"]["message"] == PARAPHRASED_NOT_FOUND_MESSAGE
    assert response["procedure"] is None
    assert not any(request["path"].endswith("/embeddings") for request in requests), (
        "an unconfigured embedding model must never reach the embedding endpoint"
    )


@pytest.mark.slow
def test_cli_vector_tier_is_skipped_when_the_provider_embed_fails(tmp_path: Path) -> None:
    manifest_path, specification_evidence_path, compatibility_evidence_path, data_dir = (
        _prepare_brake_bleed_fixture(tmp_path)
    )
    download_and_ingest(
        manifest_path,
        specification_evidence_path,
        compatibility_evidence_path,
        data_dir,
    )

    with vector_provider_server(embedding_status=500) as (provider_url, requests):
        result = run_cli(
            "ask",
            PARAPHRASED_QUERY,
            "--data-dir",
            str(data_dir),
            "--provider-url",
            provider_url,
            "--model",
            "local-open-weight-model",
            "--embedding-model",
            "local-embedding-model",
            "--provider-configuration",
            "local-test-v1",
            "--json",
        )

    assert result.returncode == 0, result.stderr
    response: dict[str, Any] = json.loads(result.stdout)
    assert response["status"] == "not_found"
    assert response["failure"]["message"] == PARAPHRASED_NOT_FOUND_MESSAGE
    assert response["procedure"] is None
    assert response["claims"] == []
    assert any(request["path"].endswith("/embeddings") for request in requests), (
        "the embedding endpoint should have been attempted before the skip"
    )


@pytest.mark.slow
def test_cli_vector_tier_is_skipped_when_embeddings_are_malformed(tmp_path: Path) -> None:
    manifest_path, specification_evidence_path, compatibility_evidence_path, data_dir = (
        _prepare_brake_bleed_fixture(tmp_path)
    )
    download_and_ingest(
        manifest_path,
        specification_evidence_path,
        compatibility_evidence_path,
        data_dir,
    )

    with vector_provider_server(malformed_embeddings=True) as (provider_url, requests):
        result = run_cli(
            "ask",
            PARAPHRASED_QUERY,
            "--data-dir",
            str(data_dir),
            "--provider-url",
            provider_url,
            "--model",
            "local-open-weight-model",
            "--embedding-model",
            "local-embedding-model",
            "--provider-configuration",
            "local-test-v1",
            "--json",
        )

    assert result.returncode == 0, result.stderr
    response: dict[str, Any] = json.loads(result.stdout)
    assert response["status"] == "not_found"
    assert response["failure"]["message"] == PARAPHRASED_NOT_FOUND_MESSAGE
    assert response["procedure"] is None
    assert response["claims"] == []
    assert response["citations"] == []
    assert any(request["path"].endswith("/embeddings") for request in requests), (
        "the embedding endpoint should have been attempted before the skip"
    )


@pytest.mark.slow
def test_cli_vector_hit_rejected_by_the_validation_gate_returns_not_found(
    tmp_path: Path,
) -> None:
    truncated_lines = [
        "17 Brake bleed",
        "1 Open the bleed valve at the caliper.",
        "2 Close the bleed valve.",
    ]
    manifest_path, specification_evidence_path, compatibility_evidence_path, data_dir = (
        _prepare_brake_bleed_fixture(tmp_path, truncated_lines)
    )
    download_and_ingest(
        manifest_path,
        specification_evidence_path,
        compatibility_evidence_path,
        data_dir,
    )

    with vector_provider_server() as (provider_url, requests):
        result = run_cli(
            "ask",
            PARAPHRASED_QUERY,
            "--data-dir",
            str(data_dir),
            "--provider-url",
            provider_url,
            "--model",
            "local-open-weight-model",
            "--embedding-model",
            "local-embedding-model",
            "--provider-configuration",
            "local-test-v1",
            "--debug",
            "--json",
        )

    assert result.returncode == 0, result.stderr
    response: dict[str, Any] = json.loads(result.stdout)
    assert response["status"] == "not_found"
    assert response["failure"]["message"] == PARAPHRASED_NOT_FOUND_MESSAGE
    assert response["procedure"] is None
    assert response["claims"] == []
    assert response["citations"] == []
    assert any(request["path"].endswith("/embeddings") for request in requests), (
        "the vector tier should have run before the gate rejected the hit"
    )
    assert "accepted=0" in result.stderr
