"""JSON Schemas for structured knowledge files in data/structured (FR-PROC-07, FR-KB-07/08).

Every record carries provenance and verification fields; unknown values must be null, never guessed.
"""
from jsonschema import Draft202012Validator

NULLABLE_STR = {"type": ["string", "null"]}
NULLABLE_LIST = {"type": ["array", "null"], "items": {"type": "string"}}
DATE_OR_NULL = {"type": ["string", "null"], "pattern": r"^\d{4}-\d{2}-\d{2}"}

ENVELOPE = {
    "id": {"type": "string", "minLength": 1},
    "category": {"enum": ["deposit", "loan", "service", "branch", "atm", "faq", "policy"]},
    "title": {"type": "string", "minLength": 1, "maxLength": 300},
    "description": NULLABLE_STR,
    "source_url": {"type": ["string", "null"], "pattern": r"^https://"},
    "source_type": {"enum": ["website", "pdf", "circular", "faq", "public_document", "manual_upload", "json_import"]},
    "publication_date": DATE_OR_NULL,
    "collection_timestamp": {"type": "string"},
    "last_verification_date": DATE_OR_NULL,
    "verification_status": {"enum": ["pending", "approved", "rejected", "archived"]},
    "document_version": {"type": "integer", "minimum": 1},
}
REQUIRED = ["id", "category", "title", "source_type", "collection_timestamp", "verification_status",
            "document_version", "data"]

DATA_SCHEMAS = {
    "product": {"type": "object", "properties": {
        "product_name": NULLABLE_STR, "summary": NULLABLE_STR, "key_figures": NULLABLE_LIST,
        "eligibility": NULLABLE_LIST, "required_documents": NULLABLE_LIST, "features": NULLABLE_LIST,
        "conditions": NULLABLE_LIST, "interest_rate_text": NULLABLE_STR, "loan_amount_text": NULLABLE_STR,
        "tenure_text": NULLABLE_STR}, "required": ["product_name"], "additionalProperties": False},
    "branch": {"type": "object", "properties": {
        "name": {"type": "string", "minLength": 1}, "branch_type": NULLABLE_STR, "district": NULLABLE_STR,
        "division": NULLABLE_STR, "address": NULLABLE_STR, "phone": NULLABLE_STR, "email": NULLABLE_STR,
        "swift_code": NULLABLE_STR, "routing_number": NULLABLE_STR, "business_hours": NULLABLE_STR,
        "branch_code": NULLABLE_STR},
        "required": ["name"], "additionalProperties": False},
    "atm": {"type": "object", "properties": {
        "atm_code": NULLABLE_STR, "name": {"type": "string", "minLength": 1}, "related_branch": NULLABLE_STR,
        "district": NULLABLE_STR, "division": NULLABLE_STR, "address": NULLABLE_STR, "availability": NULLABLE_STR,
        "latitude": {"type": ["number", "null"], "minimum": -90, "maximum": 90},
        "longitude": {"type": ["number", "null"], "minimum": -180, "maximum": 180},
        "map_url": {"type": ["string", "null"], "pattern": r"^https://"}},
        "required": ["name"], "additionalProperties": False},
    "faq": {"type": "object", "properties": {"question": {"type": "string", "minLength": 3},
                                             "answer": {"type": "string", "minLength": 1}},
            "required": ["question", "answer"], "additionalProperties": False},
}
DATA_FOR_CATEGORY = {"deposit": "product", "loan": "product", "service": "product", "policy": "product",
                     "branch": "branch", "atm": "atm", "faq": "faq"}
FILE_FOR_CATEGORY = {"deposit": "deposits.json", "loan": "loans.json", "service": "services.json",
                     "branch": "branches.json", "atm": "atms.json", "faq": "faq.json", "policy": "banking_policies.json"}


def record_schema(category: str) -> dict:
    return {"$schema": "https://json-schema.org/draft/2020-12/schema", "type": "object",
            "properties": {**ENVELOPE, "data": DATA_SCHEMAS[DATA_FOR_CATEGORY[category]]},
            "required": REQUIRED, "additionalProperties": False}


_VALIDATORS = {c: Draft202012Validator(record_schema(c)) for c in DATA_FOR_CATEGORY}


def validate_record(rec: dict) -> list[str]:
    cat = rec.get("category")
    if cat not in _VALIDATORS:
        return [f"category: must be one of {sorted(_VALIDATORS)}"]
    return [f"{'/'.join(map(str, e.absolute_path)) or '(root)'}: {e.message}"
            for e in sorted(_VALIDATORS[cat].iter_errors(rec), key=lambda e: list(e.absolute_path))]
