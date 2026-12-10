import pytest

from play_eval.answer_parser import parse_judge_answer
from play_eval.criterion import Criterion


def test_parse_judge_answer_fenced_json_returns_dict():
    answer_text = 'Here is the result:\n```json\n{"facts": []}\n```'

    data = parse_judge_answer(Criterion.LOGIC, answer_text)

    assert data == {"facts": []}


def test_parse_judge_answer_plain_json_returns_dict():
    answer_text = '{"beats": [{"classification": "DRIVER"}]}'

    data = parse_judge_answer(Criterion.NARRATIVE, answer_text)

    assert data["beats"][0]["classification"] == "DRIVER"


def test_parse_judge_answer_text_without_json_raises_value_error():
    with pytest.raises(ValueError):
        parse_judge_answer(Criterion.LOGIC, "I cannot answer")


def test_parse_judge_answer_missing_required_key_raises_value_error():
    with pytest.raises(ValueError):
        parse_judge_answer(Criterion.LOGIC, '{"other": 1}')


def test_parse_judge_answer_broken_json_raises_value_error():
    with pytest.raises(ValueError):
        parse_judge_answer(Criterion.LOGIC, '{"facts": [}')
