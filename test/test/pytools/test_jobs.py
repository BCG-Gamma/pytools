# Copyright (C) 2019-2026 Boston Consulting Group

"""
Tests for running jobs and queues of jobs in parallel.
"""

import logging

from pytools.parallelization import Job, JobRunner, SimpleQueue

log = logging.getLogger(__name__)


def test_jobs(jobs: list[Job[int]], jobs_delayed: list[Job[int]]) -> None:
    """
    Test that jobs run in any parallel setup, and return results in job order.

    The results are checked for the default number of workers, for a single worker, and
    for a negative count, which is relative to the number of CPUs. Order must not depend
    on how jobs are scheduled. The fixtures cover jobs defined by subclassing and by
    function.
    """
    assert JobRunner().run_jobs(jobs) == [0, 1, 2, 3, 4, 5, 6, 7]
    assert JobRunner(n_jobs=1).run_jobs(jobs) == [0, 1, 2, 3, 4, 5, 6, 7]
    assert JobRunner(n_jobs=-3).run_jobs(jobs) == [0, 1, 2, 3, 4, 5, 6, 7]

    assert JobRunner().run_jobs(jobs_delayed) == [2, 3, 4, 5]
    assert JobRunner(n_jobs=1).run_jobs(jobs_delayed) == [2, 3, 4, 5]
    assert JobRunner(n_jobs=-3).run_jobs(jobs_delayed) == [2, 3, 4, 5]


def test_queue(jobs: list[Job[int]], jobs_delayed: list[Job[int]]) -> None:
    """
    Test queues of jobs, and the aggregation of their results.

    The same queues are run individually and together, with the same worker setups as in
    :func:`test_jobs`. Two aggregation strategies are used: one that passes all results
    through, and one that sums them. This tests that aggregation is applied per queue
    and not across queues. The queues are reused between runs, which checks that running
    a queue does not consume it.
    """

    class PassthroughQueue(SimpleQueue[int, list[int]]):
        def aggregate(self, job_results: list[int]) -> list[int]:
            return job_results

    queue_1 = PassthroughQueue(jobs)
    queue_2 = PassthroughQueue(jobs_delayed)

    assert JobRunner().run_queue(queue_1) == [0, 1, 2, 3, 4, 5, 6, 7]
    assert JobRunner(n_jobs=1).run_queue(queue_1) == [0, 1, 2, 3, 4, 5, 6, 7]
    assert JobRunner(n_jobs=-3).run_queue(queue_1) == [0, 1, 2, 3, 4, 5, 6, 7]

    assert JobRunner().run_queue(queue_2) == [2, 3, 4, 5]
    assert JobRunner(n_jobs=1).run_queue(queue_2) == [2, 3, 4, 5]
    assert JobRunner(n_jobs=-3).run_queue(queue_2) == [2, 3, 4, 5]

    assert list(JobRunner().run_queues([queue_1, queue_2])) == [
        [0, 1, 2, 3, 4, 5, 6, 7],
        [2, 3, 4, 5],
    ]
    assert list(JobRunner(n_jobs=1).run_queues([queue_1, queue_2])) == [
        [0, 1, 2, 3, 4, 5, 6, 7],
        [2, 3, 4, 5],
    ]
    assert list(JobRunner(n_jobs=-3).run_queues([queue_1, queue_2])) == [
        [0, 1, 2, 3, 4, 5, 6, 7],
        [2, 3, 4, 5],
    ]

    class SumQueue(SimpleQueue[int, int]):
        def aggregate(self, job_results: list[int]) -> int:
            return sum(job_results)

    queue_1_sum = SumQueue(jobs)
    queue_2_sum = SumQueue(jobs_delayed)

    assert JobRunner().run_queue(queue_1_sum) == 28
    assert JobRunner(n_jobs=1).run_queue(queue_1_sum) == 28
    assert JobRunner(n_jobs=-3).run_queue(queue_1_sum) == 28

    assert JobRunner().run_queue(queue_2_sum) == 14
    assert JobRunner(n_jobs=1).run_queue(queue_2_sum) == 14
    assert JobRunner(n_jobs=-3).run_queue(queue_2_sum) == 14

    assert list(JobRunner().run_queues([queue_1_sum, queue_2_sum])) == [28, 14]
    assert list(JobRunner(n_jobs=1).run_queues([queue_1_sum, queue_2_sum])) == [28, 14]
    assert list(JobRunner(n_jobs=-3).run_queues([queue_1_sum, queue_2_sum])) == [28, 14]
