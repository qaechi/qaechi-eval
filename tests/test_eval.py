# SPDX-FileCopyrightText: 2026 Taeyong Kang and qaechi-eval contributors
#
# SPDX-License-Identifier: Apache-2.0

"""The documents and values are made up. No test calls a model."""

import json
import shutil
from datetime import datetime, timezone
from pathlib import Path

import pytest
from qaechi.parser import Extraction, FieldValue, Provenance
from qaechi.parser.schemas import QuoteCheck

from qaechi.eval import cli, judge, load_cases, load_results
from qaechi.eval.cases import CaseField, CasesError, same
from qaechi.eval.run import Result, dump
from qaechi.eval.score import evidence, outcome

EXAMPLE = Path(__file__).parent.parent / "examples" / "quotes"
Q01 = {"vendor": ("(주)푸른목재", "공급자: (주)푸른목재"),
       "customer": ("하늘가구 주식회사", "수신: 하늘가구 주식회사"),
       "total": (2640000, "합계 2,640,000원"),
       "valid_until": ("2027-01-25", "유효기한: 2027년 1월 25일까지")}
Q02 = {"vendor": ("주식회사 별빛전산", "보내는 곳: 주식회사 별빛전산"),
       "customer": ("늘봄학원", "받는 곳: 늘봄학원"),
       "total": (5940000, "합계 금액(부가세 포함) 5,940,000원"),
       "valid_until": (None, None)}


@pytest.fixture(autouse=True)
def settings(monkeypatch):
    for name in ("QAECHI_LLM_PROVIDER", "QAECHI_GRADE_PROVIDER", "QAECHI_GRADE_MODEL",
                 "QAECHI_MASK_FOR_MODEL", "OPENAI_API_KEY"):
        monkeypatch.delenv(name, raising=False)


@pytest.fixture
def folder(tmp_path):
    shutil.copytree(EXAMPLE, tmp_path / "docs")
    return tmp_path


def result(key, values, *, not_in_source=(), masked=(), route="llm", stub=False):
    fields = {name: FieldValue(value=v, provenance=Provenance(
        document_id=key, quote=quote, masked=name in masked) if quote else None)
        for name, (v, quote) in values.items()}
    return Result(id=key, parser="2.16.6", model="ollama:reader", seconds=1, extraction=Extraction(
        id=key, document_id=key, doc_type="quote", route=route, fields=fields, stub=stub,
        quote_check=QuoteCheck(checked=4, not_in_source=[f"fields.{n}" for n in not_in_source]),
        created_at=datetime(2027, 1, 1, tzinfo=timezone.utc)))


def write(path, *rows):
    path.write_text("".join(dump(r) for r in rows), encoding="utf-8")
    return str(path)


def field(kind="text", **more):
    return CaseField(name="x", kind=kind, **more)


@pytest.mark.parametrize("spec, a, b, equal", [
    (field(), "㈜ 푸른목재", "주식회사푸른목재", True),
    (field(), "푸른목재", "주식회사 푸른목재", False),
    (field("integer"), 1000, 1000.0, True),
    (field("integer"), "1,000", 1000, False),
    (field("date"), "2027-01-25", "2027-01-26", False),
    (field(compare="digits"), "02-555-0177", "02) 555 0177", True),
    (field(compare="digits"), "없음", "미정", False),
    (field(), None, None, True),
    (field(), "", None, False),
])
def test_same(spec, a, b, equal):
    assert same(spec, a, b) is equal


@pytest.mark.parametrize("change, message", [
    (lambda c: c["answers"].pop("total"), "fields and answers differ: total"),
    (lambda c: c["fields"].append(c["fields"][0]), "used twice"),
    (lambda c: c.update(anwsers={}), "anwsers"),
])
def test_a_broken_answer_sheet_is_refused(folder, change, message):
    path = folder / "docs" / "cases.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    change(data["q01"])
    path.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(CasesError, match=message):
        load_cases(path)


def test_outcomes_and_evidence():
    cases = load_cases(EXAMPLE / "cases.json")
    q02 = result("q02", {"vendor": ("늘봄학원", "받는 곳: 늘봄학원"), "customer": (None, None),
                         "total": (5940000, "합계 5,940,000원"),
                         "valid_until": ("2027-02-03", "작성일 2027-02-03")},
                 not_in_source=["total"])
    case = cases["q02"]
    assert [outcome(case, f, q02) for f in case.fields] == ["wrong", "missed", "right", "made_up"]
    assert [evidence(f, q02) for f in case.fields] == ["ok", None, "not_in_source", "ok"]
    stub = result("q02", {}, stub=True)
    assert {outcome(case, f, stub) for f in case.fields} == {"failed"}


def test_a_masked_quote_is_not_held_against_the_value():
    case = load_cases(EXAMPLE / "cases.json")["q01"]
    covered = result("q01", {**Q01, "total": (2640000, "합계 *********원")}, masked=["total"])
    assert evidence(case.fields[2], covered) == "unclear"


def test_run_writes_failures_and_resumes(folder, capsys, monkeypatch):
    cases, out = str(folder / "docs" / "cases.json"), folder / "out.jsonl"
    (folder / "docs" / "q02.txt").unlink()
    assert cli.main(["run", cases, "-o", str(out)]) == 1  # no model here, and one file is gone
    rows = load_results(out)
    assert rows["q01"].extraction.stub and "FileNotFoundError" in rows["q02"].error
    assert cli.main(["run", cases, "-o", str(out)]) == 2
    assert "exists" in capsys.readouterr().err
    out.write_text(out.read_text(encoding="utf-8").splitlines()[0] + "\n", encoding="utf-8")
    cli.main(["run", cases, "-o", str(out), "--resume"])
    assert set(load_results(out)) == {"q01", "q02"}
    monkeypatch.setenv("QAECHI_LLM_PROVIDER", "ollama")
    assert cli.main(["run", cases, "-o", str(out), "--resume"]) == 2


def test_score_and_compare(folder, capsys):
    cases = str(folder / "docs" / "cases.json")
    before = write(folder / "a.jsonl", result("q01", {**Q01, "total": (None, None)}),
                   result("q02", Q02))
    after = write(folder / "b.jsonl", result("q01", Q01), result(
        "q02", {**Q02, "customer": ("별빛전산", "보내는 곳: 주식회사 별빛전산")}))
    assert cli.main(["score", cases, before]) == 0
    assert "Right: 6/7 (85.7%)" in capsys.readouterr().out
    assert cli.main(["compare", cases, before, after]) == 0
    assert "Better 1, worse 1, changed but not better 0" in capsys.readouterr().out
    assert cli.main(["compare", cases, before, after, "--fail-on-worse"]) == 1
    one = write(folder / "c.jsonl", result("q01", Q01))
    assert cli.main(["compare", cases, before, one]) == 2


def test_judge_and_judge_check(folder, capsys, monkeypatch):
    cases = str(folder / "docs" / "cases.json")
    monkeypatch.setenv("QAECHI_LLM_PROVIDER", "ollama")
    asked = []

    def ask(schema, system, user):
        asked.append(user)
        if "Item: customer" in user:
            raise RuntimeError("no server")
        return schema(verdict="confirmed")

    monkeypatch.setattr(judge, "ask_model", ask)
    results = write(
        folder / "r.jsonl",
        # A number that is not in its quote, and a quote that is not in the document.
        result("q01", {**Q01, "total": (240000, "합계 2,640,000원"),
                       "vendor": ("(주)푸른목재", "공급자 (주)푸른숲")}),
        # The date of another item: only a model can tell, and this one does not.
        result("q02", {**Q02, "valid_until": ("2027-02-03", "작성일 2027-02-03")}))
    judged = str(folder / "j.jsonl")
    assert cli.main(["judge", cases, results, "-o", judged]) == 1  # the failed calls
    rows = {(j.id, j.field): j for j in cli._judgments(judged)}
    assert rows["q01", "total"].by == rows["q01", "vendor"].by == "code"
    assert rows["q01", "total"].verdict == rows["q01", "vendor"].verdict == "differs"
    assert rows["q01", "customer"].verdict == "unclear" and rows["q01", "customer"].error
    assert len(asked) == 6 and all(a.startswith("<document>") for a in asked)
    assert not (folder / "j.jsonl.part").exists()

    capsys.readouterr()
    assert cli.main(["judge-check", cases, results, judged, "-v"]) == 0
    out = capsys.readouterr().out
    assert "let through as confirmed: 1/2 (50.0%)" in out
    assert "called different: 1/6 (16.7%)" in out
    other = write(folder / "o.jsonl", result("q01", Q01), result("q02", Q02))
    assert cli.main(["judge-check", cases, other, judged]) == 2


def test_judge_leaves_out_what_no_model_wrote(folder):
    case = load_cases(folder / "docs" / "cases.json")["q01"]
    assert list(judge.judge_document(case, result("q01", Q01, route="parser"), folder, "m")) == []


def test_judge_needs_a_model(folder, capsys):
    results = write(folder / "r.jsonl", result("q01", Q01))
    assert cli.main(["judge", str(folder / "docs" / "cases.json"), results, "-o",
                     str(folder / "j.jsonl")]) == 2
    assert "QAECHI_GRADE_MODEL" in capsys.readouterr().err


def test_documents_without_answers_can_be_judged_not_scored(folder, capsys):
    path = folder / "docs" / "cases.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    del data["q01"]["answers"]
    path.write_text(json.dumps(data), encoding="utf-8")
    results = write(folder / "r.jsonl", result("q01", Q01))
    assert cli.main(["score", str(path), results]) == 2
    assert "no answers to compare with: q01" in capsys.readouterr().err
