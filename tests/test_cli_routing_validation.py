from __future__ import annotations

import json
import logging
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import pytest
from conftest import provider_server, run_cli

from zabm.providers import ProviderError
from zabm.response import ProviderIdentity
from zabm.routing import ModelIntentRouter

INVALID_ROUTE = {
    "intent": "procedure",
    "normalized_question": "What are the steps for Test Function for Magura?",
    "entities": [],
    "missing_fields": ["what the task refers to"],
    "ambiguous_fields": [],
    "candidate_intents": ["procedure", "specification", "ambiguous"],
}
QUESTION = "What are the steps for Test Function for Magura?"


class FakeRoutingProvider:
    """ModelProvider stand-in that returns a fixed routing result."""

    identity: ProviderIdentity

    def __init__(self, route: dict[str, Any]) -> None:
        self.identity = ProviderIdentity(
            provider="fake",
            model="fake-routing-model",
            embedding_model="fake-embedding",
            configuration="fake-test-v1",
        )
        self._route = route
        self.requests: list[Sequence[dict[str, str]]] = []

    @property
    def seed_supported(self) -> bool:
        return False

    def complete(
        self,
        messages: Sequence[dict[str, str]],
        *,
        seed: int = 0,
    ) -> str:
        del seed
        self.requests.append(messages)
        return json.dumps(self._route)

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        del texts
        return [[0.1, 0.2, 0.3]]


def test_ambiguous_in_candidate_intents_is_rejected_with_a_field_level_debug_log(
    caplog: pytest.LogCaptureFixture,
) -> None:
    provider = FakeRoutingProvider(INVALID_ROUTE)
    router = ModelIntentRouter(provider)

    with (
        caplog.at_level(logging.DEBUG, logger="zabm.llm"),
        pytest.raises(ProviderError, match="invalid request-routing result"),
    ):
        router.route(QUESTION)

    validation_records = [
        record for record in caplog.records if "Routing validation error" in record.message
    ]
    assert validation_records, "expected a routing validation error log record"
    assert all(record.levelno == logging.DEBUG for record in validation_records)
    assert any("candidate_intents" in record.getMessage() for record in validation_records)
    assert any("ambiguous" in record.getMessage() for record in validation_records)
    # Redaction posture: the validation summary must stay field-level and must
    # not echo the provider response content (which contains question text).
    assert all("Magura" not in record.getMessage() for record in validation_records)


def test_routing_system_prompt_enumerates_the_candidate_intents_vocabulary() -> None:
    provider = FakeRoutingProvider(dict(INVALID_ROUTE))
    router = ModelIntentRouter(provider)

    with pytest.raises(ProviderError, match="invalid request-routing result"):
        router.route(QUESTION)

    assert len(provider.requests) == 1
    system_messages = [message for message in provider.requests[0] if message["role"] == "system"]
    assert len(system_messages) == 1
    content = system_messages[0]["content"]
    assert "request-routing" in content
    assert "candidate_intents must be a subset of" in content
    for intent in ("specification", "compatibility", "procedure", "out_of_scope"):
        assert intent in content


def test_cli_debug_run_shows_the_field_level_routing_reason(tmp_path: Path) -> None:
    route = dict(INVALID_ROUTE)

    with provider_server({"sentences": []}, route_response=route) as (provider_url, _):
        result = run_cli(
            "ask",
            QUESTION,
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
            "--debug",
            "--json",
        )

    assert result.returncode == 1
    assert result.stdout == ""
    assert "provider returned an invalid request-routing result" in result.stderr
    assert "candidate_intents" in result.stderr
    validation_lines = [
        line for line in result.stderr.splitlines() if "Routing validation error" in line
    ]
    assert validation_lines
    # Redaction posture: the validation summary line stays field-level even
    # though --debug logs other provider interactions verbatim.
    assert all("Magura" not in line for line in validation_lines)
