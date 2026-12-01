from __future__ import annotations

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
