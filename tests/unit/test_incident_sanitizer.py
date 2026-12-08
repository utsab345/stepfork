from __future__ import annotations

import json

import pytest

from research.incident_to_ci.sanitizer import (
    SanitizationError,
    SanitizationRules,
    sanitize_json_payload,
)


def test_sanitizer_replaces_repeated_values_across_nested_strings() -> None:
    email = "Zoë+qa's@example.test"
    payload = {
        "prompt": f"Look up {email}",
        "calls": [
            {
                "arguments": {"email": email, "account": "demo-42"},
                "response": {
                    "customer": {"email": email},
                    "attempts": [{"note": f"retry for {email}"}],
                },
            }
        ],
        "unrelated": {"status": "not_found", "count": 2},
    }
    rules = SanitizationRules(
        sensitive_fields=frozenset({"email"}),
        value_replacements={"demo-42": "<ACCOUNT_1>"},
    )

    sanitized, count = sanitize_json_payload(payload, rules)

    assert sanitized == {
        "prompt": "Look up <EMAIL_1>",
        "calls": [
            {
                "arguments": {"email": "<EMAIL_1>", "account": "<ACCOUNT_1>"},
                "response": {
                    "customer": {"email": "<EMAIL_1>"},
                    "attempts": [{"note": "retry for <EMAIL_1>"}],
                },
            }
        ],
        "unrelated": {"status": "not_found", "count": 2},
    }
    assert count == 5
    assert email not in json.dumps(sanitized, ensure_ascii=False)
    assert "demo-42" not in json.dumps(sanitized)


def test_sanitizer_assigns_distinct_stable_placeholders_and_preserves_types() -> None:
    payload = {
        "records": [
            {"email": "first@example.test"},
            {"email": "second@example.test"},
            {"email": "first@example.test"},
        ],
        "enabled": True,
        "empty": None,
    }

    sanitized, _ = sanitize_json_payload(
        payload,
        SanitizationRules(frozenset({"email"}), {}),
    )

    assert sanitized == {
        "records": [
            {"email": "<EMAIL_1>"},
            {"email": "<EMAIL_2>"},
            {"email": "<EMAIL_1>"},
        ],
        "enabled": True,
        "empty": None,
    }


def test_configured_placeholder_is_reserved_from_automatic_allocation() -> None:
    payload = {
        "emails": [
            {"email": "known@example.test"},
            {"email": "alice@example.test"},
            {"email": "alice@example.test"},
        ]
    }

    sanitized, _ = sanitize_json_payload(
        payload,
        SanitizationRules(
            frozenset({"email"}),
            {"known@example.test": "<EMAIL_1>"},
        ),
    )

    assert sanitized == {
        "emails": [
            {"email": "<EMAIL_1>"},
            {"email": "<EMAIL_2>"},
            {"email": "<EMAIL_2>"},
        ]
    }


def test_distinct_configured_values_cannot_share_a_placeholder() -> None:
    with pytest.raises(SanitizationError, match="share a placeholder"):
        sanitize_json_payload(
            {"first": "first-secret", "second": "second-secret"},
            SanitizationRules(
                frozenset(),
                {
                    "first-secret": "<VALUE_1>",
                    "second-secret": "<VALUE_1>",
                },
            ),
        )


def test_missing_sensitive_fields_and_unrelated_values_are_unchanged() -> None:
    payload = {"status": "ok", "items": [1, False, None], "details": {}}

    sanitized, count = sanitize_json_payload(
        payload,
        SanitizationRules(frozenset({"email"}), {}),
    )

    assert sanitized == payload
    assert count == 0


def test_existing_credential_redaction_uses_one_consistent_placeholder() -> None:
    payload = {
        "prompt": "Authenticate with top-secret-credential",
        "credentials": {"password": "top-secret-credential"},
    }

    sanitized, _ = sanitize_json_payload(
        payload,
        SanitizationRules(
            frozenset(),
            {"top-secret-credential": "<CREDENTIAL_1>"},
        ),
    )

    assert sanitized == {
        "prompt": "Authenticate with [REDACTED]",
        "credentials": {"password": "[REDACTED]"},
    }

    already_redacted, _ = sanitize_json_payload(
        {"credentials": {"password": "[REDACTED]"}},
        SanitizationRules(frozenset(), {}),
    )
    assert already_redacted == {"credentials": {"password": "[REDACTED]"}}


def test_sensitive_non_string_values_fail_instead_of_changing_type() -> None:
    with pytest.raises(SanitizationError, match="non-string value"):
        sanitize_json_payload(
            {"customer_id": 482},
            SanitizationRules(frozenset({"customer_id"}), {}),
        )


def test_ambiguous_placeholder_or_key_collision_is_rejected() -> None:
    with pytest.raises(SanitizationError, match="contains a configured source"):
        sanitize_json_payload(
            {"email": "secret-value"},
            SanitizationRules(
                frozenset({"email"}),
                {"secret-value": "<secret-value>"},
            ),
        )

    with pytest.raises(SanitizationError, match="merge two dictionary keys"):
        sanitize_json_payload(
            {"private-key": "other", "<KEY>": "already here"},
            SanitizationRules(
                frozenset(),
                {"private-key": "<KEY>"},
            ),
        )
