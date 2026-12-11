"""A wheel of this project would hold none of the kit's skills, so its build refuses and says why."""

import os
import shutil
import subprocess
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parents[1]


def test_wheel_build_refuses_with_the_hooks_own_error(tmp_path: Path) -> None:
    """The real `uv build --wheel`, from uv's cache and with no network, stops in `hatch_build.py`.

    The class name is checked first: a build that failed for another reason (a uv cache that holds
    no hatchling, say) fails here with its own output quoted, and never passes as a refusal.
    """
    uv = shutil.which("uv")
    assert uv is not None, (
        "uv is not on PATH, so the wheel build cannot run (a case never skips)"
    )
    out_dir = tmp_path / "out"
    environment = os.environ.copy()
    environment["PYTHONDONTWRITEBYTECODE"] = "1"

    result = subprocess.run(
        [
            uv,
            "build",
            "--wheel",
            "--offline",
            "--out-dir",
            str(out_dir),
            str(_REPO_ROOT),
        ],
        capture_output=True,
        text=True,
        check=False,
        env=environment,
    )

    output = result.stdout + result.stderr
    assert ".WheelRefused: " in output, (
        f"the build did not stop in the hook (exit {result.returncode}); uv said:\n{output}"
    )
    assert result.returncode != 0, output
    assert list(out_dir.glob("*.whl")) == [], output
