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
from typing import Any
from typing import Callable
from typing import Dict
from typing import List
from typing import Optional

from asyncio import AbstractEventLoop
from asyncio import Future
from asyncio import Task

from types import FrameType

from leaf_common.asyncio.shared_loop_asyncio_executor import SharedLoopAsyncioExecutor


class SharedLoopAsyncioExecutorPool:
    """
    Creates a new shared-loop executor for every acquisition; never reuses one.

    Mirrors the surface of AsyncioExecutorPool so callers can hold either, but
    provides no reuse, idle expiry, worker pool or GC thread. Every acquisition
    builds a fresh SharedLoopAsyncioExecutor on the running loop.

    Returning an executor differs from the native pool.
    AsyncioExecutorPool.return_executor() shuts the executor down with
    wait=True, joining its thread, so the work is finished when that call
    returns. Here there is no thread to join and the executor runs on the
    caller's own loop, so a synchronous method cannot drain it; blocking would
    make the loop wait on itself. Two paths follow:

      - await areturn_executor(executor) is the complete one. It awaits
        ashutdown() and only then gives up ownership.
      - return_executor(executor) requests cancellation and returns at once.
        The pool keeps ownership until the tasks actually end, so a task that
        catches CancelledError and continues stays visible in
        get_threads_metrics() and dump_tasks_in_used_executors() rather than
        disappearing. Such an executor is "retiring"; await ashutdown() drains
        any that remain.

    All operations on active executors must run on their host event loop.
    """

    DEFAULT_IDLE_TIMEOUT_SECONDS: float = 180.0
    DEFAULT_GC_SWEEP_INTERVAL_SECONDS: float = 30.0

    # reuse_mode is accepted for signature parity with AsyncioExecutorPool;
    # this pool never reuses an executor. See the class comment.
    # pylint: disable=unused-argument
    def __init__(self, reuse_mode: bool = True, *,
                 idle_timeout_seconds: float = DEFAULT_IDLE_TIMEOUT_SECONDS,
                 gc_sweep_interval_seconds: float = DEFAULT_GC_SWEEP_INTERVAL_SECONDS,
                 max_workers: Optional[int] = None):
        """
        Constructor.

        :param reuse_mode: Ignored; this pool never reuses an executor
        :param idle_timeout_seconds: Stored for compatibility; unused
        :param gc_sweep_interval_seconds: Stored for compatibility; unused
        :param max_workers: Passed to each new executor, which ignores it
        """
        # Accept native pool options for import-level compatibility. There is
        # deliberately no reuse, idle expiry, worker pool, or cleanup thread.
        self.reuse_mode: bool = False
        self.idle_timeout_seconds: float = idle_timeout_seconds
        self.gc_sweep_interval_seconds: float = gc_sweep_interval_seconds
        # Optional: None is the real default, and is what reaches the executor.
        self.max_workers: Optional[int] = max_workers
        self.pool_used: List[SharedLoopAsyncioExecutor] = []
        self.pool_available: List[SharedLoopAsyncioExecutor] = []

        # Executors that have been returned but whose tasks have not finished.
        # Still owned by the pool: reported by metrics and task dumps, and
        # drained by ashutdown(). See the module comment.
        self.pool_retiring: List[SharedLoopAsyncioExecutor] = []

    def get_executor(self) -> SharedLoopAsyncioExecutor:
        """
        Return a fresh, started executor bound to the currently running loop.

        :return: A new SharedLoopAsyncioExecutor, already started
        """
        self._prune_retired()
        executor: SharedLoopAsyncioExecutor = SharedLoopAsyncioExecutor(max_workers=self.max_workers)
        executor.start()
        self.pool_used.append(executor)
        return executor

    def return_executor(self, executor: SharedLoopAsyncioExecutor) -> None:
        """
        Request cancellation and retire an executor without blocking.

        Ownership is KEPT until the executor's tasks actually end, so a task
        that catches CancelledError stays visible in metrics and task dumps.
        This method does NOT guarantee cleanup has completed on return; use
        await areturn_executor() when that guarantee is needed.

        A foreign or already returned executor is an error, matching the
        native pool contract.

        :param executor: The executor to retire
        """
        self._check_owned(executor)
        executor.shutdown(wait=False, cancel_futures=True)
        self.pool_used.remove(executor)
        if executor.has_pending_tasks():
            self.pool_retiring.append(executor)

    # Optional: None is the documented "wait indefinitely" value.
    async def areturn_executor(self, executor: SharedLoopAsyncioExecutor,
                               timeout: Optional[float] = None) -> None:
        """
        Retire an executor and await its cleanup. The complete path.

        The executor keeps whatever ownership it already had until cleanup
        resolves one way or the other, and only then moves:

          - Drained: the pool gives up ownership entirely.
          - Cleanup began but did not finish: the executor becomes retiring and
            the error is re-raised. ashutdown() sets the executor's shutdown
            flag before it awaits anything, so an executor that reports itself
            shut down is unusable and must not be left checked out, whether the
            wait timed out, the awaiting task was cancelled, or anything else
            went wrong. Await ashutdown() or call this again to finish the job.
          - Cleanup never began: ownership is left unchanged. ashutdown()
            refuses to run when called from one of the executor's own tasks,
            and that executor remains usable, so it stays checked out rather
            than being retired and then pruned once the calling task ends.

        The two cases are distinguished by asking the executor, not by the type
        of the error, so an unanticipated path cannot leave an unusable
        executor checked out where neither ashutdown() nor shutdown() sees it.

        :param executor: The executor to retire
        :param timeout: Seconds to wait for owned tasks, or None to wait
                    indefinitely
        """
        if executor not in self.pool_used and executor not in self.pool_retiring:
            raise ValueError(f"Returned executor {id(executor)} is not in the pool of used executors")

        drained: bool = False
        try:
            await executor.ashutdown(cancel_futures=True, timeout=timeout)
            drained = True
        finally:
            if drained:
                self._release(executor)
            elif executor.is_shutdown():
                self._retire(executor)

    def shutdown(self, wait: bool = True) -> None:
        """
        Shut the pool down. There is no GC thread to stop.

        Like leaf-common's pool.shutdown(), this does not close executors that
        are still checked out; return those individually.

        :param wait: True to require that no retiring executor is still
                    working. This pool cannot block the shared loop, so the
                    requirement raises rather than waits, as
                    SharedLoopAsyncioExecutor.shutdown(wait=True) does. Pass
                    False to skip the check.
        """
        self._prune_retired()
        if wait and self.pool_retiring:
            raise RuntimeError(f"Cannot block the shared loop to drain "
                               f"{len(self.pool_retiring)} retiring executor(s); "
                               f"use await pool.ashutdown()")

    # Optional: None is the documented "wait indefinitely" value.
    async def ashutdown(self, timeout: Optional[float] = None) -> None:
        """
        Drain every retiring executor, then give up ownership of them.

        Executors still checked out are left alone, as in shutdown(). An
        executor whose tasks outlast the timeout stays retiring.

        :param timeout: Seconds to wait for each retiring executor's tasks, or
                    None to wait indefinitely
        """
        # One pass per retiring executor; None until the loop binds one.
        executor: Optional[SharedLoopAsyncioExecutor] = None
        for executor in list(self.pool_retiring):
            await executor.ashutdown(cancel_futures=True, timeout=timeout)
            self._release(executor)

    def get_threads_metrics(self) -> Dict[str, Dict[str, int]]:
        """
        Report pool occupancy, with zero worker threads throughout.

        The native "used" and "available" buckets are joined by "retiring", so
        an executor that was returned while still running is counted rather
        than silently dropped.

        :return: A dict of bucket name to counts
        """
        self._prune_retired()
        return {
            "used": {
                "executors": len(self.pool_used),
                "work_threads": 0,
                "threads_running": 0
            },
            "available": {
                "executors": 0,
                "work_threads": 0,
                "threads_running": 0
            },
            "retiring": {
                "executors": len(self.pool_retiring),
                "work_threads": 0,
                "threads_running": 0
            },
        }

    # per_loop_timeout_s is accepted for signature parity; there is no
    # cross-thread probe here that could time out.
    # pylint: disable=unused-argument
    def dump_tasks_in_used_executors(self, per_loop_timeout_s: float = 2.0) -> Dict[str, Any]:
        """
        Snapshot owned tasks directly; no cross-thread probe or timeout needed.

        Covers retiring executors as well as used ones, each marked with
        "retiring", since a returned-but-still-running executor is exactly what
        a caller reaches for this method to find.

        :param per_loop_timeout_s: Ignored. See the comment above.
        :return: A dict keyed by str(id(executor)) describing each executor
        """
        self._prune_retired()
        result: Dict[str, Any] = {}
        # One entry per owned executor; None until the loop binds one.
        all_executors: List[SharedLoopAsyncioExecutor] = list(self.pool_used)
        all_executors.extend(self.pool_retiring)
        executor: Optional[SharedLoopAsyncioExecutor] = None
        for executor in all_executors:
            tasks: List[Dict[str, Any]] = []
            # These executors share one loop: all_tasks() would incorrectly
            # attribute other requests' tasks to every executor.
            # None until the loop binds a task, and stays None when empty.
            task: Optional[Future[Any]] = None
            for task in executor.get_tracked_tasks():
                tasks.append({
                    "name": SharedLoopAsyncioExecutor.get_task_name(task),
                    "coro": self._describe_coro(task),
                    "done": task.done(),
                    "cancelled": task.cancelled(),
                    "stack": self._describe_stack(task),
                })
            # get_event_loop() is Optional, and a dump must not raise: an
            # executor with no loop yet has none running.
            loop: Optional[AbstractEventLoop] = executor.get_event_loop()
            state: str = "responded" if loop is not None and loop.is_running() else "not_running"
            result[str(id(executor))] = {
                "loop_state": state,
                "retiring": executor in self.pool_retiring,
                "tasks": tasks,
            }
        return result

    @staticmethod
    def _describe_coro(task: Future[Any]) -> str:
        """
        Describe what a tracked task is running, whatever the factory made.

        get_coro() is an asyncio.Task method; a Future-compatible factory
        result need not have it. See the SharedLoopAsyncioExecutor class
        comment.

        :param task: The tracked Future to describe
        :return: The coroutine's qualified name, or the task's repr
        """
        # Only the lookup is guarded, so an AttributeError from inside
        # get_coro() is not mistaken for the method being absent.
        # Task.get_coro() -> Coroutine or Generator. Optional: a plain
        # Future does not have one.
        get_coro: Optional[Callable[[], Any]] = None
        try:
            get_coro = task.get_coro
        except AttributeError:
            get_coro = None
        if not callable(get_coro):
            return repr(task)
        coro: Any = get_coro()
        try:
            return coro.__qualname__
        except AttributeError:
            return repr(coro)

    @staticmethod
    def _describe_stack(future: Future[Any]) -> List[Dict[str, Any]]:
        """
        Render a tracked Future's suspended stack, when it can provide one.

        get_stack() is an asyncio.Task method; a Future-compatible factory
        result need not have it, in which case there is no stack to show.

        :param future: The tracked Future to describe
        :return: One dict per stack frame, or an empty list
        """
        # Task.get_stack(*, limit=None) -> List[FrameType]. Optional: a
        # plain Future does not have one.
        task_frames: Optional[List[FrameType]] = None
        if isinstance(future, Task):
            task: Task[Any] = future
            task_frames = task.get_stack()

        if task_frames is None:
            return []

        frames: List[Dict[str, Any]] = []
        # One entry per suspended frame, outermost first, as get_stack() returns them.
        frame: Optional[FrameType] = None
        for frame in task_frames:
            one_frame: FrameType = frame
            frames.append({"file": one_frame.f_code.co_filename,
                           "line": one_frame.f_lineno,
                           "func": one_frame.f_code.co_name})
        return frames

    def _check_owned(self, executor: SharedLoopAsyncioExecutor) -> None:
        """
        Verify this pool handed the executor out and has not taken it back.

        :param executor: The executor to check
        """
        if executor not in self.pool_used:
            raise ValueError(f"Returned executor {id(executor)} is not in the pool of used executors")

    def _retire(self, executor: SharedLoopAsyncioExecutor) -> None:
        """
        Move a checked-out executor to the retiring list.

        Idempotent, so a retry of areturn_executor() on an already retiring
        executor leaves it where it is.

        :param executor: The executor to retire
        """
        if executor in self.pool_used:
            self.pool_used.remove(executor)
        if executor not in self.pool_retiring:
            self.pool_retiring.append(executor)

    def _release(self, executor: SharedLoopAsyncioExecutor) -> None:
        """
        Give up ownership of an executor whose cleanup is finished.

        Covers both lists, since a drained executor may never have been
        retired at all.

        :param executor: The executor to forget
        """
        if executor in self.pool_used:
            self.pool_used.remove(executor)
        if executor in self.pool_retiring:
            self.pool_retiring.remove(executor)

    def _prune_retired(self) -> None:
        """
        Forget every retiring executor whose tasks have all finished.

        Called from the public methods rather than on a timer, since this pool
        has no GC thread and the shared loop gives us no other tick.
        """
        # One pass per retiring executor; None until the loop binds one.
        executor: Optional[SharedLoopAsyncioExecutor] = None
        for executor in list(self.pool_retiring):
            if not executor.has_pending_tasks():
                self.pool_retiring.remove(executor)

    @staticmethod
    def format_task_dump(dump: Dict[str, Any]) -> str:
        """
        Render a task snapshot without importing the threaded implementation.

        :param dump: A snapshot from dump_tasks_in_used_executors()
        :return: A human-readable multi-line rendering of the snapshot
        """
        if not dump:
            return "(no used executors)"
        lines: List[str] = []
        # Keys rather than items(): a tuple unpack carries no annotation.
        key: Optional[str] = None
        for key in dump.keys():
            entry: Dict[str, Any] = dump.get(key, {})
            tasks: List[Dict[str, Any]] = entry.get("tasks", [])
            lines.append(f"== executor {key}  loop_state={entry.get('loop_state', 'unknown')}  "
                         f"tasks={len(tasks)} ==")
            if entry.get("loop_state") == "probe_error":
                lines.append(f"   probe_error: {entry.get('error')}")
            # One line per task, then one per frame of its stack.
            task: Optional[Dict[str, Any]] = None
            for task in tasks:
                lines.append(f"  - name={task['name']!r}  coro={task['coro']}  "
                             f"done={task['done']}  cancelled={task['cancelled']}")
                frame: Optional[Dict[str, Any]] = None
                for frame in task.get("stack", []):
                    lines.append(f"      File \"{frame['file']}\", "
                                 f"line {frame['line']}, in {frame['func']}")
        joined: str = "\n".join(lines)
        return joined
