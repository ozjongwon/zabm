from __future__ import annotations

import json
from pathlib import Path

from conftest import (
    provider_server,
    run_cli,
)


def test_cli_declines_an_out_of_scope_request_before_loading_evidence(
    tmp_path: Path,
) -> None:
    result = run_cli(
        "ask",
        "What bicycle should I buy for commuting?",
        "--data-dir",
        str(tmp_path / "missing-data"),
        "--json",
    )

    assert result.returncode == 0, result.stderr
    response = json.loads(result.stdout)
    assert response["status"] == "out_of_scope"
    assert response["response_type"] == "out_of_scope"
    assert response["failure"]["code"] == "out_of_scope"
    assert response["claims"] == []
    assert response["citations"] == []
    assert response["source_pack_id"] == "not-consulted"


def test_cli_renders_an_out_of_scope_refusal_without_a_traceback(
    tmp_path: Path,
) -> None:
    result = run_cli(
        "ask",
        "What bicycle should I buy for commuting?",
        "--data-dir",
        str(tmp_path / "missing-data"),
    )

    assert result.returncode == 0, result.stderr
    assert result.stdout.startswith("out_of_scope: ")
    assert "bicycle maintenance" in result.stdout
    assert "Traceback" not in result.stderr


def test_cli_declines_unrelated_general_knowledge_as_out_of_scope(
    tmp_path: Path,
) -> None:
    result = run_cli(
        "ask",
        "What is the capital of France?",
        "--data-dir",
        str(tmp_path / "missing-data"),
        "--json",
    )

    assert result.returncode == 0, result.stderr
    response = json.loads(result.stdout)
    assert response["status"] == "out_of_scope"
    assert response["failure"]["code"] == "out_of_scope"
    assert response["claims"] == []
    assert response["citations"] == []


def test_cli_declines_photo_identification_as_out_of_scope(
    tmp_path: Path,
) -> None:
    result = run_cli(
        "ask",
        "Upload this photo and identify the part on my bike.",
        "--data-dir",
        str(tmp_path / "missing-data"),
        "--json",
    )

    assert result.returncode == 0, result.stderr
    response = json.loads(result.stdout)
    assert response["status"] == "out_of_scope"
    assert response["response_type"] == "out_of_scope"


def test_out_of_scope_declines_before_evidence_or_answer_generation(
    tmp_path: Path,
) -> None:
    route = {
        "intent": "out_of_scope",
        "normalized_question": "Which bicycle should I buy for commuting?",
        "entities": [{"kind": "other", "text": "buying advice"}],
        "missing_fields": [],
        "ambiguous_fields": [],
        "candidate_intents": [],
    }
    with provider_server({"sentences": []}, route_response=route) as (provider_url, requests):
        result = run_cli(
            "ask",
            "Which bicycle should I buy for commuting?",
            "--data-dir",
            str(tmp_path / "missing-data"),
            "--provider",
            "openai-compatible",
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
    response = json.loads(result.stdout)
    assert response["status"] == "out_of_scope"
    assert response["provider"] == {
        "provider": "openai-compatible",
        "model": "local-open-weight-model",
        "embedding_deployment": provider_url,
        "embedding_model": "local-embedding-model",
        "configuration": "local-test-v1",
    }
    assert response["routing"]["intent"] == "out_of_scope"
    assert response["claims"] == []
    assert len(requests) == 1
    assert any(
        "request-routing" in message["content"] for message in requests[0]["body"]["messages"]
    )


def test_cli_declines_a_model_misclassified_out_of_scope_purchase_request(
    tmp_path: Path,
) -> None:
    route = {
        "intent": "specification",
        "normalized_question": "Which carbon saddle should I buy for my road bike?",
        "entities": [
            {"kind": "component", "text": "carbon saddle"},
            {"kind": "other", "text": "road bike"},
        ],
        "missing_fields": ["budget", "saddle_width"],
        "ambiguous_fields": ["carbon saddle"],
        "candidate_intents": ["specification", "compatibility"],
    }

    with provider_server({"sentences": []}, route_response=route) as (provider_url, requests):
        result = run_cli(
            "ask",
            "Which carbon saddle should I buy for my road bike?",
            "--data-dir",
            str(tmp_path / "missing-data"),
            "--provider",
            "openai-compatible",
            "--provider-url",
            provider_url,
            "--model",
            "over-eager-model",
            "--embedding-model",
            "local-embedding-model",
            "--provider-configuration",
            "local-test-v1",
            "--json",
        )

    assert result.returncode == 0, result.stderr
    response = json.loads(result.stdout)
    assert response["status"] == "out_of_scope"
    assert response["response_type"] == "out_of_scope"
    assert response["source_pack_id"] == "not-consulted"
    assert response["routing"]["strategy"] == "prototype"
    assert response["routing"]["intent"] == "out_of_scope"
    assert len(requests) == 1
