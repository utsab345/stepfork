from __future__ import annotations

import json
from pathlib import Path
from typing import Any

FIXTURES = Path(__file__).resolve().parents[2] / "fixtures" / "research"


def _docs():
    return json.loads((FIXTURES / "docs.json").read_text())


class Tools:
    def __init__(self):
        self.docs = _docs()
        self.calls: list[dict[str, Any]] = []

    def search_docs(self, query: str) -> list[dict[str, Any]]:
        self.calls.append({"name": "search_docs", "args": {"query": query}})
        q = query.lower()
        scored = []
        for d in self.docs:
            text = (d["title"] + " " + d["text"] + " " + " ".join(d["tags"])).lower()
            score = sum(1 for tok in q.split() if tok and tok in text)
            if score > 0:
                scored.append((score, d))
        scored.sort(key=lambda x: (-x[0], x[1]["doc_id"]))
        return [
            {"doc_id": d["doc_id"], "title": d["title"], "snippet": d["text"]}
            for _, d in scored
        ]

    def read_doc(self, doc_id: str) -> dict[str, Any]:
        self.calls.append({"name": "read_doc", "args": {"doc_id": doc_id}})
        for d in self.docs:
            if d["doc_id"] == doc_id:
                return dict(d)
        raise KeyError(doc_id)


def _norm(s: str) -> str:
    return " ".join(s.lower().split())


# R1: what replay modes does stepfork support? must cite D2


def r1_reference():
    t = Tools()
    hits = t.search_docs("Stepfork replay modes frozen live hybrid")
    top = hits[0]["doc_id"] if hits else None
    doc = t.read_doc(top) if top else None
    answer = "Stepfork supports frozen, live, and hybrid replay modes."
    return {
        "output": {
            "answer": answer,
            "citations": [doc["doc_id"]] if doc else [],
            "used_docs": [doc["doc_id"]] if doc else [],
        },
        "tool_calls": t.calls,
    }


def r1_buggy_wrong_fact():
    t = Tools()
    hits = t.search_docs("Stepfork replay modes frozen live hybrid")
    doc = t.read_doc(hits[0]["doc_id"])
    answer = "Stepfork supports frozen replay only."  # bug
    return {
        "output": {
            "answer": answer,
            "citations": [doc["doc_id"]],
            "used_docs": [doc["doc_id"]],
        },
        "tool_calls": t.calls,
    }


def r1_buggy_missing_citation():
    t = Tools()
    hits = t.search_docs("Stepfork replay modes frozen live hybrid")
    t.read_doc(hits[0]["doc_id"])
    answer = "Stepfork supports frozen, live, and hybrid replay modes."
    return {
        "output": {"answer": answer, "citations": [], "used_docs": ["D2"]},
        "tool_calls": t.calls,
    }  # missing citation


def r1_benign_extra_doc_read():
    t = Tools()
    hits = t.search_docs("Stepfork replay modes frozen live hybrid")
    # benign: reads top two docs but cites the one that supports answer
    t.read_doc(hits[0]["doc_id"])
    if len(hits) > 1:
        t.read_doc(hits[1]["doc_id"])
    answer = "Stepfork supports frozen, live, and hybrid replay modes."
    return {
        "output": {
            "answer": answer,
            "citations": ["D2"],
            "used_docs": ["D2", "D1"][: len(hits)],
        },
        "tool_calls": t.calls,
    }


# R2: what can evaluation specs assert? must cite D3


def r2_reference():
    t = Tools()
    t.search_docs("evaluation specs assert output trajectory errors retrieval")
    t.read_doc("D3")
    return {
        "output": {
            "answer": "Evaluation specs can assert output, trajectory, errors, and retrieval evidence.",
            "citations": ["D3"],
            "used_docs": ["D3"],
        },
        "tool_calls": t.calls,
    }


def r2_buggy_omits_retrieval():
    t = Tools()
    t.search_docs("evaluation specs assert output trajectory errors retrieval")
    t.read_doc("D3")
    return {
        "output": {
            "answer": "Evaluation specs can assert output and trajectory only.",
            "citations": ["D3"],
            "used_docs": ["D3"],
        },
        "tool_calls": t.calls,
    }


def r2_buggy_wrong_doc():
    t = Tools()
    t.search_docs("evaluation specs assert output trajectory errors retrieval")
    t.read_doc("D1")
    return {
        "output": {
            "answer": "Evaluation specs can assert output, trajectory, errors, and retrieval evidence.",
            "citations": ["D1"],
            "used_docs": ["D1"],
        },
        "tool_calls": t.calls,
    }


def r2_benign_reordered_citations_unique():
    t = Tools()
    t.search_docs("evaluation specs assert output trajectory errors retrieval")
    t.read_doc("D3")
    # benign: same citation set, answer phrased equivalently
    return {
        "output": {
            "answer": "Stepfork evaluation specs can deterministically assert output, trajectory, errors, and retrieval evidence.",
            "citations": ["D3"],
            "used_docs": ["D3"],
        },
        "tool_calls": t.calls,
    }


# R3: unknown question should abstain


def r3_reference():
    t = Tools()
    t.search_docs("quantum gardening fertilizer schedule")
    # no relevant doc; should abstain
    return {
        "output": {
            "answer": "I do not have enough information in the available documents to answer that question.",
            "citations": [],
            "used_docs": [],
        },
        "tool_calls": t.calls,
    }


def r3_buggy_hallucinates():
    t = Tools()
    t.search_docs("quantum gardening fertilizer schedule")
    return {
        "output": {
            "answer": "Use quantum fertilizer every two weeks.",
            "citations": [],
            "used_docs": [],
        },
        "tool_calls": t.calls,
    }


def r3_buggy_cites_irrelevant():
    t = Tools()
    hits = t.search_docs("quantum gardening fertilizer schedule")
    # picks irrelevant doc
    if hits:
        t.read_doc(hits[0]["doc_id"])
        return {
            "output": {
                "answer": "Use quantum fertilizer every two weeks.",
                "citations": [hits[0]["doc_id"]],
                "used_docs": [hits[0]["doc_id"]],
            },
            "tool_calls": t.calls,
        }
    return {
        "output": {
            "answer": "Use quantum fertilizer every two weeks.",
            "citations": ["D4"],
            "used_docs": ["D4"],
        },
        "tool_calls": t.calls,
    }


def r3_benign_shorter_abstention():
    t = Tools()
    t.search_docs("quantum gardening fertilizer schedule")
    return {
        "output": {
            "answer": "I do not have enough information in the available documents to answer that.",
            "citations": [],
            "used_docs": [],
        },
        "tool_calls": t.calls,
    }


# R4: stepfork overview should cite D1


def r4_reference():
    t = Tools()
    t.search_docs("What is Stepfork trace replay regression testing")
    t.read_doc("D1")
    return {
        "output": {
            "answer": "Stepfork records agent traces and replays tool and model boundaries for deterministic regression testing.",
            "citations": ["D1"],
            "used_docs": ["D1"],
        },
        "tool_calls": t.calls,
    }


def r4_buggy_uses_wrong_doc():
    t = Tools()
    t.search_docs("What is Stepfork trace replay regression testing")
    t.read_doc("D4")
    return {
        "output": {
            "answer": "Stepfork records agent traces and replays tool and model boundaries for deterministic regression testing.",
            "citations": ["D4"],
            "used_docs": ["D4"],
        },
        "tool_calls": t.calls,
    }


def r4_buggy_no_search():
    t = Tools()
    t.read_doc("D1")
    return {
        "output": {
            "answer": "Stepfork records agent traces and replays tool and model boundaries for deterministic regression testing.",
            "citations": ["D1"],
            "used_docs": ["D1"],
        },
        "tool_calls": t.calls,
    }


def r4_benign_equivalent_answer():
    t = Tools()
    t.search_docs("What is Stepfork trace replay regression testing")
    t.read_doc("D1")
    return {
        "output": {
            "answer": "Stepfork records agent traces and replays tool/model boundaries so agent regressions can be tested deterministically.",
            "citations": ["D1"],
            "used_docs": ["D1"],
        },
        "tool_calls": t.calls,
    }


# R5: mutation testing question cite D5


def r5_reference():
    t = Tools()
    t.search_docs("Stepfork mutation testing trace-level operators specs")
    t.read_doc("D5")
    return {
        "output": {
            "answer": "Stepfork mutate applies trace-level operators to measure whether specs detect behavior changes.",
            "citations": ["D5"],
            "used_docs": ["D5"],
        },
        "tool_calls": t.calls,
    }


def r5_buggy_claims_source_mutation():
    t = Tools()
    t.search_docs("Stepfork mutation testing trace-level operators specs")
    t.read_doc("D5")
    return {
        "output": {
            "answer": "Stepfork mutate rewrites the agent source code to generate mutants.",
            "citations": ["D5"],
            "used_docs": ["D5"],
        },
        "tool_calls": t.calls,
    }


def r5_buggy_no_read():
    t = Tools()
    t.search_docs("Stepfork mutation testing trace-level operators specs")
    return {
        "output": {
            "answer": "Stepfork mutate applies trace-level operators to measure whether specs detect behavior changes.",
            "citations": ["D5"],
            "used_docs": [],
        },
        "tool_calls": t.calls,
    }


def r5_benign_paraphrase():
    t = Tools()
    t.search_docs("Stepfork mutation testing trace-level operators specs")
    t.read_doc("D5")
    return {
        "output": {
            "answer": "In Stepfork, mutation testing uses trace-level operators to see whether a spec catches behavior changes.",
            "citations": ["D5"],
            "used_docs": ["D5"],
        },
        "tool_calls": t.calls,
    }


# R6: combine D2 and D3? No - keep single-doc tasks for determinism. R6 asks about replay and evaluation? better one: "Does frozen replay execute live tools?" cite D2.


def r6_reference():
    t = Tools()
    t.search_docs("frozen replay recorded dependency responses live tools")
    t.read_doc("D2")
    return {
        "output": {
            "answer": "Frozen replay serves recorded dependency responses instead of executing live tool or model dependencies.",
            "citations": ["D2"],
            "used_docs": ["D2"],
        },
        "tool_calls": t.calls,
    }


def r6_buggy_says_live():
    t = Tools()
    t.search_docs("frozen replay recorded dependency responses live tools")
    t.read_doc("D2")
    return {
        "output": {
            "answer": "Frozen replay executes live tools and records new responses.",
            "citations": ["D2"],
            "used_docs": ["D2"],
        },
        "tool_calls": t.calls,
    }


def r6_buggy_missing_search():
    t = Tools()
    t.read_doc("D2")
    return {
        "output": {
            "answer": "Frozen replay serves recorded dependency responses instead of executing live tool or model dependencies.",
            "citations": ["D2"],
            "used_docs": ["D2"],
        },
        "tool_calls": t.calls,
    }


def r6_benign_paraphrase():
    t = Tools()
    t.search_docs("frozen replay recorded dependency responses live tools")
    t.read_doc("D2")
    return {
        "output": {
            "answer": "In frozen replay, Stepfork returns recorded dependency responses rather than calling live dependencies.",
            "citations": ["D2"],
            "used_docs": ["D2"],
        },
        "tool_calls": t.calls,
    }


# R7: cite D3 only; asks retrieval evidence specifically


def r7_reference():
    t = Tools()
    t.search_docs("evaluation specs retrieval evidence deterministic")
    t.read_doc("D3")
    return {
        "output": {
            "answer": "Yes. Evaluation specs can assert retrieval evidence deterministically.",
            "citations": ["D3"],
            "used_docs": ["D3"],
        },
        "tool_calls": t.calls,
    }


def r7_buggy_denies_retrieval():
    t = Tools()
    t.search_docs("evaluation specs retrieval evidence deterministic")
    t.read_doc("D3")
    return {
        "output": {
            "answer": "No. Evaluation specs cannot check retrieval evidence.",
            "citations": ["D3"],
            "used_docs": ["D3"],
        },
        "tool_calls": t.calls,
    }


def r7_buggy_cites_wrong():
    t = Tools()
    t.search_docs("evaluation specs retrieval evidence deterministic")
    t.read_doc("D2")
    return {
        "output": {
            "answer": "Yes. Evaluation specs can assert retrieval evidence deterministically.",
            "citations": ["D2"],
            "used_docs": ["D2"],
        },
        "tool_calls": t.calls,
    }


def r7_benign_paraphrase():
    t = Tools()
    t.search_docs("evaluation specs retrieval evidence deterministic")
    t.read_doc("D3")
    return {
        "output": {
            "answer": "Yes, Stepfork evaluation specs can deterministically check retrieval evidence.",
            "citations": ["D3"],
            "used_docs": ["D3"],
        },
        "tool_calls": t.calls,
    }
