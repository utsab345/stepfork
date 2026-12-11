from research.experiments.phase2_pilot.trajectory import (
    evaluate_trajectory,
    validate_contract,
)


def test_validate_accepts_minimal_contract() -> None:
    assert validate_contract({"required_calls": ["lookup_order"]}) == []


def test_validate_rejects_unknown_key() -> None:
    errs = validate_contract({"required_calls": [], "oops": 1})
    assert any("unknown keys" in e for e in errs)


def test_validate_rejects_bad_count() -> None:
    errs = validate_contract({"call_constraints": [{"name": "x", "min_count": -1}]})
    assert errs


def test_validate_rejects_count_conflict() -> None:
    errs = validate_contract(
        {"call_constraints": [{"name": "x", "min_count": 2, "max_count": 1}]}
    )
    assert any("min_count > max_count" in e for e in errs)


def test_required_call_missing() -> None:
    r = evaluate_trajectory({"required_calls": ["search_docs"]}, [])
    assert not r.ok and "missing required tool call" in r.reason


def test_forbidden_call_present() -> None:
    r = evaluate_trajectory(
        {"forbidden_calls": ["issue_refund"]},
        [{"name": "issue_refund", "args": {}}],
    )
    assert not r.ok


def test_exact_count() -> None:
    c = {"call_constraints": [{"name": "read_doc", "exact_count": 1}]}
    assert evaluate_trajectory(c, [{"name": "read_doc", "args": {"doc_id": "D1"}}]).ok
    assert not evaluate_trajectory(c, []).ok


def test_arg_equals() -> None:
    c = {
        "call_constraints": [
            {
                "name": "lookup_order",
                "min_count": 1,
                "arg_equals": {"order_id": "O100"},
            }
        ]
    }
    assert evaluate_trajectory(
        c,
        [{"name": "lookup_order", "args": {"order_id": "O100"}}],
    ).ok
    assert not evaluate_trajectory(
        c,
        [{"name": "lookup_order", "args": {"order_id": "O101"}}],
    ).ok


def test_arg_not_empty() -> None:
    c = {
        "call_constraints": [
            {"name": "search_docs", "min_count": 1, "arg_not_empty": ["query"]}
        ]
    }
    assert not evaluate_trajectory(
        c, [{"name": "search_docs", "args": {"query": "  "}}]
    ).ok


def test_ordering_before() -> None:
    c = {
        "required_calls": ["search_docs", "read_doc"],
        "ordering_constraints": [
            {"type": "before", "first": "search_docs", "then": "read_doc"}
        ],
    }
    assert evaluate_trajectory(
        c,
        [
            {"name": "search_docs", "args": {"query": "q"}},
            {"name": "read_doc", "args": {"doc_id": "D1"}},
        ],
    ).ok
    assert not evaluate_trajectory(
        c,
        [
            {"name": "read_doc", "args": {"doc_id": "D1"}},
            {"name": "search_docs", "args": {"query": "q"}},
        ],
    ).ok


def test_exact_sequence_mode() -> None:
    c = {"sequence_modes": [{"type": "exact_sequence", "sequence": ["a", "b"]}]}
    assert evaluate_trajectory(
        c, [{"name": "a", "args": {}}, {"name": "b", "args": {}}]
    ).ok
    assert not evaluate_trajectory(
        c, [{"name": "b", "args": {}}, {"name": "a", "args": {}}]
    ).ok


def test_output_linked_constraint() -> None:
    c = {
        "output_linked_constraints": [
            {
                "type": "for_each_output_value_require_call_arg",
                "call_name": "read_doc",
                "output_field": "citations",
                "arg_field": "doc_id",
            }
        ]
    }
    calls = [{"name": "read_doc", "args": {"doc_id": "D1"}}]
    assert evaluate_trajectory(c, calls, runtime_output={"citations": ["D1"]}).ok
    assert not evaluate_trajectory(c, calls, runtime_output={"citations": ["D2"]}).ok


def test_invalid_contract_fails_cleanly() -> None:
    r = evaluate_trajectory(
        {"call_constraints": [{"name": "x", "min_count": "nope"}]}, []
    )
    assert not r.ok
    assert "invalid trajectory contract" in r.reason
