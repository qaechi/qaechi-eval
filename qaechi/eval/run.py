# SPDX-FileCopyrightText: 2026 Taeyong Kang and qaechi-eval contributors
#
# SPDX-License-Identifier: Apache-2.0

"""Run the parser over the documents, one JSON line per document.

The run uses the parser installed here and its own QAECHI_* settings, so the numbers are those
of the setup you would deploy. A document that fails is written with its error, not left out.
"""

from __future__ import annotations

import json
import time
from collections.abc import Callable, Iterable, Iterator
from pathlib import Path
from typing import TypeVar

import qaechi.parser as qp
from pydantic import BaseModel, ConfigDict
from qaechi.parser import config

from .cases import Case

T = TypeVar("T", bound=BaseModel)


class Result(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    parser: str
    model: str
    seconds: float
    extraction: qp.Extraction | None = None
    error: str | None = None

    @property
    def failed(self) -> bool:
        # A stub result read nothing: no source, or no model configured.
        return self.extraction is None or self.extraction.stub


def model_label(role: str = "extract") -> str:
    if not config.llm_available(role):
        return "none"
    return f"{config.llm_provider(role)}:{config.llm_model(role)}"


def run_cases(cases: Iterable[Case], folder: Path) -> Iterator[Result]:
    for case in cases:
        started = time.monotonic()
        extraction, error = None, None
        try:
            extraction = qp.parse(str(folder / case.file), case.doc_type, document_id=case.id,
                                  fields=[f.spec() for f in case.fields])
        except Exception as exc:  # noqa: BLE001 - written to the result, and counted as failed
            error = f"{type(exc).__name__}: {exc}"
        yield Result(id=case.id, parser=qp.__version__, model=model_label(),
                     seconds=round(time.monotonic() - started, 1), extraction=extraction,
                     error=error)


class ResultsError(ValueError):
    """A results file cannot be used."""


def load_lines(path: str | Path, model: type[T], key: Callable[[T], object]) -> list[T]:
    rows, seen = [], set()
    for number, line in enumerate(Path(path).read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            row = model.model_validate(json.loads(line))
        except ValueError as exc:
            raise ResultsError(f"{path}, line {number}: {exc}") from exc
        if key(row) in seen:
            raise ResultsError(f"{path}, line {number}: {key(row)} is there twice")
        seen.add(key(row))
        rows.append(row)
    return rows


def load_results(path: str | Path) -> dict[str, Result]:
    return {r.id: r for r in load_lines(path, Result, lambda r: r.id)}


def dump(row: BaseModel) -> str:
    return row.model_dump_json(by_alias=True) + "\n"
