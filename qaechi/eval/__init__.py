# SPDX-FileCopyrightText: 2026 Taeyong Kang and qaechi-eval contributors
#
# SPDX-License-Identifier: Apache-2.0

"""qaechi-eval: score qaechi-parser results against an answer sheet, compare two runs, and
measure a model judge before trusting it. See `qaechi-eval --help`."""

from .cases import Case, load_cases
from .compare import Change, changes
from .judge import Judgment, judge_document
from .judge_check import JudgeScore, check_judge
from .run import Result, load_results, run_cases
from .score import Score, outcome, score

__version__ = "0.1.0"  # x-release-please-version

__all__ = ["Case", "Change", "JudgeScore", "Judgment", "Result", "Score", "changes",
           "check_judge", "judge_document", "load_cases", "load_results", "outcome",
           "run_cases", "score"]
