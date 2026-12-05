# Contributing

Use Python 3.12 or later and [uv](https://docs.astral.sh/uv/). Install the locked dependencies and run the development checks.

```bash
uv sync --frozen --all-extras --dev
uv run ruff check .
uv run ruff format --check .
uv run mypy
uv run pytest
```

Keep tool IDs stable and use the existing MCP annotations for read-only and
write tools. Document changes to tool arguments or return values in the
[tool catalog](docs/tools/catalog.md). Use mock or synthetic Taiga data in tests.

See the [deployment guide](docs/deployment/README.md) for the development Compose
stack. Include a short summary of the change and verification steps in your pull
request.
