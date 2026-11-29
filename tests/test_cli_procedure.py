from __future__ import annotations

import json
from pathlib import Path
from typing import Any, cast

import pytest
from conftest import (
    complete_procedure_lines,
    download_and_ingest,
    prepare_procedure_fixture,
    provider_server,
    run_cli,
)
from fixtures import (
    write_continued_split_step_fixture_pdf,
    write_split_step_fixture_pdf,
    write_wrapped_step_fixture_pdf,
)
from pypdf import PdfReader

REPO_ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.slow
def test_cli_returns_every_ordered_step_and_warning_with_citations(tmp_path: Path) -> None:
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
        "What are the steps to replace the Trail Post spring?",
        "--data-dir",
        str(data_dir),
        "--json",
    )

    assert result.returncode == 0, result.stderr
    response: dict[str, Any] = json.loads(result.stdout)
    assert response["status"] == "supported"
    assert response["response_type"] == "procedure"
    assert response["procedure"]["title"] == "Trail Post spring replacement"
    assert [step["number"] for step in response["procedure"]["steps"]] == [1, 2, 3]
    assert [step["text"] for step in response["procedure"]["steps"]] == [
        "Remove the spring cap.",
        "Replace the spring.",
        "Install the spring cap.",
    ]
    assert response["procedure"]["steps"][0]["warnings"] == [
        {
            "severity": "notice",
            "text": "Hold the spring under compression.",
        }
    ]
    for step in response["procedure"]["steps"]:
        assert step["citation"] == {
            "document_id": "test-manual",
            "title": "Test Bicycle Manual",
            "manufacturer": "Test Manufacturer",
            "printed_page": 17,
            "physical_page": 1,
            "section": "Trail Post spring replacement",
            "retrieval_date": "2026-11-23",
            "source_manifest_version": "test-1",
        }
        reader = PdfReader(data_dir.parent / "pdf-doc" / "test-manual.pdf")
        source_page = cast(Any, reader.pages[step["citation"]["physical_page"] - 1])
        extracted_text: str = source_page.extract_text() or ""
        source_text = " ".join(extracted_text.split())
        assert " ".join(step["text"].split()) in source_text


@pytest.mark.slow
def test_cli_uses_the_local_provider_for_complete_procedure_phrasing(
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

    with provider_server(generated) as (provider_url, requests):
        result = run_cli(
            "ask",
            "What are the steps to replace the Trail Post spring?",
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
    assert response["status"] == "supported"
    assert response["procedure"]["title"] == "Trail Post spring replacement"
    assert [step["number"] for step in response["procedure"]["steps"]] == [1, 2, 3]
    assert response["provider"]["provider"] == "openai-compatible"
    assert [claim["claim_id"] for claim in response["claims"]] == [
        sentence["claim_id"] for sentence in generated["sentences"]
    ]
    assert len(requests) == 2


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
def test_cli_extracts_steps_with_separate_number_markers_and_navigation_notes(
    tmp_path: Path,
) -> None:
    manifest_path, specification_evidence_path, compatibility_evidence_path, data_dir = (
        prepare_procedure_fixture(
            tmp_path,
            [],
            pdf_writer=write_split_step_fixture_pdf,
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
        "What are the steps to replace the Trail Post spring?",
        "--data-dir",
        str(data_dir),
        "--json",
    )

    assert result.returncode == 0, result.stderr
    response: dict[str, Any] = json.loads(result.stdout)
    assert response["status"] == "supported"
    assert response["response_type"] == "procedure"
    assert [step["number"] for step in response["procedure"]["steps"]] == [1, 2]
    assert [step["text"] for step in response["procedure"]["steps"]] == [
        "Remove the spring cap.",
        "Replace the spring.",
    ]


@pytest.mark.slow
def test_cli_uses_the_preceding_heading_when_a_continuation_page_has_styled_notes(
    tmp_path: Path,
) -> None:
    manifest_path, specification_evidence_path, compatibility_evidence_path, data_dir = (
        prepare_procedure_fixture(
            tmp_path,
            [],
            pdf_writer=write_continued_split_step_fixture_pdf,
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
        "What are the steps to replace the Trail Post spring?",
        "--data-dir",
        str(data_dir),
        "--json",
    )

    assert result.returncode == 0, result.stderr
    response: dict[str, Any] = json.loads(result.stdout)
    assert response["status"] == "supported"
    assert response["procedure"]["title"] == "Trail Post spring replacement"
    assert [step["number"] for step in response["procedure"]["steps"]] == [1, 2]
    assert [step["citation"]["physical_page"] for step in response["procedure"]["steps"]] == [
        1,
        2,
    ]


@pytest.mark.slow
def test_cli_accepts_a_numbered_test_function_section_as_a_procedure(
    tmp_path: Path,
) -> None:
    lines = [
        "Test Function",
        "1 Press the remote lever.",
        "2 Confirm that the mechanism extends.",
        "This concludes the Test Function procedure.",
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
        "What are the steps for the Test Function?",
        "--data-dir",
        str(data_dir),
        "--json",
    )

    assert result.returncode == 0, result.stderr
    response: dict[str, Any] = json.loads(result.stdout)
    assert response["status"] == "supported"
    assert response["procedure"]["title"] == "Test Function"
    assert [step["number"] for step in response["procedure"]["steps"]] == [1, 2]


@pytest.mark.slow
def test_cli_matches_a_procedure_using_model_context_from_the_source_title(
    tmp_path: Path,
) -> None:
    lines = [
        "Test Function",
        "1 Press the remote lever.",
        "2 Confirm that the mechanism extends.",
        "This concludes the Test Function procedure.",
    ]
    manifest_path, specification_evidence_path, compatibility_evidence_path, data_dir = (
        prepare_procedure_fixture(
            tmp_path,
            lines,
            source_title="Trail Post Remote Hydraulic Manual",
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
        "What are the steps to test the Trail Post remote hydraulic function?",
        "--data-dir",
        str(data_dir),
        "--json",
    )

    assert result.returncode == 0, result.stderr
    response: dict[str, Any] = json.loads(result.stdout)
    assert response["status"] == "supported"
    assert response["procedure"]["title"] == "Test Function"


@pytest.mark.slow
def test_cli_routes_explicit_steps_for_hose_installation_to_a_procedure(
    tmp_path: Path,
) -> None:
    lines = [
        "Hose Sizing and Remote Installation",
        "1 Route the hose to the handlebar remote.",
        "2 Cut the hydraulic hose.",
        "This concludes the Hose Sizing and Remote Installation procedure.",
    ]
    manifest_path, specification_evidence_path, compatibility_evidence_path, data_dir = (
        prepare_procedure_fixture(
            tmp_path,
            lines,
            source_title="RockShox Reverb Stealth Hydraulic Hose Manual",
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
        "What are the steps for hose sizing and remote installation on a RockShox Reverb?",
        "--data-dir",
        str(data_dir),
        "--json",
    )

    assert result.returncode == 0, result.stderr
    response: dict[str, Any] = json.loads(result.stdout)
    assert response["status"] == "supported"
    assert response["procedure"]["title"] == "Hose Sizing and Remote Installation"


@pytest.mark.slow
def test_cli_matches_a_size_and_install_request_to_hose_sizing(
    tmp_path: Path,
) -> None:
    lines = [
        "Hose Sizing and Remote Installation",
        "1 Route the hose to the handlebar remote.",
        "2 Cut the hydraulic hose.",
        "This concludes the Hose Sizing and Remote Installation procedure.",
    ]
    manifest_path, specification_evidence_path, compatibility_evidence_path, data_dir = (
        prepare_procedure_fixture(
            tmp_path,
            lines,
            source_title="RockShox Reverb Stealth Hydraulic Hose Manual",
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
        "How do I size and install the hydraulic hose and remote for a Reverb Stealth?",
        "--data-dir",
        str(data_dir),
        "--json",
    )

    assert result.returncode == 0, result.stderr
    response: dict[str, Any] = json.loads(result.stdout)
    assert response["status"] == "supported"
    assert response["procedure"]["title"] == "Hose Sizing and Remote Installation"


@pytest.mark.slow
def test_cli_matches_an_ordered_test_function_request(
    tmp_path: Path,
) -> None:
    lines = [
        "Test Function",
        "1 Press the remote lever.",
        "2 Confirm that the mechanism extends.",
        "This concludes the Test Function procedure.",
    ]
    manifest_path, specification_evidence_path, compatibility_evidence_path, data_dir = (
        prepare_procedure_fixture(
            tmp_path,
            lines,
            source_title="RockShox Reverb Remote Manual",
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
        "Give the ordered Test Function procedure for a RockShox Reverb remote.",
        "--data-dir",
        str(data_dir),
        "--json",
    )

    assert result.returncode == 0, result.stderr
    response: dict[str, Any] = json.loads(result.stdout)
    assert response["status"] == "supported"
    assert response["procedure"]["title"] == "Test Function"


@pytest.mark.slow
def test_cli_matches_a_function_confirmation_request(
    tmp_path: Path,
) -> None:
    lines = [
        "Test Function",
        "1 Press the remote lever.",
        "2 Confirm that the mechanism extends.",
        "This concludes the Test Function procedure.",
    ]
    manifest_path, specification_evidence_path, compatibility_evidence_path, data_dir = (
        prepare_procedure_fixture(
            tmp_path,
            lines,
            source_title="RockShox Reverb Remote Hydraulic Manual",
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
        "Which steps confirm that the RockShox Reverb remote hydraulic system functions correctly?",
        "--data-dir",
        str(data_dir),
        "--json",
    )

    assert result.returncode == 0, result.stderr
    response: dict[str, Any] = json.loads(result.stdout)
    assert response["status"] == "supported"
    assert response["procedure"]["title"] == "Test Function"


@pytest.mark.slow
def test_cli_matches_step_wording_to_the_containing_procedure(
    tmp_path: Path,
) -> None:
    lines = [
        "Hose Sizing and Remote Installation",
        "1 Route the hose to the handlebar remote.",
        "2 Cut the hydraulic hose.",
        "This concludes the Hose Sizing and Remote Installation procedure.",
    ]
    manifest_path, specification_evidence_path, compatibility_evidence_path, data_dir = (
        prepare_procedure_fixture(
            tmp_path,
            lines,
            source_title="RockShox Reverb Stealth Hydraulic Hose Manual",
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
        "Walk me through routing and cutting the Reverb hydraulic hose to the handlebar remote.",
        "--data-dir",
        str(data_dir),
        "--json",
    )

    assert result.returncode == 0, result.stderr
    response: dict[str, Any] = json.loads(result.stdout)
    assert response["status"] == "supported"
    assert response["procedure"]["title"] == "Hose Sizing and Remote Installation"
    assert response["procedure"]["match"] is None


@pytest.mark.slow
def test_cli_matches_a_step_behavior_question_to_its_procedure(
    tmp_path: Path,
) -> None:
    lines = [
        "Test Function",
        "1 Press the remote actuator and push the seatpost down by hand.",
        "2 Adjust the speed adjuster and repeat step 1.",
        "This concludes the Test Function procedure.",
    ]
    manifest_path, specification_evidence_path, compatibility_evidence_path, data_dir = (
        prepare_procedure_fixture(
            tmp_path,
            lines,
            source_title="RockShox Reverb Remote Hydraulic Manual",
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
        "What should happen when I press the remote actuator and push the Reverb seatpost by hand?",
        "--data-dir",
        str(data_dir),
        "--json",
    )

    assert result.returncode == 0, result.stderr
    response: dict[str, Any] = json.loads(result.stdout)
    assert response["status"] == "supported"
    assert response["procedure"]["title"] == "Test Function"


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
def test_cli_matches_a_request_for_steps_and_attached_notices(
    tmp_path: Path,
) -> None:
    lines = [
        "Hose Sizing and Remote Installation",
        "1 Route the hose to the handlebar remote.",
        "NOTICE",
        "Cut the hose squarely.",
        "This concludes the Hose Sizing and Remote Installation procedure.",
    ]
    manifest_path, specification_evidence_path, compatibility_evidence_path, data_dir = (
        prepare_procedure_fixture(
            tmp_path,
            lines,
            source_title="RockShox Reverb Stealth Hydraulic Hose Manual",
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
        "Can you list the Reverb remote hose sizing steps and attached notices?",
        "--data-dir",
        str(data_dir),
        "--json",
    )

    assert result.returncode == 0, result.stderr
    response: dict[str, Any] = json.loads(result.stdout)
    assert response["status"] == "supported"
    assert response["procedure"]["title"] == "Hose Sizing and Remote Installation"


@pytest.mark.slow
def test_cli_preserves_wrapped_step_text_around_a_split_number_marker(
    tmp_path: Path,
) -> None:
    manifest_path, specification_evidence_path, compatibility_evidence_path, data_dir = (
        prepare_procedure_fixture(
            tmp_path,
            [],
            pdf_writer=write_wrapped_step_fixture_pdf,
            source_title="RockShox Reverb Stealth Hydraulic Hose Manual",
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
        "What are the steps for hose sizing and remote installation on a RockShox Reverb?",
        "--data-dir",
        str(data_dir),
        "--json",
    )

    assert result.returncode == 0, result.stderr
    response: dict[str, Any] = json.loads(result.stdout)
    assert response["status"] == "supported"
    assert response["procedure"]["steps"][0]["text"] == (
        "With the seatpost fully extended and at the desired ride height in the frame, "
        "route the hose."
    )
    assert response["procedure"]["steps"][0]["warnings"] == [
        {
            "severity": "notice",
            "text": "Do not kink the hydraulic hose. A kink can prevent fluid flow.",
        }
    ]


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
def test_cli_inspects_the_retrieval_evidence_used_for_a_procedure(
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
        "evidence",
        "What are the steps to replace the Trail Post spring?",
        "--data-dir",
        str(data_dir),
        "--json",
    )

    assert result.returncode == 0, result.stderr
    inspection: dict[str, Any] = json.loads(result.stdout)
    assert inspection["source_pack_id"] == "test-1"
    assert len(inspection["matches"]) == 1
    match = inspection["matches"][0]
    assert match["title"] == "Trail Post spring replacement"
    assert match["complete"] is True
    assert match["validation_issues"] == []
    assert match["pages"][0]["physical_page"] == 1
    assert match["pages"][0]["printed_page"] == 17
    assert {block["kind"] for block in match["pages"][0]["blocks"]} >= {
        "heading",
        "table",
        "step",
        "warning",
    }
    table = next(block for block in match["pages"][0]["blocks"] if block["kind"] == "table")
    assert table["cells"] == ["Part", "Tool", "Torque"]
    assert [step["number"] for step in match["steps"]] == [1, 2, 3]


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
def test_cli_routes_an_imperative_maintenance_task_to_a_procedure(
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
        "Replace the Trail Post spring.",
        "--data-dir",
        str(data_dir),
        "--json",
    )

    assert result.returncode == 0, result.stderr
    response: dict[str, Any] = json.loads(result.stdout)
    assert response["status"] == "supported"
    assert response["response_type"] == "procedure"
    assert response["procedure"]["title"] == "Trail Post spring replacement"


@pytest.mark.slow
def test_cli_attaches_a_warning_before_the_first_step(tmp_path: Path) -> None:
    lines = [
        "17 Trail Post spring replacement",
        "WARNING",
        "Release spring pressure before removing the cap.",
        "1 Remove the spring cap.",
        "2 Replace the spring.",
        "3 Install the spring cap.",
        "This concludes the Trail Post spring replacement procedure.",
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
    assert response["status"] == "supported"
    assert response["procedure"]["steps"][0]["warnings"] == [
        {
            "severity": "warning",
            "text": "Release spring pressure before removing the cap.",
        }
    ]


@pytest.mark.slow
def test_cli_keeps_multiple_procedures_and_leading_warnings_separate(
    tmp_path: Path,
) -> None:
    lines = [
        "17 Trail Post service procedures",
        "50 Hour Service Spring replacement",
        "NOTICE",
        "Hold the spring under compression.",
        "1 Remove the spring cap.",
        "2 Replace the spring.",
        "3 Install the spring cap.",
        "This concludes the Spring replacement procedure.",
        "200 Hour Service Bearing replacement",
        "1 Remove the bearing.",
        "2 Install the bearing.",
        "This concludes the Bearing replacement procedure.",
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

    spring_result = run_cli(
        "ask",
        "What are the steps for spring replacement?",
        "--data-dir",
        str(data_dir),
        "--json",
    )
    bearing_result = run_cli(
        "ask",
        "What are the steps for bearing replacement?",
        "--data-dir",
        str(data_dir),
        "--json",
    )

    assert spring_result.returncode == 0, spring_result.stderr
    spring: dict[str, Any] = json.loads(spring_result.stdout)
    assert spring["status"] == "supported"
    assert spring["procedure"]["title"] == "Spring replacement"
    assert [step["text"] for step in spring["procedure"]["steps"]] == [
        "Remove the spring cap.",
        "Replace the spring.",
        "Install the spring cap.",
    ]
    assert spring["procedure"]["steps"][0]["warnings"] == [
        {
            "severity": "notice",
            "text": "Hold the spring under compression.",
        }
    ]

    assert bearing_result.returncode == 0, bearing_result.stderr
    bearing: dict[str, Any] = json.loads(bearing_result.stdout)
    assert bearing["status"] == "supported"
    assert bearing["procedure"]["title"] == "Bearing replacement"
    assert [step["text"] for step in bearing["procedure"]["steps"]] == [
        "Remove the bearing.",
        "Install the bearing.",
    ]
    assert all(step["warnings"] == [] for step in bearing["procedure"]["steps"])


@pytest.mark.slow
def test_cli_keeps_repeated_section_titles_as_separate_evidence(tmp_path: Path) -> None:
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
        "evidence",
        "What are the steps for spring replacement?",
        "--data-dir",
        str(data_dir),
        "--json",
    )

    assert result.returncode == 0, result.stderr
    inspection: dict[str, Any] = json.loads(result.stdout)
    assert len(inspection["matches"]) == 2
    assert all(match["complete"] for match in inspection["matches"])
    assert [[step["text"] for step in match["steps"]] for match in inspection["matches"]] == [
        ["Remove the road spring.", "Install the road spring."],
        ["Remove the trail spring.", "Install the trail spring."],
    ]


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
    assert response["procedure"] is None
