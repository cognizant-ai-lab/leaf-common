
# Copyright © 2023-2026 Cognizant Technology Solutions Corp, www.cognizant.com.
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.
#
# END COPYRIGHT

from asyncio import create_task
from asyncio import sleep as async_sleep
from asyncio import Task
from logging import Logger
from statistics import fmean
from time import monotonic
from typing import Any
from typing import Dict
from typing import List
from typing import Optional


class EventLoopLagMonitor:
    """
    Periodically samples asyncio event-loop responsiveness by scheduling a
    sleep at fixed intervals and measuring how much actual wake-up time
    slipped from the scheduled time. A perfectly responsive loop reports
    lag near zero; a loop blocked by a sync call shows lag equal to the
    duration of that block.

    Run with create_task(monitor.run()); cancel the task to stop.
    """

    # pylint: disable=too-many-instance-attributes
    def __init__(self, sample_interval_seconds: float = 0.1,
                 report_every_n_samples: int = 50,
                 break_between_reports_seconds: float = 0.0,
                 logger: Optional[Logger] = None) -> None:
        """
        :param sample_interval_seconds: Time between samples. Smaller = finer
                                  resolution but more CPU. 0.05-0.1s is typical.
        :param report_every_n_samples: How many samples to aggregate before
                                  updating the exported metrics.
        :param break_between_reports_seconds: Optional sleep after each metrics update.
                                  Note this introduces a gap in sampling.
        :param logger: Optional logger (currently unused; this class only updates metrics).
        """
        self.interval: float = sample_interval_seconds
        self.batch_size: int = report_every_n_samples
        self.break_between_reports: float = break_between_reports_seconds
        self.logger: Logger = logger
        self.task: Optional[Task] = None
        self._samples: List[float] = []
        self.max_p50_ms: float = 0.0
        self.max_p95_ms: float = 0.0
        self.max_mean_ms: float = 0.0
        self.max_max_ms: float = 0.0
        # Metrics dictionary to store the computed metrics for external access
        self.metrics_dict: Dict[str, Any] = {}

    async def run(self) -> None:
        """
        Sampling loop. Cancel the surrounding task to stop.
        """
        expected: float = monotonic() + self.interval
        while True:
            await async_sleep(self.interval)
            now: float = monotonic()
            lag: float = max(0.0, now - expected)
            self._samples.append(lag)

            if len(self._samples) >= self.batch_size:
                self._report()
                # Clear the samples after reporting.
                self._samples.clear()
                if self.break_between_reports > 0:
                    await async_sleep(self.break_between_reports)

            now = monotonic()
            expected = now + self.interval  # resync so one big spike doesn't bias the rest

    def start(self) -> None:
        """
        Start the monitoring loop in a background task.
        """
        self.task = create_task(self.run())

    def stop(self) -> None:
        """
        Stop the monitoring loop and cancel the background task.
        """
        if self.task:
            self.task.cancel()
            self.task = None

    def get_metrics(self) -> Dict[str, Any]:
        """
        Return the latest computed metrics as a dictionary.
        """
        return dict(self.metrics_dict)

    def _report(self) -> None:
        """
        Compute and save a report of the collected lag samples,
        including percentiles and mean.
        """
        samples: List[float] = self._samples
        if len(samples) == 0:
            return
        samples_ms: List[float] = [s * 1000 for s in samples]
        samples_ms_sorted: List[float] = sorted(samples_ms)
        n: int = len(samples_ms_sorted)
        p50: float = samples_ms_sorted[n // 2]
        p95: float = samples_ms_sorted[int(n * 0.95)]
        p99: float = samples_ms_sorted[min(int(n * 0.99), n - 1)]
        self.max_p50_ms = max(self.max_p50_ms, p50)
        self.max_p95_ms = max(self.max_p95_ms, p95)
        mean_ms: float = fmean(samples_ms)
        max_samples_ms: float = samples_ms[0]
        sample: Optional[float] = None
        for sample in samples_ms:
            use_sample: float = float(sample)
            max_samples_ms = max(use_sample, max_samples_ms)
        self.max_mean_ms = max(self.max_mean_ms, mean_ms)
        self.max_max_ms = float(max(self.max_max_ms, max_samples_ms))
        self.metrics_dict = {
            "p50_ms": p50,
            "p95_ms": p95,
            "p99_ms": p99,
            "max_ms": max_samples_ms,
            "mean_ms": mean_ms,
            "max_p50_ms": self.max_p50_ms,
            "max_p95_ms": self.max_p95_ms,
            "max_mean_ms": self.max_mean_ms,
            "max_max_ms": self.max_max_ms,
        }
