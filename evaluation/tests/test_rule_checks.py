from play_eval.rule_checks import check_play_text

PLAY_TEXT = """TITLE

ПЛАТОН (вздыхает): Я не могу больше ждать письма.
АННА: Ты не один в этом доме, Платон.
ПЛАТОН ИЛЬИН (смотрит в окно): Я не могу больше ждать письма.
НИКОЛАЙ: Я беру скрипку.
НИКОЛАЙ: Я иду к двери.
НИКОЛАЙ: Я закрываю дверь за собой.
"""


def test_check_play_text_counts_speeches_and_labels():
    metrics = check_play_text(PLAY_TEXT)

    assert metrics["rule_speeches"] == 6
    assert metrics["rule_speaker_labels"] == 4


def test_check_play_text_detects_unstable_speaker_label():
    metrics = check_play_text(PLAY_TEXT)

    assert metrics["rule_speaker_label_variants"] == 1


def test_check_play_text_counts_repeated_speech_once():
    metrics = check_play_text(PLAY_TEXT)

    assert metrics["rule_repeated_speeches"] == 1
    assert metrics["rule_repeated_speech_rate"] == 0.1667


def test_check_play_text_finds_longest_same_speaker_run():
    metrics = check_play_text(PLAY_TEXT)

    assert metrics["rule_longest_same_speaker_run"] == 3


def test_check_play_text_empty_text_returns_none_rates():
    metrics = check_play_text("")

    assert metrics["rule_speeches"] == 0
    assert metrics["rule_repeated_speech_rate"] is None
    assert metrics["rule_stage_direction_share"] is None
