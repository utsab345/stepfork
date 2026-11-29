# RAG evidence

Stepfork can record what a RAG node observed without calling or trusting a
vector store at replay time. Evidence is optional, local-only, and explicit: the
adapter never instruments a retriever for you. You wrap the node and call
`capture_retrieval` inside it with the items your retriever already returned.

Install the optional adapter first:

```bash
pip install "stepfork[langgraph]"
```

## Complete offline example

Save this as `rag_evidence.py`. It uses a fake retriever, so it needs no API key
or network access.

```python
from __future__ import annotations

from pathlib import Path
from typing import Any

from stepfork import Trace, record
from stepfork.integrations.langgraph import (
    capture_retrieval,
    record_assembled_context,
    traced_node,
)
from stepfork.inspect import inspect_bundle
from stepfork.trace import EvidenceCaptureMode, read_and_validate_evidence_manifest

SECRET = "sk-demo-secret-1234567890"
BUNDLE = Path("rag.sftrace")


def fake_retriever(question: str) -> list[dict[str, Any]]:
    return [
        {
            "source_id": "handbook",
            "document_id": "refund-policy",
            "chunk_id": "chunk-7",
            "version": "v3",
            "content": "Refunds are allowed within 30 days.",
            "metadata": {"section": "refunds"},
            "score": 0.83,
        }
    ]


def retrieve(state: dict[str, Any]) -> dict[str, Any]:
    items = fake_retriever(state["question"])
    evidence = capture_retrieval(
        query={"q": state["question"], "api_key": SECRET},
        items=items,
        retriever="fake-retriever",
        collection="handbook",
        capture_mode=EvidenceCaptureMode.REDACTED,
    )
    assert evidence is not None
    assert evidence.results is not None
    record_assembled_context(
        {"messages": [{"role": "user", "content": state["question"]}]},
        capture_mode=EvidenceCaptureMode.DIGESTS,
    )
    return {"context": [item["content"] for item in items]}


def answer(state: dict[str, Any]) -> dict[str, Any]:
    return {"answer": state["context"][0]}


if __name__ == "__main__":
    retrieve_node = traced_node(
        retrieve,
        name="retrieve",
        capture_mode=EvidenceCaptureMode.REDACTED,
        state_selector=lambda state: {
            "question": state["question"],
            "api_key": state["api_key"],
        },
    )
    with record("rag-agent", output=BUNDLE) as session:
        state = retrieve_node(
            {"question": "What is the refund policy?", "api_key": SECRET}
        )
        result = answer(state)
        session.set_output(result)

    inspection = inspect_bundle(BUNDLE)
    assert inspection.evidence_status == "recorded"
    assert len(inspection.evidence) == 2
    assert SECRET not in (BUNDLE / "evidence.json").read_text()

    trace = Trace.load(BUNDLE)
    manifest = read_and_validate_evidence_manifest(BUNDLE, trace)
    assert manifest is not None
    assert len(manifest.records) == 2
    print(result)
```

Run it:

```bash
python rag_evidence.py
```

```text
{'answer': 'Refunds are allowed within 30 days.'}
```

## What the sidecar proves

`query_digest` and `content_digest` fingerprint the captured, redacted values.
`item_digest` identifies the chunk independently of rank and score, while
`results_digest` covers the observed ordered sequence. `assembled_context_digest`
records the prompt context separately from raw retrieved text. None of these
values is reversible, and SHA-256 is not anonymization: low-entropy queries and
document IDs can still be guessed. Treat digest-only evidence as sensitive
metadata.

Redaction happens before canonicalization, digest computation, and persistence.
The example selects an `api_key` field and uses `redacted` mode; the persisted
sidecar contains `[REDACTED]`, not the secret. Redaction is best-effort, so keep
secrets out of captured values whenever possible.

## Replay and forks

Frozen replay reruns local control flow and substitutes recorded dependency
boundaries; it does not query the fake retriever again. Historical evidence
appears in `stepfork replay --json` and `stepfork inspect --json` as
`historical`, or as `historical_overridden` when fork provenance shows the joined
boundary was overridden. It is never rewritten to claim it observed an override.

Retained evidence records are copied into a fork with a normalized `run_id`.
Records whose referenced events were excluded are dropped, so the fork sidecar
has no dangling references.

## Boundary with expectation anchoring (issue #30)

Evidence answers "what did the recorded run observe?" It does **not** answer
"does the exported expectation assert the intended claim rather than a copy of
the buggy run?" That is the separate `stepfork score` / issue #30 boundary. A
retrieval digest can support reproduction and diagnosis; it cannot make a
run-pinned expectation claim-pinned, and it is not proof that a vector database,
index, or document corpus currently matches the recording.
