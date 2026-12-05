"""What a replaced part tells us about the root cause.

Parts are the strongest structured signal in the data, and the one place where two cases in
different languages can be tied together without reading text. Two decisions are made here:

* **Part class.** SKUs are often specific to an equipment type (``ALT-450`` on a CX-450,
  ``SEALKIT-BC-120`` on an AP-120). The catalogue needs "alternator", not "the alternator of
  one model", so SKUs are reduced to a class shared across types in a family.
* **Role.** Only diagnostic parts say anything about the cause. Consumables (refrigerant
  after a leak repair) and whole-unit swaps (warranty replacements) must not be used to tie
  causes together, or every refrigerant leak collapses into one cause.

Production reads both from the ERP parts master (material group, consumable flag,
"complete unit" flag). ``SkuPartCatalog`` stands in for it using SKU conventions in the sample.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from enum import Enum
from typing import Protocol

from .domain import Case


class PartRole(str, Enum):
    DIAGNOSTIC = "diagnostic"
    CONSUMABLE = "consumable"
    WHOLE_UNIT = "whole_unit"


class PartCatalog(Protocol):
    def part_class(self, sku: str) -> str: ...

    def role(self, sku: str) -> PartRole: ...


class SkuPartCatalog:
    """Stand-in for the parts master: derives class and role from the SKU string.

    ``SEALKIT-BC-120`` -> ``SEALKIT-BC``: tokens that are model codes (taken from the
    equipment types in the data) or pure numbers are dropped. ``CONTACTOR-M1`` keeps ``M1``
    because M1 and M2 are different contactors.
    """

    DEFAULT_CONSUMABLE_PREFIXES = ("REFRIG", "SEALANT", "OIL", "GREASE", "COOLANT")
    DEFAULT_WHOLE_UNIT_PREFIXES = ("UNIT",)

    def __init__(
        self,
        model_tokens: Iterable[str],
        consumable_prefixes: Iterable[str] = DEFAULT_CONSUMABLE_PREFIXES,
        whole_unit_prefixes: Iterable[str] = DEFAULT_WHOLE_UNIT_PREFIXES,
    ) -> None:
        self._model_tokens = {token.upper() for token in model_tokens}
        self._consumable = tuple(p.upper() for p in consumable_prefixes)
        self._whole_unit = tuple(p.upper() for p in whole_unit_prefixes)

    @classmethod
    def from_cases(cls, cases: Iterable[Case], **kwargs: Iterable[str]) -> SkuPartCatalog:
        tokens: set[str] = set()
        for case in cases:
            pieces = re.split(r"[-\s]+", case.equipment_type.upper())
            tokens.update(pieces)
            tokens.add("".join(pieces))
        return cls(tokens, **kwargs)

    def part_class(self, sku: str) -> str:
        head, *tail = sku.upper().split("-")
        kept = [t for t in tail if t and not t.isdigit() and t not in self._model_tokens]
        return "-".join([head, *kept])

    def role(self, sku: str) -> PartRole:
        head = sku.upper().split("-")[0]
        if head.startswith(self._whole_unit):
            return PartRole.WHOLE_UNIT
        if head.startswith(self._consumable):
            return PartRole.CONSUMABLE
        return PartRole.DIAGNOSTIC


def diagnostic_classes(catalog: PartCatalog, skus: Iterable[str]) -> frozenset[str]:
    """Part classes that can tie a case to a cause (consumables and unit swaps removed)."""
    return frozenset(catalog.part_class(s) for s in skus if catalog.role(s) is PartRole.DIAGNOSTIC)
