# qaechi-eval

Scores [qaechi-parser](https://github.com/qaechi/qaechi-parser) on your own documents: which values
are right, what changed after switching the model, and how far a local model can be trusted as a
judge. It runs on your machine and sends documents only to the model you configure.

[한국어](README.ko.md) | [Modules](https://qaechi.github.io/modules/)

```bash
pip install "qaechi-eval[parse]"
```

## What it does not tell you

- The score holds for the documents you measured. Twenty clean quotes say little about scans.
- `confirmed` by the judge does not mean correct. `judge-check` counts how often it was wrong.
- Results are read from files. It does not watch a running service.

## Score a model

Write the answers next to the documents, in one JSON file
([example](examples/quotes/cases.json)):

```json
{"q01": {"file": "q01.txt", "docType": "quote",
         "fields": [{"name": "total", "kind": "integer", "description": "합계 금액(부가세 포함, 원)"}],
         "answers": {"total": 2640000}}}
```

`null` says that the document does not state the value, so that a made-up value is counted.
`"compare": "digits"` on a field compares only the digits, for phone numbers.

```bash
export QAECHI_LLM_PROVIDER=ollama QAECHI_LLM_MODEL=gemma4:e2b
qaechi-eval run examples/quotes/cases.json -o results/e2b.jsonl
qaechi-eval score examples/quotes/cases.json results/e2b.jsonl -v
```

| Outcome | Meaning |
|---|---|
| `right` | The value is the answer |
| `wrong` | The document states another value |
| `made_up` | The document does not state it, and the result has a value |
| `missed` | The document states it, and the result is null |
| `empty_ok` | Not stated, and null in the result |
| `failed` | The document could not be read |

`score` also shows what the quote alone says about right and wrong values. No model is called.

## Compare two runs

```bash
QAECHI_LLM_MODEL=gemma4:e4b qaechi-eval run examples/quotes/cases.json -o results/e4b.jsonl
qaechi-eval compare examples/quotes/cases.json results/e2b.jsonl results/e4b.jsonl --fail-on-worse
```

It lists every field that changed. `--fail-on-worse` exits with 1 when one got worse, for CI. Going
from null to a wrong value counts as worse: an empty field gets looked at, a wrong one gets used.

## Judge values with a local model (experimental)

```bash
export QAECHI_GRADE_PROVIDER=ollama QAECHI_GRADE_MODEL=gemma4:e4b
qaechi-eval judge examples/quotes/cases.json results/e2b.jsonl -o results/judged.jsonl
qaechi-eval judge-check examples/quotes/cases.json results/e2b.jsonl results/judged.jsonl -v
```

Each value becomes `confirmed`, `differs` or `unclear`. The code decides when the quote is not in
the document, or a number or date is not the one in its quote. The model gets the rest, one value
at a time. Use another model than the one that read the values: a model tends to agree with itself.

`differs` means that the evidence does not carry the value. The value itself can still be right, for
example when the quote holds only the label next to the amount.

`judge` also works without `answers`. Run `judge-check` on documents with answers first.

### Measured

`gemma4:e4b` as the judge, on 24 made-up Korean documents that three stored runs had read
(2026-12-29, judged once, on a CPU):

| Values read by | Wrong values let through | Right values called `differs` |
|---|---|---|
| `gemma4:e2b`, older parser | 4 of 17 | 8 of 104 (7.7%) |
| `gemma4:e2b`, parser 2.16.4 | 1 of 3 | 9 of 129 (7.0%) |
| `gemma4:e4b`, older parser (judging itself) | 1 of 7 | 3 of 123 (2.4%) |

Wrong includes made up. Of the 20 false alarms, 14 came from the code: the amount was right and its
quote did not hold it. Values let through include a company name with its registration number, and
the total in place of the VAT. Use the judge to pick values for review, not to accept them. A run
took about half an hour.

## Where it runs

| Setup | How |
|---|---|
| Library | `pip install`, as above, or in a CI job |
| [Lite stack](https://github.com/qaechi/qaechi-stack) | The `eval` profile, with the parser version and models of the stack |
| Scale, Batch | Measure on Lite. They run the same parser and models |

The parser's settings apply: `QAECHI_MASK_FOR_MODEL` keeps ID numbers out of what an external judge
is sent, and `QAECHI_OCR` reads scans. Result files hold values and quotes from your documents, so
treat them like the documents. With `QAECHI_MASK_OUTPUT` the numbers in stored quotes are covered,
and such values are `unclear`.

## License

Apache-2.0. See [LICENSE](LICENSE).
