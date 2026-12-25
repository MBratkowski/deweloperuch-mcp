# Model evals

The tests check that a tool returns the right data. The evals check what a model does with it: does it choose the right tool for a question, pass the right arguments and say honestly what the data does not show.

```
uv run python evals/run_evals.py                              # every case once
uv run python evals/run_evals.py --case no_income_data --runs 5
uv run python evals/run_evals.py --model haiku
```

- **Needs** Claude Code (`claude`), signed in. A run uses that account's tokens. It is not part of `make check` or CI.
- **Sends nothing to deweloperuch.pl.** The model talks to the real MCP server (`offline_server.py`) which answers from the responses saved in `tests/fixtures`. It has no other tools and does not see this repository.
- **Grading is code** (`eval_grading.py`): the tool calls and the facts in the answer, not another model's opinion. A failed case prints the calls and the answer. An expression can be too strict: read the answer before you change a tool description.
- A model's answers vary, so judge a change by several `--runs`, not one.
- **Exit codes:** 0 every run passed, 1 some did not, 2 the evals could not run (no `claude`, not signed in, no answer).

The cases are in `eval_cases.py`. They cover `get_short_term_rentals`: choosing it for counts, districts and the ranking of powiats; not choosing it for offers, RCN transactions, GUS data or long-term rents; no invented income; season is not a trend; a cut list is called cut. A case for another tool is one more `EvalCase`; its places must have saved responses.

The offline tests of the evals themselves (grading, the server, the command) are in `tests/model_evals/`.
