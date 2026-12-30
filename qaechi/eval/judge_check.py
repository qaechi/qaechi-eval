# SPDX-FileCopyrightText: 2026 Taeyong Kang and qaechi-eval contributors
#
# SPDX-License-Identifier: Apache-2.0

"""How far can the judge be trusted? Its verdicts next to the answer sheet.

Two numbers matter: how many bad values it let through as `confirmed`, and how many right
values it called `differs`. One percentage would hide the first behind the many right values.
"""

from __future__ import annotations

from pydantic import BaseModel, Field

from .cases import Case
from .judge import Judgment, Verdict
from .run import Result, ResultsError
from .score import outcome, select, value_of

VERDICTS: tuple[Verdict, ...] = ("confirmed", "differs", "unclear")


def _zero() -> dict[Verdict, int]:
    return dict.fromkeys(VERDICTS, 0)


class JudgeScore(BaseModel):
    # Verdicts on right values and on bad ones (wrong or made up), by who decided.
    right: dict[str, dict[Verdict, int]] = Field(
        default_factory=lambda: {"code": _zero(), "model": _zero()})
    bad: dict[str, dict[Verdict, int]] = Field(
        default_factory=lambda: {"code": _zero(), "model": _zero()})
    let_through: list[Judgment] = Field(default_factory=list)
    false_alarms: list[Judgment] = Field(default_factory=list)

    def total(self, side: str, verdict: Verdict | None = None) -> int:
        rows = getattr(self, side).values()
        return sum(sum(r.values()) if verdict is None else r[verdict] for r in rows)


def check_judge(cases: dict[str, Case], results: dict[str, Result],
                judgments: list[Judgment]) -> JudgeScore:
    select(cases, results)  # every document is known and has answers
    out = JudgeScore()
    for j in judgments:
        case, result = cases.get(j.id), results.get(j.id)
        field = next((f for f in case.fields if f.name == j.field), None) if case else None
        if result is None or field is None or value_of(result, j.field) != j.value:
            raise ResultsError(f"{j.id}.{j.field}: the judgment is not about these results")
        good = outcome(case, field, result) == "right"
        (out.right if good else out.bad)[j.by][j.verdict] += 1
        if good and j.verdict == "differs":
            out.false_alarms.append(j)
        if not good and j.verdict == "confirmed":
            out.let_through.append(j)
    return out
