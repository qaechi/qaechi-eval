# SPDX-FileCopyrightText: 2026 Taeyong Kang and qaechi-eval contributors
#
# SPDX-License-Identifier: Apache-2.0

"""What changed between two runs, field by field.

A total can stay the same while one document gets better and another gets worse, so the
comparison is per field. Both runs must hold the same documents.
"""

from __future__ import annotations

from dataclasses import dataclass

from .cases import Case, Value
from .run import Result, ResultsError
from .score import Outcome, outcome, select, value_of

# A wrong value is worse than an empty one: someone may use it.
_RANK: dict[Outcome, int] = {"right": 2, "empty_ok": 2, "missed": 1, "failed": 1,
                             "wrong": 0, "made_up": 0}


@dataclass(frozen=True)
class Change:
    id: str
    field: str
    before: Outcome
    after: Outcome
    value_before: Value
    value_after: Value

    @property
    def direction(self) -> int:
        """1 better, -1 worse, 0 as bad as before."""
        a, b = _RANK[self.before], _RANK[self.after]
        return (b > a) - (b < a)


def changes(cases: dict[str, Case], before: dict[str, Result],
            after: dict[str, Result]) -> list[Change]:
    if set(before) != set(after):
        only = ", ".join(sorted(set(before) ^ set(after)))
        raise ResultsError(f"the runs hold different documents: {only}")
    out = []
    for case, old in select(cases, before):
        new = after[case.id]
        for field in case.fields:
            a, b = outcome(case, field, old), outcome(case, field, new)
            if a != b:
                out.append(Change(case.id, field.name, a, b, value_of(old, field.name),
                                  value_of(new, field.name)))
    return out
