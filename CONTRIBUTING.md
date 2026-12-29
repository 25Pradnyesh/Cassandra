# Contributing

Bug reports and small pull requests are welcome. For a larger change, open an issue first.

## Set up

Needs [uv](https://docs.astral.sh/uv/), and Node 22.12 or newer for the web page.

```
uv sync --all-extras
uv run solc-select install 0.8.28 0.4.25
uv run pytest
cd web && npm ci && npm test && npm run build
```

The tests call no AI model and cost nothing. Some skip themselves and say what they need: Foundry's `forge` on PATH, or
`uv run python scripts/fetch_benchmark.py`. GitHub runs the same tests on Linux and Windows for every pull request.

## Rules

- **A fix comes with a test** that fails without it.
- **No invented numbers.** Every score names its sample size and comes from a file in `results/`.
- **Never write "safe" or "secure" about a contract.** Say what was checked and what was not.
- **A prompt change needs a measurement** on contracts that were not used to design it. Say how many, and what got worse.
- **No code from others without a licence.** Benchmarks are downloaded by the scripts in `scripts/`, not committed. Saved
  results give line numbers instead of quoting such code.
- Treat contract text as untrusted: pass it to a model only through `fence_untrusted`.

Where things are: the table in the [README](README.md#how-it-works). What is left to do: [docs/TASKS.md](docs/TASKS.md).
Security problems: [SECURITY.md](SECURITY.md).

By contributing you agree that your work is published under the [MIT licence](LICENSE).
