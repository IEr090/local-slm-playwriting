# play-eval

A small, separate tool that checks generated plays. It does not import anything from the main project.

It has three parts:

1. **Rule checks** (plain Python, free): repeated speeches, unstable speaker labels, longest run of one speaker, stage-direction share. Columns start with `rule_`.
2. **Internal consistency** (one LLM question per play): the judge gets the request, the character cards and the play with line numbers (`L123| ...`). It lists contradictions, repeated reveals, repeated text and staging errors, each with exact quotes. The code checks the quotes against `play.txt` (`consistency_quotes_anywhere_rate`), so invented evidence is visible. The prompt is in `prompts/internal_consistency_prompt.txt`.
3. **Pairwise comparison** (two LLM questions per pair): which of two plays for the same request is better, for prompt adherence, plot, character development, dialogue, internal consistency and overall. The pair is judged in both orders. A criterion has a winner only if both orders agree, otherwise it is a tie (this removes position bias).

## Usage

```bash
cd evaluation
uv sync
export OPENAI_API_KEY=...        # never commit or paste the key

# rule checks + consistency for every run, one table
uv run play-eval check ../backend/experiments/output/<experiment> --client openai --model gpt-6-luna --reasoning-effort high

# which play is better (same request, two runs)
uv run play-eval compare <run_a> <run_b> --client openai --model gpt-6-luna --reasoning-effort high
```

- `--client stub` (default) makes no API calls and is meant for dry runs and tests.
- `check` saves the judge answer as `<run>/consistency_<model>_<effort>.json` and reuses it on the next call; `--overwrite` asks again. The table is `play_eval_report.xlsx`.
- `compare` writes `pairwise_result.json` with the winner per criterion and the reasons.
- The key is read only from the environment variable `OPENAI_API_KEY` and is never logged.

## Known limits

The judge finds the most visible consistency problems, not all of them, and the number of issues varies a little between calls. Compare plays with `compare`, and use the consistency numbers as a rough signal, not as an absolute score.

## Tests

```bash
uv run pytest
```
