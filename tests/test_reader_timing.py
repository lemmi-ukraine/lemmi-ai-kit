"""`reader_timing`: the report-only check that times a reader at n and at 2n, and the count of a list's reads.

Every case but one drives it with a clock the case advances by hand, so it times nothing and
cannot flake on a busy machine. The one that uses the real clock asks only that a wait of 50 ms is
not counted. A plant's cost is the number of seconds its read adds to
that clock, which the helper reads before and after the read as it reads the real one. The costs
are whole numbers, so every sum and every ratio is exact and a case compares with `==`: a
tolerance could hide a wrong formula.

The cases that fire it are the plants: a cost that grows as n reads 2.0 and raises no warning, a
cost that grows as n squared reads 4.0 and warns, and the boundary, where a ratio of 3.0 warns
and one just below it does not. The rest hold the helper to what it says about its own
measurement: the best of the runs is the least one, the time `prepare` takes is no part of it, a
machine that slows down on the way does not look like a slow reader, a wait is not counted, and
each size is read as many times as asked.
"""

from __future__ import annotations

import math
import time
import warnings
from collections import Counter
from collections.abc import Callable, Generator, Iterator
from contextlib import contextmanager

import pytest
from reader_timing import (
    CountedReads,
    DoublingResult,
    QuadraticGrowthWarning,
    measure_doubling,
    report_doubling,
)

N = 8
BOUND_SECONDS = 5.0


class Clock:
    """A clock that moves only when a plant spends time on it."""

    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now

    def spend(self, seconds: float) -> None:
        self.now += seconds


def plant(
    clock: Clock, cost: Callable[[int], float]
) -> Callable[[int], Callable[[], object]]:
    """`prepare` for a reader that spends `cost(size)` seconds on every read of `size`."""

    def prepare(size: int) -> Callable[[], object]:
        def read() -> None:
            clock.spend(cost(size))

        return read

    return prepare


@contextmanager
def no_warning() -> Generator[None]:
    """Inside it every warning is an error, so a case that must not warn fails if one does."""
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        yield


def test_a_reader_whose_cost_grows_as_n_reads_2_and_raises_no_warning() -> None:
    clock = Clock()

    result = measure_doubling(plant(clock, lambda size: float(size)), N, clock=clock)

    assert result == DoublingResult(best_n=8.0, best_2n=16.0, ratio=2.0)
    with no_warning():
        report_doubling("a linear plant", result, BOUND_SECONDS)


def test_a_reader_whose_cost_grows_as_n_squared_reads_4_and_warns() -> None:
    clock = Clock()

    result = measure_doubling(
        plant(clock, lambda size: float(size * size)), N, clock=clock
    )

    assert result == DoublingResult(best_n=64.0, best_2n=256.0, ratio=4.0)
    with pytest.warns(QuadraticGrowthWarning):
        report_doubling("a quadratic plant", result, BOUND_SECONDS)


def test_a_ratio_of_exactly_3_warns() -> None:
    result = DoublingResult(best_n=1.0, best_2n=3.0, ratio=3.0)

    with pytest.warns(QuadraticGrowthWarning):
        report_doubling("on the boundary", result, BOUND_SECONDS)


def test_a_ratio_just_below_3_does_not_warn() -> None:
    result = DoublingResult(best_n=1.0, best_2n=2.99, ratio=2.99)

    with no_warning():
        report_doubling("under the boundary", result, BOUND_SECONDS)


def test_the_best_of_the_repeats_is_the_least_time() -> None:
    """Five reads at each size, each a different cost: the least is not the first, the last, the
    middle one or the mean, so a helper that took any of those reads another number."""
    clock = Clock()
    costs: dict[int, Iterator[float]] = {
        N: iter([5.0, 3.0, 9.0, 4.0, 7.0]),
        2 * N: iter([20.0, 16.0, 30.0, 12.0, 14.0]),
    }

    def prepare(size: int) -> Callable[[], object]:
        def read() -> None:
            clock.spend(next(costs[size]))

        return read

    result = measure_doubling(prepare, N, clock=clock)

    assert result == DoublingResult(best_n=3.0, best_2n=12.0, ratio=4.0)


def test_the_time_prepare_takes_is_not_counted() -> None:
    """Building the input costs a thousand seconds, far more than any read: if the helper timed
    it, both bests would carry it and the ratio would read near 1."""
    clock = Clock()

    def prepare(size: int) -> Callable[[], object]:
        clock.spend(1000.0)

        def read() -> None:
            clock.spend(float(size))

        return read

    result = measure_doubling(prepare, N, clock=clock)

    assert result == DoublingResult(best_n=8.0, best_2n=16.0, ratio=2.0)


def test_a_machine_that_slows_down_on_the_way_does_not_look_like_a_slow_reader() -> (
    None
):
    """From the sixth read on, every read takes twice as long. With all reads at n first, the
    linear reader would read 4.0; by turns, both sizes have reads from before the change."""
    clock = Clock()
    reads = 0

    def prepare(size: int) -> Callable[[], object]:
        def read() -> None:
            nonlocal reads
            reads += 1
            clock.spend(float(size if reads <= 5 else 2 * size))

        return read

    result = measure_doubling(prepare, N, clock=clock)

    assert result == DoublingResult(best_n=8.0, best_2n=16.0, ratio=2.0)


def test_the_time_a_reader_waits_is_not_counted() -> None:
    """A run that waits for a processor on a busy machine is not a slow reader. The sleep stands
    for that wait: a clock on the wall would read at least its 50 ms."""
    wait = 0.05

    result = measure_doubling(lambda size: lambda: time.sleep(wait), N, repeats=1)

    assert result.best_n < wait
    assert result.best_2n < wait


def test_each_size_is_prepared_once_and_read_as_many_times_as_asked() -> None:
    clock = Clock()
    prepared: list[int] = []
    reads: Counter[int] = Counter()

    def prepare(size: int) -> Callable[[], object]:
        prepared.append(size)

        def read() -> None:
            reads[size] += 1
            clock.spend(float(size))

        return read

    measure_doubling(prepare, N, clock=clock)
    assert sorted(prepared) == [N, 2 * N]
    assert reads == Counter({N: 5, 2 * N: 5}), "five is the default"

    prepared.clear()
    reads.clear()
    measure_doubling(prepare, N, repeats=2, clock=clock)
    assert sorted(prepared) == [N, 2 * N]
    assert reads == Counter({N: 2, 2 * N: 2})


def test_a_reader_that_takes_no_time_at_n_has_no_ratio_and_raises_nothing() -> None:
    """A ratio over zero is no number, and a report must not turn a coarse clock into an error."""
    clock = Clock()

    result = measure_doubling(plant(clock, lambda size: 0.0), N, clock=clock)

    assert result.best_n == 0.0
    assert math.isnan(result.ratio)
    with no_warning():
        report_doubling("a reader of nothing", result, BOUND_SECONDS)


def test_the_line_printed_is_the_warning_text_and_holds_the_five_values(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """A run's output and its warnings summary say the same line, and the line holds what the
    report is for: the label, the best time at n and at 2n, the ratio and the bound."""
    result = DoublingResult(best_n=0.125, best_2n=0.5, ratio=4.0)

    with pytest.warns(QuadraticGrowthWarning) as caught:
        report_doubling("a reader of a file", result, 7.5)

    printed = capsys.readouterr().out
    assert len(caught) == 1
    assert printed == f"{caught[0].message}\n"
    for value in ("a reader of a file", "0.125", "0.5", "4.00", "7.5"):
        assert value in printed


def test_a_line_is_printed_when_the_ratio_does_not_warn(
    capsys: pytest.CaptureFixture[str],
) -> None:
    with no_warning():
        report_doubling("a linear reader", DoublingResult(1.0, 2.0, 2.0), BOUND_SECONDS)

    assert "a linear reader" in capsys.readouterr().out


# --- the reads of a list, counted ------------------------------------------------------------


_TAKES: dict[str, tuple[Callable[[CountedReads], object], int]] = {
    "by place": (lambda words: words[0] + words[-1], 2),
    "a cut": (lambda words: words[1:3], 2),
    "a cut of a cut": (lambda words: words[3:][1:], 3),
    "a loop": (lambda words: [word.upper() for word in words], 5),
    "joined": (lambda words: " ".join(words), 5),
    "a cut, then gone through": (lambda words: [*words[2:], "end"], 6),
    "its length": (lambda words: len(words), 0),
}


@pytest.mark.parametrize("way", _TAKES)
def test_each_way_to_take_items_from_the_list_is_counted(way: str) -> None:
    given = ["a", "b", "c", "d", "e"]
    take, reads = _TAKES[way]
    words = CountedReads(given)

    taken = take(words)

    assert words.reads == reads
    assert taken == take(CountedReads(given))
    assert list(words) == given


def test_a_reader_that_cuts_the_list_at_each_word_costs_the_square() -> None:
    words = CountedReads(["!"] * 1000)
    rest: list[str] = words
    while rest:
        rest = rest[1:]

    assert words.reads == sum(range(1000))
