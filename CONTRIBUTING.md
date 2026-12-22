# Contributing

Thanks for helping. This library has one maintainer, so small, focused pull requests move fastest.

## Set up

```bash
git clone https://github.com/Neurotech-HQ/ghala-python-sdk.git
cd ghala-python-sdk
python -m venv .venv && . .venv/bin/activate
pip install -e ".[dev]"
ruff check . && ruff format --check . && mypy && pytest
```

Needs Python 3.10 or newer. The tests run offline against a fake transport. To also send through the sandbox, set `GHALA_TEST_KEY` to a `ghala_test_` key. Never put a real key in code, a test, an issue or a log.

## Before you open a pull request

- Add or change a test for what you changed. A bug fix gets a test that fails without the fix.
- Run `ruff check .`, `ruff format .`, `mypy` and `pytest`.
- Write resource methods in `src/ghala/resources.py` only. Then run `python3 scripts/gen_async.py` to refresh `aresources.py`. CI fails when it is out of date.
- Update the README if how the library is used changes, and add a line to `CHANGELOG.md`.
- If the API changed, run `python3 scripts/sync-spec.py path/to/openapi.yaml`, follow what it reports, and refresh the snapshot with `--write`. A new field is either typed on its model or listed under `raw_only` in `spec/operations.json`.
- A change that breaks existing code needs a note in `MIGRATION.md`.
- Keep docs and messages short and plain.

## Releasing

The maintainer bumps `VERSION` in `src/ghala/_version.py` and `CHANGELOG.md`, then pushes a tag such as `v0.1.1`. The release workflow checks the tag matches the version, runs the checks, publishes to PyPI and creates the GitHub release. The PyPI token lives only in the repository secret `PYPI_TOKEN`.
