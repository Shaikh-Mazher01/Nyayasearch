import pytest

from scripts import demo_offline


@pytest.mark.parametrize("step", range(1, 9))
def test_every_demo_step_runs_offline(step, capsys):
    demo_offline.main(["--only", str(step)])
    assert f"STEP {step}" in capsys.readouterr().out


def test_demo_shows_the_headline_fixes(capsys):
    demo_offline.main(["--only", "7"])
    out = capsys.readouterr().out
    assert "correct HINDI" in out and "KEPT" in out and "FLIPPED meaning" in out and "REJECTED" in out
