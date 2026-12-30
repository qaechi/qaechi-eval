# SPDX-FileCopyrightText: 2026 Taeyong Kang and qaechi-eval contributors
#
# SPDX-License-Identifier: Apache-2.0

"""The answer sheet: one JSON file next to the documents.

    {"q01": {"file": "q01.txt", "docType": "quote",
             "fields": [{"name": "total", "kind": "integer", "description": "합계 금액"}],
             "answers": {"total": 1320000}}}

An answer of null says that the document does not state the value. Every field needs an answer:
a forgotten one would otherwise count as "not stated" and make a right value look made up.
Leave `answers` out altogether for documents that are only judged.
"""

from __future__ import annotations

import json
import re
import unicodedata
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator
from qaechi.parser import FieldSpec

Value = str | int | float | None


class CaseField(FieldSpec):
    # `digits` compares only the digits, for phone and registration numbers.
    compare: Literal["value", "digits"] = "value"

    def spec(self) -> FieldSpec:
        return FieldSpec(**self.model_dump(exclude={"compare"}))


class Case(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    file: str
    doc_type: str = Field(alias="docType")
    fields: list[CaseField] = Field(min_length=1)
    answers: dict[str, Value] | None = None

    @model_validator(mode="after")
    def _every_field_has_an_answer(self) -> Case:
        names = [f.name for f in self.fields]
        if len(set(names)) != len(names):
            raise ValueError("a field name is used twice")
        if self.answers is not None and set(names) != set(self.answers):
            differ = ", ".join(sorted(set(names) ^ set(self.answers)))
            raise ValueError(f"fields and answers differ: {differ} (write null for a value the "
                             "document does not state)")
        return self


class CasesError(ValueError):
    """The answer sheet cannot be used."""


def load_cases(path: str | Path) -> dict[str, Case]:
    data = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    if not isinstance(data, dict) or not data:
        raise CasesError(f"{path}: expected an object of documents by id")
    cases = {}
    for key, item in data.items():
        try:
            cases[key] = Case.model_validate({**item, "id": key})
        except (ValidationError, TypeError) as exc:
            raise CasesError(f"{path}: {key}: {exc}") from exc
    return cases


def same(field: CaseField, a: Any, b: Any) -> bool:
    """Are two values of a field the same? Spaces, full-width forms and (주) = 주식회사 do not
    matter in text; numbers compare as numbers."""
    if a is None or b is None:
        return a is b
    if field.compare == "digits":
        a, b = (re.sub(r"\D", "", str(v)) for v in (a, b))
        return bool(a) and a == b
    if field.kind in ("integer", "number"):
        try:
            return abs(float(a) - float(b)) < 1e-9 * max(1.0, abs(float(b)))
        except (TypeError, ValueError):
            return False
    return _text(a) == _text(b)


def _text(value: Any) -> str:
    text = re.sub(r"\s+", "", unicodedata.normalize("NFKC", str(value)))  # ㈜ becomes (주)
    return text.replace("(주)", "주식회사").strip("「」\"'")
