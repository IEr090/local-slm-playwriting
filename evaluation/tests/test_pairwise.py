import json
from pathlib import Path

from play_eval.pairwise import PAIRWISE_CRITERIA, judge_pair, summarize
from play_eval.play_run import PlayRun


class FixedClient:
    """Returns the given winner for every criterion, per call order."""

    def __init__(self, winners_per_call: list[str]):
        self.winners_per_call = winners_per_call
        self.call_count = 0

    def complete(self, prompt: str) -> str:
        winner = self.winners_per_call[self.call_count]
        self.call_count += 1
        return json.dumps({"results": {name: {"winner": winner, "reason": "r"} for name in PAIRWISE_CRITERIA}})


def build_play_run(name: str) -> PlayRun:
    return PlayRun(Path(name), "exp", name, "m", "prompt", f"text of {name}", {"characters": []})


def test_judge_pair_first_play_wins_when_both_orders_agree():
    client = FixedClient(["A", "B"])

    result = judge_pair(client, build_play_run("one"), build_play_run("two"))

    assert set(result.winners.values()) == {"first"}
    assert summarize(result.winners)["first"] == len(PAIRWISE_CRITERIA)


def test_judge_pair_position_bias_becomes_tie():
    client = FixedClient(["A", "A"])

    result = judge_pair(client, build_play_run("one"), build_play_run("two"))

    assert set(result.winners.values()) == {"tie"}


def test_judge_pair_retries_once_on_invalid_answer():
    class BrokenOnceClient(FixedClient):
        def complete(self, prompt):
            if self.call_count == 0:
                self.call_count += 1
                return "no json"
            self.call_count += 1
            return json.dumps({"results": {name: {"winner": "B"} for name in PAIRWISE_CRITERIA}})

    client = BrokenOnceClient([])

    result = judge_pair(client, build_play_run("one"), build_play_run("two"))

    assert client.call_count == 3
    assert set(result.winners.values()) == {"tie"}
