from __future__ import annotations

import statistics
from pathlib import Path

from test_cli_evaluation import (
    evaluation_provider_server,
    prepare_evaluation_fixture,
    run_evaluation,
    write_evaluation_fixture,
)


def test_evaluation_records_invalid_full_agent_routing_as_item_failure(
    tmp_path: Path,
) -> None:
    manifest_path, pdf_dir, data_dir = prepare_evaluation_fixture(tmp_path)
    evaluation_set_path = write_evaluation_fixture(tmp_path)

    with evaluation_provider_server(invalid_routing=True) as (provider_url, _):
        result, report, output_path = run_evaluation(
            tmp_path=tmp_path,
            manifest_path=manifest_path,
            pdf_dir=pdf_dir,
            data_dir=data_dir,
            evaluation_set_path=evaluation_set_path,
            provider_url=provider_url,
        )

    assert result.returncode == 0, result.stderr
    assert output_path.is_file()
    full_agent = next(config for config in report["configurations"] if config["id"] == "full-agent")
    first_item = full_agent["runs"][0]["items"][0]
    assert first_item["answer_generation_failed"] is True
    assert first_item["response"]["status"] == "not_found"
    assert "invalid request-routing" in first_item["response"]["failure"]["message"]


def test_evaluation_records_provider_failure_as_item_failure_for_every_baseline(
    tmp_path: Path,
) -> None:
    manifest_path, pdf_dir, data_dir = prepare_evaluation_fixture(tmp_path)
    evaluation_set_path = write_evaluation_fixture(tmp_path)

    with evaluation_provider_server(empty_chat_after=1) as (provider_url, _):
        result, report, output_path = run_evaluation(
            tmp_path=tmp_path,
            manifest_path=manifest_path,
            pdf_dir=pdf_dir,
            data_dir=data_dir,
            evaluation_set_path=evaluation_set_path,
            provider_url=provider_url,
        )

    assert result.returncode == 0, result.stderr
    assert output_path.is_file()
    for configuration in report["configurations"]:
        first_item = configuration["runs"][0]["items"][0]
        assert first_item["answer_generation_failed"] is True
        assert first_item["response"]["status"] == "not_found"
        assert "invalid chat completion" in first_item["response"]["failure"]["message"]


def test_evaluation_accepts_provider_json_in_markdown_fences(
    tmp_path: Path,
) -> None:
    manifest_path, pdf_dir, data_dir = prepare_evaluation_fixture(tmp_path)
    evaluation_set_path = write_evaluation_fixture(tmp_path)

    with evaluation_provider_server(fenced_json=True) as (provider_url, _):
        result, report, _ = run_evaluation(
            tmp_path=tmp_path,
            manifest_path=manifest_path,
            pdf_dir=pdf_dir,
            data_dir=data_dir,
            evaluation_set_path=evaluation_set_path,
            provider_url=provider_url,
        )

    assert result.returncode == 0, result.stderr
    full_agent = next(config for config in report["configurations"] if config["id"] == "full-agent")
    assert all(item["answer_passed"] for run in full_agent["runs"] for item in run["items"])


def test_evaluation_records_per_item_latency_after_an_explicit_warmup(
    tmp_path: Path,
) -> None:
    manifest_path, pdf_dir, data_dir = prepare_evaluation_fixture(tmp_path)
    evaluation_set_path = write_evaluation_fixture(tmp_path)

    with evaluation_provider_server() as (provider_url, requests):
        result, report, _ = run_evaluation(
            tmp_path=tmp_path,
            manifest_path=manifest_path,
            pdf_dir=pdf_dir,
            data_dir=data_dir,
            evaluation_set_path=evaluation_set_path,
            provider_url=provider_url,
        )

    assert result.returncode == 0, result.stderr
    assert report["latency_measurement"]["scope"] == "per-scored-item"
    assert report["latency_measurement"]["warmup_excluded"] is True
    assert report["latency_measurement"]["warmup_requests"] == 2
    assert any(
        "unreported warm-up" in request["body"]["messages"][0]["content"]
        for request in requests
        if "messages" in request["body"]
    )
    assert any(request["path"].endswith("/embeddings") for request in requests)

    full_agent = report["configurations"][-1]
    for run in full_agent["runs"]:
        latencies = [item["latency_ms"] for item in run["items"]]
        assert len(latencies) == 4
        assert all(latency >= 0 for latency in latencies)
        assert run["metrics"]["latency_median_ms"] == statistics.median(latencies)


def test_evaluation_records_numbers_unsupported_by_the_retrieved_evidence(
    tmp_path: Path,
) -> None:
    manifest_path, pdf_dir, data_dir = prepare_evaluation_fixture(tmp_path)
    evaluation_set_path = write_evaluation_fixture(tmp_path)
    generated = {
        "response_type": "specification",
        "status": "supported",
        "claims": [{"text": "The clamp bolt torque is 9 N·m."}],
        "specification": {
            "manufacturer": "Test Manufacturer",
            "model": "Trail Post",
            "component": "remote clamp bolt",
            "attribute": "torque",
            "value": {
                "minimum": 2.8,
                "maximum": 3.4,
                "unit": "N·m",
                "display": "2.8-3.4 N·m",
            },
            "conditions": [
                "Remote: Standard Remote",
                "Fastener: remote clamp bolt",
                "Tool: T25 TORX wrench",
                "Service: 50/200 Hour Service",
            ],
        },
        "compatibility": None,
        "procedure": None,
        "failure_message": None,
        "clarification_message": None,
        "clarification_missing_information": [],
    }

    with evaluation_provider_server(generated) as (provider_url, _):
        result, report, _ = run_evaluation(
            tmp_path=tmp_path,
            manifest_path=manifest_path,
            pdf_dir=pdf_dir,
            data_dir=data_dir,
            evaluation_set_path=evaluation_set_path,
            provider_url=provider_url,
        )

    assert result.returncode == 0, result.stderr
    plain_rag = next(
        configuration
        for configuration in report["configurations"]
        if configuration["id"] == "plain-rag"
    )
    specification_result = plain_rag["runs"][0]["items"][0]
    assert specification_result["answer_passed"] is False
    assert specification_result["unsupported_numbers"] == ["9"]
