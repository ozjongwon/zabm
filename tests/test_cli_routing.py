from __future__ import annotations

import json
from pathlib import Path

import pytest
from conftest import (
    complete_procedure_lines,
    prepare_procedure_fixture,
    prepare_source_fixture,
    provider_server,
    run_cli,
)
from conftest import download_and_ingest as download_and_ingest_procedure
from conftest import download_and_ingest_specification_only as download_and_ingest


@pytest.mark.slow
def test_cli_routes_a_non_english_request_through_a_semantic_route(
    tmp_path: Path,
) -> None:
    manifest_path, evidence_path, data_dir = prepare_source_fixture(tmp_path)
    download_and_ingest(manifest_path, evidence_path, data_dir)
    route = {
        "intent": "specification",
        "normalized_question": "What is the Trail Post Standard Remote clamp bolt torque?",
        "entities": [
            {"kind": "model", "text": "Trail Post"},
            {"kind": "component", "text": "remote clamp bolt"},
            {"kind": "attribute", "text": "torque"},
        ],
        "missing_fields": [],
        "ambiguous_fields": [],
        "candidate_intents": [],
    }
    generated = {
        "sentences": [
            {
                "claim_id": "test-clamp-torque",
                "text": (
                    "Test Manufacturer Trail Post remote clamp bolt torque is "
                    "2.8-3.4 N·m (25-30 in-lb)."
                ),
            }
        ]
    }

    with provider_server(generated, route_response=route) as (provider_url, requests):
        result = run_cli(
            "ask",
            "Welches Drehmoment gilt für die Klemmschraube am Trail Post?",
            "--data-dir",
            str(data_dir),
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
    assert response["status"] == "supported"
    assert response["response_type"] == "specification"
    assert response["routing"] == {
        "routing_version": "structured-intent-v1",
        "strategy": "model",
        "intent": "specification",
        "normalized_question": "What is the Trail Post Standard Remote clamp bolt torque?",
        "entities": route["entities"],
        "missing_fields": [],
        "ambiguous_fields": [],
        "candidate_intents": [],
    }
    assert len(requests) == 2
    assert any(
        "request-routing" in message["content"] for message in requests[0]["body"]["messages"]
    )
    assert not any(
        "request-routing" in message["content"] for message in requests[1]["body"]["messages"]
    )


@pytest.mark.slow
def test_cli_falls_back_to_prototype_routing_when_a_model_route_finds_no_evidence(
    tmp_path: Path,
) -> None:
    manifest_path, evidence_path, data_dir = prepare_source_fixture(tmp_path)
    download_and_ingest(manifest_path, evidence_path, data_dir)
    route: dict[str, object] = {
        "intent": "procedure",
        "normalized_question": "Service the component.",
        "entities": [],
        "missing_fields": [],
        "ambiguous_fields": [],
        "candidate_intents": [],
    }
    generated = {
        "sentences": [
            {
                "claim_id": "test-clamp-torque",
                "text": (
                    "Test Manufacturer Trail Post remote clamp bolt torque is "
                    "2.8-3.4 N·m (25-30 in-lb)."
                ),
            }
        ]
    }

    with provider_server(generated, route_response=route) as (provider_url, requests):
        result = run_cli(
            "ask",
            "What torque should I use for the Trail Post Standard Remote clamp bolt?",
            "--data-dir",
            str(data_dir),
            "--provider",
            "openai-compatible",
            "--provider-url",
            provider_url,
            "--model",
            "weak-routing-model",
            "--embedding-model",
            "local-embedding-model",
            "--provider-configuration",
            "local-test-v1",
            "--json",
        )

    assert result.returncode == 0, result.stderr
    response = json.loads(result.stdout)
    assert response["status"] == "supported"
    assert response["routing"]["strategy"] == "prototype"
    assert response["routing"]["intent"] == "specification"
    assert response["provider"]["model"] == "weak-routing-model"
    assert len(requests) == 2
    assert (
        "What torque should I use for the Trail Post"
        in requests[1]["body"]["messages"][-1]["content"]
    )


def test_cli_falls_back_to_prototype_when_a_model_marks_a_procedure_ambiguous(
    tmp_path: Path,
) -> None:
    manifest_path, evidence_path, compatibility_path, data_dir = prepare_procedure_fixture(
        tmp_path,
        complete_procedure_lines(),
    )
    download_and_ingest_procedure(
        manifest_path,
        evidence_path,
        compatibility_path,
        data_dir,
    )
    route = {
        "intent": "ambiguous",
        "normalized_question": "What are the steps for the Trail Post spring replacement?",
        "entities": [{"kind": "task", "text": "Trail Post spring replacement"}],
        "missing_fields": ["what the task refers to"],
        "ambiguous_fields": ["Trail Post spring replacement"],
        "candidate_intents": ["procedure", "specification"],
    }
    procedure_id = "test-manual#trail-post-spring-replacement-p1"
    generated = {
        "sentences": [
            {
                "claim_id": f"{procedure_id}#step-1",
                "text": "Step 1: Remove the spring cap.",
            },
            {
                "claim_id": f"{procedure_id}#step-1-warning-1",
                "text": "Notice: Hold the spring under compression.",
            },
            {
                "claim_id": f"{procedure_id}#step-2",
                "text": "Step 2: Replace the spring.",
            },
            {
                "claim_id": f"{procedure_id}#step-3",
                "text": "Step 3: Install the spring cap.",
            },
        ]
    }

    with provider_server(generated, route_response=route) as (provider_url, requests):
        result = run_cli(
            "ask",
            "What are the steps to replace the Trail Post spring?",
            "--data-dir",
            str(data_dir),
            "--provider",
            "openai-compatible",
            "--provider-url",
            provider_url,
            "--model",
            "over-cautious-router",
            "--embedding-model",
            "local-embedding-model",
            "--provider-configuration",
            "local-test-v1",
            "--json",
        )

    assert result.returncode == 0, result.stderr
    response = json.loads(result.stdout)
    assert response["status"] == "supported"
    assert response["response_type"] == "procedure"
    assert response["routing"]["strategy"] == "prototype"
    assert response["routing"]["intent"] == "procedure"
    assert [step["number"] for step in response["procedure"]["steps"]] == [1, 2, 3]
    assert len(requests) == 2


def test_cli_requests_clarification_when_the_request_family_is_ambiguous(
    tmp_path: Path,
) -> None:
    route = {
        "intent": "ambiguous",
        "normalized_question": "Trail Post",
        "entities": [{"kind": "model", "text": "Trail Post"}],
        "missing_fields": ["task"],
        "ambiguous_fields": ["question_family"],
        "candidate_intents": ["specification", "procedure"],
    }

    with provider_server({"sentences": []}, route_response=route) as (provider_url, requests):
        result = run_cli(
            "ask",
            "Trail Post",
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
    assert response["status"] == "clarification_required"
    assert response["response_type"] == "ambiguous"
    assert response["claims"] == []
    assert response["citations"] == []
    assert response["clarification"] == {
        "message": (
            "Please clarify whether you need a specification, compatibility result, or procedure."
        ),
        "missing_information": ["question family", "task"],
    }
    assert response["routing"]["intent"] == "ambiguous"
    assert response["routing"]["candidate_intents"] == ["specification", "procedure"]
    assert len(requests) == 1


def test_router_output_cannot_set_status_or_citations(tmp_path: Path) -> None:
    route = {
        "intent": "specification",
        "normalized_question": "What is the Trail Post clamp bolt torque?",
        "entities": [],
        "missing_fields": [],
        "ambiguous_fields": [],
        "candidate_intents": [],
        "status": "supported",
        "citations": ["fabricated"],
    }

    with provider_server(
        {"sentences": []},
        route_response=route,
    ) as (provider_url, _):
        result = run_cli(
            "ask",
            "What is the Trail Post clamp bolt torque?",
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

    assert result.returncode == 1
    assert result.stdout == ""
    assert "provider returned an invalid request-routing result" in result.stderr
