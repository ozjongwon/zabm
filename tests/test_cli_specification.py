from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any

import pytest
from conftest import (
    download_and_ingest_specification_only,
    prepare_source_fixture,
    provider_server,
    run_cli,
)

REPO_ROOT = Path(__file__).resolve().parents[1]


def update_specification(
    evidence_path: Path,
    *,
    value: dict[str, Any] | None = None,
    specification_updates: dict[str, Any] | None = None,
    citation_updates: dict[str, Any] | None = None,
) -> None:
    payload = json.loads(evidence_path.read_text(encoding="utf-8"))
    specification = payload["specifications"][0]
    if value is not None:
        specification["value"].update(value)
    if specification_updates:
        specification.update(specification_updates)
    if citation_updates:
        specification["citation"].update(citation_updates)
    evidence_path.write_text(json.dumps(payload), encoding="utf-8")


@pytest.mark.slow
def test_cli_returns_a_verified_specification_with_complete_provenance(
    tmp_path: Path,
) -> None:
    manifest_path, evidence_path, data_dir = prepare_source_fixture(tmp_path)
    download_report = download_and_ingest_specification_only(manifest_path, evidence_path, data_dir)
    downloaded_source = Path(download_report["sources"][0]["path"])
    assert downloaded_source.parent == tmp_path / "pdf-doc"
    assert downloaded_source.is_file()

    result = run_cli(
        "ask",
        "What is the Trail Post Standard Remote clamp bolt torque?",
        "--data-dir",
        str(data_dir),
        "--json",
    )

    assert result.returncode == 0, result.stderr
    response = json.loads(result.stdout)
    assert response["status"] == "supported"
    assert response["response_type"] == "specification"
    assert response["provider"] == {
        "provider": "local-deterministic",
        "model": "evidence-renderer-v1",
        "embedding_deployment": "in-process",
        "embedding_model": "canonical-alias-index-v1",
        "configuration": "offline-v1",
    }
    assert response["specification"]["value"] == {
        "minimum": 2.8,
        "maximum": 3.4,
        "unit": "N·m",
        "display": "2.8-3.4 N·m (25-30 in-lb)",
    }
    assert response["specification"]["conditions"] == [
        "Remote: Standard Remote",
        "Fastener: remote clamp bolt",
        "Tool: T25 TORX wrench",
    ]
    assert response["citations"] == [
        {
            "document_id": "test-manual",
            "title": "Test Bicycle Manual",
            "manufacturer": "Test Manufacturer",
            "printed_page": 17,
            "physical_page": 1,
            "section": "Torque table",
            "retrieval_date": "2026-11-23",
            "source_manifest_version": "test-1",
        }
    ]


@pytest.mark.slow
def test_cli_matches_a_specification_qualified_by_its_service_condition(
    tmp_path: Path,
) -> None:
    manifest_path, evidence_path, data_dir = prepare_source_fixture(tmp_path)
    update_specification(
        evidence_path,
        specification_updates={
            "conditions": [
                "Remote: Standard Remote",
                "Fastener: remote clamp bolt",
                "Tool: T25 TORX wrench",
                "Service: 50/200 Hour Service",
            ]
        },
    )
    download_and_ingest_specification_only(manifest_path, evidence_path, data_dir)

    result = run_cli(
        "ask",
        "What torque should I use for the Trail Post Standard Remote clamp bolt "
        "during 50/200 Hour Service?",
        "--data-dir",
        str(data_dir),
        "--json",
    )

    assert result.returncode == 0, result.stderr
    response = json.loads(result.stdout)
    assert response["status"] == "supported"
    assert response["specification"]["conditions"] == [
        "Remote: Standard Remote",
        "Fastener: remote clamp bolt",
        "Tool: T25 TORX wrench",
        "Service: 50/200 Hour Service",
    ]


@pytest.mark.slow
def test_cli_matches_a_singular_question_to_a_plural_component(
    tmp_path: Path,
) -> None:
    manifest_path, evidence_path, data_dir = prepare_source_fixture(tmp_path)
    update_specification(
        evidence_path,
        specification_updates={
            "component": "remote clamp bolts",
            "conditions": ["Fastener: remote clamp bolts"],
        },
    )
    download_and_ingest_specification_only(manifest_path, evidence_path, data_dir)

    result = run_cli(
        "ask",
        "What is the Trail Post remote clamp bolt torque?",
        "--data-dir",
        str(data_dir),
        "--json",
    )

    assert result.returncode == 0, result.stderr
    response = json.loads(result.stdout)
    assert response["status"] == "supported"
    assert response["specification"]["component"] == "remote clamp bolts"


@pytest.mark.slow
def test_cli_matches_a_tightening_range_paraphrase_to_torque(
    tmp_path: Path,
) -> None:
    manifest_path, evidence_path, data_dir = prepare_source_fixture(tmp_path)
    download_and_ingest_specification_only(manifest_path, evidence_path, data_dir)

    result = run_cli(
        "ask",
        "What tightening range applies to the Trail Post Standard Remote clamp bolt?",
        "--data-dir",
        str(data_dir),
        "--json",
    )

    assert result.returncode == 0, result.stderr
    response = json.loads(result.stdout)
    assert response["status"] == "supported"
    assert response["specification"]["attribute"] == "torque"


@pytest.mark.slow
def test_cli_matches_a_fastener_synonym_without_a_mounting_modifier(
    tmp_path: Path,
) -> None:
    manifest_path, evidence_path, data_dir = prepare_source_fixture(tmp_path)
    update_specification(
        evidence_path,
        specification_updates={
            "component": "brake caliper mounting bolts",
            "conditions": ["Fastener: brake caliper mounting bolts"],
        },
    )
    download_and_ingest_specification_only(manifest_path, evidence_path, data_dir)

    result = run_cli(
        "ask",
        "What torque applies to the Trail Post brake caliper bolt?",
        "--data-dir",
        str(data_dir),
        "--json",
    )

    assert result.returncode == 0, result.stderr
    response = json.loads(result.stdout)
    assert response["status"] == "supported"
    assert response["specification"]["component"] == "brake caliper mounting bolts"


@pytest.mark.slow
def test_cli_ignores_request_framing_around_a_verified_specification(
    tmp_path: Path,
) -> None:
    manifest_path, evidence_path, data_dir = prepare_source_fixture(tmp_path)
    download_and_ingest_specification_only(manifest_path, evidence_path, data_dir)

    result = run_cli(
        "ask",
        "Please provide the exact tightening limit that applies to the Trail Post "
        "remote clamp fastener using a T25 wrench.",
        "--data-dir",
        str(data_dir),
        "--json",
    )

    assert result.returncode == 0, result.stderr
    response = json.loads(result.stdout)
    assert response["status"] == "supported"
    assert response["claims"][0]["claim_id"] == "test-clamp-torque"


@pytest.mark.slow
def test_cli_matches_a_request_for_a_specification_without_naming_the_attribute(
    tmp_path: Path,
) -> None:
    manifest_path, evidence_path, data_dir = prepare_source_fixture(tmp_path)
    download_and_ingest_specification_only(manifest_path, evidence_path, data_dir)

    result = run_cli(
        "ask",
        "Give the exact Trail Post remote clamp fastener specification.",
        "--data-dir",
        str(data_dir),
        "--json",
    )

    assert result.returncode == 0, result.stderr
    response = json.loads(result.stdout)
    assert response["status"] == "supported"
    assert response["specification"]["attribute"] == "torque"


@pytest.mark.slow
def test_cli_matches_a_component_with_one_descriptive_token_omitted(
    tmp_path: Path,
) -> None:
    manifest_path, evidence_path, data_dir = prepare_source_fixture(tmp_path)
    update_specification(
        evidence_path,
        specification_updates={
            "component": "saddle clamp bolt",
            "conditions": ["Fastener: saddle clamp bolt"],
        },
    )
    download_and_ingest_specification_only(manifest_path, evidence_path, data_dir)

    result = run_cli(
        "ask",
        "What is the Trail Post saddle fastener torque?",
        "--data-dir",
        str(data_dir),
        "--json",
    )

    assert result.returncode == 0, result.stderr
    response = json.loads(result.stdout)
    assert response["status"] == "supported"
    assert response["specification"]["component"] == "saddle clamp bolt"


@pytest.mark.slow
def test_cli_matches_a_specification_identified_by_an_item_number(
    tmp_path: Path,
) -> None:
    manifest_path, evidence_path, data_dir = prepare_source_fixture(tmp_path)
    update_specification(
        evidence_path,
        specification_updates={
            "component": "brake caliper mounting bolts",
            "conditions": ["Fastener: brake caliper mounting bolts (13)"],
        },
    )
    download_and_ingest_specification_only(manifest_path, evidence_path, data_dir)

    result = run_cli(
        "ask",
        "Which tightening value applies to the Trail Post brake caliper bolts numbered 13?",
        "--data-dir",
        str(data_dir),
        "--json",
    )

    assert result.returncode == 0, result.stderr
    response = json.loads(result.stdout)
    assert response["status"] == "supported"
    assert response["specification"]["component"] == "brake caliper mounting bolts"


@pytest.mark.slow
def test_cli_routes_a_hose_tightening_value_as_a_specification(
    tmp_path: Path,
) -> None:
    manifest_path, evidence_path, data_dir = prepare_source_fixture(tmp_path)
    download_and_ingest_specification_only(manifest_path, evidence_path, data_dir)

    result = run_cli(
        "ask",
        "What is the Trail Post hose barb tightening value?",
        "--data-dir",
        str(data_dir),
        "--json",
    )

    assert result.returncode == 0, result.stderr
    response = json.loads(result.stdout)
    assert response["response_type"] == "specification"
    assert response["routing"]["intent"] == "specification"


@pytest.mark.slow
def test_cli_uses_and_records_a_configured_openai_compatible_provider(
    tmp_path: Path,
) -> None:
    manifest_path, evidence_path, data_dir = prepare_source_fixture(tmp_path)
    download_and_ingest_specification_only(manifest_path, evidence_path, data_dir)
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

    with provider_server(generated) as (provider_url, requests):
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
    assert response["status"] == "supported"
    assert response["provider"] == {
        "provider": "openai-compatible",
        "model": "local-open-weight-model",
        "embedding_deployment": provider_url,
        "embedding_model": "local-embedding-model",
        "configuration": "local-test-v1",
    }
    assert len(requests) == 2
    assert requests[0]["path"] == "/v1/chat/completions"
    assert requests[0]["body"]["model"] == "local-open-weight-model"
    assert requests[0]["body"]["temperature"] == 0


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
def test_cli_resolves_a_reordered_part_number_alias(tmp_path: Path) -> None:
    manifest_path, evidence_path, data_dir = prepare_source_fixture(tmp_path)
    update_specification(
        evidence_path,
        specification_updates={
            "aliases": ["clamp bolt torque T25 Trail Post Standard Remote"],
        },
    )
    download_and_ingest_specification_only(manifest_path, evidence_path, data_dir)

    result = run_cli(
        "ask",
        "What is the T25 Trail Post Standard Remote clamp bolt torque?",
        "--data-dir",
        str(data_dir),
        "--json",
    )

    assert result.returncode == 0, result.stderr
    response = json.loads(result.stdout)
    assert response["status"] == "supported"
    assert response["specification"]["component"] == "remote clamp bolt"
    assert response["claims"][0]["claim_id"] == "test-clamp-torque"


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
