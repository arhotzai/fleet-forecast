"""
AI extraction: invoice PDF → PROPOSED Invoice_Lines (never saved here; the user
reviews them and saves through POST /documents/{id}/lines).

Uses the Claude API (ANTHROPIC_API_KEY, model claude-sonnet-5-5) with a JSON-schema
structured output. Without a key it raises ExtractionUnavailable with a clear message.
"""
from __future__ import annotations

import base64
import json
import os

from fleet_erp.store import schema

MODEL = os.environ.get("FLEET_EXTRACT_MODEL", "claude-sonnet-5-5")


class ExtractionUnavailable(Exception):
    status = 503


class ExtractionFailed(Exception):
    status = 502


_NUM = {"type": ["number", "null"]}
_STR = {"type": ["string", "null"]}
_LINE = {
    "type": "object", "additionalProperties": False,
    "properties": {
        "Invoice_No": _STR, "Line_No": {"type": "integer"},
        "Lease_ID": _STR, "Event_ID": _STR, "Unit_ID": _STR,
        "Year": {"type": ["integer", "null"]}, "Month": {"type": ["integer", "null"]},
        "Line_Type": {"type": "string", "enum": list(schema.INVOICE_LINE_TYPES)},
        "Quantity": _NUM, "Quantity_Unit": _STR,
        "Rate": _NUM, "Amount": _NUM, "Currency": _STR, "Notes": _STR,
    },
    "required": ["Invoice_No", "Line_No", "Lease_ID", "Event_ID", "Unit_ID", "Year", "Month",
                 "Line_Type", "Quantity", "Quantity_Unit", "Rate", "Amount", "Currency", "Notes"],
}
SCHEMA = {
    "type": "object", "additionalProperties": False,
    "properties": {"invoice_no": _STR, "invoice_date": _STR, "issuer": _STR, "currency": _STR,
                   "lines": {"type": "array", "items": _LINE}, "warnings": {"type": "array", "items": {"type": "string"}}},
    "required": ["invoice_no", "invoice_date", "issuer", "currency", "lines", "warnings"],
}

_SYSTEM = (
    "You read aircraft/engine lease invoices (rent, maintenance reserves 'MR', end-of-lease "
    "compensation 'EOL', adjustments) and transcribe EVERY charge line into structured rows. "
    "Rules: one row per charged line; Year/Month = the usage/billing month the line refers to "
    "(not the invoice date) when stated; Quantity = flight hours (FH), cycles (FC) or months; "
    "Rate = the unit rate; Amount = the line amount as printed (credits negative). Map lines to "
    "the provided Lease_ID / Event_ID / Unit_ID only when the invoice clearly identifies them "
    "(serial numbers, MSN, event names); otherwise leave them null. Never invent numbers: use "
    "null when a value is not printed. Put anything uncertain in 'warnings'.")


def extract_invoice_lines(data: bytes, content_type: str, file_name: str = "",
                          hints: dict | None = None, client=None) -> dict:
    key = os.environ.get("ANTHROPIC_API_KEY")
    if client is None and not key:
        raise ExtractionUnavailable(
            "AI extraction is not configured on the server (no ANTHROPIC_API_KEY). "
            "Type the invoice lines manually and save them with POST /documents/{id}/lines.")
    ct = (content_type or "").lower()
    if ct == "application/pdf" or file_name.lower().endswith(".pdf"):
        block = {"type": "document", "source": {"type": "base64", "media_type": "application/pdf",
                                                "data": base64.b64encode(data).decode()}}
    elif ct in ("image/png", "image/jpeg", "image/gif", "image/webp"):
        block = {"type": "image", "source": {"type": "base64", "media_type": ct,
                                             "data": base64.b64encode(data).decode()}}
    else:
        raise ExtractionFailed("Only PDF (or PNG/JPEG) invoices can be read.")
    prompt = "Transcribe this invoice into lines."
    if hints:
        prompt += ("\n\nKnown identifiers in this user's database (use them to map lines):\n"
                   + json.dumps(hints, separators=(",", ":"), default=str)[:20000])
    import anthropic
    if client is None:
        try:          # identity encoding: Anaconda's decompressor is broken for this SDK (see main.py)
            import httpx2
            client = anthropic.Anthropic(api_key=key, http_client=httpx2.Client(
                headers={"accept-encoding": "identity"}, timeout=300))
        except ImportError:
            client = anthropic.Anthropic(api_key=key, timeout=300)
    try:
        msg = client.messages.create(
            model=MODEL, max_tokens=16000, system=_SYSTEM,
            output_config={"format": {"type": "json_schema", "schema": SCHEMA}},
            messages=[{"role": "user", "content": [block, {"type": "text", "text": prompt}]}])
    except anthropic.RateLimitError:
        raise ExtractionFailed("The AI service is rate-limited right now — try again in a minute.")
    except anthropic.APIStatusError as e:
        raise ExtractionFailed(f"AI request failed ({e.status_code}): {e.message}")
    except anthropic.APIConnectionError:
        raise ExtractionFailed("Could not reach the AI service.")
    if getattr(msg, "stop_reason", None) == "refusal":
        raise ExtractionFailed("The AI declined to read this document.")
    if getattr(msg, "stop_reason", None) == "max_tokens":
        raise ExtractionFailed("The invoice is too long to read in one go.")
    text = next((b.text for b in msg.content if getattr(b, "type", "") == "text"), "")
    try:
        out = json.loads(text)
    except ValueError:
        raise ExtractionFailed("The AI returned an unreadable answer — try again.")
    lines = []
    for i, ln in enumerate(out.get("lines") or [], start=1):
        row = {c: ln.get(c) for c in schema.INVOICE_LINE_COLUMNS if c != "Doc_ID"}
        row["Invoice_No"] = row.get("Invoice_No") or out.get("invoice_no")
        row["Currency"] = row.get("Currency") or out.get("currency")
        row["Line_No"] = row.get("Line_No") or i
        lines.append(row)
    return {"model": getattr(msg, "model", MODEL), "invoice_no": out.get("invoice_no"),
            "invoice_date": out.get("invoice_date"), "issuer": out.get("issuer"),
            "currency": out.get("currency"), "lines": lines, "warnings": out.get("warnings") or [],
            "saved": False}
