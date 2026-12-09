# Copyright (C) 2019-2026 Boston Consulting Group

"""
Shared fixtures: lists of jobs for the tests of the parallelization module.
"""

import logging

import pytest

from pytools.parallelization import Job

logging.basicConfig(level=logging.DEBUG)
log = logging.getLogger(__name__)


@pytest.fixture
def jobs() -> list[Job[int]]:
    """
    Provide eight jobs that are defined by subclassing :class:`.Job`.

    Each job returns its own index, so that tests can check that results come back in
    the order of the jobs, regardless of how the jobs were scheduled.
    """
    # generate jobs using a class

    class TestJob(Job[int]):
        def __init__(self, x: int) -> None:
            self.x = x

        def run(self) -> int:
            return self.x

    return [TestJob(i) for i in range(8)]


@pytest.fixture
def jobs_delayed() -> list[Job[int]]:
    """
    Provide four jobs that are created using :meth:`.Job.delayed`.

    This is the functional way of defining jobs. It must behave exactly like the
    subclass-based jobs of the :func:`jobs` fixture, so that tests can run both flavours
    through the same assertions.
    """

    # generate jobs using class function Job.delayed
    def plus_2(x: int) -> int:
        return x + 2

    return [Job.delayed(plus_2)(i) for i in range(4)]
