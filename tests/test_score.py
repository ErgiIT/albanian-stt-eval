from pathlib import Path

import pytest

from stt_eval import score

EXAMPLE = Path(__file__).parent.parent / "examples" / "lines.tsv"


def rows():
    return score.read_lines(EXAMPLE)


def test_unclear_lines_are_left_out():
    assert score.score(rows(), "live").lines == 7


def test_wer_on_the_examples():
    # live: 1 (nuk) + 1 (tre) + 1 (shpi) + 1 (s'kam) = 4 errors over 25 said words
    assert score.score(rows(), "live").wer == pytest.approx(4 / 25)
    # rehear: 1 (kushtojnë) + 1 (extra po) = 2
    assert score.score(rows(), "rehear").wer == pytest.approx(2 / 25)


def test_flips_and_numbers():
    live = score.score(rows(), "live")
    assert live.flips == 1  # line 7 lost its "s'"; line 2 lost "nuk" but its "jo" still says no
    assert live.numbers == 1


def test_better_worse_and_sign_test():
    b, w = score.better_worse(rows(), "live", "rehear")
    assert (b, w) == (4, 2)
    assert score.sign_test(4, 2) == pytest.approx(0.6875)
    assert score.sign_test(18, 5) == pytest.approx(0.0106, abs=1e-4)
    assert score.sign_test(0, 0) == 1.0


def test_split_is_by_call_and_stable():
    assert score.split_of("call-x") == score.split_of("call-x")
    assert {score.split_of(f"call-{i}") for i in range(20)} == {"dev", "test"}


def test_report_names_both_systems():
    out = score.report(rows(), "live", "rehear")
    assert "rehear vs live: 4 lines better, 2 worse" in out
