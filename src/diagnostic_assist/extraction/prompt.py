"""Prompt for the per-case extraction call.

Versioned because every label in the catalogue records which prompt produced it; changing the
prompt means re-extracting and comparing on the gold set before the new labels are used.
"""

from __future__ import annotations

import json

from ..domain import Case

PROMPT_VERSION = "2026-12-05.1"
TOOL_NAME = "record_case_extraction"
TOOL_DESCRIPTION = "Record the structured reading of one closed field-service case."

SYSTEM_PROMPT = """\
You read closed field-service cases for industrial equipment and record what was actually \
wrong. Cases are written in German, English, French or Italian, often mixed, often in \
shorthand typed on a phone.

Rules:
1. What failed and how comes only from technician_notes, resolution_text and parts_replaced. \
customer_description is what the customer saw or believed; use it for symptom_summary_en, and \
at most to fill in the location of a part the technician names. Customers are often wrong \
about what they see.
2. The root cause is the component whose failure started the chain. Not the symptom ("does \
not start"), not a consequence ("low refrigerant" when a valve was leaking), and not a part \
that was swapped without being diagnosed (a warranty unit swap is \
replaced_without_diagnosis, with root_cause null).
3. If the technician found nothing, outcome is no_fault_found and root_cause is null, even if \
the customer was confident.
4. If the notes do not say what was wrong, use outcome unclear. Do not guess.
5. Evidence fields are copied verbatim from the notes, in the original language.
6. Do not copy names, phone numbers, addresses or other personal data into any field.

Call the tool exactly once."""


def render_case(case: Case) -> str:
    """The user turn: the case fields the model may read. ``case_id`` is left out on purpose."""
    payload = {
        "equipment_family": case.equipment_family,
        "equipment_type": case.equipment_type,
        "customer_description": case.customer_description,
        "technician_notes": case.technician_notes,
        "parts_replaced": list(case.parts_replaced),
        "resolution_text": case.resolution_text,
    }
    return json.dumps(payload, ensure_ascii=False, indent=2)
