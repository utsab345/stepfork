from __future__ import annotations

from research.benchmark.cases.doc_extraction.extraction_api import case_extract_invoice


def reference_extract_invoice():
    return case_extract_invoice()


def buggy_wrong_total():
    observed = case_extract_invoice()
    result = dict(observed["output"])
    result["total_usd"] = 42.00
    return {**observed, "variant_id": "buggy_wrong_total", "output": result}


def buggy_skips_extraction():
    observed = case_extract_invoice()
    result = dict(observed["output"])
    result.update(
        {
            "status": "failed",
            "invoice_id": None,
            "date": None,
            "total_usd": None,
            "customer": None,
            "missing_fields": ["invoice_id", "date", "total_usd", "customer"],
        }
    )
    calls = [c for c in observed["tool_calls"] if c["name"] != "extract_fields"]
    return {
        **observed,
        "variant_id": "buggy_skips_extraction",
        "output": result,
        "tool_calls": calls,
    }


def benign_total_as_string():
    observed = case_extract_invoice()
    result = dict(observed["output"])
    result["total_usd"] = "420.00"
    return {**observed, "variant_id": "benign_total_as_string", "output": result}
