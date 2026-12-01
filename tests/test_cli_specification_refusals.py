from __future__ import annotations

import copy
import json
from pathlib import Path

import pytest
from conftest import (
    download_and_ingest_specification_only,
    prepare_source_fixture,
    provider_server,
    run_cli,
)
from test_cli_specification import update_specification


@pytest.mark.slow
def test_cli_rejects_generated_prose_without_a_validated_claim(
    tmp_path: Path,
) -> None:
    manifest_path, evidence_path, data_dir = prepare_source_fixture(tmp_path)
    download_and_ingest_specification_only(manifest_path, evidence_path, data_dir)
    generated = {
        "sentences": [
            {
                "claim_id": "test-clamp-torque",
                "text": "Trail Post remote clamp bolt torque is 2.8-3.4 N·m.",
            },
            {
                "claim_id": "invented-claim",
                "text": "Apply thread-locking compound before installation.",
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
            "local-open-weight-model",
            "--embedding-model",
            "local-embedding-model",
            "--provider-configuration",
            "local-test-v1",
            "--json",
        )

    assert result.returncode == 0, result.stderr
    response = json.loads(result.stdout)
    assert response["status"] == "not_found"
    assert "claim IDs did not match" in response["failure"]["message"]
    assert "invented-claim" in response["failure"]["message"]
    assert response["specification"] is None
    assert response["claims"] == []
    assert response["citations"] == []
    assert response["provider"]["model"] == "local-open-weight-model"


@pytest.mark.slow
def test_cli_rejects_a_generated_number_absent_from_the_validated_claim(
    tmp_path: Path,
) -> None:
    manifest_path, evidence_path, data_dir = prepare_source_fixture(tmp_path)
    download_and_ingest_specification_only(manifest_path, evidence_path, data_dir)
    generated = {
        "sentences": [
            {
                "claim_id": "test-clamp-torque",
                "text": "Trail Post remote clamp bolt torque is 9 N·m.",
            }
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
            "local-open-weight-model",
            "--embedding-model",
            "local-embedding-model",
            "--provider-configuration",
            "local-test-v1",
            "--json",
        )

    assert result.returncode == 0, result.stderr
    response = json.loads(result.stdout)
    assert response["status"] == "not_found"
    assert "unsupported number" in response["failure"]["message"]
    assert response["specification"] is None
    assert response["claims"] == []
    assert response["citations"] == []


@pytest.mark.slow
def test_cli_rejects_extra_advice_attached_to_a_validated_claim_id(
    tmp_path: Path,
) -> None:
    manifest_path, evidence_path, data_dir = prepare_source_fixture(tmp_path)
    download_and_ingest_specification_only(manifest_path, evidence_path, data_dir)
    generated = {
        "sentences": [
            {
                "claim_id": "test-clamp-torque",
                "text": (
                    "Trail Post remote clamp bolt torque is 2.8-3.4 N·m. "
                    "Apply grease before installation."
                ),
            }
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
            "local-open-weight-model",
            "--embedding-model",
            "local-embedding-model",
            "--provider-configuration",
            "local-test-v1",
            "--json",
        )

    assert result.returncode == 0, result.stderr
    response = json.loads(result.stdout)
    assert response["status"] == "not_found"
    assert "unsupported content" in response["failure"]["message"]
    assert response["specification"] is None
    assert response["claims"] == []
    assert response["citations"] == []


@pytest.mark.slow
def test_generated_output_cannot_set_response_status_or_citations(
    tmp_path: Path,
) -> None:
    manifest_path, evidence_path, data_dir = prepare_source_fixture(tmp_path)
    download_and_ingest_specification_only(manifest_path, evidence_path, data_dir)
    generated = {
        "sentences": [
            {
                "claim_id": "test-clamp-torque",
                "text": "Trail Post remote clamp bolt torque is 2.8-3.4 N·m.",
            }
        ],
        "status": "out_of_scope",
        "citations": [],
        "response_type": "out_of_scope",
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
            "local-open-weight-model",
            "--embedding-model",
            "local-embedding-model",
            "--provider-configuration",
            "local-test-v1",
            "--json",
        )

    assert result.returncode == 0, result.stderr
    response = json.loads(result.stdout)
    assert response["status"] == "not_found"
    assert response["response_type"] == "specification"
    assert response["citations"] == []


@pytest.mark.slow
def test_cli_asks_for_the_missing_detail_when_an_alias_is_ambiguous(
    tmp_path: Path,
) -> None:
    manifest_path, evidence_path, data_dir = prepare_source_fixture(tmp_path)
    payload = json.loads(evidence_path.read_text(encoding="utf-8"))
    first = payload["specifications"][0]
    first["aliases"] = ["Trail Post remote torque"]
    second = copy.deepcopy(first)
    second["id"] = "test-clamp-torque-left"
    second["component"] = "left remote clamp bolt"
    second["conditions"] = [
        "Remote: Standard Remote",
        "Side: left",
        "Fastener: left remote clamp bolt",
    ]
    payload["specifications"].append(second)
    evidence_path.write_text(json.dumps(payload), encoding="utf-8")
    download_and_ingest_specification_only(manifest_path, evidence_path, data_dir)

    result = run_cli(
        "ask",
        "What is the Trail Post remote torque?",
        "--data-dir",
        str(data_dir),
        "--json",
    )

    assert result.returncode == 0, result.stderr
    response = json.loads(result.stdout)
    assert response["status"] == "clarification_required"
    assert response["failure"] is None
    assert response["clarification"]["message"] == ("Please identify the exact component and side.")
    assert response["clarification"]["missing_information"] == ["component", "side"]
    assert response["specification"] is None
    assert response["claims"] == []
    assert response["citations"] == []


@pytest.mark.slow
def test_cli_asks_for_a_missing_component_instead_of_treating_it_as_not_found(
    tmp_path: Path,
) -> None:
    manifest_path, evidence_path, data_dir = prepare_source_fixture(tmp_path)
    download_and_ingest_specification_only(manifest_path, evidence_path, data_dir)

    result = run_cli(
        "ask",
        "What is the Trail Post torque?",
        "--data-dir",
        str(data_dir),
        "--json",
    )

    assert result.returncode == 0, result.stderr
    response = json.loads(result.stdout)
    assert response["status"] == "clarification_required"
    assert response["clarification"] == {
        "message": "Please identify the exact component.",
        "missing_information": ["component"],
    }
    assert response["specification"] is None
    assert response["claims"] == []


@pytest.mark.slow
def test_cli_renders_a_clarification_request_without_a_traceback(
    tmp_path: Path,
) -> None:
    manifest_path, evidence_path, data_dir = prepare_source_fixture(tmp_path)
    download_and_ingest_specification_only(manifest_path, evidence_path, data_dir)

    result = run_cli(
        "ask",
        "What is the Trail Post torque?",
        "--data-dir",
        str(data_dir),
    )

    assert result.returncode == 0, result.stderr
    assert result.stdout == "clarification_required: Please identify the exact component.\n"


@pytest.mark.slow
def test_cli_refuses_an_adjacent_model_without_substituting_a_specification(
    tmp_path: Path,
) -> None:
    manifest_path, evidence_path, data_dir = prepare_source_fixture(tmp_path)
    download_and_ingest_specification_only(manifest_path, evidence_path, data_dir)

    result = run_cli(
        "ask",
        "What is the Trail Post V9 Standard Remote clamp bolt torque?",
        "--data-dir",
        str(data_dir),
        "--json",
    )

    assert result.returncode == 0, result.stderr
    response = json.loads(result.stdout)
    assert response["status"] == "not_found"
    assert response["failure"]["code"] == "not_found"
    assert response["specification"] is None
    assert response["claims"] == []
    assert response["citations"] == []
    assert "Trail Post" not in response["failure"]["message"]


@pytest.mark.slow
def test_cli_returns_not_found_for_a_specification_outside_the_source_pack(
    tmp_path: Path,
) -> None:
    manifest_path, evidence_path, data_dir = prepare_source_fixture(tmp_path)
    download_and_ingest_specification_only(manifest_path, evidence_path, data_dir)

    result = run_cli(
        "ask",
        "What is the Trail Post dropper cable torque?",
        "--data-dir",
        str(data_dir),
        "--json",
    )

    assert result.returncode == 0, result.stderr
    response = json.loads(result.stdout)
    assert response["status"] == "not_found"
    assert response["failure"]["code"] == "not_found"
    assert response["specification"] is None
    assert response["claims"] == []
    assert response["citations"] == []


@pytest.mark.slow
def test_cli_rejects_a_specification_value_not_in_its_evidence_excerpt(
    tmp_path: Path,
) -> None:
    manifest_path, evidence_path, data_dir = prepare_source_fixture(tmp_path)
    update_specification(
        evidence_path,
        value={"minimum": 4.0, "maximum": 5.0, "display": "4.0-5.0 N·m"},
    )
    download_and_ingest_specification_only(manifest_path, evidence_path, data_dir)

    result = run_cli(
        "ask",
        "What is the Trail Post Standard Remote clamp bolt torque?",
        "--data-dir",
        str(data_dir),
        "--json",
    )

    assert result.returncode == 0, result.stderr
    response = json.loads(result.stdout)
    assert response["status"] == "not_found"
    assert "numeric value" in response["failure"]["message"]
    assert response["specification"] is None
    assert response["claims"] == []
    assert response["citations"] == []


@pytest.mark.slow
def test_cli_rejects_a_numeric_field_not_in_its_evidence_excerpt(
    tmp_path: Path,
) -> None:
    manifest_path, evidence_path, data_dir = prepare_source_fixture(tmp_path)
    update_specification(evidence_path, value={"minimum": 3.2})
    download_and_ingest_specification_only(manifest_path, evidence_path, data_dir)

    result = run_cli(
        "ask",
        "What is the Trail Post Standard Remote clamp bolt torque?",
        "--data-dir",
        str(data_dir),
        "--json",
    )

    assert result.returncode == 0, result.stderr
    response = json.loads(result.stdout)
    assert response["status"] == "not_found"
    assert "numeric value" in response["failure"]["message"]
    assert response["specification"] is None


@pytest.mark.slow
def test_cli_rejects_a_specification_with_an_invalid_citation(
    tmp_path: Path,
) -> None:
    manifest_path, evidence_path, data_dir = prepare_source_fixture(tmp_path)
    update_specification(evidence_path, citation_updates={"section": "Missing section"})
    download_and_ingest_specification_only(manifest_path, evidence_path, data_dir)

    result = run_cli(
        "ask",
        "What is the Trail Post Standard Remote clamp bolt torque?",
        "--data-dir",
        str(data_dir),
        "--json",
    )

    assert result.returncode == 0, result.stderr
    response = json.loads(result.stdout)
    assert response["status"] == "not_found"
    assert "cited section" in response["failure"]["message"]
    assert response["specification"] is None
    assert response["citations"] == []


@pytest.mark.slow
def test_cli_rejects_a_specification_without_a_unit(tmp_path: Path) -> None:
    manifest_path, evidence_path, data_dir = prepare_source_fixture(tmp_path)
    update_specification(evidence_path, value={"unit": ""})
    download_and_ingest_specification_only(manifest_path, evidence_path, data_dir)

    result = run_cli(
        "ask",
        "What is the Trail Post Standard Remote clamp bolt torque?",
        "--data-dir",
        str(data_dir),
        "--json",
    )

    assert result.returncode == 0, result.stderr
    response = json.loads(result.stdout)
    assert response["status"] == "not_found"
    assert "unit" in response["failure"]["message"]
    assert response["specification"] is None


@pytest.mark.slow
def test_cli_rejects_a_unit_that_does_not_match_the_evidence_excerpt(
    tmp_path: Path,
) -> None:
    manifest_path, evidence_path, data_dir = prepare_source_fixture(tmp_path)
    update_specification(evidence_path, value={"unit": "mm"})
    download_and_ingest_specification_only(manifest_path, evidence_path, data_dir)

    result = run_cli(
        "ask",
        "What is the Trail Post Standard Remote clamp bolt torque?",
        "--data-dir",
        str(data_dir),
        "--json",
    )

    assert result.returncode == 0, result.stderr
    response = json.loads(result.stdout)
    assert response["status"] == "not_found"
    assert "unit does not match" in response["failure"]["message"]
    assert response["specification"] is None


@pytest.mark.slow
def test_cli_rejects_a_specification_without_required_conditions(tmp_path: Path) -> None:
    manifest_path, evidence_path, data_dir = prepare_source_fixture(tmp_path)
    update_specification(evidence_path, specification_updates={"conditions": []})
    download_and_ingest_specification_only(manifest_path, evidence_path, data_dir)

    result = run_cli(
        "ask",
        "What is the Trail Post Standard Remote clamp bolt torque?",
        "--data-dir",
        str(data_dir),
        "--json",
    )

    assert result.returncode == 0, result.stderr
    response = json.loads(result.stdout)
    assert response["status"] == "not_found"
    assert "conditions" in response["failure"]["message"]
    assert response["specification"] is None


@pytest.mark.slow
def test_cli_does_not_answer_from_an_unverified_extraction(tmp_path: Path) -> None:
    manifest_path, evidence_path, data_dir = prepare_source_fixture(tmp_path)
    update_specification(
        evidence_path,
        specification_updates={
            "verification": {
                "status": "machine_extracted",
                "verified_by": "",
                "verified_at": None,
            }
        },
    )
    download_and_ingest_specification_only(manifest_path, evidence_path, data_dir)

    result = run_cli(
        "ask",
        "What is the Trail Post Standard Remote clamp bolt torque?",
        "--data-dir",
        str(data_dir),
        "--json",
    )

    assert result.returncode == 0, result.stderr
    response = json.loads(result.stdout)
    assert response["status"] == "not_found"
    assert "human verification" in response["failure"]["message"]
    assert response["specification"] is None
