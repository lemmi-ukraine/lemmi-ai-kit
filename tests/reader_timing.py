"""A report-only timing check: how a reader's time grows when its input doubles.

A reader of a user's file that rescans from each position of its input is quadratic, and a
suite can stay green on it: the tests that pin the fixes hold wide absolute bounds, and a reader
made quadratic on purpose still passed them at the size tested. A bound at one size cannot see
what the ratio does: double the input, and a linear reader takes about twice as long where a
quadratic one takes about four times.

`measure_doubling` times a reader at n and at 2n by turns, the best of several runs of each, and
`report_doubling` prints one line and, from `RATIO_THRESHOLD` up, issues a
`QuadraticGrowthWarning`. It is a report and never a gate: neither function fails a test for how
long a reader took. The warning reaches the run's warnings summary, where the `print` of a
passing test is captured and hidden. Whether a warning is also an error is for the run's warning
filters to say, and making the ratio a gate is the maintainers' ruling, not this module's.

The time is the processor time of this process, never the time on the wall. With 40 runs side by
side, wall time read 3.0 or more for 15 of 240 linear readings, because a run that waits for a
processor looks like a slow one; processor time read it for none of the same 240.

Where it stops seeing: a quadratic part far smaller than the reader's own time leaves the ratio
inside the linear range, so it is flagged only once that part has grown to a share of the time. A
program the reader starts, such as git, is not in the time. Where the processor clock moves in
steps (about 16 ms on Windows), a read shorter than one step has no ratio: the line says nan and
nothing warns. A read of one or two steps can warn though the reader is linear. So choose an n
whose read takes several steps, or leave the report to the runs on Linux and macOS, as the tests
of `scaffold` do: a reader grows the same way on every machine, and a larger n costs a quadratic
reader four times the time for each doubling.

Usage, in a test that already holds an absolute bound on the reader:

    def prepare(size: int) -> Callable[[], object]:
        content = build_input(size)
        return lambda: read(content)

    report_doubling("read on this input", measure_doubling(prepare, n), bound_s)

Where the reader's input is a list, its work can be counted in place of timed: `CountedReads` counts the items that the
reader takes. That number is the same on every machine, so a test may hold it with a limit and fail.
"""

from __future__ import annotations

import math
import time
import warnings
from collections.abc import Callable, Iterable, Iterator
from typing import NamedTuple, SupportsIndex, overload

# Measured on 2026-12-25 on one busy macOS machine, inside pytest, alone and up to 40 runs side by
# side: 284 readings of linear readers read 1.79 to 2.26, and 284 of the same readers with a
# quadratic search added, each far inside its absolute bound, read 3.49 to 3.78. Neither Linux nor
# Windows was measured with this clock.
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


def measure_doubling(
    prepare: Callable[[int], Callable[[], object]],
    n: int,
    *,
    repeats: int = 5,
    clock: Callable[[], float] = time.process_time,
) -> DoublingResult:
    """Time the read `prepare` builds at `n` and at `2 * n`, the best of `repeats` runs of each.

    `prepare(size)` builds the input for `size` and returns a function of no arguments that
    reads it. The building is never timed, and `prepare` is called once for each of the two
    sizes. The two sizes are read by turns, so a machine that slows down on the way slows both.
    The best of the runs stands for a size because noise only adds to a time, so the least run is
    the one nearest the reader's own cost. `clock` is a parameter so that a case can time a plant
    with a clock it advances by hand.
    """
    reads = (prepare(n), prepare(2 * n))
    times: tuple[list[float], list[float]] = ([], [])
    for _ in range(repeats):
        for read, taken in zip(reads, times, strict=True):
            started = clock()
            read()
            taken.append(clock() - started)
    best_n, best_2n = min(times[0]), min(times[1])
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


class CountedReads(list[str]):
    """A list that counts the items a reader takes from it: one by its place, one for each step through the list, and
    for a cut as many as it holds. The reads of a cut, and of a cut of that, count with those of the list.

    Not counted: what Python takes from a list without asking it, as `words + [x]`, `words == other` and `x in words`
    do, and the work that a reader does on an item once it has it.
    """

    def __init__(self, items: Iterable[str], count: list[int] | None = None) -> None:
        super().__init__(items)
        self._count = [0] if count is None else count  # shared with each cut

    @property
    def reads(self) -> int:
        return self._count[0]

    @overload
    def __getitem__(self, at: SupportsIndex, /) -> str: ...
    @overload
    def __getitem__(self, at: slice, /) -> list[str]: ...
    def __getitem__(self, at: SupportsIndex | slice, /) -> str | list[str]:
        if not isinstance(at, slice):
            self._count[0] += 1
            return super().__getitem__(at)
        cut = super().__getitem__(at)
        self._count[0] += len(cut)
        return CountedReads(cut, self._count)

    def __iter__(self) -> Iterator[str]:
        for item in super().__iter__():
            self._count[0] += 1
            yield item
