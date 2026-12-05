"""The closed-case record as it arrives from the field-service system."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

from pydantic import BaseModel, ConfigDict, field_validator


class Case(BaseModel):
    """A closed historical case. Field names follow the export, so loading is plain validation."""

    model_config = ConfigDict(frozen=True)

    case_id: str
    equipment_family: str
    equipment_type: str
    created_at: datetime
    language: str
    customer_description: str
    technician_notes: str = ""
    parts_replaced: tuple[str, ...] = ()
    resolution_text: str | None = None

    @field_validator("technician_notes", mode="before")
    @classmethod
    def _none_to_empty(cls, value: str | None) -> str:
        return value or ""

    @field_validator("parts_replaced", mode="before")
    @classmethod
    def _normalise_skus(cls, value: list[str] | None) -> tuple[str, ...]:
        return tuple(sku.strip().upper() for sku in (value or ()) if sku and sku.strip())

    @property
    def diagnosis_text(self) -> str:
        """Text written by whoever stood in front of the machine.

        Root causes are read from this and never from ``customer_description``: the customer
        describes a symptom and is often wrong about it (C-48712 reports oil; it was condensate).
        """
        return "\n".join(part for part in (self.technician_notes, self.resolution_text or "") if part)


def load_cases(path: str | Path) -> list[Case]:
    """Load an export file.

    Production ingestion also dedupes on ``case_id`` (latest export wins), because cases are
    re-exported when edited after closing. The sample has no duplicates.
    """
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    return [Case.model_validate(item) for item in raw]
