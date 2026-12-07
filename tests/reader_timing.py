"""A report-only timing check: how a reader's time grows when its input doubles.

A reader of a user's file that rescans from each position of its input is quadratic, and a
suite can stay green on it: the tests that pin the fixes hold wide absolute bounds, and a reader
made quadratic on purpose still passed them at the size tested. A bound at one size cannot see
what the ratio does: double the input, and a linear reader takes about twice as long where a
quadratic one takes about four times.

`measure_doubling` times a reader at n and at 2n, the best of several runs of each, and
`report_doubling` prints one line and, from `RATIO_THRESHOLD` up, issues a
`QuadraticGrowthWarning`. It is a report and never a gate: neither function fails a test for how
long a reader took. The warning reaches the run's warnings summary, where the `print` of a
passing test is captured and hidden. Whether a warning is also an error is for the run's warning
filters to say, and making the ratio a gate is the maintainers' ruling, not this module's.

Where it stops seeing: a quadratic part far smaller than the reader's own time leaves the ratio
inside the linear range, so it is flagged only once that part has grown to a share of the time.

Usage, in a test that already holds an absolute bound on the reader:

    def prepare(size: int) -> Callable[[], object]:
        content = build_input(size)
        return lambda: read(content)

    report_doubling("read on this input", measure_doubling(prepare, n), bound_s)
"""

from __future__ import annotations

import math
import time
import warnings
from collections.abc import Callable
from typing import NamedTuple

# Linear readers read 1.65 to 2.38 and readers made quadratic on purpose read 3.28 to 4.56
# (measured on 2026-12-07 on one Windows machine over 12 rounds, with other sessions busy;
# every one of those readers passed its absolute bound at the size tested; task
# `reader-timing-check`), so 3.0 sits 0.62 above the worst linear reading and 0.28 below the
# weakest quadratic one. That measurement did not cover Linux, a CI runner or a run inside
# pytest: its readers were timed in a standalone process.
RATIO_THRESHOLD = 3.0


class QuadraticGrowthWarning(UserWarning):
    """A reader's time grew by `RATIO_THRESHOLD` or more when its input doubled."""


class DoublingResult(NamedTuple):
    """What `measure_doubling` found: the best time at n, the best at 2n, and their ratio."""

    best_n: float
    """The least time, in seconds, of the runs at n."""
    best_2n: float
    """The least time, in seconds, of the runs at 2n."""
    ratio: float
    """`best_2n / best_n`: about 2 for a linear reader and about 4 for a quadratic one. It is
    nan when `best_n` is zero, because a ratio over zero is no number."""


def _best_of(
    read: Callable[[], object], repeats: int, clock: Callable[[], float]
) -> float:
    """The least time of `repeats` runs of `read`, each timed on its own."""
    times: list[float] = []
    for _ in range(repeats):
        started = clock()
        read()
        times.append(clock() - started)
    return min(times)


def measure_doubling(
    prepare: Callable[[int], Callable[[], object]],
    n: int,
    *,
    repeats: int = 5,
    clock: Callable[[], float] = time.perf_counter,
) -> DoublingResult:
    """Time the read `prepare` builds at `n` and at `2 * n`, the best of `repeats` runs of each.

    `prepare(size)` builds the input for `size` and returns a function of no arguments that
    reads it. The building is never timed, and `prepare` is called once for each of the two
    sizes. The best of the runs stands for a size because noise only adds to a time, so the least
    run is the one nearest the reader's own cost. `clock` is a parameter so that a case can time
    a plant with a clock it advances by hand.
    """
    best_n = _best_of(prepare(n), repeats, clock)
    best_2n = _best_of(prepare(2 * n), repeats, clock)
    ratio = best_2n / best_n if best_n > 0 else math.nan
    return DoublingResult(best_n, best_2n, ratio)


def report_doubling(label: str, result: DoublingResult, bound_s: float) -> None:
    """Print one line for `label` and, when the ratio reads as quadratic, warn with that line.

    The line holds the label, the best time at n and at 2n, the ratio and the test's own
    absolute bound, so a ratio near 4 shows beside a bound the reader still passes. It raises
    nothing of its own: whether the warning is an error is for the caller's warning filters.
    """
    line = (
        f"{label}: best at n {result.best_n:.3g} s, at 2n {result.best_2n:.3g} s, "
        f"ratio {result.ratio:.2f} (warns from {RATIO_THRESHOLD:g}), bound {bound_s:g} s"
    )
    print(line)
    if result.ratio >= RATIO_THRESHOLD:
        warnings.warn(line, QuadraticGrowthWarning, stacklevel=2)
