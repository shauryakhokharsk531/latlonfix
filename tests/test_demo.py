from __future__ import annotations

import runpy
from pathlib import Path

from conftest import normalise

DEMO = Path(__file__).resolve().parent.parent / "scripts" / "demo.py"


def test_demo_script_prints_the_seed_17_summary(capsys):
    namespace = runpy.run_path(str(DEMO), run_name="demo")
    assert namespace["run"]() == 0
    out = normalise(capsys.readouterr().out)
    assert "wrong repairs 0 of 576 proposed" in out
    assert "Example repairs" in out
