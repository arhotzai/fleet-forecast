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
# Text fields are plain strings ("" = not stated): the API allows at most 16 union-typed
# (nullable) parameters per schema, so only numbers stay nullable. "" is turned back into None.
_STR = {"type": "string"}
_LINE = {
    "type": "object", "additionalProperties": False,
    "properties": {
        "Invoice_No": _STR, "Line_No": {"type": "integer"},
        "Lease_ID": _STR, "Event_ID": _STR, "Unit_ID": _STR,
        "Year": {"type": ["integer", "null"]}, "Month": {"type": ["integer", "null"]},
        "Line_Type": {"type": "string", "enum": list(schema.INVOICE_LINE_TYPES)},
        "Quantity": _NUM, "Quantity_Unit": _STR,
        "Rate": _NUM, "Amount": _NUM, "Currency": _STR, "Notes": _STR,
        "Description": _STR, "Rate_Label": _STR,
    },
    "required": ["Invoice_No", "Line_No", "Lease_ID", "Event_ID", "Unit_ID", "Year", "Month",
                 "Line_Type", "Quantity", "Quantity_Unit", "Rate", "Amount", "Currency", "Notes",
                 "Description", "Rate_Label"],
}
SCHEMA = {
    "type": "object", "additionalProperties": False,
    "properties": {"invoice_no": _STR, "invoice_date": _STR, "issuer": _STR, "currency": _STR,
                   "asset_ref": _STR, "lease_id": _STR, "category": _STR, "doc_type": _STR,
                   "refers_to_invoice_no": _STR,
                   "lines": {"type": "array", "items": _LINE}, "warnings": {"type": "array", "items": {"type": "string"}}},
    "required": ["invoice_no", "invoice_date", "issuer", "currency", "asset_ref", "lease_id", "category",
                 "doc_type", "refers_to_invoice_no", "lines", "warnings"],
}

_SYSTEM = (
    "You read aircraft/engine lease invoices (rent, maintenance reserves 'MR', end-of-lease "
    "compensation 'EOL', adjustments) and transcribe EVERY charge line into structured rows. "
    "Rules: one row per charged line; Year/Month = the usage/billing month the line refers to "
    "(not the invoice date) when stated; Quantity = flight hours (FH), cycles (FC) or months; "
    "Rate = the unit rate; Amount = the line amount as printed (credits negative). Map lines to "
    "the provided Lease_ID / Event_ID / Unit_ID only when the invoice clearly identifies them "
    "(serial numbers, MSN, event names); otherwise leave them null. Never invent numbers: use "
    "null when a number is not printed and an empty string when a text is not printed. Put anything uncertain in 'warnings'. Description = the "
    "line's wording exactly as printed. Rate_Label = the rate_label of the ONE candidate rate "
    "(when candidates are given) the line charges — names may differ (e.g. 'Eng #2 Perf. "
    "Restoration' = the PRSV rate of the engine in position 2 / RH); 'Rent' for rent; null when "
    "unsure, when several candidates fit, or for interest, fees and other charges. Header: issuer = the "
    "lessor; asset_ref = the aircraft tail / MSN or engine ESN / APU S/N the invoice is for; lease_id = "
    "the candidate's lease_id when the candidates name it, else null; category = 'rent', "
    "'maintenance' (maintenance reserve contributions) or 'claims' (reimbursement of a shop visit "
    "from the reserves), null when unclear. doc_type = 'invoice', 'credit_note' or 'debit_note'; "
    "refers_to_invoice_no = the earlier invoice number the document refers to or replaces, when printed. "
    "Credit notes: amounts negative.")


def _blank_to_none(v):
    """Structured output uses "" for an unknown text field; the rest of the code expects None."""
    if isinstance(v, dict):
        return {k: _blank_to_none(x) for k, x in v.items()}
    if isinstance(v, list):
        return [_blank_to_none(x) for x in v]
    return None if isinstance(v, str) and not v.strip() else v


def extract_invoice_lines(data: bytes, content_type: str, file_name: str = "",
                          hints: dict | None = None, client=None, candidates: list | None = None) -> dict:
    """``candidates`` (Invoice Controlling): the lease's rates for the invoice month
    [{candidate_id = rate_label, event_id, event_name, unit_id, serial, position, basis,
    rate_in_force, currency, …}]; the model names the one each line charges in Rate_Label (the
    app re-checks it — financial/invoice_control.match_lines)."""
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
    if candidates:
        prompt += ("\n\nCandidate rates of this lease (set Rate_Label to one rate_label, or 'Rent', "
                   "or null):\n" + json.dumps(candidates, separators=(",", ":"), default=str, ensure_ascii=False)[:20000])
    msg, out = _ask(client, key, _SYSTEM, [block, {"type": "text", "text": prompt}], SCHEMA, 16000,
                    "The invoice is too long to read in one go.")
    lines = []
    for i, ln in enumerate(out.get("lines") or [], start=1):
        row = {c: ln.get(c) for c in schema.INVOICE_LINE_COLUMNS if c != "Doc_ID"}
        row["Invoice_No"] = row.get("Invoice_No") or out.get("invoice_no")
        row["Currency"] = row.get("Currency") or out.get("currency")
        row["Line_No"] = row.get("Line_No") or i
        lines.append(row)
    cat = str(out.get("category") or "").strip().lower()
    dt = str(out.get("doc_type") or "").strip().lower().replace(" ", "_")
    return {"model": getattr(msg, "model", MODEL), "invoice_no": out.get("invoice_no"),
            "invoice_date": out.get("invoice_date"), "issuer": out.get("issuer"),
            "currency": out.get("currency"), "asset_ref": out.get("asset_ref"), "lease_id": out.get("lease_id"),
            "category": cat if cat in ("rent", "maintenance", "claims") else None,
            "doc_type": dt if dt in ("invoice", "credit_note", "debit_note") else "invoice",
            "refers_to_invoice_no": str(out.get("refers_to_invoice_no") or "").strip() or None,
            "lines": lines, "warnings": out.get("warnings") or [], "saved": False}


def _ask(client, key, system: str, content: list, schema: dict, max_tokens: int, too_long: str):
    """One structured-output call (model MODEL) → (message, parsed JSON). Errors → ExtractionFailed."""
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
            model=MODEL, max_tokens=max_tokens, system=system,
            output_config={"format": {"type": "json_schema", "schema": schema}},
            messages=[{"role": "user", "content": content}])
    except anthropic.RateLimitError:
        raise ExtractionFailed("The AI service is rate-limited right now — try again in a minute.")
    except anthropic.APIStatusError as e:
        raise ExtractionFailed(f"AI request failed ({e.status_code}): {e.message}")
    except anthropic.APIConnectionError:
        raise ExtractionFailed("Could not reach the AI service.")
    if getattr(msg, "stop_reason", None) == "refusal":
        raise ExtractionFailed("The AI declined to read this document.")
    if getattr(msg, "stop_reason", None) == "max_tokens":
        raise ExtractionFailed(too_long)
    text = next((b.text for b in msg.content if getattr(b, "type", "") == "text"), "")
    try:
        return msg, _blank_to_none(json.loads(text))
    except ValueError:
        raise ExtractionFailed("The AI returned an unreadable answer — try again.")


# ───────────── Invoice Controlling search: description → filters (never a free-form query) ─────────────
SEARCH_KEYS = ("category", "lease_id", "asset", "lessor", "from", "to", "status", "min_amount", "max_amount",
               "invoice_no", "text")
SEARCH_CATEGORIES = ("rent", "maintenance", "claims")
# "awaiting_invoice" is a board cell status (no invoice exists yet): never an invoice filter (FIX_QUEUE)
SEARCH_STATUSES = ("to_review", "approved", "approved_with_difference", "rejected")
SEARCH_SCHEMA = {
    "type": "object", "additionalProperties": False,
    "properties": {"category": _STR, "lease_id": _STR, "asset": _STR, "lessor": _STR, "from": _STR, "to": _STR,
                   "status": _STR, "min_amount": _NUM, "max_amount": _NUM, "invoice_no": _STR, "text": _STR},
    "required": list(SEARCH_KEYS),
}
_SEARCH_SYSTEM = (
    "You turn a user's description of the lease invoices they are looking for into search filters. "
    "Fill only what the description says; null otherwise. category: rent | maintenance (maintenance "
    "reserve contributions) | claims (maintenance claims: reimbursements after a shop visit). "
    "status: to_review | approved | approved_with_difference | rejected. from / to: "
    "months as YYYY-MM (e.g. 'first half of 2026' = 2026-01 to 2026-06). asset: an aircraft tail / MSN or "
    "engine / APU serial; lease_id only when a lease id is named. text: other words to look for in "
    "the invoice lines (event names such as PRSV, LLP). Amounts as plain numbers.")


def validate_search(f: dict | None) -> dict:
    """Keep only the known keys with valid values (invalid ones dropped)."""
    import re
    out = {k: None for k in SEARCH_KEYS}
    for k, v in (f or {}).items():
        if k not in out or v in (None, ""):
            continue
        if k in ("min_amount", "max_amount"):
            try:
                x = float(v)
            except (TypeError, ValueError):
                continue
            out[k] = x if x == x else None
            continue
        v = str(v).strip()[:120]
        if k == "category":
            v = v.lower()
            v = {"maintenance reserves": "maintenance", "mr": "maintenance", "claim": "claims"}.get(v, v)
            out[k] = v if v in SEARCH_CATEGORIES else None
        elif k == "status":
            v = v.lower().replace(" ", "_")
            out[k] = v if v in SEARCH_STATUSES else None
        elif k in ("from", "to"):
            m = re.fullmatch(r"(\d{4})-(\d{1,2})(?:-\d{1,2})?", v)
            out[k] = f"{int(m.group(1)):04d}-{int(m.group(2)):02d}" if m and 1 <= int(m.group(2)) <= 12 else None
        else:
            out[k] = v or None
    return out


def parse_invoice_search(text: str, context: dict | None = None, today: str | None = None, client=None) -> dict:
    """{filters, model}: the description turned into SEARCH_KEYS (structured output, validated)."""
    key = os.environ.get("ANTHROPIC_API_KEY")
    if client is None and not key:
        raise ExtractionUnavailable(
            "AI search is not configured on the server (no ANTHROPIC_API_KEY). Use the filters instead.")
    prompt = f"Today is {today or ''}.\nDescription: {str(text or '')[:1000]}"
    if context:
        prompt += ("\nKnown leases / assets / lessors:\n"
                   + json.dumps(context, separators=(",", ":"), default=str)[:8000])
    msg, out = _ask(client, key, _SEARCH_SYSTEM, [{"type": "text", "text": prompt}], SEARCH_SCHEMA, 1000,
                    "The description is too long.")
    return {"filters": validate_search(out if isinstance(out, dict) else {}),
            "model": getattr(msg, "model", MODEL)}
