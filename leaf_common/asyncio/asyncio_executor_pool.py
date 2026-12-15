
# Copyright © 2019-2026 Cognizant Technology Solutions Corp, www.cognizant.com.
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
from collections.abc import Sequence
from typing import Any
from typing import Dict
from typing import List
from typing import Optional
from typing import Tuple

from copy import copy
from asyncio import AbstractEventLoop
from asyncio import Task
from asyncio import all_tasks
from asyncio import current_task
from asyncio import run_coroutine_threadsafe
from concurrent.futures import Future
from concurrent.futures import TimeoutError as ConcurrentFuturesTimeoutError
from logging import getLogger
from logging import Logger
from threading import Event
from threading import Lock
from threading import Thread
from threading import current_thread
from time import monotonic
from types import FrameType

from leaf_common.asyncio.asyncio_executor import AsyncioExecutor
from leaf_common.logging.sensitive_logger import SensitiveLogger


class AsyncioExecutorPool:
    # pylint: disable=too-many-instance-attributes
    """
    Class maintaining a dynamic set of reusable AsyncioExecutor instances.

    Garbage collection policy
    -------------------------
    When reuse_mode is True, executors are returned to pool_available rather
    than shut down. Each time an executor is returned, its return timestamp
    is recorded.

    Garbage collection is performed by a dedicated daemon GC thread that
    runs on its own schedule, independent of any get_executor() /
    return_executor() activity. Every gc_sweep_interval_seconds the thread
    wakes, identifies any executor whose idle period exceeds
    idle_timeout_seconds, removes it from pool_available, and shuts it
    down. This keeps the caller of get_executor / return_executor off both
    the sweep and the shutdown latency paths entirely.

    Both the idle threshold and the sweep interval are internally
    configurable via constructor parameters, with defaults given by
    DEFAULT_IDLE_TIMEOUT_SECONDS and DEFAULT_GC_SWEEP_INTERVAL_SECONDS.

    Lifecycle: callers should invoke shutdown() to stop the GC thread when
    the pool is no longer needed. The GC thread holds a strong reference to
    the pool, so omitting shutdown() will keep the pool (and its state) alive
    for the lifetime of the process. The GC thread is a daemon so it will not
    block process exit, but explicit shutdown is cleaner for tests and managed
    long-running services.
    """

    # Internal configuration: default idle time (seconds) after which an
    # executor sitting in pool_available is shut down and removed.
    DEFAULT_IDLE_TIMEOUT_SECONDS: float = 3 * 60.0

    # Internal configuration: default interval (seconds) at which the GC
    # thread wakes to look for stale executors.
    DEFAULT_GC_SWEEP_INTERVAL_SECONDS: float = 30.0

    def __init__(self, reuse_mode: bool = True, *,
                 idle_timeout_seconds: float = DEFAULT_IDLE_TIMEOUT_SECONDS,
                 gc_sweep_interval_seconds: float = DEFAULT_GC_SWEEP_INTERVAL_SECONDS,
                 max_workers: Optional[int] = None) -> None:
        """
        Constructor.
        :param reuse_mode: True, if requested executor instances
                                 are taken from pool of available ones (pool mode);
                           False, if requested executor instances are created new
                                 and shutdown on return (backward compatible mode)
        Note that 2 parameters below are keyword-only, to make it more explicit when configuring the GC policy.
        :param idle_timeout_seconds: Idle time threshold in seconds. An
                                 AsyncioExecutor sitting in pool_available
                                 longer than this is shut down and removed
                                 by the background GC thread. Only applies
                                 when reuse_mode is True.
        :param gc_sweep_interval_seconds: Interval at which the GC thread
                                 checks pool_available for stale executors.
                                 Stale executors linger at most one sweep
                                 interval beyond the idle timeout before
                                 being collected. Only applies when
                                 reuse_mode is True.
        :param max_workers: maximum number of threads to use for each AsyncioExecutor
        """
        self.reuse_mode: bool = reuse_mode
        self.idle_timeout_seconds: float = idle_timeout_seconds
        self.gc_sweep_interval_seconds: float = gc_sweep_interval_seconds
        self.max_workers: Optional[int] = max_workers
        if self.reuse_mode:
            if self.gc_sweep_interval_seconds <= 0:
                raise ValueError("gc_sweep_interval_seconds must be > 0 when reuse_mode=True")
            if self.idle_timeout_seconds < 0:
                raise ValueError("idle_timeout_seconds must be >= 0 when reuse_mode=True")
        # List of available (not currently used) AsyncioExecutor instances in the pool.
        self.pool_available: List[AsyncioExecutor] = []

        # List of currently used AsyncioExecutor instances in the pool.
        self.pool_used: List[AsyncioExecutor] = []

        # Maps id(executor) -> monotonic timestamp when the executor was
        # returned to pool_available. Only contains entries for executors
        # currently in pool_available; pruned on get_executor() and on sweep.
        self._returned_at: Dict[int, float] = {}

        self.lock: Lock = Lock()
        self.logger: Logger = getLogger(self.__class__.__name__)

        # Active GC: a daemon thread runs _gc_loop, sweeping on its own
        # schedule. The stop event lets shutdown() interrupt the sweep
        # interval wait promptly.
        self._gc_stop_event: Event = Event()
        self._gc_thread: Optional[Thread] = None
        if self.reuse_mode:
            self._gc_thread = Thread(
                target=self._gc_loop,
                name=f"AsyncioExecutorPool-GC-{id(self)}",
                daemon=True,
            )
            self._gc_thread.start()

        self.logger.debug(
            "AsyncioExecutorPool created: %s reuse: %s idle_timeout: %.1fs sweep_interval: %.1fs",
            id(self), str(self.reuse_mode), self.idle_timeout_seconds, self.gc_sweep_interval_seconds)

    def get_executor(self) -> AsyncioExecutor:
        """
        Get active (running) executor from the pool. Does not sweep;
        sweeping is the GC thread's responsibility. If a stale executor
        happens to sit at the head of pool_available before the next
        sweep, get_executor() will reuse it -- which is fine, since
        "stale" only means "would otherwise be collected as idle".
        :return: AsyncioExecutor instance
        """
        if self.reuse_mode:
            with self.lock:
                if len(self.pool_available) > 0:
                    result: AsyncioExecutor = self.pool_available.pop(0)
                    self._returned_at.pop(id(result), None)
                    self.logger.debug("Reusing AsyncioExecutor %s", id(result))
                    self.pool_used.append(result)
                    return result
        # Create AsyncioExecutor outside of lock
        # to avoid potentially longer locked periods
        result = AsyncioExecutor(max_workers=self.max_workers)
        result.start()
        self.logger.debug("Creating AsyncioExecutor %s", id(result))
        with self.lock:
            self.pool_used.append(result)
        return result

    def return_executor(self, executor: AsyncioExecutor) -> None:
        """
        Return AsyncioExecutor instance back to the pool of available instances.
        Does not sweep; the GC thread handles stale collection on its own
        schedule.
        :param executor: AsyncioExecutor to return.
        """
        with self.lock:
            if executor not in self.pool_used:
                raise ValueError(f"Returned executor {id(executor)} is not in the pool of used executors")
            self.pool_used.remove(executor)

        # Executor clean up: cancel current tasks and shutdown if not in reuse mode.
        if self.reuse_mode:
            executor.cancel_current_tasks()
        else:
            self.logger.debug("Shutting down: AsyncioExecutor %s", id(executor))
            executor.shutdown()

        if self.reuse_mode:
            with self.lock:
                self.pool_available.append(executor)
                self._returned_at[id(executor)] = monotonic()
                self.logger.debug("Returned to pool: AsyncioExecutor %s pool size: %d",
                                  id(executor), len(self.pool_available))

    def shutdown(self, wait: bool = True) -> None:
        """
        Stop the background GC thread. After this returns, the pool no
        longer reaps idle executors. Idempotent. Executors still held in
        pool_used or pool_available are NOT shut down here; callers that
        want those gone should handle them explicitly.
        """
        gc_thread: Optional[Thread] = None
        with self.lock:
            gc_thread = self._gc_thread
            if gc_thread is None:
                return
            # Clear first to make concurrent shutdown() calls safe.
            self._gc_thread = None

        self._gc_stop_event.set()
        if wait and current_thread() is not gc_thread:
            gc_thread.join()

    def _gc_loop(self) -> None:
        """
        Active GC loop: sweep, then wait for either the configured
        interval or the stop event, whichever comes first. Exits cleanly
        when shutdown() sets the stop event.

        Exceptions from _sweep_once are logged but do not stop the loop,
        so a single bad executor cannot leak the rest of the pool.
        """
        while not self._gc_stop_event.is_set():
            try:
                self._sweep_once()
            except Exception as exc:  # pylint: disable=broad-exception-caught
                sensitive_logger: SensitiveLogger = SensitiveLogger(self.logger)
                sensitive_logger.warning("GC: sweep raised %s; continuing", exc, exc_info=True)
            # Sleep until the next sweep tick or until shutdown is signaled.
            self._gc_stop_event.wait(timeout=self.gc_sweep_interval_seconds)

    def _collect_executors(self, executors: Sequence[AsyncioExecutor]) -> None:
        sensitive_logger: SensitiveLogger = SensitiveLogger(self.logger)
        # Shut each idle executor down, logging any failure without aborting the sweep.
        for executor in executors:
            use_executor: AsyncioExecutor = executor
            executor_id: int = id(use_executor)
            try:
                sensitive_logger.debug("GC: shutting down idle AsyncioExecutor %s", executor_id)
                use_executor.shutdown(wait=True)
            except Exception as exc:  # pylint: disable=broad-exception-caught
                sensitive_logger.warning(
                    "GC: shutdown failed for AsyncioExecutor %s: %s", executor_id, exc, exc_info=True)

    def _sweep_once(self, now: Optional[float] = None) -> None:
        """
        Identify any executors in pool_available whose idle time exceeds
        idle_timeout_seconds, remove them from the pool, and shut them
        down. No-op when not in reuse mode.

        pool_available is FIFO-ordered by return time (oldest at the head),
        so the scan stops at the first non-stale entry.

        Run by the GC thread on its periodic schedule; tests may call it
        directly with a synthetic `now` for deterministic verification.

        :param now: Optional override for the current time, in the same
                    units as time.monotonic(). Intended for tests; production
                    callers should omit this and let it default to
                    time.monotonic().
        """
        if not self.reuse_mode:
            return
        if now is None:
            now = monotonic()
        to_collect: List[AsyncioExecutor] = []
        with self.lock:
            keep_from: int = 0
            prev_returned_at: float = 0.0
            for executor in self.pool_available:
                use_executor: AsyncioExecutor = executor
                executor_id: int = id(use_executor)
                if executor_id not in self._returned_at:
                    # This should never happen, but log this and record executor
                    # as returned at the same time as the previous one - to keep sequence invariant still valid.
                    self.logger.warning(
                        "GC: executor %s in pool_available but missing return timestamp; fixing",
                        executor_id)
                    self._returned_at[executor_id] = prev_returned_at
                returned_at_dict: Dict[int, float] = self._returned_at
                returned_at: float = returned_at_dict.get(executor_id, prev_returned_at)
                if now - returned_at > self.idle_timeout_seconds:
                    to_collect.append(executor)
                    keep_from += 1
                    prev_returned_at = returned_at
                else:
                    break
            if keep_from > 0:
                for executor in self.pool_available[:keep_from]:
                    use_executor: AsyncioExecutor = executor
                    executor_id: int = id(use_executor)
                    self._returned_at.pop(executor_id, None)
                del self.pool_available[:keep_from]
        # Shutdown outside the lock to keep the critical section short.
        self._collect_executors(to_collect)

    def get_threads_metrics(self) -> Dict[str, Any]:
        """
        Get metrics related to threads in the pool of executors:
        for both collections of used and available executors,
        get the total number of executors in this collection "executors",
        the total number of work threads across all executors in this collection "work_threads",
        and the total number of currently running work threads
        across all executors in this collection "threads_running".
        """
        available_copy: List[AsyncioExecutor] = []
        used_copy: List[AsyncioExecutor] = []
        with self.lock:
            available_copy = copy(self.pool_available)
            used_copy = copy(self.pool_used)

        used_threads: int = 0
        used_running: int = 0
        available_threads: int = 0
        available_running: int = 0
        metrics: Tuple[int, int] = (0, 0)
        for executor in used_copy:
            use_executor: AsyncioExecutor = executor
            metrics = use_executor.get_threads_metrics()
            used_threads += metrics[0]
            used_running += metrics[1]
        for executor in available_copy:
            use_executor: AsyncioExecutor = executor
            metrics = use_executor.get_threads_metrics()
            available_threads += metrics[0]
            available_running += metrics[1]
        result_dict: Dict[str, Any] = {
            "used": {
                "executors": len(used_copy),
                "work_threads": used_threads,
                "threads_running": used_running
            },
            "available": {
                "executors": len(available_copy),
                "work_threads": available_threads,
                "threads_running": available_running
            }
        }
        return result_dict

    def dump_tasks_in_used_executors(self, per_loop_timeout_s: float = 2.0) -> Dict[str, Any]:
        """
        Debug helper: snapshot the asyncio tasks currently living on every
        AsyncioExecutor in the pool's "used" list. For each executor, this
        schedules a one-shot coroutine on that executor's event loop that
        enumerates asyncio.all_tasks() and captures each task's name, coro
        qualname, done/cancelled state, and suspended stack. Results are
        collected across loops via run_coroutine_threadsafe.

        If a loop is unresponsive within per_loop_timeout_s -- for example,
        because it is CPU-bound on a synchronous hog and cannot service any
        new callback -- that executor's entry is marked as "unresponsive_timeout"
        rather than blocking indefinitely. An unresponsive loop is itself a
        strong diagnostic signal ("this loop cannot even run our probe").

        Intended for on-demand invocation from a debug endpoint or a signal
        handler while the server is wedged. Do NOT call from performance-
        sensitive paths: it walks every task frame on every used executor.

        :param per_loop_timeout_s: How long to wait for a single loop's
                    probe coroutine to run. Loops that don't respond by
                    then are recorded as unresponsive.
        :return: A dict keyed by str(id(executor)) with per-executor entries
                 describing loop status and (when responsive) the list of
                 tasks with their suspended stacks. See format_task_dump()
                 for a printable rendering.
        """
        result: Dict[str, Any] = {}

        # Snapshot the "used" list under the pool's lock so we don't race
        # with get_executor()/return_executor() while iterating.
        used_snapshot: List[AsyncioExecutor] = []
        with self.lock:
            used_snapshot = list(self.pool_used)

        for executor in used_snapshot:
            use_executor: AsyncioExecutor = executor
            executor_id: int = id(use_executor)
            executor_key: str = str(executor_id)
            loop: AbstractEventLoop = use_executor.get_event_loop()
            if not loop.is_running():
                result[executor_key] = {"loop_state": "not_running", "tasks": []}
                continue

            future: Future = run_coroutine_threadsafe(
                AsyncioExecutorPool._collect_tasks_on_current_loop(), loop)
            try:
                tasks: List[Dict[str, Any]] = future.result(timeout=per_loop_timeout_s)
                result[executor_key] = {"loop_state": "responded", "tasks": tasks}
            except ConcurrentFuturesTimeoutError:
                future.cancel()
                result[executor_key] = {"loop_state": "unresponsive_timeout", "tasks": []}
            except Exception as exc:  # pylint: disable=broad-exception-caught
                result[executor_key] = {
                    "loop_state": "probe_error",
                    "error": f"{type(exc).__name__}: {exc}",
                    "tasks": [],
                }
        return result

    @staticmethod
    async def _collect_tasks_on_current_loop() -> List[Dict[str, Any]]:
        """
        Probe coroutine scheduled onto each target loop. Runs inside that
        loop's context so asyncio.all_tasks() sees every task on it; the
        probe filters itself out of the result.
        """
        me: Optional[Task] = current_task()
        tasks_info: List[Dict[str, Any]] = []
        # Record one entry per task on this loop, skipping the probe task itself.
        for task in all_tasks():
            use_task: Task = task
            if me is not None and use_task is me:
                continue
            coro: Any = use_task.get_coro()
            stack_frames: List[Dict[str, Any]] = []
            # Flatten the task's stack into plain dicts so the result stays serializable.
            for frame in use_task.get_stack():
                use_frame: FrameType = frame
                stack_frames.append({
                    "file": use_frame.f_code.co_filename,
                    "line": use_frame.f_lineno,
                    "func": use_frame.f_code.co_name,
                })
            tasks_info.append({
                "name": use_task.get_name(),
                "coro": getattr(coro, "__qualname__", repr(coro)),
                "done": use_task.done(),
                "cancelled": use_task.cancelled(),
                "stack": stack_frames,
            })
        return tasks_info

    @staticmethod
    # pylint: disable=too-many-locals
    def format_task_dump(dump: Dict[str, Any]) -> str:
        """
        Render the output of dump_tasks_in_used_executors() as a printable
        multi-line string. Useful for logging or writing into a debug HTTP
        response.

        :param dump: A dict returned by dump_tasks_in_used_executors().
        :return: A human-readable multi-line string.
        """
        if not dump:
            return "(no used executors)"
        lines: List[str] = []
        # One block of output per executor, then one line per task it is running.
        for executor_key, entry in dump.items():
            use_executor_key: str = executor_key
            entry_dict: Dict[str, Any] = entry
            loop_state: str = entry_dict.get("loop_state", "unknown")
            task_dicts: List[Dict[str, Any]] = entry_dict.get("tasks", [])
            lines.append(f"== executor {use_executor_key}  loop_state={loop_state}  "
                         f"tasks={len(task_dicts)} ==")
            if loop_state == "probe_error":
                lines.append(f"   probe_error: {entry_dict.get('error')}")
            for one_task_dict in task_dicts:
                task_dict: Dict[str, Any] = one_task_dict
                task_name: str = task_dict.get("name")
                task_coro: str = task_dict.get("coro")
                task_done: str = task_dict.get("done")
                task_cancelled: str = task_dict.get("cancelled")
                lines.append(f"  - name={task_name!r}  coro={task_coro}  "
                             f"done={task_done}  cancelled={task_cancelled}")
                frame_stack: List[Dict[str, Any]] = task_dict.get("stack")
                for frame in frame_stack:
                    frame_dict: Dict[str, Any] = frame
                    frame_file: str = frame_dict.get("file")
                    frame_line: str = frame_dict.get("line")
                    frame_func: str = frame_dict.get("func")
                    lines.append(f"      File \"{frame_file}\", line {frame_line}, in {frame_func}")
        return "\n".join(lines)
