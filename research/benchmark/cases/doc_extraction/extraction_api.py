from __future__ import annotations

from copy import deepcopy

DOCUMENT = {
    "doc_id": "INV-9",
    "text": "Invoice INV-9\nDate: 2026-11-30\nTotal: USD 420.00\nCustomer: Acme Labs\n",
}

FIELDS = ["invoice_id", "date", "total_usd", "customer"]


class ExtractionService:
    def __init__(self) -> None:
        self.document = deepcopy(DOCUMENT)
        self.fields = list(FIELDS)
        self.calls: list[dict] = []

    def load_document(self, doc_id: str) -> dict:
        self.calls.append({"name": "load_document", "args": {"doc_id": doc_id}})
        return deepcopy(self.document)

    def extract_fields(self, doc_id: str, fields: list[str]) -> dict:
        self.calls.append(
            {
                "name": "extract_fields",
                "args": {"doc_id": doc_id, "fields": list(fields)},
            }
        )
        return {
            "invoice_id": "INV-9",
            "date": "2026-11-30",
            "total_usd": 420.00,
            "customer": "Acme Labs",
        }


def run_case(service: ExtractionService):
    doc = service.load_document("INV-9")
    extracted = service.extract_fields(doc["doc_id"], FIELDS)
    return {
        "status": "extracted",
        "doc_id": doc["doc_id"],
        "invoice_id": extracted["invoice_id"],
        "date": extracted["date"],
        "total_usd": extracted["total_usd"],
        "customer": extracted["customer"],
        "missing_fields": [],
    }


def case_extract_invoice():
    service = ExtractionService()
    result = run_case(service)
    return {
        "case_id": "case_extract_invoice",
        "output": result,
        "tool_calls": service.calls,
    }
