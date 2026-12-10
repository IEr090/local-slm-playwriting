# play-eval

Standalone module that judges generated plays. It does not import the backend
and only reads run folders from `backend/experiments/output/`.

Idea: a language model **labels** the play (this line is out of character, this
fact is violated, ...), and plain Python **counts** the labels into metrics.

## Criteria

The six judge prompts in `prompts/` come from the open-source
[DramaBench](https://github.com/IIIIQIIII/DramaBench) project (MIT, see
`prompts/LICENSE-DramaBench`) and are used unchanged. Cite the paper:
DramaBench, arXiv:2512.19012.

| Criterion | File stem | Metrics |
|---|---|---|
| Character consistency | `character_consistency` | `character_ooc_rate` |
| Logic consistency | `logic_consistency` | `logic_break_rate` |
| Conflict handling | `conflict_handling` | `conflict_score`, `conflict_dropped` |
| Emotional depth | `emotional_depth` | `emotion_arc_shift`, `emotion_valence_shift`, `emotion_complex_moments` |
| Dialogue quality | `dialogue_quality` | `dialogue_subtext_density`, `dialogue_exposition_rate`, `dialogue_filler_rate` |
| Narrative efficiency | `narrative_efficiency` | `narrative_effective_rate`, `narrative_redundant_rate` |

The judge sees the original user request and the planned character cards as
`{CONTEXT}` and the whole play as `{CONTINUATION}`. The templates were written
for continuing a script, so "continuation" here means the whole play.

Checks without a model (`rule_*` columns): repeated speeches, unstable speaker
labels (ПЛАТОН / ПЛАТОН ИЛЬИН), longest series of speeches by one speaker
(narration written as a monologue), share of stage directions.

## Usage

```bash
cd evaluation
uv sync
uv run play-eval prompts ../backend/experiments/output/<experiment>      # filled prompts for manual use
uv run play-eval judge   ../backend/experiments/output/<experiment>      # stub judge, no API call
export OPENAI_API_KEY=...                                                 # never commit or paste the key
uv run play-eval judge   ../backend/experiments/output/<experiment> --client openai   # gpt-6-luna
uv run play-eval score   ../backend/experiments/output/<experiment>      # reads judge_gpt-6-luna
uv run pytest
```

- `prompts` writes `judge_prompts/<criterion>.txt` into every run folder. Paste
  one into a chat, save the JSON answer as `judge_<name>/<criterion>.json`, then
  run `score --judge-folder judge_<name>`.
- `judge --client stub` writes empty, valid answers into `judge_stub/`. They
  are marked `"stub": true`. Use them only to check the pipeline.
- `judge --client openai` sends the six prompts to the OpenAI Chat Completions
  API (default model `gpt-6-luna`, `--model` and `--reasoning-effort` change it)
  and writes `judge_<model>/` (`judge_<model>_<effort>/` if the effort is not the default `low`). Existing answers are skipped, `--overwrite`
  asks again. The key is read from `OPENAI_API_KEY`. Token usage is logged per call.
- A path can be a run folder (contains `play.txt`) or an experiment folder
  (its `run_*` folders are used).
- `score` writes `play_eval_report.xlsx` (one row per run). The default
  `--judge-folder` is `judge_gpt-6-luna`.

## Adding a real judge

Another provider needs one class with the `JudgeClient` method from
`judge_client.py` (`complete(criterion, prompt) -> str`), like
`openai_client.py`, plus one branch in `_create_judge_client` in `cli.py`.
