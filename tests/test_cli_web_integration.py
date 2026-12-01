"""Web-adapter integration scenarios per issue #05 (GitHub issue #1).

The web chat and the CLI call the same ``answer_question`` service, so the
canonical-envelope comparison documented in ``web-chat-acceptance.md`` and
``operational-handoff.md`` is automatable: both adapters must return identical
canonical envelopes for the same question and evidence directory, excluding the
request-specific ``request_id`` and ``timestamp``. These tests exercise the real
``ZabmHTTPServer`` on loopback against real ingested fixture packs and pin the
HTTP boundary behavior: malformed requests fail at the adapter without invoking
the answer service, and a provider failure surfaces as an HTTP error instead of
a supported answer. The scenario set covers the representative outcomes the
acceptance docs list: supported specification, clarification, not found,
conflicting evidence, and out of scope. Browser rendering of the envelope
remains a manual acceptance step and is intentionally not covered here.
"""

from __future__ import annotations

import http.client
import json
import os
from collections.abc import Generator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from threading import Thread
from typing import Any, cast

import pytest
from conftest import (
    download_and_ingest,
    download_and_ingest_specification_only,
    prepare_source_fixture,
    provider_server,
    run_cli,
)
from test_cli_conflict import prepare_conflict_fixture

from zabm.providers import ModelProvider, configured_provider
from zabm.web import ZabmHTTPServer

SPEC_QUESTION = "What is the Trail Post Standard Remote clamp bolt torque?"
OUT_OF_SCOPE_QUESTION = "What bicycle should I buy for commuting?"
NOT_FOUND_QUESTION = "What is the Trail Post dropper cable torque?"
CLARIFICATION_QUESTION = "What torque should I use for the bolt?"
CONFLICT_QUESTION = "What is the Trail Post Standard Remote clamp bolt torque?"
REQUEST_SPECIFIC_FIELDS = frozenset({"request_id", "timestamp"})
MAX_REQUEST_BYTES = 16 * 1024


@dataclass(frozen=True)
class EvidencePack:
    data_dir: Path


@pytest.fixture(scope="module", autouse=True)
def clean_zabm_environment() -> Generator[None]:
    """Keep adapter output deterministic regardless of the developer environment.

    Both sides of every comparison must see the same ZABM_* configuration, and
    the assertions assume canonical English output, so the module removes every
    ZABM_* variable from the process environment (the CLI subprocess inherits it
    through ``run_cli``).
    """
    patcher = pytest.MonkeyPatch()
    for name in [key for key in os.environ if key.startswith("ZABM_")]:
        patcher.delenv(name, raising=False)
    yield
    patcher.undo()


@pytest.fixture(scope="module")
def evidence_pack(tmp_path_factory: pytest.TempPathFactory) -> EvidencePack:
    tmp_path = tmp_path_factory.mktemp("web-integration")
    manifest_path, evidence_path, data_dir = prepare_source_fixture(tmp_path)
    download_and_ingest_specification_only(manifest_path, evidence_path, data_dir)
    return EvidencePack(data_dir=data_dir)


@contextmanager
def web_server(
    data_dir: Path,
    provider: ModelProvider | None = None,
) -> Generator[int]:
    server = ZabmHTTPServer(("127.0.0.1", 0), data_dir, provider)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    address = cast(tuple[str, int], server.server_address)
    try:
        yield address[1]
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


def web_request(
    port: int,
    method: str,
    path: str,
    body: bytes | None = None,
    headers: dict[str, str] | None = None,
    *,
    omit_content_length: bool = False,
) -> tuple[int, bytes]:
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    try:
        if omit_content_length:
            connection.putrequest(method, path)
            for name, value in (headers or {}).items():
                connection.putheader(name, value)
            connection.endheaders(body or b"")
        else:
            connection.request(method, path, body=body, headers=headers or {})
        response = connection.getresponse()
        return response.status, response.read()
    finally:
        connection.close()


def post_question(port: int, question: str) -> tuple[int, bytes]:
    return web_request(
        port,
        "POST",
        "/api/ask",
        json.dumps({"question": question}).encode(),
    )


def canonical_envelope(payload: dict[str, Any]) -> dict[str, Any]:
    """Strip the request-specific fields the acceptance docs say may differ."""
    return {key: value for key, value in payload.items() if key not in REQUEST_SPECIFIC_FIELDS}


def test_web_returns_the_same_supported_envelope_as_the_cli(
    evidence_pack: EvidencePack,
) -> None:
    with web_server(evidence_pack.data_dir) as port:
        status, body = post_question(port, SPEC_QUESTION)
    assert status == 200, body
    web_response = json.loads(body)

    cli_result = run_cli("ask", SPEC_QUESTION, "--data-dir", str(evidence_pack.data_dir), "--json")
    assert cli_result.returncode == 0, cli_result.stderr
    cli_response = json.loads(cli_result.stdout)

    assert web_response["status"] == "supported"
    assert web_response["response_type"] == "specification"
    assert web_response["claims"][0]["claim_id"] == "test-clamp-torque"
    assert web_response["specification"]["value"]["display"] == "2.8-3.4 N·m (25-30 in-lb)"
    assert web_response["citations"][0]["printed_page"] == 17
    assert canonical_envelope(web_response) == canonical_envelope(cli_response)


@pytest.mark.parametrize(
    ("question", "expected_status"),
    [
        (OUT_OF_SCOPE_QUESTION, "out_of_scope"),
        (NOT_FOUND_QUESTION, "not_found"),
    ],
)
def test_web_refusals_match_the_cli_and_carry_no_substantive_payload(
    evidence_pack: EvidencePack,
    question: str,
    expected_status: str,
) -> None:
    with web_server(evidence_pack.data_dir) as port:
        status, body = post_question(port, question)
    assert status == 200, body
    web_response = json.loads(body)

    cli_result = run_cli("ask", question, "--data-dir", str(evidence_pack.data_dir), "--json")
    assert cli_result.returncode == 0, cli_result.stderr
    cli_response = json.loads(cli_result.stdout)

    assert web_response["status"] == expected_status
    assert web_response["failure"] is not None
    assert web_response["claims"] == []
    assert web_response["citations"] == []
    assert web_response["specification"] is None
    assert web_response["compatibility"] is None
    assert web_response["procedure"] is None
    assert canonical_envelope(web_response) == canonical_envelope(cli_response)


def test_web_clarification_matches_the_cli_and_names_the_missing_fields(
    evidence_pack: EvidencePack,
) -> None:
    with web_server(evidence_pack.data_dir) as port:
        status, body = post_question(port, CLARIFICATION_QUESTION)
    assert status == 200, body
    web_response = json.loads(body)

    cli_result = run_cli(
        "ask",
        CLARIFICATION_QUESTION,
        "--data-dir",
        str(evidence_pack.data_dir),
        "--json",
    )
    assert cli_result.returncode == 0, cli_result.stderr
    cli_response = json.loads(cli_result.stdout)

    assert web_response["status"] == "clarification_required"
    assert web_response["clarification"]["message"] == (
        "Please identify the exact model and component."
    )
    assert web_response["clarification"]["missing_information"] == ["model", "component"]
    assert web_response["claims"] == []
    assert web_response["citations"] == []
    assert canonical_envelope(web_response) == canonical_envelope(cli_response)


def test_web_conflict_matches_the_cli_and_shows_every_candidate(tmp_path: Path) -> None:
    manifest_path, evidence_path, compatibility_path, data_dir = prepare_conflict_fixture(tmp_path)
    download_and_ingest(manifest_path, evidence_path, compatibility_path, data_dir)

    with web_server(data_dir) as port:
        status, body = post_question(port, CONFLICT_QUESTION)
    assert status == 200, body
    web_response = json.loads(body)

    cli_result = run_cli(
        "ask",
        CONFLICT_QUESTION,
        "--data-dir",
        str(data_dir),
        "--json",
    )
    assert cli_result.returncode == 0, cli_result.stderr
    cli_response = json.loads(cli_result.stdout)

    assert web_response["status"] == "conflicting_evidence"
    assert web_response["failure"]["code"] == "conflicting_evidence"
    assert web_response["conflicts"]["precedence_established"] is False
    assert [candidate["claim_id"] for candidate in web_response["conflicts"]["candidates"]] == [
        "test-clamp-torque-rev-b",
        "test-clamp-torque-rev-c",
    ]
    assert web_response["claims"] == []
    assert web_response["specification"] is None
    assert canonical_envelope(web_response) == canonical_envelope(cli_response)


def test_web_out_of_scope_refusal_does_not_consult_the_source_pack(
    evidence_pack: EvidencePack,
) -> None:
    with web_server(evidence_pack.data_dir) as port:
        status, body = post_question(port, OUT_OF_SCOPE_QUESTION)

    assert status == 200, body
    response = json.loads(body)
    assert response["status"] == "out_of_scope"
    assert response["source_pack_id"] == "not-consulted"


def test_web_serves_the_chat_page_and_unknown_routes_stay_json_errors(
    evidence_pack: EvidencePack,
) -> None:
    with web_server(evidence_pack.data_dir) as port:
        page_status, page_body = web_request(port, "GET", "/")
        missing_status, missing_body = web_request(port, "GET", "/nope")
        bad_api_status, bad_api_body = web_request(port, "POST", "/api/other", b"{}")

    assert page_status == 200
    assert b"<!doctype html>" in page_body
    assert missing_status == 404
    assert json.loads(missing_body) == {"error": "The requested page does not exist."}
    assert bad_api_status == 404
    assert json.loads(bad_api_body) == {"error": "The requested endpoint does not exist."}


@pytest.mark.parametrize(
    ("request_kwargs", "expected_status"),
    [
        ({"body": b'{"question":"x"}', "omit_content_length": True}, 411),
        ({"body": b"not json"}, 400),
        ({"body": b"[1, 2]"}, 400),
        ({"body": b'{"question": 42}'}, 400),
        ({"body": b'{"question": ""}'}, 400),
        ({"body": b'{"question": "   "}'}, 400),
        ({"body": json.dumps({"question": "q" * 1001}).encode()}, 400),
        ({"body": b""}, 413),
        ({"body": b'{"question":"' + b"x" * (MAX_REQUEST_BYTES + 1) + b'"}'}, 413),
    ],
)
def test_web_boundary_rejects_malformed_requests_without_answering(
    tmp_path: Path,
    request_kwargs: dict[str, Any],
    expected_status: int,
) -> None:
    with web_server(tmp_path / "unused-data") as port:
        status, body = web_request(port, "POST", "/api/ask", **request_kwargs)

    payload = json.loads(body)
    assert status == expected_status
    assert set(payload) == {"error"}, payload
    assert payload.get("error")


def test_web_reports_provider_failure_as_an_http_error(tmp_path: Path) -> None:
    with provider_server(response_body=b'{"choices": []}') as (provider_url, _):
        provider = configured_provider(
            provider="openai-compatible",
            base_url=provider_url,
            model="test-model",
            embedding_model="test-embedding",
            configuration="test-v1",
        )
        with web_server(tmp_path / "unused-data", provider) as port:
            status, body = post_question(port, SPEC_QUESTION)

        cli_result = run_cli(
            "ask",
            SPEC_QUESTION,
            "--data-dir",
            str(tmp_path / "unused-data"),
            "--provider",
            "openai-compatible",
            "--provider-url",
            provider_url,
            "--model",
            "test-model",
            "--embedding-model",
            "test-embedding",
            "--provider-configuration",
            "test-v1",
            "--json",
        )

    assert status == 502
    payload = json.loads(body)
    assert set(payload) == {"error"}
    assert "could not answer the request" in payload["error"]
    assert cli_result.returncode == 1
    assert cli_result.stdout == ""
    assert cli_result.stderr.startswith("zabm ask: ")
