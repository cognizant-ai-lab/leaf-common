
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
from typing import Optional

from leaf_common.asyncio.asyncio_executor_pool import AsyncioExecutorPool
from leaf_common.asyncio.asyncio_executor_types import AsyncioExecutorTypes
from leaf_common.asyncio.shared_loop_asyncio_executor_pool import SharedLoopAsyncioExecutorPool


class AsyncioExecutorFactory():
    """
    Factory class for executor pools.

    Given a string from AsyncioExecutorTypes, create_pool() dishes out the pool
    that hands out that kind of executor.

    This factory does not build a bare executor. Executors are constructed
    only by their pool, so every executor has an owner that knows how to start
    it, hand it out and tear it down. A caller that wants one asks a pool:

        pool = AsyncioExecutorFactory.create_pool(reuse_mode=False)
        executor = pool.get_executor()      # already started
        ...
        pool.return_executor(executor)      # shuts it down when reuse_mode=False
        pool.shutdown()

    Note that the SHARED_LOOP pool cannot complete cleanup synchronously, since
    its executors run on the caller's own loop. There, retire with
    "await pool.areturn_executor(executor)" instead. See
    shared_loop_asyncio_executor.md.

    A caller needing one long-lived executor, such as a background service,
    makes a pool-of-one with reuse_mode=False. That costs no threads: the
    pool's GC thread exists only when reuse_mode is True.

    The two pool implementations are interchangeable per deployment, not at
    run time. A server process wants the threaded executor; a browser has no
    threads, so it wants the shared-loop one. The choice belongs to whoever
    configures the process, not to the submitting code.

    Two constraints keep this transpilable to JavaScript:

    1. The registry below is a static dict of already-imported classes.
       Resolving an implementation by module name through importlib fails in a
       browser bundle, where the importlib stub uses Node's createRequire.
    2. The type is an explicit argument. This class does not sniff sys.platform
       or probe for a running loop, because platform branching does not
       survive transpilation.
    """

    # pylint: disable=too-many-arguments,too-many-positional-arguments
    @staticmethod
    def create_pool(executor_type: str = AsyncioExecutorTypes.THREADED,
                    reuse_mode: bool = True,
                    *,
                    idle_timeout_seconds: float = AsyncioExecutorPool.DEFAULT_IDLE_TIMEOUT_SECONDS,
                    gc_sweep_interval_seconds: float = AsyncioExecutorPool.DEFAULT_GC_SWEEP_INTERVAL_SECONDS,
                    max_workers: Optional[int] = None) -> Any:
        """
        Create a pool that hands out executors of the requested type.

        The arguments after executor_type are those of AsyncioExecutorPool, and
        are passed through unchanged. The SHARED_LOOP pool accepts all of them
        for compatibility but honors none of them: it has no reuse, no idle
        expiry, no worker threads, and no GC thread to sweep with.

        :param executor_type: One of AsyncioExecutorTypes. Defaults to THREADED,
                    which is what every caller predating this factory got.
        :param reuse_mode: True if requested executor instances are taken from a
                    pool of available ones; False if they are created new and
                    shut down on return. Pass False for a pool-of-one holding a
                    single long-lived executor.
        :param idle_timeout_seconds: Idle time in seconds after which a pooled
                    executor is collected. Only applies when reuse_mode is True.
        :param gc_sweep_interval_seconds: Interval in seconds at which the GC
                    thread looks for stale executors. Only applies when
                    reuse_mode is True.
        :param max_workers: Maximum number of threads per executor.
        :return: A new executor pool of the requested type
        """
        if executor_type == AsyncioExecutorTypes.THREADED:
            return AsyncioExecutorPool(reuse_mode,
                                       idle_timeout_seconds=idle_timeout_seconds,
                                       gc_sweep_interval_seconds=gc_sweep_interval_seconds,
                                       max_workers=max_workers)
        if executor_type == AsyncioExecutorTypes.SHARED_LOOP:
            return SharedLoopAsyncioExecutorPool(reuse_mode,
                                                 idle_timeout_seconds=idle_timeout_seconds,
                                                 gc_sweep_interval_seconds=gc_sweep_interval_seconds,
                                                 max_workers=max_workers)
        raise ValueError(
            f"Unknown executor pool type '{executor_type}'. Expected one of: "
            f"{', '.join(AsyncioExecutorTypes.ASYNCIO_EXECUTOR_TYPES)}")
