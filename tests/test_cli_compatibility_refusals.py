from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any

import pytest
from conftest import run_cli
from test_cli_compatibility import (
    download_and_ingest,
    prepare_compatibility_fixture,
    update_compatibility_rule,
)


@pytest.mark.slow
def test_cli_does_not_infer_compatibility_from_matching_dimensions(
    tmp_path: Path,
) -> None:
    manifest_path, specification_evidence_path, compatibility_evidence_path, data_dir = (
        prepare_compatibility_fixture(tmp_path)
    )
    download_and_ingest(
        manifest_path,
        specification_evidence_path,
        compatibility_evidence_path,
        data_dir,
    )

    result = run_cli(
        "ask",
        ("Are a 31.6 mm Trail Post A2 seatpost and a 30.9 mm Trail Post B1 seatpost compatible?"),
        "--data-dir",
        str(data_dir),
        "--json",
    )

    assert result.returncode == 0, result.stderr
    response: dict[str, Any] = json.loads(result.stdout)
    assert response["status"] == "not_found"
    assert response["response_type"] == "compatibility"
    assert response["compatibility"] == {
        "outcome": "not_found",
        "component_a": None,
        "component_b": None,
        "conditions": [],
    }
    assert response["failure"]["code"] == "not_found"
    assert response["claims"] == []
    assert response["citations"] == []


@pytest.mark.slow
def test_cli_refuses_a_false_premise_connector_without_a_nearby_substitute(
    tmp_path: Path,
) -> None:
    manifest_path, specification_evidence_path, compatibility_evidence_path, data_dir = (
        prepare_compatibility_fixture(tmp_path)
    )
    download_and_ingest(
        manifest_path,
        specification_evidence_path,
        compatibility_evidence_path,
        data_dir,
    )

    result = run_cli(
        "ask",
        "Is a hose barb with barb sleeve V2 compatible with the Trail Post A2 seatpost?",
        "--data-dir",
        str(data_dir),
        "--json",
    )

    assert result.returncode == 0, result.stderr
    response: dict[str, Any] = json.loads(result.stdout)
    assert response["status"] == "not_found"
    assert response["compatibility"]["outcome"] == "not_found"
    assert response["compatibility"]["component_a"] is None
    assert response["compatibility"]["component_b"] is None
    assert response["claims"] == []
    assert response["citations"] == []


@pytest.mark.slow
def test_cli_asks_for_the_component_when_a_compatibility_alias_is_ambiguous(
    tmp_path: Path,
) -> None:
    manifest_path, specification_evidence_path, compatibility_evidence_path, data_dir = (
        prepare_compatibility_fixture(tmp_path)
    )
    payload = json.loads(compatibility_evidence_path.read_text(encoding="utf-8"))
    first = payload["compatibility_rules"][0]
    first["component_a"]["aliases"].append("Trail Post hose connector")
    second = copy.deepcopy(first)
    second["id"] = "test-barb-type-b-trail-post-a2"
    second["component_a"]["name"] = "hose barb with barb sleeve Type B"
    second["component_a"]["aliases"] = ["Trail Post hose connector"]
    payload["compatibility_rules"].append(second)
    compatibility_evidence_path.write_text(json.dumps(payload), encoding="utf-8")
    download_and_ingest(
        manifest_path,
        specification_evidence_path,
        compatibility_evidence_path,
        data_dir,
    )

    result = run_cli(
        "ask",
        "Is the Trail Post hose connector compatible with the Trail Post A2 seatpost?",
        "--data-dir",
        str(data_dir),
        "--json",
    )

    assert result.returncode == 0, result.stderr
    response: dict[str, Any] = json.loads(result.stdout)
    assert response["status"] == "clarification_required"
    assert response["clarification"] == {
        "message": "Please identify the exact component.",
        "missing_information": ["component"],
    }
    assert response["compatibility"] is None
    assert response["claims"] == []
    assert response["citations"] == []


@pytest.mark.slow
def test_cli_asks_for_the_missing_component_of_a_compatibility_pair(
    tmp_path: Path,
) -> None:
    manifest_path, specification_evidence_path, compatibility_evidence_path, data_dir = (
        prepare_compatibility_fixture(tmp_path)
    )
    download_and_ingest(
        manifest_path,
        specification_evidence_path,
        compatibility_evidence_path,
        data_dir,
    )

    result = run_cli(
        "ask",
        "Is the hose barb with barb sleeve compatible?",
        "--data-dir",
        str(data_dir),
        "--json",
    )

    assert result.returncode == 0, result.stderr
    response: dict[str, Any] = json.loads(result.stdout)
    assert response["status"] == "clarification_required"
    assert response["clarification"] == {
        "message": "Please identify the exact component.",
        "missing_information": ["component"],
    }
    assert response["compatibility"] is None
    assert response["claims"] == []


@pytest.mark.slow
def test_cli_asks_for_an_abbreviated_component_instead_of_not_found(
    tmp_path: Path,
) -> None:
    manifest_path, specification_evidence_path, compatibility_evidence_path, data_dir = (
        prepare_compatibility_fixture(tmp_path)
    )
    download_and_ingest(
        manifest_path,
        specification_evidence_path,
        compatibility_evidence_path,
        data_dir,
    )

    result = run_cli(
        "ask",
        "Is the hose barb compatible with the Trail Post seatpost?",
        "--data-dir",
        str(data_dir),
        "--json",
    )

    assert result.returncode == 0, result.stderr
    response: dict[str, Any] = json.loads(result.stdout)
    assert response["status"] == "clarification_required"
    assert response["clarification"]["missing_information"] == ["component"]


@pytest.mark.slow
def test_cli_asks_for_a_component_when_the_compatibility_request_has_no_subject(
    tmp_path: Path,
) -> None:
    manifest_path, specification_evidence_path, compatibility_evidence_path, data_dir = (
        prepare_compatibility_fixture(tmp_path)
    )
    download_and_ingest(
        manifest_path,
        specification_evidence_path,
        compatibility_evidence_path,
        data_dir,
    )

    result = run_cli(
        "ask",
        "Is it compatible?",
        "--data-dir",
        str(data_dir),
        "--json",
    )

    assert result.returncode == 0, result.stderr
    response: dict[str, Any] = json.loads(result.stdout)
    assert response["status"] == "clarification_required"
    assert response["clarification"] == {
        "message": "Please identify the exact component.",
        "missing_information": ["component"],
    }
    assert response["compatibility"] is None


@pytest.mark.slow
def test_cli_rejects_dimension_only_evidence_labelled_as_compatible(
    tmp_path: Path,
) -> None:
    manifest_path, specification_evidence_path, compatibility_evidence_path, data_dir = (
        prepare_compatibility_fixture(tmp_path)
    )
    update_compatibility_rule(
        compatibility_evidence_path,
        rule_updates={"evidence_excerpts": ["31.6 mm matches 31.6 mm."]},
    )
    download_and_ingest(
        manifest_path,
        specification_evidence_path,
        compatibility_evidence_path,
        data_dir,
    )

    result = run_cli(
        "ask",
        "Is the hose barb with barb sleeve compatible with the Trail Post A2 seatpost?",
        "--data-dir",
        str(data_dir),
        "--json",
    )

    assert result.returncode == 0, result.stderr
    response: dict[str, Any] = json.loads(result.stdout)
    assert response["status"] == "not_found"
    assert response["compatibility"]["outcome"] == "not_found"
    assert "explicit compatibility statement" in response["failure"]["message"]
    assert response["claims"] == []
    assert response["citations"] == []


@pytest.mark.slow
def test_cli_rejects_an_unverified_compatibility_rule(tmp_path: Path) -> None:
    manifest_path, specification_evidence_path, compatibility_evidence_path, data_dir = (
        prepare_compatibility_fixture(tmp_path)
    )
    update_compatibility_rule(
        compatibility_evidence_path,
        rule_updates={
            "verification": {
                "status": "machine_extracted",
                "verified_by": "",
                "verified_at": None,
            }
        },
    )
    download_and_ingest(
        manifest_path,
        specification_evidence_path,
        compatibility_evidence_path,
        data_dir,
    )

    result = run_cli(
        "ask",
        "Is the hose barb with barb sleeve compatible with the Trail Post A2 seatpost?",
        "--data-dir",
        str(data_dir),
        "--json",
    )

    assert result.returncode == 0, result.stderr
    response: dict[str, Any] = json.loads(result.stdout)
    assert response["status"] == "not_found"
    assert response["compatibility"]["outcome"] == "not_found"
    assert "human verification" in response["failure"]["message"]
    assert response["claims"] == []
    assert response["citations"] == []


@pytest.mark.slow
def test_cli_rejects_a_compatibility_rule_with_an_invalid_citation(
    tmp_path: Path,
) -> None:
    manifest_path, specification_evidence_path, compatibility_evidence_path, data_dir = (
        prepare_compatibility_fixture(tmp_path)
    )
    update_compatibility_rule(
        compatibility_evidence_path,
        citation_updates={"section": "Missing section"},
    )
    download_and_ingest(
        manifest_path,
        specification_evidence_path,
        compatibility_evidence_path,
        data_dir,
    )

    result = run_cli(
        "ask",
        "Is the hose barb with barb sleeve compatible with the Trail Post A2 seatpost?",
        "--data-dir",
        str(data_dir),
        "--json",
    )

    assert result.returncode == 0, result.stderr
    response: dict[str, Any] = json.loads(result.stdout)
    assert response["status"] == "not_found"
    assert response["compatibility"]["outcome"] == "not_found"
    assert "cited section" in response["failure"]["message"]
    assert response["claims"] == []
    assert response["citations"] == []
