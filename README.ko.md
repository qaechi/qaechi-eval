# qaechi-eval

[qaechi-parser](https://github.com/qaechi/qaechi-parser)를 내 문서로 채점합니다. 어떤 값이 맞았는지, 모델을
바꾼 뒤 무엇이 달라졌는지, 로컬 모델의 판정을 어디까지 믿을 수 있는지 확인합니다. 내 컴퓨터에서 실행되며,
문서는 설정한 모델에만 전달됩니다.

[English](README.md) | [모듈 구성](https://qaechi.github.io/ko/modules/)

```bash
pip install "qaechi-eval[parse]"
```

## 알 수 없는 것

- 점수는 측정한 문서에만 해당합니다. 깨끗한 견적서 20건의 점수로 스캔 문서를 짐작할 수 없습니다.
- 판정 모델의 `confirmed`는 정답이라는 뜻이 아닙니다. 얼마나 틀리는지는 `judge-check`로 셉니다.
- 결과 파일을 읽어 채점합니다. 운영 중인 서비스를 감시하지 않습니다.

## 모델 채점

문서 옆에 정답을 JSON 파일 하나로 적습니다([예시](examples/quotes/cases.json)).

```json
{"q01": {"file": "q01.txt", "docType": "quote",
         "fields": [{"name": "total", "kind": "integer", "description": "합계 금액(부가세 포함, 원)"}],
         "answers": {"total": 2640000}}}
```

문서에 없는 값은 `null`로 적습니다. 그래야 지어낸 값을 셀 수 있습니다. 전화번호처럼 숫자만 비교할 필드에는
`"compare": "digits"`를 더합니다.

```bash
export QAECHI_LLM_PROVIDER=ollama QAECHI_LLM_MODEL=gemma4:e2b
qaechi-eval run examples/quotes/cases.json -o results/e2b.jsonl
qaechi-eval score examples/quotes/cases.json results/e2b.jsonl -v
```

| 결과 | 뜻 |
|---|---|
| `right` | 정답과 같음 |
| `wrong` | 문서에 적힌 값과 다름 |
| `made_up` | 문서에 없는데 값을 냄 |
| `missed` | 문서에 있는데 `null` |
| `empty_ok` | 문서에 없고 결과도 `null` |
| `failed` | 문서를 읽지 못함 |

`score`는 인용문만 보고 알 수 있는 것도 맞은 값과 틀린 값으로 나눠 보여 줍니다. 모델은 호출하지 않습니다.

## 두 결과 비교

```bash
QAECHI_LLM_MODEL=gemma4:e4b qaechi-eval run examples/quotes/cases.json -o results/e4b.jsonl
qaechi-eval compare examples/quotes/cases.json results/e2b.jsonl results/e4b.jsonl --fail-on-worse
```

달라진 필드를 모두 보여 줍니다. `--fail-on-worse`는 나빠진 필드가 있으면 1로 끝나므로 CI에서 쓸 수 있습니다.
`null`이 틀린 값으로 바뀌면 나빠진 것으로 셉니다. 빈 값은 사람이 다시 보지만 틀린 값은 그대로 쓰이기 때문입니다.

## 로컬 모델로 값 판정(실험 기능)

```bash
export QAECHI_GRADE_PROVIDER=ollama QAECHI_GRADE_MODEL=gemma4:e4b
qaechi-eval judge examples/quotes/cases.json results/e2b.jsonl -o results/judged.jsonl
qaechi-eval judge-check examples/quotes/cases.json results/e2b.jsonl results/judged.jsonl -v
```

값마다 `confirmed`(확인됨), `differs`(근거와 다름), `unclear`(판단 못 함) 중 하나가 나옵니다. 인용문이 문서에
없거나 숫자, 날짜가 인용문과 다르면 코드가 판정합니다. 나머지는 모델이 값을 하나씩 봅니다. 값을 읽은 모델과
다른 모델을 쓰세요. 같은 모델은 자기 답에 동의하기 쉽습니다.

`differs`는 근거로 그 값을 확인할 수 없다는 뜻입니다. 인용문에 금액 없이 항목 이름만 있는 경우처럼 값 자체는
맞을 수 있습니다.

`judge`는 `answers`가 없어도 동작합니다. 먼저 정답이 있는 문서로 `judge-check`를 해 보세요.

### 측정값

지어낸 한국어 문서 24건을 읽은 저장된 결과 세 벌을 `gemma4:e4b`가 판정했습니다(2026-12-29, CPU에서 한 번씩 실행).

| 값을 읽은 모델 | 통과시킨 틀린 값 | `differs`로 잘못 지적한 맞는 값 |
|---|---|---|
| `gemma4:e2b`, 이전 버전 파서 | 17개 중 4개 | 104개 중 8개(7.7%) |
| `gemma4:e2b`, 파서 2.16.4 | 3개 중 1개 | 129개 중 9개(7.0%) |
| `gemma4:e4b`, 이전 버전 파서(자기 답을 판정) | 7개 중 1개 | 123개 중 3개(2.4%) |

틀린 값에는 지어낸 값도 포함됩니다. 잘못 지적한 20개 중 14개는 코드의 판정으로, 금액은 맞지만 인용문에 그 금액이 없던
경우입니다. 통과시킨 값에는 사업자등록번호가 붙은 회사 이름과 부가세 자리에 들어간 합계 금액이 있습니다. 값을 그대로
받아들이는 기준이 아니라 다시 볼 값을 고르는 용도로 쓰세요. 한 벌을 판정하는 데 30분 정도 걸렸습니다.

## 실행 위치

| 구성 | 방법 |
|---|---|
| 라이브러리 | 위와 같이 `pip install`. CI 작업에서도 같음 |
| [Lite 스택](https://github.com/qaechi/qaechi-stack) | `eval` 프로필. 스택의 파서 버전과 모델을 그대로 씀 |
| Scale, Batch | Lite에서 측정. 파서와 모델이 같음 |

파서 설정이 그대로 적용됩니다. `QAECHI_MASK_FOR_MODEL`은 외부 판정 모델에 식별번호가 가지 않게 하고,
`QAECHI_OCR`은 스캔 문서를 읽습니다. 결과 파일에는 문서의 값과 인용문이 들어 있으니 원본 문서처럼 관리하세요.
`QAECHI_MASK_OUTPUT`을 켜면 저장된 인용문의 번호가 가려지므로 그 값은 `unclear`가 됩니다.

## 라이선스

Apache-2.0. [LICENSE](LICENSE)를 참고하세요.
