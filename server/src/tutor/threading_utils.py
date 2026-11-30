"""Run a model on exactly one dedicated thread (MLX / ONNX / torch are not thread-hopping safe)."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor


class SingleThreadModel[T]:
    def __init__(self, name: str, loader: Callable[[], T]) -> None:
        self._pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix=name)
        self._model: Future[T] = self._pool.submit(loader)

    def wait_loaded(self) -> T:
        return self._model.result()

    async def call[R](self, fn: Callable[[T], R]) -> R:
        loop = asyncio.get_running_loop()
        return await loop.run_in_executor(self._pool, lambda: fn(self._model.result()))

    def submit[R](self, fn: Callable[[T], R]) -> Future[R]:
        """Schedule on the model thread without awaiting (used by streaming producers)."""
        return self._pool.submit(lambda: fn(self._model.result()))

    def shutdown(self) -> None:
        self._pool.shutdown(wait=False, cancel_futures=True)
