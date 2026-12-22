"""A kill -9 at any moment of a run loses nothing, leaves nothing behind and never stops the next run."""
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

from portable import HANG
from test_every_attempt import ENVIRONMENT


@pytest.mark.parametrize("again", ["0", "1"])
def test_a_kill_before_any_change_on_the_drive(tmp_path, again):
    """Before each of about 200 calls that change something, and with `again` a second time in the run after it."""
    script, workers = Path(__file__).with_name("kill_points.py"), min(4, os.cpu_count() or 1)
    done = subprocess.run([sys.executable, "-W", "ignore", str(script), str(tmp_path/"kills"), str(workers), again],
                          env=ENVIRONMENT, capture_output=True, text=True, timeout=HANG * 4)
    assert done.returncode == 0, done.stderr
    report = json.loads(done.stdout)
    assert report["places"] > 150 and set(report["workers"]) == {0}
    assert report["bad"] == {}
