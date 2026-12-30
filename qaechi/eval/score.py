# SPDX-FileCopyrightText: 2026 Taeyong Kang and qaechi-eval contributors
#
# SPDX-License-Identifier: Apache-2.0

"""Compare values with the answer sheet. No model is involved.

  right      the value is the answer
  wrong      the document states another value
  made_up    the document does not state the value, and the result has one
  missed     the document states the value, and the result is null
  empty_ok   not stated, and null in the result
  failed     the document could not be read, so none of its fields count as answered
"""

from __future__ import annotations

from collections import Counter
from typing import Literal

from pydantic import BaseModel, Field
from qaechi.parser.evidence import value_in_quote

from .cases import Case, CaseField
from .cases import same as same_value
from .run import Result, ResultsError

Outcome = Literal["right", "wrong", "made_up", "missed", "empty_ok", "failed"]
OUTCOMES: tuple[Outcome, ...] = ("right", "wrong", "made_up", "missed", "empty_ok", "failed")

# What the code can say about a value from its evidence alone, without the answer.
Evidence = Literal["ok", "no_quote", "not_in_source", "differs", "unclear"]


def value_of(result: Result, name: str):
    value = result.extraction.fields.get(name) if result.extraction else None
    return value.value if value else None


def outcome(case: Case, field: CaseField, result: Result) -> Outcome:
    if result.failed:
        return "failed"
    want, got = case.answers[field.name], value_of(result, field.name)
    if got is None:
        return "empty_ok" if want is None else "missed"
    if want is None:
        return "made_up"
    return "right" if same_value(field, got, want) else "wrong"


def evidence(field: CaseField, result: Result) -> Evidence | None:
    """None without a value. `unclear`: the quote is real and the code cannot compare the two."""
    found = result.extraction.fields.get(field.name) if result.extraction else None
    if found is None or found.value is None:
        return None
    if found.provenance is None or not found.provenance.quote.strip():
        return "no_quote"
    if f"fields.{field.name}" in result.extraction.quote_check.not_in_source:
        return "not_in_source"
    if found.provenance.masked:
        return "unclear"  # the stored quote has its numbers covered, the value may not
    inside = value_in_quote(found.value, found.provenance.quote, field.kind)
    return "unclear" if inside is None else "ok" if inside else "differs"


class Score(BaseModel):
    documents: int = 0
    outcomes: dict[Outcome, int] = Field(default_factory=lambda: dict.fromkeys(OUTCOMES, 0))
    by_field: dict[str, dict[Outcome, int]] = Field(default_factory=dict)
    # Values by evidence, apart for right values and for wrong or made-up ones.
    evidence_right: dict[str, int] = Field(default_factory=dict)
    evidence_wrong: dict[str, int] = Field(default_factory=dict)
    # Fields whose value the documents state, those of failed documents included.
    stated: int = 0
    seconds: float = 0.0


def select(cases: dict[str, Case], results: dict[str, Result]) -> list[tuple[Case, Result]]:
    unknown = sorted(set(results) - set(cases))
    if unknown:
        raise ResultsError(f"not in the answer sheet: {', '.join(unknown)}")
    open_ = sorted(key for key in results if cases[key].answers is None)
    if open_:
        raise ResultsError(f"no answers to compare with: {', '.join(open_)}")
    return [(cases[key], result) for key, result in results.items()]


def score(cases: dict[str, Case], results: dict[str, Result]) -> Score:
    out = Score()
    right, wrong = Counter(), Counter()
    for case, result in select(cases, results):
        out.documents += 1
        out.seconds += result.seconds
        for field in case.fields:
            got = outcome(case, field, result)
            out.outcomes[got] += 1
            row = out.by_field.setdefault(f"{case.doc_type}.{field.name}",
                                          dict.fromkeys(OUTCOMES, 0))
            row[got] += 1
            out.stated += case.answers[field.name] is not None
            if got in ("right", "wrong", "made_up"):
                (right if got == "right" else wrong)[evidence(field, result)] += 1
    out.evidence_right, out.evidence_wrong = dict(right), dict(wrong)
    return out
