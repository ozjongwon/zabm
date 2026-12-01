from __future__ import annotations

import json
from pathlib import Path

import pytest
from conftest import download_and_ingest_specification_only as download_and_ingest
from conftest import (
    prepare_source_fixture,
    provider_server,
    run_cli,
)


@pytest.mark.slow
def test_cli_reports_the_model_response_when_claim_phrasing_is_invalid(
    tmp_path: Path,
) -> None:
    manifest_path, evidence_path, data_dir = prepare_source_fixture(tmp_path)
    download_and_ingest(manifest_path, evidence_path, data_dir)
    route: dict[str, object] = {
        "intent": "specification",
        "normalized_question": "What is the Trail Post Standard Remote clamp bolt torque?",
        "entities": [],
        "missing_fields": [],
        "ambiguous_fields": [],
        "candidate_intents": [],
    }
    model_response = "The torque is 2.8-3.4 N·m, but this is not JSON."

    with provider_server(
        {"sentences": []},
        route_response=route,
        generated_response_body=json.dumps(
            {
                "choices": [
                    {
                        "message": {
                            "role": "assistant",
                            "content": model_response,
                        }
                    }
                ]
            }
        ).encode(),
    ) as (provider_url, _):
        result = run_cli(
            "ask",
            "What is the Trail Post Standard Remote clamp bolt torque?",
            "--data-dir",
            str(data_dir),
            "--provider",
            "openai-compatible",
            "--provider-url",
            provider_url,
            "--model",
            "weak-phrasing-model",
            "--embedding-model",
            "local-embedding-model",
            "--provider-configuration",
            "local-test-v1",
            "--json",
        )

    assert result.returncode == 0, result.stderr
    response = json.loads(result.stdout)
    assert response["status"] == "not_found"
    assert response["failure"]["message"] == (
        "Generated answer was rejected because the model response was not valid "
        f"claim-linked JSON. Response: {model_response}"
    )


@pytest.mark.slow
def test_cli_accepts_a_claim_split_across_multiple_generated_sentences(
    tmp_path: Path,
) -> None:
    manifest_path, evidence_path, data_dir = prepare_source_fixture(tmp_path)
    download_and_ingest(manifest_path, evidence_path, data_dir)
    generated = {
        "sentences": [
            {
                "claim_id": "test-clamp-torque",
                "text": "Test Manufacturer Trail Post remote clamp bolt torque",
            },
            {
                "claim_id": "test-clamp-torque",
                "text": "is 2.8-3.4 N·m (25-30 in-lb).",
            },
        ]
    }

    with provider_server(generated) as (provider_url, _):
        result = run_cli(
            "ask",
            "What is the Trail Post Standard Remote clamp bolt torque?",
            "--data-dir",
            str(data_dir),
            "--provider",
            "openai-compatible",
            "--provider-url",
            provider_url,
            "--model",
            "sentence-splitting-model",
            "--embedding-model",
            "local-embedding-model",
            "--provider-configuration",
            "local-test-v1",
            "--json",
        )

    assert result.returncode == 0, result.stderr
    response = json.loads(result.stdout)
    assert response["status"] == "supported"
    assert response["claims"] == [
        {
            "claim_id": "test-clamp-torque",
            "evidence_ids": ["test-clamp-torque"],
            "text": (
                "Test Manufacturer Trail Post remote clamp bolt torque "
                "is 2.8-3.4 N·m (25-30 in-lb)."
            ),
        }
    ]
