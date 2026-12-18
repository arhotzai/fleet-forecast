"""
AI contract reading: a lease agreement or amendment (PDF / Word / image) → a PROPOSAL of
everything the forecast needs — the asset and its engines / APU, the lease, and every event
with maintenance compensation (MR reserve or EOL): who pays what, single rate or matrix
(FH/FC × derate), escalation method, annual reconciliation, delivery conditions.

Nothing is saved here: the user reviews / corrects the proposal in Lease Manager and saves it
through POST /contracts/apply (fleet_erp.financial.contract_apply builds the rows).

Claude API (ANTHROPIC_API_KEY), model claude-opus-5-5 by default, JSON-schema structured output,
streamed (long contracts). Without a key → ExtractionUnavailable with a clear message.
"""
from __future__ import annotations

import base64
import io
import json
import os
import re
import zipfile

from fleet_erp.store.extract import ExtractionFailed, ExtractionUnavailable

MODEL = os.environ.get("FLEET_CONTRACT_MODEL", "claude-opus-5-5")

_N = {"type": ["number", "null"]}
_S = {"type": ["string", "null"]}
_B = {"type": ["boolean", "null"]}


def _obj(props: dict) -> dict:
    return {"type": "object", "additionalProperties": False, "properties": props, "required": list(props)}


_ROW = _obj({"Ratio": _N, "Derate": _N, "Derate_To": _N, "Rate": _N})
_EVENT = _obj({
    "Event_ID": {"type": "string"},          # short id: PRSV, LLP, APU, LG, C_CHECK, 6Y, 12Y, HSI …
    "Event_Name": {"type": "string"},
    "Unit_Kind": {"type": "string", "enum": ["ENGINE", "APU", "LANDING_GEAR", "AIRFRAME", "PROPELLER", "OTHER"]},
    "Unit_ID": _S,                           # one serial when the clause is for one unit only
    "Payment_Type": {"type": "string", "enum": ["MR", "EOL"]},
    "Basis": {"type": "string", "enum": ["FH", "FC", "MONTH", "APU_HR"]},
    "Rate_Kind": {"type": "string", "enum": ["single", "table"]},
    "Rate": _N,
    "Has_Derate": {"type": "boolean"},
    "Ratio_Lookup": {"type": "string", "enum": ["interpolate", "bands"]},
    "Derate_Lookup": {"type": "string", "enum": ["interpolate", "bands"]},
    "Table": {"type": "array", "items": _ROW},
    "Currency": _S,
    "Rate_Start_Date": _S,
    "Escalation_Pct": _N,
    "Escalation_Date": _S,
    "Escalation_Frequency": {"type": ["string", "null"], "enum": ["Annual", "Semi-annual", "Monthly", "None", None]},
    "Escalation_Method": _S,                 # in words: fixed %, index (CPI / ECI / OEM list price), cap …
    "Rate_Setting": {"type": "string", "enum": ["monthly", "annual_reconciliation"]},
    "Adjustment_Date": _S,
    "Initial_Ratio": _N,
    "Applied_Rate": _N,
    "Reimbursable": _B,
    "Reimbursement_Cap": _N,
    "Delivery_Condition": _N,
    "EOL_Direction": {"type": ["string", "null"], "enum": ["MIRROR", "ONE_WAY", None]},
    "Source": _S,                            # clause / page / short quote
    "Confidence": {"type": "string", "enum": ["high", "medium", "low"]},
})
_UNIT = _obj({
    "Unit_ID": {"type": "string"}, "Unit_Kind": {"type": "string", "enum": ["ENGINE", "APU", "LANDING_GEAR", "PROPELLER", "OTHER"]},
    "Unit_Type": _S, "Position": _S, "TSN": _N, "CSN": _N, "As_Of": _S, "Last_SV_Date": _S, "Source": _S,
})
SCHEMA = _obj({
    "document_type": {"type": "string", "enum": ["lease", "amendment", "other"]},
    "summary": {"type": "string"},
    "effective_date": _S,
    "asset": _obj({
        "Asset_Kind": {"type": "string", "enum": ["Aircraft", "Spare Engine", "APU"]},
        "MSN": _S, "Registration": _S, "Serial": _S, "Aircraft_Family": _S, "Engine_Type": _S,
        "Lessor": _S, "Lessee": _S, "Currency": _S, "Delivery_Date": _S, "Redelivery_Date": _S,
        "Monthly_Rent": _N, "Rent_Escalation_Pct": _N, "Rent_Escalation_Date": _S,
        "Rent_Escalation_Frequency": {"type": ["string", "null"], "enum": ["Annual", "Semi-annual", "Monthly", "None", None]},
    }),
    "units": {"type": "array", "items": _UNIT},
    "events": {"type": "array", "items": _EVENT},
    "warnings": {"type": "array", "items": {"type": "string"}},
})


# ── what is sent to the API ──
# Structured output allows at most 16 optional (union-typed) parameters per schema; SCHEMA has ~40.
# So the API gets every optional value as a plain string ("" = not stated) and the answer is turned
# back into numbers / booleans / None with SCHEMA's own types (_decode).
def _api_schema(sch):
    if isinstance(sch, list):
        return [_api_schema(x) for x in sch]
    if not isinstance(sch, dict):
        return sch
    t = sch.get("type")
    if isinstance(t, list) and "null" in t:
        base = [x for x in t if x != "null"][0]
        if base == "number":
            return {"type": "string", "description": "number, digits only (e.g. 251.5); empty string when not stated"}
        if base == "boolean":
            return {"type": "string", "enum": ["yes", "no", ""]}
        out = {"type": "string"}
        if "enum" in sch:
            out["enum"] = [x for x in sch["enum"] if x is not None] + [""]
        return out
    return {k: _api_schema(v) for k, v in sch.items()}


API_SCHEMA = _api_schema(SCHEMA)


def _num(v):
    if v is None or isinstance(v, (int, float)) and not isinstance(v, bool):
        return v
    t = re.sub(r"[^0-9.\-]", "", str(v).replace(",", ""))
    try:
        return float(t) if t not in ("", "-", ".", "-.") else None
    except ValueError:
        return None


def _decode(v, sch):
    """The API answer back to SCHEMA's types: "" → None, numbers, yes / no → booleans."""
    if not isinstance(sch, dict):
        return v
    t = sch.get("type")
    if isinstance(t, list) and "null" in t:
        base = [x for x in t if x != "null"][0]
        if v is None or (isinstance(v, str) and not v.strip()):
            return None
        if base == "number":
            return _num(v)
        if base == "boolean":
            return v if isinstance(v, bool) else {"yes": True, "no": False}.get(str(v).strip().lower())
        return v.strip() if isinstance(v, str) else v
    if t == "object" and isinstance(v, dict):
        props = sch.get("properties", {})
        return {k: _decode(x, props.get(k)) for k, x in v.items()}
    if t == "array" and isinstance(v, list):
        return [_decode(x, sch.get("items")) for x in v]
    return v

_SYSTEM = """You are an aircraft / engine leasing specialist. You read lease agreements and their \
amendments and transcribe the maintenance-compensation terms into structured data for a fleet \
forecasting system. Be exact and never invent: a value not stated in the document is an empty string, and \
anything ambiguous goes in "warnings" (with the clause).

What to extract
- document_type: "lease" for the original agreement, "amendment" for a supplement / side letter \
changing it; effective_date = the date the amendment's changes apply from.
- asset: the leased object. Aircraft: MSN, registration, family (e.g. A320neo, A320ceo, ATR 72-600). \
Spare engine / APU: Serial (ESN / APU S/N), Engine_Type. Lessor, lessee, currency, delivery and \
scheduled return (redelivery) dates, basic monthly rent and its escalation.
- units: every engine, APU, landing gear and propeller named (serial, type, position LH/RH/NLG/LMLG/RMLG), \
with TSN / CSN (or hours / cycles since new) and the date they are stated at (As_Of), last shop \
visit date when given.
- events: ONE entry per event that carries maintenance compensation — maintenance reserves (MR, \
supplemental rent, maintenance contributions) or end-of-lease / return compensation (EOL). Typical: \
engine performance restoration (Event_ID "PRSV"), engine LLP replacement ("LLP"), APU ("APU"), \
landing gear overhaul ("LG"), airframe checks ("C_CHECK", "6Y", "12Y" …), propeller ("PROP"). Use \
the provided known event ids when one matches. If the clause applies to each engine, leave Unit_ID \
null; set Unit_ID only when a single serial is meant.
  * Basis = what the rate is per: flight hour (FH), cycle (FC), month (MONTH) or APU hour (APU_HR).
  * Rate_Kind "single" → Rate. Rate_Kind "table" → Table rows (the matrix): one row per FH/FC ratio \
(Ratio) and, when the table has derate columns, per derate (Derate as the point or the band start, \
Derate_To as the band end). Ratio_Lookup "bands" when the table gives ranges (e.g. 1.0–1.5), \
"interpolate" when it gives points. Same for derate (Derate_Lookup).
  * Rate_Start_Date = the date the quoted rates are expressed in (base date). Escalation: \
percentage, first escalation date, frequency, and Escalation_Method in words (fixed %, index such \
as CPI / ECI / OEM catalogue, caps / floors) — when it is an index without a fixed %, leave \
Escalation_Pct null and explain in Escalation_Method.
  * Rate_Setting "annual_reconciliation" when the lessee pays a provisional / estimated rate during \
the year and an annual adjustment recalculates it on the actual utilisation (FH/FC ratio, derate); \
Adjustment_Date = the reconciliation date; Initial_Ratio / Applied_Rate when the document states \
the initial assumption or provisional rate. Otherwise "monthly" (rate read each month from the \
matrix at that month's utilisation, or a plain rate).
  * MR: Reimbursable (reserves paid back for qualifying shop visits) and Reimbursement_Cap.
  * EOL: Delivery_Condition = life used at delivery in the event's unit (FH, FC or months since last \
event) the compensation compares against; EOL_Direction "MIRROR" when either party may pay, \
"ONE_WAY" when only the lessee pays.
  * Source: the clause / page and a short quote; Confidence high / medium / low.
- warnings: anything the user must check (illegible tables, conflicting clauses, index-based \
escalation, items you could not place)."""


def docx_text(data: bytes) -> str:
    """Plain text of a .docx (paragraphs; table rows as tab-separated cells) without extra packages."""
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        xml = z.read("word/document.xml").decode("utf8", "ignore")
    xml = re.sub(r"</w:tc>", "\t", xml)
    xml = re.sub(r"</w:(p|tr)>", "\n", xml)
    xml = re.sub(r"<w:tab/>", "\t", xml)
    text = re.sub(r"<[^>]+>", "", xml)
    for a, b in (("&amp;", "&"), ("&lt;", "<"), ("&gt;", ">"), ("&quot;", '"'), ("&apos;", "'")):
        text = text.replace(a, b)
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def _content_block(data: bytes, content_type: str, file_name: str) -> dict:
    ct, fn = (content_type or "").lower(), (file_name or "").lower()
    if ct == "application/pdf" or fn.endswith(".pdf"):
        return {"type": "document", "source": {"type": "base64", "media_type": "application/pdf",
                                               "data": base64.b64encode(data).decode()}}
    if ct in ("image/png", "image/jpeg", "image/gif", "image/webp") or fn.endswith((".png", ".jpg", ".jpeg", ".webp")):
        mt = ct if ct.startswith("image/") else ("image/png" if fn.endswith(".png") else "image/webp" if fn.endswith(".webp") else "image/jpeg")
        return {"type": "image", "source": {"type": "base64", "media_type": mt, "data": base64.b64encode(data).decode()}}
    if fn.endswith(".docx") or "wordprocessingml" in ct:
        try:
            text = docx_text(data)
        except Exception:
            raise ExtractionFailed("Could not open this Word file — save it as PDF and upload again.")
        return {"type": "document", "source": {"type": "text", "media_type": "text/plain", "data": text},
                "title": file_name or "contract"}
    if fn.endswith((".txt", ".md")) or ct.startswith("text/"):
        return {"type": "document", "source": {"type": "text", "media_type": "text/plain",
                                               "data": data.decode("utf8", "ignore")}, "title": file_name or "contract"}
    raise ExtractionFailed("Upload the contract as PDF, Word (.docx) or a screenshot (PNG / JPEG).")


def _client(key: str):
    import anthropic
    try:          # identity encoding: Anaconda's decompressor is broken for this SDK (see main.py)
        import httpx2
        return anthropic.Anthropic(api_key=key, http_client=httpx2.Client(
            headers={"accept-encoding": "identity"}, timeout=900))
    except ImportError:
        return anthropic.Anthropic(api_key=key, timeout=900)


def extract_contract(data: bytes, content_type: str, file_name: str = "", hints: dict | None = None,
                     amendment: bool = False, client=None) -> dict:
    key = os.environ.get("ANTHROPIC_API_KEY")
    if client is None and not key:
        raise ExtractionUnavailable("Claude is not configured on the server (no ANTHROPIC_API_KEY) — "
                                    "enter the contract terms by hand in Lease Manager.")
    block = _content_block(data, content_type, file_name)
    prompt = ("This is an AMENDMENT to an existing lease: extract only what it changes, with the date "
              "the changes apply from." if amendment else "Read this lease agreement.")
    if hints:
        prompt += ("\n\nWhat this user's database already holds (match ids and serials to these when "
                   "they correspond):\n" + json.dumps(hints, separators=(",", ":"), default=str)[:30000])
    import anthropic
    client = client or _client(key)
    req = dict(model=MODEL, max_tokens=64000, system=_SYSTEM,
               thinking={"type": "adaptive"},
               output_config={"effort": "high", "format": {"type": "json_schema", "schema": API_SCHEMA}},
               messages=[{"role": "user", "content": [block, {"type": "text", "text": prompt}]}])
    try:
        try:   # server-side fallback: a declined request is retried on another model in the same call
            with client.beta.messages.stream(**req, betas=["server-side-fallback-2026-07-01"], fallbacks="default") as s:
                msg = s.get_final_message()
        except anthropic.BadRequestError as e:
            if "fallback" not in str(e).lower():
                raise
            with client.messages.stream(**req) as s:
                msg = s.get_final_message()
    except anthropic.AuthenticationError:
        raise ExtractionUnavailable("Claude is not connected: the server's Anthropic API key is invalid.")
    except anthropic.RateLimitError:
        raise ExtractionFailed("Claude is busy (rate limit) — try again in a minute.")
    except anthropic.APIStatusError as e:
        raise ExtractionFailed(f"Claude could not read the contract ({e.status_code}): {e.message}")
    except anthropic.APIConnectionError:
        raise ExtractionFailed("Could not reach Claude — try again.")
    if getattr(msg, "stop_reason", None) == "refusal":
        raise ExtractionFailed("Claude declined to read this document.")
    if getattr(msg, "stop_reason", None) == "max_tokens":
        raise ExtractionFailed("The contract is too long to read in one go — upload the maintenance-reserve "
                               "and return-condition sections separately.")
    text = next((b.text for b in msg.content if getattr(b, "type", "") == "text"), "")
    try:
        out = _decode(json.loads(text), SCHEMA)
    except ValueError:
        raise ExtractionFailed("Claude returned an unreadable answer — try again.")
    out["model"] = getattr(msg, "model", MODEL)
    return out
