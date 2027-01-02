"""Synthetic offline retrieval checks by DeepNeuron (AI-assisted)."""

from __future__ import annotations

from itertools import permutations
from pathlib import Path

import pytest

from stepfork import record
from stepfork.evaluation import CheckStatus, EvaluationSpec, evaluate_bundle
from stepfork.integrations.langgraph import capture_retrieval
from stepfork.trace import (
    JsonValue,
    query_digest,
    retrieval_item_identity_digest,
    retrieval_results_digest,
)

QUERIES = ("Travel cap", "Meal cap", "Hotel cap", "Mileage cap")
DOCUMENTS = ("travel", "meal", "hotel", "mileage")
TRAVEL = retrieval_item_identity_digest({"document_id": "travel"})
RESULTS = retrieval_results_digest([{"item_digest": TRAVEL, "rank": 1}])


def _record(path: Path, lookups: list[tuple[str, list[str]]]) -> None:
    with record("caps", output=path) as session:
        # Sharing an event does not make two captures one retrieval record.
        for query, docs in lookups:
            capture_retrieval(
                query=query,
                items=[{"document_id": doc} for doc in docs],
                event_id=session.trace.events[0].id,
            )
        session.set_output({"citation": "travel"})


def _check(path: Path, requirements: dict[str, JsonValue], expected: bool) -> None:
    def spec(**options: bool) -> EvaluationSpec:
        return EvaluationSpec.model_validate(
            {
                "name": "travel policy",
                "output": {"equals": {"citation": "travel"}},
                "retrieval": {**requirements, **options},
            }
        )

    baseline = evaluate_bundle(path, spec())
    assert baseline.passed and baseline.score == 1.0
    report = evaluate_bundle(path, spec(require_same_record=True))
    assert report.passed is expected
    assert report.error_count == 0
    assert report.checks[:-1] == baseline.checks
    check = report.checks[-1]
    assert check.name == "retrieval.same_record"
    assert check.status is (CheckStatus.PASSED if expected else CheckStatus.FAILED)


@pytest.mark.parametrize("docs", list(permutations(DOCUMENTS)))
def test_query_result_permutations(tmp_path: Path, docs: tuple[str, ...]) -> None:
    # The answer, queries and collection of result sets never change. Only
    # six of the 24 assignments actually return travel for the travel query.
    path = tmp_path / "caps.sftrace"
    _record(path, [(q, [doc]) for q, doc in zip(QUERIES, docs, strict=True)])
    _check(
        path,
        {
            "required_evidence": True,
            "min_records": 4,
            "min_items": 1,
            "query_digest": query_digest("Travel cap"),
            "required_document_ids": ["travel"],
            "required_item_digests": [TRAVEL],
            "results_digest": RESULTS,
        },
        expected=docs[0] == "travel",
    )


@pytest.mark.parametrize(
    "requirement",
    [
        {"required_document_ids": ["travel"]},
        {"required_item_digests": [TRAVEL]},
        {"results_digest": RESULTS},
        {"min_items": 2},
    ],
)
def test_other_query_cannot_supply_field(
    tmp_path: Path, requirement: dict[str, JsonValue]
) -> None:
    path = tmp_path / "other.sftrace"
    _record(
        path, [("Travel cap", ["meal"]), ("Other", ["travel"]), ("More", ["a", "b"])]
    )
    _check(path, {"query_digest": query_digest("Travel cap"), **requirement}, False)


@pytest.mark.parametrize("retry", [["meal"], ["meal", "travel"]])
def test_retries_need_one_complete_match(tmp_path: Path, retry: list[str]) -> None:
    path = tmp_path / "retry.sftrace"
    _record(path, [("Travel cap", ["travel"]), ("Travel cap", retry)])
    _check(
        path,
        {
            "query_digest": query_digest("Travel cap"),
            "required_document_ids": ["travel", "meal"],
        },
        expected="travel" in retry,
    )


def test_pairwise_matches_are_insufficient(tmp_path: Path) -> None:
    # Every pair of conditions holds somewhere, but never all three together.
    path = tmp_path / "pairs.sftrace"
    _record(
        path,
        [
            ("Travel cap", ["travel"]),
            ("Travel cap", ["meal"]),
            ("Other", ["travel", "meal"]),
        ],
    )
    _check(
        path,
        {
            "query_digest": query_digest("Travel cap"),
            "required_document_ids": ["meal"],
            "required_item_digests": [TRAVEL],
        },
        False,
    )


def test_items_cannot_be_pooled_even_without_a_query(tmp_path: Path) -> None:
    path = tmp_path / "items.sftrace"
    _record(path, [("Travel cap", ["travel"]), ("Other", ["meal"])])
    meal = retrieval_item_identity_digest({"document_id": "meal"})
    _check(path, {"required_item_digests": [TRAVEL, meal]}, False)


def test_same_record_requires_a_record(tmp_path: Path) -> None:
    path = tmp_path / "none.sftrace"
    _record(path, [])
    _check(path, {}, False)
