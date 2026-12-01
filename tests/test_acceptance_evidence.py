"""Enhanced acceptance evidence tests per issue #07 (GitHub issue #5).

The v1 acceptance procedure (``remote-llm-acceptance.md``) scores a frozen
evaluation ladder into ``data/evaluation/acceptance-report-v1.json`` and records
the canonical artifact checksums in that document and in
``operational-handoff.md``. Nothing previously verified that the tracked report
still matches the tracked evidence: a re-scoring change, a threshold edit, or an
undocumented artifact edit could silently drift from the accepted run. These
tests pin the tracked evidence so scoring or documentation drift fails in
pytest: rebuilding the report through the canonical
``build_acceptance_report`` path must reproduce the tracked report exactly, the
recorded gate verdicts must still hold, and every documented checksum must
match the file it describes. Re-running the ladder itself needs live provider
credentials and stays a documented manual procedure.
"""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any

from zabm.acceptance import build_acceptance_report, load_evaluation_artifact

REPO_ROOT = Path(__file__).resolve().parents[1]
EVALUATION_DIR = REPO_ROOT / "data" / "evaluation"
RESULTS_PATH = EVALUATION_DIR / "baseline-results-v1.json"
REPORT_PATH = EVALUATION_DIR / "acceptance-report-v1.json"
SMOKE_PATH = EVALUATION_DIR / "deepseek-provider-smoke-v1.json"
GATE_IDS = (
    "full_agent_accuracy",
    "improvement_over_llm_only",
    "improvement_over_plain_rag",
    "citation_validity",
    "correct_abstention",
    "fabricated_numeric_values",
    "remote_llm_latency",
)
CHECKSUM_BLOCK_PATTERN = re.compile(
    r"^```text\n((?:[0-9a-f]{64}  \S+\n)+)```$",
    re.MULTILINE,
)


def tracked_report() -> dict[str, Any]:
    return json.loads(REPORT_PATH.read_text(encoding="utf-8"))


def documented_checksums() -> dict[str, str]:
    """Collect ``<sha256>  <path>`` checksum lines from the two docs.

    The mapping is keyed by the path as written so duplicate listings must
    agree instead of silently overriding each other. The handoff document also
    records rebuild checksums of the gitignored generated catalogs under bare
    names (``specifications.json`` and friends); those describe local rebuild
    output, not tracked files, so only repo-relative ``data/`` paths are
    returned.
    """
    documented: dict[str, str] = {}
    for doc_name in ("docs/remote-llm-acceptance.md", "docs/operational-handoff.md"):
        text = (REPO_ROOT / doc_name).read_text(encoding="utf-8")
        blocks = CHECKSUM_BLOCK_PATTERN.findall(text)
        assert blocks, f"{doc_name} must record canonical artifact checksums"
        for block in blocks:
            for line in block.strip().splitlines():
                checksum, path = line.split("  ", 1)
                normalized = path.strip()
                if not normalized.startswith("data/"):
                    continue
                previous = documented.setdefault(normalized, checksum)
                assert previous == checksum, (
                    f"{doc_name} records {normalized} as {checksum} but another "
                    f"document records {previous}"
                )
    return documented


def test_rebuilding_the_acceptance_report_reproduces_the_tracked_report() -> None:
    evaluation = load_evaluation_artifact(RESULTS_PATH)
    rebuilt = build_acceptance_report(
        evaluation_path=RESULTS_PATH,
        evaluation=evaluation,
        execution_environment="remote-llm",
    )
    assert json.loads(rebuilt.model_dump_json()) == tracked_report()


def test_tracked_report_records_a_passing_remote_llm_run_with_every_gate() -> None:
    report = tracked_report()
    assert report["artifact_version"] == "acceptance-report-v1"
    assert report["status"] == "passed"
    assert report["failed_gates"] == []
    assert report["execution_environment"] == "remote-llm"
    assert [gate["id"] for gate in report["gates"]] == list(GATE_IDS)
    assert all(gate["status"] == "passed" for gate in report["gates"])
    assert report["evaluation"]["sha256"] == hashlib.sha256(RESULTS_PATH.read_bytes()).hexdigest()
    assert report["evaluation"]["path"] == "data/evaluation/baseline-results-v1.json"


def test_tracked_report_evaluates_the_full_frozen_ladder() -> None:
    report = tracked_report()
    configurations = report["configurations"]
    assert [configuration["id"] for configuration in configurations] == [
        "llm-only",
        "plain-rag",
        "hybrid-retrieval",
        "full-agent",
    ]
    # The accepted run used deepseek, which does not support seeds; the report
    # records that honestly instead of claiming seeded runs.
    assert all(not run["seed_supported"] for run in configurations[0]["runs"])
    for configuration in configurations:
        assert configuration["run_count"] == 3
        assert [run["seed"] for run in configuration["runs"]] == [0, 1, 2]
        assert all(run["temperature"] == 0.0 for run in configuration["runs"])
    assert report["methodology"]["bootstrap_seed"] == 20_261_124
    assert report["methodology"]["bootstrap_resamples"] == 10_000
    assert report["methodology"]["warmup_excluded"] is True


def test_tracked_report_binds_the_recorded_provider_identity() -> None:
    provider = tracked_report()["provider"]
    assert provider == {
        "provider": "deepseek",
        "model": "deepseek-chat",
        "embedding_deployment": "http://127.0.0.1:11434/v1",
        "embedding_model": "mxbai-embed-large:latest",
        "configuration": "deepseek-chat,mxbai-embed-large:latest,temperature=0",
    }


def test_documented_checksums_match_the_tracked_artifacts() -> None:
    documented = documented_checksums()
    assert set(documented) == {
        "data/evaluation/baseline-results-v1.json",
        "data/evaluation/acceptance-report-v1.json",
        "data/evaluation/deepseek-provider-smoke-v1.json",
    }, documented
    for relative_path, checksum in documented.items():
        artifact = REPO_ROOT / relative_path
        assert artifact.is_file(), relative_path
        assert hashlib.sha256(artifact.read_bytes()).hexdigest() == checksum, relative_path


def test_provider_smoke_artifact_records_the_accepted_provider_half() -> None:
    """The smoke artifact must record the accepted provider identity and both halves.

    ``zabm provider-smoke`` exercises chat and embeddings independently; the
    accepted run proved both halves work with the recorded latencies, vector
    counts, and 1024-dimension embeddings. Structure pins keep the artifact
    meaningful instead of a bare "provider names appear somewhere" check.
    """
    smoke = json.loads(SMOKE_PATH.read_text(encoding="utf-8"))
    assert smoke["provider"] == tracked_report()["provider"]
    assert smoke["chat"]["response_characters"] > 0
    assert smoke["chat"]["latency_ms"] > 0
    assert smoke["embeddings"]["vector_count"] == smoke["embeddings"]["input_count"]
    assert smoke["embeddings"]["vector_count"] > 0
    assert smoke["embeddings"]["dimensions"] > 0
