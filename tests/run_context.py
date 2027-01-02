"""What a measurement ran on, printed beside its figures: the computer, its load, and how each run ended.

    uv run python -B tests/run_context.py --runs 20 -- <program> [<argument> ...]

starts the program that many times, one after the other, throws its output away and prints the lines that a record
of times needs. A script that takes its times itself prints the same lines:

    taken = Measurement(folder)
    for _ in range(20):
        taken.run("the old hook", old_command)
        taken.run("the new hook", new_command)
    print("\\n".join(taken.lines()))

`folder` is where the measured program reads and writes: the line on the computer names its file system. A run that
ended with another code than 0 is named and is in no figure, because a run that failed early is a fast one. What the
system does not tell reads `not read`. The lines hold no name of the computer or of its user and no path, because a
record is public: a label is the program's file name, or what `--name` says.

Exit 0: each run ended with exit 0. 1: one did not. 2: wrong use, or a program that could not be started.

Not seen: how busy the computer was between the two readings of its load. Linux and macOS give an average of the last
minute, so there a short measurement reads nearly the same load twice.
"""

from __future__ import annotations

import argparse
import ctypes
import io
import os
import platform
import statistics
import subprocess
import sys
import time
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any, cast

NOT_READ = "not read"


def _told(ask: Callable[[], str]) -> str:
    """What `ask` answers, or that the system did not tell."""
    try:
        return ask() or NOT_READ
    except (
        OSError,
        ValueError,
        LookupError,
        StopIteration,
        subprocess.SubprocessError,
    ):
        return NOT_READ


def _printed(*command: str) -> str:
    return subprocess.run(
        command, capture_output=True, text=True, timeout=30, check=True
    ).stdout


def _processor() -> str:
    if sys.platform == "win32":
        import winreg  # only Windows has it

        place = r"HARDWARE\DESCRIPTION\System\CentralProcessor\0"
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, place) as key:
            name = str(winreg.QueryValueEx(key, "ProcessorNameString")[0])
    elif sys.platform == "darwin":
        name = _printed("sysctl", "-n", "machdep.cpu.brand_string")
    else:
        lines = Path("/proc/cpuinfo").read_text(encoding="utf-8").splitlines()
        named = (
            line.partition(":")[2] for line in lines if line.startswith("model name")
        )
        name = next(named, platform.machine())  # an ARM processor has no such line
    return " ".join(name.split())


class _MemoryStatus(ctypes.Structure):
    """What Windows fills in: its own length first, then a share and seven sizes."""

    _fields_ = [
        ("length", ctypes.c_ulong),
        ("share", ctypes.c_ulong),
        ("total", ctypes.c_ulonglong),
        ("free", ctypes.c_ulonglong),
        ("others", ctypes.c_ulonglong * 5),
    ]


def _memory() -> str:
    if sys.platform == "win32":
        status = _MemoryStatus(length=ctypes.sizeof(_MemoryStatus))
        if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
            raise OSError("no memory status")
        total, free = int(status.total), int(status.free)
    else:
        total, free = os.sysconf("SC_PHYS_PAGES") * os.sysconf("SC_PAGE_SIZE"), 0
        if sys.platform == "linux":
            lines = Path("/proc/meminfo").read_text(encoding="utf-8").splitlines()
            free = next(
                int(line.split()[1]) * 1024
                for line in lines
                if line.startswith("MemAvailable")
            )
    whole = f"{total / 1e9:.1f} GB of memory"
    return f"{whole}, {free / 1e9:.1f} GB of it free" if free else whole


def _file_system(folder: Path) -> str:
    at = folder.resolve()
    if sys.platform == "win32":
        root = ctypes.create_unicode_buffer(1024)
        name = ctypes.create_unicode_buffer(64)
        kernel = ctypes.windll.kernel32
        if not kernel.GetVolumePathNameW(str(at), root, 1024) or not (
            kernel.GetVolumeInformationW(
                root.value, None, 0, None, None, None, name, 64
            )
        ):
            raise OSError("no volume")
        return name.value
    if sys.platform == "darwin":
        # The volume that holds the folder: a folder such as /private stands on another one than `/`.
        volume = _printed("df", "-P", str(at)).splitlines()[-1].split()[0]
        rows = _printed("mount").splitlines()  # /dev/disk3s5 on / (apfs, local)
        kinds = [
            row.rpartition(" (")[2] for row in rows if row.startswith(f"{volume} on ")
        ]
        return kinds[0].split(",")[0]
    while not os.path.ismount(at):
        at = at.parent
    mounts = Path("/proc/self/mounts").read_text(encoding="utf-8").splitlines()
    place = str(at).replace(" ", "\\040")
    # The last one counts: a later mount hides an earlier one at the same place.
    return [row[2] for row in map(str.split, mounts) if row[1] == place][-1]


def _processor_times() -> tuple[int, int]:
    """On Windows, since its start: the time in which no processor had work, and all of their time."""
    if sys.platform != "win32":
        raise OSError("read on Windows alone")
    idle, kernel, user = (ctypes.c_ulonglong() for _ in range(3))
    if not ctypes.windll.kernel32.GetSystemTimes(
        ctypes.byref(idle), ctypes.byref(kernel), ctypes.byref(user)
    ):
        raise OSError("no processor times")
    # The kernel's time holds the idle time.
    return idle.value, kernel.value + user.value


def _load() -> str:
    if sys.platform == "win32":
        idle, whole = _processor_times()
        time.sleep(1)
        idle_then, whole_then = _processor_times()
        return f"{100 * (1 - (idle_then - idle) / max(1, whole_then - whole)):.0f} %"
    return f"{os.getloadavg()[0]:.1f}"


class Measurement:
    """The times of one or more things on this computer. Make it right before the first run: it reads the load then,
    and once more in `lines`."""

    def __init__(self, folder: Path) -> None:
        self._folder = folder
        self._taken: dict[str, list[tuple[float, int]]] = {}
        self._before = _told(_load)

    def add(self, label: str, seconds: float, code: int = 0) -> None:
        """A time that the caller took, and the code that the run ended with."""
        self._taken.setdefault(label, []).append((seconds, code))

    def run(
        self, label: str, command: Sequence[str], **given: Any
    ) -> subprocess.CompletedProcess[Any]:
        """Run `command` once, `given` as `subprocess.run` takes it, and add its time."""
        start = time.perf_counter()
        done = cast(
            "subprocess.CompletedProcess[Any]",
            subprocess.run(command, check=False, **given),
        )
        self.add(label, time.perf_counter() - start, done.returncode)
        return done

    @property
    def failed(self) -> bool:
        return any(code != 0 for runs in self._taken.values() for _, code in runs)

    def lines(self) -> list[str]:
        after = _told(_load)
        count = os.cpu_count() or 0
        processors = (
            f"{count} processor{'s' if count != 1 else ''}" if count else NOT_READ
        )
        name = _told(_processor)
        named = f"processor {NOT_READ}" if name == NOT_READ else name
        memory, files = _told(_memory), _told(lambda: _file_system(self._folder))
        kept = f"memory {NOT_READ}" if memory == NOT_READ else memory
        unit = (
            "the processors' time in use, over a second"
            if sys.platform == "win32"
            else "programs at work or waiting, on average over the last minute"
        )
        return [
            f"computer: {named}, {processors}, {kept}, files on {files}",
            f"system: {platform.platform()}, Python {platform.python_version()}",
            f"load: {self._before} before, {after} after ({unit})",
            *(
                line
                for label, runs in self._taken.items()
                for line in _figures(label, runs)
            ),
        ]


def _figures(label: str, runs: Sequence[tuple[float, int]]) -> list[str]:
    good = [seconds for seconds, code in runs if code == 0]
    bad = [
        f"run {number} with exit {code}"
        for number, (_, code) in enumerate(runs, 1)
        if code
    ]
    lines: list[str] = []
    if good:
        lines.append(
            f"{label}: {len(good)} run{'s' if len(good) != 1 else ''}, "
            f"median {statistics.median(good):.3f} s, least {min(good):.3f} s, most {max(good):.3f} s"
        )
    if bad:
        are = "are" if len(bad) > 1 else "is"
        lines.append(
            f"{label}: {len(bad)} of {len(runs)} runs failed and {are} in no figure: {', '.join(bad)}"
        )
    return lines


def main(arguments: Sequence[str]) -> int:
    parser = argparse.ArgumentParser(
        description="Time a program and print what it ran on beside the figures."
    )
    parser.add_argument(
        "--runs", type=int, required=True, help="how often it is started"
    )
    parser.add_argument("--name", help="its label in the lines; else its file name")
    parser.add_argument(
        "--folder",
        type=Path,
        default=Path(),
        help="where it reads and writes; else this folder",
    )
    parser.add_argument(
        "command", nargs="+", help="after `--`: the program and its arguments"
    )
    given = parser.parse_args(arguments)
    # A label may hold letters that the encoding of a pipe lacks, and the figures come after all the runs.
    cast("io.TextIOWrapper", sys.stdout).reconfigure(errors="backslashreplace")
    command: list[str] = given.command
    if given.runs < 1:
        parser.error("--runs: at least 1")
    label = given.name or Path(command[0]).stem
    taken = Measurement(given.folder)
    nothing = subprocess.DEVNULL
    try:
        for _ in range(given.runs):
            taken.run(label, command, stdin=nothing, stdout=nothing, stderr=nothing)
    except OSError as error:
        print(f"error: {label} could not be started: {error.strerror}", file=sys.stderr)
        return 2
    print("\n".join(taken.lines()))
    return 1 if taken.failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
