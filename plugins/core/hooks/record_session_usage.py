"""SessionStart, in the background: count the earlier sessions of this folder in the usage ledger.

The work is `lemmi_ai_kit.usage_recorder`; this script only starts it beside itself, because a hook
script imports nothing but the standard library. It prints nothing and always exits 0, whatever
that module says or does.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

if __name__ == "__main__":
    source = Path(__file__).resolve().parents[1] / "src"
    subprocess.run(
        # -P: without it the project's folder stands first on the import path, and a file of the
        # project, such as a `json.py`, would run.
        [sys.executable, "-B", "-P", "-m", "lemmi_ai_kit.usage_recorder"],
        env={**os.environ, "PYTHONPATH": str(source)},
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        check=False,
    )
