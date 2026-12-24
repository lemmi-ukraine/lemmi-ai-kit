"""`whole_file.write_whole`: a file is replaced whole or not at all (team-progress-and-docs,
design 3). The scaffold writes every file through it, so tests/test_scaffold_links.py holds the
rest: a refused replace, an interrupt, a link at the temporary name, the mode, a read-only file.
"""

from __future__ import annotations

import errno
import os
import subprocess
import sys
from pathlib import Path

import pytest

from lemmi_ai_kit.whole_file import write_whole

OLD = b"the old page\n"
NEW = b"a line of the new page\n" * 100

# The writer is named on the command line: the one under test, or a write in place, which is the
# control. The exit code is the error's number.
LIMITED_DRIVER = """\
import resource
import signal
import sys
from pathlib import Path

from lemmi_ai_kit.whole_file import write_whole

path, size, writer = Path(sys.argv[1]), int(sys.argv[2]), sys.argv[3]
# Process state: no file of this process may grow past the limit, and growing past it is an error
# of the write, not a signal that ends the process.
signal.signal(signal.SIGXFSZ, signal.SIG_IGN)
hard = resource.getrlimit(resource.RLIMIT_FSIZE)[1]
resource.setrlimit(resource.RLIMIT_FSIZE, (size // 2, hard))
write = write_whole if writer == "whole" else Path.write_bytes
try:
    write(path, sys.stdin.buffer.read())
except OSError as error:
    sys.exit(error.errno)
"""


def test_a_write_makes_the_file_and_replaces_it_and_leaves_nothing_beside_it(
    tmp_path: Path,
) -> None:
    path = tmp_path / "page.md"
    for content in (OLD, NEW):
        write_whole(path, content)
        assert path.read_bytes() == content
        assert os.listdir(tmp_path) == ["page.md"]


@pytest.mark.skipif(sys.platform == "win32", reason="the size limit is POSIX")
@pytest.mark.parametrize(
    ("writer", "left"),
    [("whole", OLD), ("in place", NEW[: len(NEW) // 2])],
)
def test_a_write_that_stops_half_way_leaves_the_old_file_whole(
    tmp_path: Path, writer: str, left: bytes
) -> None:
    """In a process whose files may not grow past half of the new bytes. The write in place shows
    that the limit stops a write half way."""
    folder = tmp_path / "project"
    folder.mkdir()
    path = folder / "page.md"
    path.write_bytes(OLD)
    driver = tmp_path / "driver.py"
    driver.write_text(LIMITED_DRIVER, encoding="utf-8")
    done = subprocess.run(
        [sys.executable, "-B", str(driver), str(path), str(len(NEW)), writer],
        input=NEW,
        capture_output=True,
        timeout=120,
        check=False,
    )
    assert (done.returncode, done.stderr) == (errno.EFBIG, b"")
    assert path.read_bytes() == left
    assert os.listdir(folder) == ["page.md"]
