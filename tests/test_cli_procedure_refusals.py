from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from conftest import (
    complete_procedure_lines,
    download_and_ingest,
    prepare_procedure_fixture,
    run_cli,
)


@pytest.mark.slow
def test_cli_refuses_a_truncated_procedure_without_returning_steps(tmp_path: Path) -> None:
    lines = [
        "17 Trail Post spring replacement",
        "1 Remove the spring cap.",
        "3 Install the spring cap.",
    ]
    manifest_path, specification_evidence_path, compatibility_evidence_path, data_dir = (
        prepare_procedure_fixture(tmp_path, lines)
    )
    download_and_ingest(
        manifest_path,
        specification_evidence_path,
        compatibility_evidence_path,
        data_dir,
    )

    result = run_cli(
        "ask",
        "What are the steps to replace the Trail Post spring?",
        "--data-dir",
        str(data_dir),
        "--json",
    )

    assert result.returncode == 0, result.stderr
    response: dict[str, Any] = json.loads(result.stdout)
    assert response["status"] == "not_found"
    assert response["response_type"] == "procedure"
    assert response["failure"]["code"] == "not_found"
    assert "only partial procedure evidence" in response["failure"]["message"]
    assert response["procedure"] is None
    assert response["claims"] == []
    assert response["citations"] == []


@pytest.mark.slow
def test_cli_does_not_substitute_structured_evidence_for_a_procedure(
    tmp_path: Path,
) -> None:
    lines = [
        "17 Trail Post spring torque table",
        "Trail Post spring torque: 20 N·m.",
    ]
    manifest_path, specification_evidence_path, compatibility_evidence_path, data_dir = (
        prepare_procedure_fixture(tmp_path, lines)
    )
    specification_evidence_path.write_text(
        json.dumps(
            {
                "specifications": [
                    {
                        "id": "test-spring-torque",
                        "manufacturer": "Test Manufacturer",
                        "model": "Trail Post",
                        "component": "spring",
                        "attribute": "torque",
                        "aliases": [],
                        "value": {
                            "minimum": 20,
                            "maximum": 20,
                            "unit": "N·m",
                            "display": "20 N·m",
                        },
                        "conditions": ["Model: Trail Post"],
                        "source_id": "test-manual",
                        "citation": {
                            "printed_page": 17,
                            "physical_page": 1,
                            "section": "Trail Post spring torque table",
                        },
                        "evidence_excerpts": ["Trail Post spring torque: 20 N·m."],
                        "verification": {
                            "status": "human_verified",
                            "verified_by": "repository-maintainer",
                            "verified_at": "2026-11-23",
                        },
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    download_and_ingest(
        manifest_path,
        specification_evidence_path,
        compatibility_evidence_path,
        data_dir,
    )

    result = run_cli(
        "ask",
        "How do I check the Trail Post spring torque?",
        "--data-dir",
        str(data_dir),
        "--json",
    )

    assert result.returncode == 0, result.stderr
    response: dict[str, Any] = json.loads(result.stdout)
    assert response["status"] == "not_found"
    assert response["response_type"] == "procedure"
    assert response["specification"] is None
    assert response["procedure"] is None
    assert response["claims"] == []
    assert response["citations"] == []


@pytest.mark.slow
def test_cli_refuses_a_procedure_without_a_source_defined_end(tmp_path: Path) -> None:
    lines = [
        "17 Trail Post spring replacement",
        "1 Remove the spring cap.",
        "2 Replace the spring.",
    ]
    manifest_path, specification_evidence_path, compatibility_evidence_path, data_dir = (
        prepare_procedure_fixture(tmp_path, lines)
    )
    download_and_ingest(
        manifest_path,
        specification_evidence_path,
        compatibility_evidence_path,
        data_dir,
    )

    result = run_cli(
        "ask",
        "What are the steps to replace the Trail Post spring?",
        "--data-dir",
        str(data_dir),
        "--json",
    )

    assert result.returncode == 0, result.stderr
    response: dict[str, Any] = json.loads(result.stdout)
    assert response["status"] == "not_found"
    assert "procedure end" in response["failure"]["message"]
    assert response["procedure"] is None
    assert response["claims"] == []


@pytest.mark.slow
def test_cli_refuses_an_adjacent_model_without_reusing_a_procedure(tmp_path: Path) -> None:
    manifest_path, specification_evidence_path, compatibility_evidence_path, data_dir = (
        prepare_procedure_fixture(tmp_path, complete_procedure_lines())
    )
    download_and_ingest(
        manifest_path,
        specification_evidence_path,
        compatibility_evidence_path,
        data_dir,
    )

    result = run_cli(
        "ask",
        "What are the steps to replace the Trail Post X1 spring?",
        "--data-dir",
        str(data_dir),
        "--json",
    )

    assert result.returncode == 0, result.stderr
    response: dict[str, Any] = json.loads(result.stdout)
    assert response["status"] == "not_found"
    assert response["procedure"] is None
    assert response["claims"] == []
    assert response["citations"] == []


@pytest.mark.slow
def test_cli_rejects_an_end_marker_that_precedes_the_procedure_steps(
    tmp_path: Path,
) -> None:
    lines = [
        "17 Trail Post spring replacement",
        "This concludes the Trail Post spring replacement procedure.",
        "1 Remove the spring cap.",
        "2 Replace the spring.",
    ]
    manifest_path, specification_evidence_path, compatibility_evidence_path, data_dir = (
        prepare_procedure_fixture(tmp_path, lines)
    )
    download_and_ingest(
        manifest_path,
        specification_evidence_path,
        compatibility_evidence_path,
        data_dir,
    )

    result = run_cli(
        "ask",
        "What are the steps to replace the Trail Post spring?",
        "--data-dir",
        str(data_dir),
        "--json",
    )

    assert result.returncode == 0, result.stderr
    response: dict[str, Any] = json.loads(result.stdout)
    assert response["status"] == "not_found"
    assert "procedure end" in response["failure"]["message"]
    assert response["procedure"] is None


@pytest.mark.slow
def test_cli_reports_partial_evidence_for_an_incomplete_matching_section(
    tmp_path: Path,
) -> None:
    lines = [
        "Trail Post reach adjustment",
        "Turn the adjuster to change reach.",
        "Check lever clearance after adjustment.",
    ]
    manifest_path, specification_evidence_path, compatibility_evidence_path, data_dir = (
        prepare_procedure_fixture(
            tmp_path,
            lines,
            source_title="Trail Post Brake Manual",
        )
    )
    download_and_ingest(
        manifest_path,
        specification_evidence_path,
        compatibility_evidence_path,
        data_dir,
    )

    result = run_cli(
        "ask",
        "What are the steps for Trail Post reach adjustment?",
        "--data-dir",
        str(data_dir),
        "--json",
    )

    assert result.returncode == 0, result.stderr
    response: dict[str, Any] = json.loads(result.stdout)
    assert response["status"] == "not_found"
    assert response["procedure"] is None
    assert "only partial procedure evidence was available" in response["failure"]["message"]


@pytest.mark.slow
def test_cli_reports_partial_evidence_for_a_single_distinctive_task_word(
    tmp_path: Path,
) -> None:
    lines = [
        "Trail Post reach adjustment",
        "Turn the adjuster to change reach.",
        "Check lever clearance after adjustment.",
    ]
    manifest_path, specification_evidence_path, compatibility_evidence_path, data_dir = (
        prepare_procedure_fixture(
            tmp_path,
            lines,
            source_title="Trail Post Brake Manual",
        )
    )
    download_and_ingest(
        manifest_path,
        specification_evidence_path,
        compatibility_evidence_path,
        data_dir,
    )

    result = run_cli(
        "ask",
        "What are the steps for reach adjustment?",
        "--data-dir",
        str(data_dir),
        "--json",
    )

    assert result.returncode == 0, result.stderr
    response: dict[str, Any] = json.loads(result.stdout)
    assert response["status"] == "not_found"
    assert response["procedure"] is None
    assert "only partial procedure evidence was available" in response["failure"]["message"]


@pytest.mark.slow
def test_cli_asks_for_the_task_when_two_procedures_share_an_identity(
    tmp_path: Path,
) -> None:
    lines = [
        "17 Trail Post service procedures",
        "50 Hour Service Spring replacement",
        "1 Remove the road spring.",
        "2 Install the road spring.",
        "This concludes the Spring replacement procedure.",
        "50 Hour Service Spring replacement",
        "1 Remove the trail spring.",
        "2 Install the trail spring.",
        "This concludes the Spring replacement procedure.",
    ]
    manifest_path, specification_evidence_path, compatibility_evidence_path, data_dir = (
        prepare_procedure_fixture(tmp_path, lines)
    )
    download_and_ingest(
        manifest_path,
        specification_evidence_path,
        compatibility_evidence_path,
        data_dir,
    )

    result = run_cli(
        "ask",
        "What are the steps for spring replacement?",
        "--data-dir",
        str(data_dir),
        "--json",
    )

    assert result.returncode == 0, result.stderr
    response: dict[str, Any] = json.loads(result.stdout)
    assert response["status"] == "clarification_required"
    assert response["clarification"] == {
        "message": "Please identify the exact task.",
        "missing_information": ["task"],
    }
    assert response["procedure"] is None
    assert response["claims"] == []
    assert response["citations"] == []


@pytest.mark.slow
def test_cli_asks_for_a_task_when_the_procedure_request_has_no_subject(
    tmp_path: Path,
) -> None:
    manifest_path, specification_evidence_path, compatibility_evidence_path, data_dir = (
        prepare_procedure_fixture(tmp_path, complete_procedure_lines())
    )
    download_and_ingest(
        manifest_path,
        specification_evidence_path,
        compatibility_evidence_path,
        data_dir,
    )

    result = run_cli(
        "ask",
        "What are the steps?",
        "--data-dir",
        str(data_dir),
        "--json",
    )

    assert result.returncode == 0, result.stderr
    response: dict[str, Any] = json.loads(result.stdout)
    assert response["status"] == "clarification_required"
    assert response["clarification"] == {
        "message": "Please identify the exact task.",
        "missing_information": ["task"],
    }
    assert response["procedure"] is None


@pytest.mark.slow
def test_cli_asks_for_a_task_for_a_generic_repair_request(tmp_path: Path) -> None:
    manifest_path, specification_evidence_path, compatibility_evidence_path, data_dir = (
        prepare_procedure_fixture(tmp_path, complete_procedure_lines())
    )
    download_and_ingest(
        manifest_path,
        specification_evidence_path,
        compatibility_evidence_path,
        data_dir,
    )

    result = run_cli(
        "ask",
        "Walk me through the repair.",
        "--data-dir",
        str(data_dir),
        "--json",
    )

    assert result.returncode == 0, result.stderr
    response: dict[str, Any] = json.loads(result.stdout)
    assert response["status"] == "clarification_required"
    assert response["clarification"] == {
        "message": "Please identify the exact task.",
        "missing_information": ["task"],
    }
    assert response["procedure"] is None
