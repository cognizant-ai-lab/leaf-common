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
from asyncio import AbstractEventLoop
from asyncio import Future
from asyncio import Task
from asyncio import current_task
from asyncio import get_running_loop
from asyncio import isfuture
from asyncio import wait as wait_on_tasks
from contextvars import Context
from contextvars import ContextVar
from contextvars import copy_context
from inspect import Parameter
from inspect import Signature
from inspect import isawaitable
from inspect import iscoroutine
from inspect import signature
from types import MappingProxyType
from typing import Any
from typing import Awaitable
from typing import Callable
from typing import ClassVar
from typing import Coroutine
from typing import List
from typing import Optional
from typing import Set
from typing import Tuple
from typing import Union

from leaf_common.asyncio.task_executor import TaskExecutor
from leaf_common.utils.map import Map


class SharedLoopAsyncioExecutor(TaskExecutor):
    """
    Tracks one request's tasks while borrowing the host's running event loop.

    The counterpart to AsyncioExecutor, which owns a thread and the loop on it.
    This variant creates no threads, so it works where threads are unavailable:
    Pyodide in the browser, and transpiled JavaScript. It also runs on native
    asyncio, which is how it is tested.

    Call start() from async code. submit() returns an awaitable Future.
    Synchronous callables run on the loop and must not block. Clean up with
    await cancel_current_tasks() and await ashutdown(); the synchronous
    shutdown(wait=True) refuses to block on pending tasks. This is not a
    drop-in replacement for callers of AsyncToSyncGenerator or the threaded
    executor pool.

    Only work submitted through this executor is owned; callers must await any
    child tasks they spawn from within it. The host loop and its settings,
    including its task factory, are left untouched.

    A host task factory may return any Future-compatible object. Such a result
    need not be an asyncio.Task and need not provide get_name(), get_coro() or
    get_stack(), so ownership requires only the Future API and the Task-only
    methods are guarded and used for reporting alone. Constructing asyncio.Task
    directly would guarantee the type but bypass a factory the host installed
    deliberately, so it is not done.

    Ownership therefore cannot be decided by object identity: a factory
    returning a non-Task Future delegates execution to an inner Task, so the
    tracked object is not the task asyncio reports as current. The owned root
    task is marked in the context each submitted task runs in instead. See
    _OWNING_ROOT and _pending().
    """

    # Identifies the owned root task the current execution descends from.
    #
    # Object identity cannot answer this: a factory returning a non-Task Future
    # delegates to an inner Task, so _tasks holds the wrapper while
    # asyncio.current_task() is the inner Task.
    #
    # The value is a chain of (executor, holder) pairs, appended to rather than
    # overwritten, so an executor used inside another executor's task does not
    # erase the outer entry. Overwriting would allow the outer executor to be
    # drained from inside the inner's task.
    #
    # Each holder is a one-slot list because the context must exist before
    # create_task() returns the task. An empty holder is meaningful: it means
    # execution reaching the guard is the eager first step of the coroutine
    # being scheduled, which is still this executor's work.
    #
    # Child tasks inherit the chain, so an untracked child is judged by whether
    # its owned root is still pending.
    #
    # One ContextVar for the class, never per instance: a Context strongly
    # references every ContextVar set in it, and these executors are per
    # request.
    # The chain is a tuple of (executor, one-slot task holder) pairs, grown by
    # _push_owning_root() and read by _owns_current_execution().
    _OWNING_ROOT: ClassVar[ContextVar[Tuple[Tuple["SharedLoopAsyncioExecutor", List[Future[Any]]], ...]]] = \
        ContextVar("shared_loop_owning_root", default=())

    # pylint: disable=unused-argument
    def __init__(self, max_workers: Optional[int] = None):
        """
        Constructor.

        :param max_workers: Ignored.
                            max_workers is accepted so callers need not branch on executor type.
                            None is the real default, since no worker count is ever used.
        """
        # Accepted for constructor compatibility; no worker threads are created.
        super().__init__()
        # Optional: both stay None until start() binds this executor to a loop.
        self._loop: Optional[AbstractEventLoop] = None
        self._context: Optional[Context] = None
        self._shutdown: bool = False
        # Map is a dict subclass, not an alias, so {} does not satisfy it.
        self._tasks: Map[Future[Any], bool] = Map()
        # Whether this loop's create_task() accepts context=. Probed once on
        # first use. See _create_task_in_context().
        # Optional: None is the "not probed yet" state the probe below tests for.
        self._loop_takes_context: Optional[bool] = None

    # Optional: the docstring's "or None" is the type, now that the
    # TaskExecutor interface says so too.
    def get_event_loop(self) -> Optional[AbstractEventLoop]:
        """
        Return the borrowed loop, or None before start().

        :return: The borrowed loop, or None before start()
        """
        return self._loop

    def start(self) -> None:
        """
        Bind to the running loop and capture this request's ContextVars.
        """
        if self._shutdown:
            raise RuntimeError("Cannot restart an executor after shutdown")
        # The loop this executor borrows for the rest of its life.
        loop: AbstractEventLoop = get_running_loop()
        if self._loop is None:
            self._loop = loop
            self._context = copy_context()
        elif self._loop is not loop:
            raise RuntimeError("Executor must be used on its original event loop")

    def _check_loop(self, *, allow_shutdown: bool = False) -> None:
        """
        Verify the executor is started and called from its own loop.

        :param allow_shutdown: True to permit the check after shutdown
        """
        if self._loop is None:
            raise RuntimeError("Call start() from async code before using the executor")
        if get_running_loop() is not self._loop:
            raise RuntimeError("Executor must be used on its original event loop")
        if self._shutdown and not allow_shutdown:
            raise RuntimeError("Cannot schedule new tasks after shutdown")

    # Callable[[], Any]: context.run() below passes no arguments.
    def initialize(self, init_function: Callable[[], Any]) -> None:
        """
        Run a synchronous initializer in the request context; propagate errors.

        ContextVar changes apply to future submissions, not the calling task.
        Thread-local variables cannot provide request isolation on a shared loop.

        :param init_function: A synchronous no-argument initializer
        """
        self._check_loop()
        result: Any = self._context.run(init_function)
        if isawaitable(result):
            if iscoroutine(result):
                result.close()
            raise TypeError("initialize() requires a synchronous initializer")

    @staticmethod
    def get_function_name(function: Union[Callable[..., Any], Awaitable[Any]],
                          submitter_id: str) -> str:
        """
        Build the same submitter-prefixed task names as leaf-common.

        :param function: The callable or awaitable to name
        :param submitter_id: Prefix for the name; omitted when empty
        :return: The task name
        """
        # Optional: None until one of the two branches below names the function.
        name: Optional[str] = None
        try:
            name = function.__qualname__
        except AttributeError:
            # Callables such as functools.partial carry no __qualname__.
            name = type(function).__name__

        func_name: str = name
        if submitter_id:
            func_name = f"{submitter_id}:{name}"
        return func_name

    # The union is what submit() accepts: anything else raises below.
    def submit(self, submitter_id: str, function: Union[Callable[..., Any], Awaitable[Any]], /,
               *args: Any, **kwargs: Any) -> Future[Any]:
        """
        Schedule a callable or awaitable; return its task, including its result.

        Sync callables run inline when the task runs, never in a worker thread.
        Callable results that are awaitable are awaited as well.

        :param submitter_id: Prefix for the task name
        :param function: The callable or awaitable to run
        :param args: args for the callable
        :param kwargs: keyword args for the callable
        :return: The owned Future for the submitted work
        """
        future: Optional[Future[Any]] = None
        self._check_loop()
        if isawaitable(function):
            if args or kwargs:
                raise TypeError("Arguments cannot be supplied with an awaitable")
            future = self.create_task(function, submitter_id)
            return future

        if not callable(function):
            raise TypeError("submit() requires a callable or awaitable")

        future = self._schedule(self._invoke(function, *args, **kwargs),
                                self.get_function_name(function, submitter_id), False)
        return future

    async def _invoke(self, function: Callable[..., Any], *args: Any, **kwargs: Any) -> Any:
        """
        Call a callable on the loop, awaiting its result when it is awaitable.

        :param function: The callable to invoke
        :param args: args for the callable
        :param kwargs: keyword args for the callable
        :return: The callable's result, awaited if it was awaitable
        """
        result: Any = function(*args, **kwargs)
        if isfuture(result):
            result_future: Future[Any] = result
            if result_future.get_loop() is not self._loop:
                raise ValueError("Awaitable belongs to another event loop")
            if isinstance(result_future, Task):
                raise TypeError("submit() cannot adopt an existing asyncio.Task")
            if not result_future.done():
                raise TypeError("submit() cannot adopt a pending Future; submit the work that completes it instead")

        retval: Any = result
        if isawaitable(result):
            result_awaitable: Awaitable[Any] = result
            retval = await result_awaitable
        return retval

    def create_task(self, awaitable: Awaitable[Any], submitter_id: str,
                    raise_exception: bool = False) -> Future[Any]:
        """
        Schedule an awaitable; optionally report failures to the loop handler.

        Accepts a coroutine, or any awaitable that runs inside the task this
        schedules. Work already being driven elsewhere is rejected: an existing
        Task, or a Future still pending. Everything this executor can be asked
        to drain must be an execution it scheduled, and so must carry the
        ownership marker. Otherwise cleanup called from that execution would go
        unrecognised and wait on itself.

        Awaiting the returned task always propagates its exception, regardless of
        raise_exception. The flag controls reporting of background failures only.

        :param awaitable: The awaitable to schedule
        :param submitter_id: Prefix for the task name
        :param raise_exception: True to report background failures to the loop
        :return: The owned Future for the scheduled work
        """
        self._check_loop()
        if not isawaitable(awaitable):
            raise TypeError("create_task() requires an awaitable")

        # asyncio.isfuture(), not isinstance(), so these checks cover the same
        # structural Future objects the rest of the class accepts. A subclass
        # check would let one through to be scheduled, failing only once
        # _consume() awaited it.
        if isfuture(awaitable):
            if awaitable.get_loop() is not self._loop:
                raise ValueError("Awaitable belongs to another event loop")
            if isinstance(awaitable, Task):
                raise TypeError("create_task() cannot adopt an existing asyncio.Task")
            if not awaitable.done():
                # A pending Future is a handle on work driven elsewhere; a
                # bare Future cannot run a coroutine itself. Wrapping it would
                # make this executor wait on an execution it never scheduled
                # and cannot mark, so an ashutdown() from that execution would
                # deadlock against its own wrapper.
                raise TypeError("create_task() cannot adopt a pending Future; "
                                "submit the work that completes it instead")

        # Use coroutine objects directly so cancellation before the first step
        # cannot leave a nested coroutine unawaited.
        # Optional: None until one of the two branches below supplies one.
        coroutine: Optional[Coroutine[Any, Any, Any]] = None
        if iscoroutine(awaitable):
            coroutine = awaitable
        else:
            coroutine = self._consume(awaitable)

        future: Future[Any] = self._schedule(coroutine,
                                             self.get_function_name(awaitable, submitter_id),
                                             raise_exception)
        return future

    def _create_task_in_context(self, coroutine: Coroutine[Any, Any, Any], name: str,
                                context: Context) -> Future[Any]:
        """
        Schedule a coroutine so it runs in the given context.

        CPython's AbstractEventLoop.create_task takes context=, but this class
        borrows the host's loop, and a hand-written loop need not implement the
        full signature. Pyodide's WebLoop is one such loop, so rejecting
        context= must not break every submission.

        The loop is probed once rather than by catching TypeError: a TypeError
        raised elsewhere in create_task() would be indistinguishable from a
        rejected keyword, and retrying would schedule the work twice.

        :param coroutine: The coroutine to schedule
        :param name: The task name to request
        :param context: The context the task should run in
        :return: Whatever the loop's create_task() produced
        """
        future: Optional[Future[Any]] = None
        if self._loop_takes_context is None:
            self._loop_takes_context = self._takes_context(self._loop.create_task)
            # Optional: get_task_factory() returns None when none is installed.
            task_factory: Optional[Callable[..., Any]] = self._loop.get_task_factory()
            if task_factory is not None:
                self._loop_takes_context = (
                    self._loop_takes_context and self._takes_context(task_factory))
        if self._loop_takes_context:
            future = self._loop.create_task(coroutine, name=name, context=context)
            return future

        # The loop cannot be told which context to use, so enter it here.
        # asyncio.Task snapshots copy_context() at construction when given no
        # context, and that snapshot is taken inside this run(), so the task
        # still receives this context, ownership marker included.
        future = context.run(self._loop.create_task, coroutine, name=name)
        return future

    @staticmethod
    def _takes_context(create_task: Callable[..., Any]) -> bool:
        """
        Report whether a loop's create_task() accepts a context keyword.

        :param create_task: The bound create_task of the loop in use
        :return: True if context= can be passed. A loop whose signature cannot
                 be read is assumed to follow the standard contract, as
                 CPython's own loops do.
        """
        # Optional: None until the signature below is read without raising.
        parameters: Optional[MappingProxyType[str, Parameter]] = None
        try:
            task_signature: Signature = signature(create_task)
            parameters = task_signature.parameters
        except (TypeError, ValueError):
            return True

        if "context" in parameters:
            return True

        # Optional: None until the loop binds it, and stays None when empty.
        parameter: Optional[Parameter] = None
        for parameter in parameters.values():
            use_parameter: Parameter = parameter
            if use_parameter.kind is Parameter.VAR_KEYWORD:
                return True
        return False

    @staticmethod
    async def _consume(awaitable: Awaitable[Any]) -> Any:
        """
        Wrap a non-coroutine awaitable so it can be handed to create_task().

        :param awaitable: The awaitable to await
        :return: Whatever the awaitable produces
        """
        result: Any = await awaitable
        return result

    def _schedule(self, coroutine: Coroutine[Any, Any, Any], name: str,
                  raise_exception: bool) -> Future[Any]:
        """
        Create a task on the host loop and take ownership of it.

        :param coroutine: The coroutine to schedule
        :param name: The task name to request
        :param raise_exception: True to report background failures to the loop
        :return: The Future the host loop's task factory produced
        """
        # The holder is pushed onto the chain before the task exists, so that
        # a host eager task factory -- which runs the coroutine's first step
        # inside create_task() below -- already sees this executor as the owner
        # of what is running. It receives the task itself immediately after.
        # See _OWNING_ROOT.
        root_holder: List[Future[Any]] = []
        context: Context = self._context.copy()
        context.run(self._push_owning_root, SharedLoopAsyncioExecutor._OWNING_ROOT.get(), root_holder)
        future: Optional[Future[Any]] = None
        try:
            # Whatever the host's task factory produced; need not be a Task.
            future = self._create_task_in_context(coroutine, name, context)
        except BaseException:
            coroutine.close()
            raise
        root_holder.append(future)

        # By this point the factory has already scheduled the work. If we
        # cannot own the object it handed back, cancel it rather than let it
        # run untracked and outside shutdown.
        try:
            future = self._track_task(future, raise_exception)
        except BaseException:
            # Only the lookup is guarded. Calling inside the try would also
            # swallow an error raised by cancel() itself.
            # Future.cancel(msg=None) -> bool. Optional: it may not be there.
            if isinstance(future, Future):
                future.cancel()
            raise
        return future

    def _track_task(self, task: Future[Any], raise_exception: bool = False) -> Future[Any]:
        """
        Take ownership of a task on this loop (without changing its context).

        Internal: not part of the TaskExecutor interface, and deliberately not
        public. Ownership is only ever taken of work this executor scheduled
        itself, because the self-cleanup guard has to be able to recognise the
        work that is running. Anything adopted from outside would defeat that:
        it carries no ownership marker, and for a non-Task Future
        asyncio.current_task() reports its inner runner rather than the
        wrapper in _tasks, so cleanup called from that work would wait on the
        caller itself instead of being refused.

        Accepts any Future-compatible object, because a host task factory may
        return one from _schedule(); those carry the marker. See the class
        comment.

        :param task: A Future on this executor's event loop
        :param raise_exception: True to report background failures to the loop
        :return: The same Future, now owned by this executor
        """
        self._check_loop()
        if not isfuture(task) or task.get_loop() is not self._loop:
            raise ValueError("Expected a Future-compatible object on the executor's event loop")
        if task not in self._tasks:
            task.add_done_callback(self.submission_done)
        self._tasks[task] = raise_exception
        return task

    def submission_done(self, task: Future[Any]) -> None:
        """
        Release references and retrieve errors, including unawaited failures.

        :param task: The owned Future that just finished
        """
        report: bool = self._tasks.get(task, False)
        del self._tasks[task]

        if task.cancelled():
            return

        # exception() returns BaseException or None, not Exception: a task can
        # fail with a BaseException, and None is the ordinary success case.
        exception: Optional[BaseException] = task.exception()
        if report and exception is not None:
            self._loop.call_exception_handler({
                "message": f"Executor task failed: {self.get_task_name(task)}",
                "exception": exception,
                "task": task,
            })

    @staticmethod
    def get_task_name(future: Future[Any]) -> str:
        """
        Name a tracked task for reporting, whatever the factory produced.

        get_name() is an asyncio.Task method. A Future-compatible factory
        result need not have it, so fall back to repr().

        :param future: The tracked Future to name
        :return: The task's name, or its repr when it has none
        """
        # Task.get_name() -> str. Optional: a plain Future does not have one.
        name: Optional[str] = None
        if isinstance(future, Task):
            task: Task[Any] = future
            name = task.get_name()
        else:
            name = repr(future)
        return name

    def get_tracked_tasks(self) -> List[Future[Any]]:
        """
        Report the tasks this executor owns, finished ones included.

        Ownership bookkeeping is internal, so callers needing to see it, such
        as a pool rendering a task dump, ask here rather than reading the
        table directly.

        :return: A snapshot list of every Future still tracked by this executor
        """
        return list(self._tasks)

    def is_shutdown(self) -> bool:
        """
        Report whether this executor has stopped accepting new work.

        ashutdown() and shutdown() set this before they do anything that can
        fail or be interrupted, so an owner that sees it set knows the executor
        is unusable regardless of how its cleanup call ended.

        :return: True once shutdown has begun
        """
        return self._shutdown

    def has_pending_tasks(self) -> bool:
        """
        Report whether any owned task is still running.

        Unlike _pending(), this never raises when called from inside an owned
        task, because it is a question a caller may ask from anywhere.

        :return: True if at least one owned task has not finished
        """
        # Optional: None until the loop binds it, and stays None when empty.
        task: Optional[Future[Any]] = None
        for task in self._tasks.keys():
            if not task.done():
                return True
        return False

    def _pending(self) -> List[Future[Any]]:
        """
        Report unfinished owned tasks, refusing to run inside one of them.

        Cleanup that would wait on the execution performing it is rejected.
        The test is whether a still-pending owned task is an ancestor of the
        caller, not merely whether the caller came from this executor. A
        detached child whose owned root has finished is not in the drained set
        and cannot be waited on, so cleanup from it is allowed.

        Two checks are needed, because neither covers every case:

          - The owning root catches work submitted through this executor
            whatever the task factory returned, including a non-Task wrapper
            and that work's children. Since `tasks` holds only this executor's
            pending work, a root from another executor, or one already
            finished, is absent from it. It cannot catch work under a factory
            that discards the context= it is given.
          - The identity check covers that case: a tracked object that is
            itself the running task, which such a factory returns.

        :return: The owned tasks that have not finished
        """
        tasks: List[Future[Any]] = []
        # Optional: None until the loop binds it, and stays None when empty.
        task: Optional[Future[Any]] = None
        for task in self._tasks.keys():
            if not task.done():
                tasks.append(task)
        if self._owns_current_execution(tasks) or current_task() in tasks:
            raise RuntimeError("Await executor cleanup outside its owned tasks")
        return tasks

    def _push_owning_root(self, inherited: Tuple[Tuple["SharedLoopAsyncioExecutor", List[Future[Any]]], ...],
                          holder: List[Future[Any]]) -> None:
        """
        Append this executor's ownership entry to the submitter's chain.

        Must run inside the context being prepared, so the write lands there.
        The chain is passed in rather than read here because each task runs in
        a copy of the context captured at start(), not the submitter's. Without
        carrying it across, a task submitted from inside another task would
        start a fresh chain and lose its ancestry.

        :param inherited: The chain in effect where the submission was made
        :param holder: The one-slot list that will receive the task
        """
        SharedLoopAsyncioExecutor._OWNING_ROOT.set(inherited + ((self, holder),))

    def _owns_current_execution(self, tasks: List[Future[Any]]) -> bool:
        """Report whether the caller is running inside this executor's own work.

        Every entry for this executor is considered, not just the innermost.
        A nested submission appends its own entry, so a descendant may descend
        from several of this executor's tasks at once; draining waits on all of
        them, so any one still pending is enough to refuse. Stopping at the
        first entry missed the case where the nearest root had finished while
        an outer one was still pending and awaiting the caller.

        :param tasks: This executor's unfinished owned tasks
        :return: True if draining those tasks would wait on the caller
        """
        for executor, holder in SharedLoopAsyncioExecutor._OWNING_ROOT.get():
            # An empty holder means create_task() has not returned yet, so this
            # is the eager first step of the coroutine being scheduled. It is
            # ours, even though it is not in `tasks` yet.
            if executor is self and (not holder or holder[0] in tasks):
                return True
        return False

    @staticmethod
    async def _drain(tasks: List[Future[Any]], timeout: Optional[float]) -> None:
        """
        Wait for tasks to finish, raising TimeoutError if any remain.

        :param tasks: The tasks to wait on
        :param timeout: Seconds to wait, or None to wait indefinitely
        """
        if tasks:
            # A tuple unpack carries no annotation, so name the pair and index it.
            waited: Tuple[Set[Future[Any]], Set[Future[Any]]] = await wait_on_tasks(tasks, timeout=timeout)
            pending: Set[Future[Any]] = waited[1]
            if pending:
                raise TimeoutError(f"{len(pending)} executor task(s) did not finish")

    async def cancel_current_tasks(self, timeout: float = 5.0) -> None:
        """
        Cancel and await a snapshot of owned tasks; keep the executor reusable.

        Tasks that ignore cancellation remain tracked if the timeout expires.
        New tasks submitted during cancellation are outside this snapshot.

        :param timeout: Seconds to wait for cancelled tasks to finish
        """
        self._check_loop(allow_shutdown=True)
        # The unfinished tasks this call will cancel and then wait on.
        tasks: List[Future[Any]] = self._pending()
        # Optional: None until the loop binds it, and stays None when empty.
        task: Optional[Future[Any]] = None
        for task in tasks:
            use_task: Future[Any] = task
            use_task.cancel()
        await self._drain(tasks, timeout)

    # Optional: None is the default, meaning wait without a deadline.
    async def ashutdown(self, *, cancel_futures: bool = True, timeout: Optional[float] = None) -> None:
        """
        Reject submissions and await owned tasks without stopping the host loop.

        By default cancel outstanding work. With cancel_futures=False, let it
        finish. A timeout does not drop ownership of unfinished tasks.

        :param cancel_futures: True to cancel outstanding work first
        :param timeout: Seconds to wait for owned tasks, or None to wait
                    indefinitely
        """
        self._check_loop(allow_shutdown=True)
        # The unfinished tasks this call will wait on, cancelled or not.
        tasks: List[Future[Any]] = self._pending()
        self._shutdown = True
        if cancel_futures:
            # Optional: None until the loop binds it, and stays None when empty.
            task: Optional[Future[Any]] = None
            for task in tasks:
                use_task: Future[Any] = task
                use_task.cancel()
        await self._drain(tasks, timeout)

    def shutdown(self, wait: bool = True, *, cancel_futures: bool = False) -> None:
        """
        Nonblocking shutdown; use ashutdown() when pending work must be awaited.

        :param wait: True to raise if owned tasks are still pending
        :param cancel_futures: True to cancel outstanding work
        """
        self._check_loop(allow_shutdown=True)
        # The unfinished tasks that make a blocking shutdown impossible.
        tasks: List[Future[Any]] = self._pending()
        if wait and tasks:
            raise RuntimeError("Cannot block the shared loop; use await executor.ashutdown()")
        self._shutdown = True
        if cancel_futures:
            # Optional: None until the loop binds it, and stays None when empty.
            task: Optional[Future[Any]] = None
            for task in tasks:
                use_task: Future[Any] = task
                use_task.cancel()

    def get_threads_metrics(self) -> Tuple[int, int]:
        """
        This executor creates no threads.

        :return: A (0, 0) tuple, since there are no threads to count
        """
        return 0, 0

    def is_running_in_owned_loop(self) -> bool:
        """
        :return: True if we are running in the executor's event loop.
        """
        running_loop: Optional[AbstractEventLoop] = None
        try:
            running_loop = get_running_loop()
        except RuntimeError:
            # No event loop is running on the current thread
            return False

        in_executor: bool = running_loop is self.get_event_loop()
        return in_executor
