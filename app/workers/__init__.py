import asyncio
import logging
from typing import Callable, Optional
from dataclasses import dataclass, field

logger = logging.getLogger(__name__)


@dataclass
class WorkerConfig:
    max_concurrent: int = 2
    poll_interval: float = 1.0
    retry_attempts: int = 3


class WorkerPool:
    _instance = None

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._initialized = False
        return cls._instance

    def __init__(self, config: Optional[WorkerConfig] = None):
        if self._initialized:
            return

        self.config = config or WorkerConfig()
        self._running = False
        self._workers: list[asyncio.Task] = []
        self._job_processor: Optional[Callable] = None
        self._initialized = True

    def set_job_processor(self, processor: Callable):
        self._job_processor = processor

    async def start(self, worker_count: int = 1):
        if self._running:
            return

        self._running = True

        for i in range(worker_count):
            task = asyncio.create_task(self._worker_loop(f"worker-{i}"))
            self._workers.append(task)

        logger.info(f"Started {worker_count} workers")

    async def stop(self):
        self._running = False

        if self._workers:
            await asyncio.gather(*self._workers, return_exceptions=True)
            self._workers.clear()

        logger.info("Workers stopped")

    async def _worker_loop(self, name: str):
        logger.info(f"{name} started")

        from app.stores.job_queue import job_queue

        while self._running:
            try:
                pending = job_queue.get_pending_jobs(self.config.max_concurrent)

                if not pending:
                    await asyncio.sleep(self.config.poll_interval)
                    continue

                for job in pending:
                    if not self._running:
                        break

                    if self._job_processor:
                        asyncio.create_task(self._job_processor(job))

                    await asyncio.sleep(0.05)

            except Exception as e:
                logger.error(f"Worker {name} error: {e}")
                await asyncio.sleep(1.0)

        logger.info(f"{name} stopped")


worker_pool = WorkerPool()