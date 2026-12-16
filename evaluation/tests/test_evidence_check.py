from play_eval.evidence_check import check_evidence

PLAY_TEXT = "\n".join(
    [
        "ЛИАМ: Я был там, когда он принял решение.",
        "",
        "ТОМАС: Я не знаю, почему он выбрал меня.",
        "ЭЛЕОНОРА: Это письмо - «последнее слово» отца.",
        "ЛИАМ: Поздно уже.",
    ]
)


def test_check_evidence_exact_quote_at_right_line_counts_everywhere():
    issues = [{"evidence": [{"line": 1, "quote": "Я был там, когда он принял решение"}]}]

    metrics = check_evidence(issues, PLAY_TEXT)

    assert metrics["consistency_evidence_quotes"] == 1
    assert metrics["consistency_quotes_near_line_rate"] == 1.0
    assert metrics["consistency_quotes_anywhere_rate"] == 1.0


def test_check_evidence_quote_with_wrong_line_is_only_found_anywhere():
    issues = [{"evidence": [{"line": 40, "quote": "Я не знаю, почему он выбрал меня"}]}]

    metrics = check_evidence(issues, PLAY_TEXT)

    assert metrics["consistency_quotes_near_line_rate"] == 0.0
    assert metrics["consistency_quotes_anywhere_rate"] == 1.0


def test_check_evidence_invented_quote_is_not_found():
    issues = [{"evidence": [{"line": 1, "quote": "Этого в пьесе нет совсем"}]}]

    metrics = check_evidence(issues, PLAY_TEXT)

    assert metrics["consistency_quotes_anywhere_rate"] == 0.0


def test_check_evidence_ellipsis_splits_quote_into_parts():
    issues = [{"evidence": [{"line": 1, "quote": "«Я был там... принял решение»"}]}]

    metrics = check_evidence(issues, PLAY_TEXT)

    assert metrics["consistency_quotes_anywhere_rate"] == 1.0


def test_check_evidence_without_quotes_returns_none_rates():
    metrics = check_evidence([], PLAY_TEXT)

    assert metrics["consistency_evidence_quotes"] == 0
    assert metrics["consistency_quotes_near_line_rate"] is None
