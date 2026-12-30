# Contributing

Small, focused PRs get reviewed fastest. For a new check, open an issue first and say which
mistake it finds that the existing ones miss.

```bash
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install ".[dev]"
ruff check .
pytest
```

Install again after changing the code (`pip install --no-deps --force-reinstall .`): `qaechi` is a
namespace shared by several packages, so the tests run against the installed one.

- **Made-up documents only.** No real contracts, names or numbers in examples, tests or issues.
- What code can decide stays in code. A model is asked only for the rest.
- Tests do not call a model. A change to the judge's prompt needs `judge-check` numbers from
  before and after, on documents that were not used to write it.
- PR titles follow [Conventional Commits](https://www.conventionalcommits.org/).
- Sign every commit (`git commit -s`). The sign-off certifies the
  [Developer Certificate of Origin](https://developercertificate.org/), and CI checks it.

Contributions are accepted under the [Apache-2.0](LICENSE) license.
