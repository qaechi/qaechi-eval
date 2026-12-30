# SPDX-FileCopyrightText: 2026 Taeyong Kang and qaechi-eval contributors
#
# SPDX-License-Identifier: Apache-2.0

"""Command line.

  qaechi-eval run CASES -o RESULTS             parse the documents of an answer sheet
  qaechi-eval score CASES RESULTS              compare the values with the answers
  qaechi-eval compare CASES BEFORE AFTER       what changed between two runs
  qaechi-eval judge CASES RESULTS -o JUDGED    check each value against its document
  qaechi-eval judge-check CASES RESULTS JUDGED measure the judge against the answers

Documents are looked up next to CASES. The parser and the judge take their QAECHI_* settings
from the environment; the judge is the grade model (QAECHI_GRADE_PROVIDER, QAECHI_GRADE_MODEL).
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import __version__
from .cases import CasesError, load_cases
from .compare import changes
from .judge import Judgment, judge_document
from .judge_check import VERDICTS, check_judge
from .run import ResultsError, dump, load_lines, load_results, model_label, run_cases
from .score import OUTCOMES, evidence, outcome, score, select, value_of


class Stop(Exception):
    """A message for the user; exit code 2."""


def table(head: list[str], rows: list[list[object]]) -> str:
    lines = [head, ["---"] * len(head), *rows]
    return "\n".join("| " + " | ".join(str(c) for c in row) + " |" for row in lines)


def percent(part: int, whole: int) -> str:
    return f"{part}/{whole} ({part / whole:.1%})" if whole else "0/0"


def _judgments(path: str) -> list[Judgment]:
    return load_lines(path, Judgment, lambda j: (j.id, j.field))


def _new_file(path: str) -> Path:
    out = Path(path)
    if out.exists() and out.stat().st_size:
        raise Stop(f"{path} exists. Choose another name.")
    out.parent.mkdir(parents=True, exist_ok=True)
    return out


def _run(args: argparse.Namespace) -> int:
    cases, out = load_cases(args.cases), Path(args.output)
    model = model_label()
    done = {}
    if args.resume and out.exists():
        done = load_results(out)
        import qaechi.parser as qp

        if any((r.parser, r.model) != (qp.__version__, model) for r in done.values()):
            raise Stop(f"{out} was written with another parser version or model.")
    else:
        out = _new_file(args.output)
    todo = [c for c in cases.values() if c.id not in done]
    bad = 0
    with out.open("a", encoding="utf-8", newline="\n") as file:
        for n, row in enumerate(run_cases(todo, Path(args.cases).parent), 1):
            file.write(dump(row))
            file.flush()
            bad += row.failed
            state = row.error or ("nothing was read" if row.failed else "done")
            print(f"{n}/{len(todo)} {row.id} {row.seconds}s {state}", file=sys.stderr)
    if bad:
        print(f"{bad} document(s) failed.", file=sys.stderr)
    return 1 if bad else 0


def _score(args: argparse.Namespace) -> int:
    cases, results = load_cases(args.cases), load_results(args.results)
    s = score(cases, results)
    if args.json:
        print(s.model_dump_json(indent=2))
        return 0
    missing = len(cases) - len(results)
    print(f"{s.documents} documents, {s.seconds:.0f} s"
          + (f", {missing} not in the results" if missing else ""))
    o = s.outcomes
    print(f"Right: {percent(o['right'], s.stated)} of the values the documents state")
    print(f"Wrong {o['wrong']}, made up {o['made_up']}, missed {o['missed']}, "
          f"failed {o['failed']}\n")
    print(table(["Field", *OUTCOMES], [[name, *(row[k] for k in OUTCOMES)]
                                       for name, row in sorted(s.by_field.items())]))
    print("\n" + table(["Evidence", "right", "wrong or made up"],
                       [[k, s.evidence_right.get(k, 0), s.evidence_wrong.get(k, 0)]
                        for k in ("ok", "unclear", "differs", "not_in_source", "no_quote")]))
    if args.verbose:
        rows = [[c.id, f.name, got, c.answers[f.name], value_of(r, f.name), evidence(f, r)]
                for c, r in select(cases, results) for f in c.fields
                if (got := outcome(c, f, r)) not in ("right", "empty_ok")]
        print("\n" + table(["Document", "Field", "Outcome", "Answer", "Value", "Evidence"], rows))
    return 0


def _compare(args: argparse.Namespace) -> int:
    cases = load_cases(args.cases)
    found = changes(cases, load_results(args.before), load_results(args.after))
    worse = [c for c in found if c.direction < 0]
    if args.json:
        print(json.dumps([{**c.__dict__, "direction": c.direction} for c in found],
                         ensure_ascii=False, indent=2))
    else:
        print(f"Better {sum(c.direction > 0 for c in found)}, worse {len(worse)}, "
              f"changed but not better {sum(c.direction == 0 for c in found)}")
        if found:
            print("\n" + table(
                ["Document", "Field", "Before", "After", "Value before", "Value after"],
                [[c.id, c.field, c.before, c.after, c.value_before, c.value_after]
                 for c in sorted(found, key=lambda c: c.direction)]))
    return 1 if worse and args.fail_on_worse else 0


def _judge(args: argparse.Namespace) -> int:
    cases, results = load_cases(args.cases), load_results(args.results)
    unknown = sorted(set(results) - set(cases))
    if unknown:
        raise Stop(f"not in the answer sheet: {', '.join(unknown)}")
    model = model_label("grade")
    if model == "none":
        raise Stop("no model for the judge. Set QAECHI_GRADE_PROVIDER and QAECHI_GRADE_MODEL. "
                   'Ollama also needs: pip install "qaechi-eval[parse]"')
    if any(r.model == model for r in results.values()):
        print(f"{model} also read the values. A model tends to agree with itself; prefer "
              "another one (QAECHI_GRADE_MODEL).", file=sys.stderr)
    out = _new_file(args.output)
    errors = 0
    # The file gets its name when it is complete: a cut one would look finished.
    part = out.with_name(out.name + ".part")
    with part.open("w", encoding="utf-8", newline="\n") as file:
        for n, (key, result) in enumerate(results.items(), 1):
            rows = list(judge_document(cases[key], result, Path(args.cases).parent, model))
            file.writelines(dump(r) for r in rows)
            file.flush()
            failed = [r for r in rows if r.error]
            errors += len(failed)
            print(f"{n}/{len(results)} {key}: {len(rows)} values"
                  + (f", {len(failed)} failed: {failed[0].error}" if failed else ""),
                  file=sys.stderr)
    part.replace(out)
    if errors:
        print(f"{errors} value(s) could not be judged and are `unclear`.", file=sys.stderr)
    return 1 if errors else 0


def _judge_check(args: argparse.Namespace) -> int:
    s = check_judge(load_cases(args.cases), load_results(args.results),
                    _judgments(args.judgments))
    if args.json:
        print(s.model_dump_json(indent=2))
        return 0
    bad, right = s.total("bad"), s.total("right")
    print(f"Bad values let through as confirmed: {percent(s.total('bad', 'confirmed'), bad)}")
    print(f"Right values called different: {percent(s.total('right', 'differs'), right)}")
    print(f"Left open: {percent(s.total('bad', 'unclear') + s.total('right', 'unclear'), bad + right)}\n")
    print(table(["Decided by", "Values", *VERDICTS],
                [[by, side, *(rows[by][v] for v in VERDICTS)]
                 for side, rows in (("bad", s.bad), ("right", s.right))
                 for by in ("code", "model")]))
    if args.verbose:
        print("\n" + table(["Document", "Field", "Value", "Mistake"],
                           [[j.id, j.field, j.value, "let through"] for j in s.let_through]
                           + [[j.id, j.field, j.value, "false alarm"] for j in s.false_alarms]))
    return 0


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="qaechi-eval", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--version", action="version", version=__version__)
    sub = p.add_subparsers(dest="command", required=True)

    def add(name, fn, *positional, output=False, json_=False, verbose=False):
        c = sub.add_parser(name)
        c.set_defaults(fn=fn)
        for arg in positional:
            c.add_argument(arg)
        if output:
            c.add_argument("-o", "--output", required=True)
        if json_:
            c.add_argument("--json", action="store_true", help="print JSON")
        if verbose:
            c.add_argument("-v", "--verbose", action="store_true", help="list every mistake")
        return c

    add("run", _run, "cases", output=True).add_argument(
        "--resume", action="store_true", help="continue a stopped run")
    add("score", _score, "cases", "results", json_=True, verbose=True)
    add("compare", _compare, "cases", "before", "after", json_=True).add_argument(
        "--fail-on-worse", action="store_true", help="exit with 1 when a field got worse")
    add("judge", _judge, "cases", "results", output=True)
    add("judge-check", _judge_check, "cases", "results", "judgments", json_=True, verbose=True)
    return p


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")  # a Windows console may use another code page
    args = parser().parse_args(argv)
    try:
        return args.fn(args)
    except (Stop, CasesError, ResultsError, OSError, json.JSONDecodeError) as exc:
        print(f"qaechi-eval: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
