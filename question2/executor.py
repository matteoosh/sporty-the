"""
Task Executor Framework
-----------------------
A framework for running operational tasks with logging and error
handling.
YOUR TASK: Extend this framework to support:
1. Configurable retry logic
2. Timeout handling for slow tasks
3. Additional task type(s) of your choosing
You MAY modify existing code if you justify the changes in
DECISIONS.md.
You MUST follow the existing patterns unless you justify diverging.
"""

from __future__ import annotations

import abc
import asyncio
import json
import logging
import multiprocessing as mp
import os
import random
import sys
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any

# ============================================================================
# Logging Setup (DO NOT MODIFY)
# ============================================================================


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        """Serialize log records as JSON with optional task context."""
        log_entry = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "message": record.getMessage(),
            "logger": record.name,
        }
        if hasattr(record, "task_id"):
            log_entry["task_id"] = record.task_id
        if record.exc_info:
            log_entry["exception"] = self.formatException(record.exc_info)
        return json.dumps(log_entry)


def setup_logging(level: int = logging.INFO) -> logging.Logger:
    """Configure and return the task executor logger instance."""
    logger = logging.getLogger("task_executor")
    logger.setLevel(level)
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter())
    logger.addHandler(handler)
    return logger


# ============================================================================
# Core Data Structures
# ============================================================================


class TaskStatus(Enum):
    PENDING = "pending"
    RUNNING = "running"
    SUCCESS = "success"
    FAILED = "failed"
    TIMEOUT = "timeout"


@dataclass
class TaskResult:
    task_id: str
    status: TaskStatus
    started_at: datetime
    completed_at: datetime | None = None
    result_data: dict[str, Any] = field(default_factory=dict)
    error_message: str | None = None
    attempts: int = 1


@dataclass
class TaskConfig:
    """Configuration for a single task execution request."""

    task_id: str
    task_type: str
    target: str
    params: dict[str, Any] = field(default_factory=dict)
    max_retries: int = 0
    backoff_seconds: float = 0.5
    backoff_multiplier: float = 2.0
    backoff_jitter: float = 0.2
    timeout_seconds: float = 10.0
    retry_on_timeout: bool = True


# ============================================================================
# Task Interface and Registry
# ============================================================================


class BaseTask(abc.ABC):
    """
    Abstract base class for all task types.
    Implementations must:
    - Be registered via @register_task decorator
    - Implement execute() method
    - Return result data as dict (or raise exception on failure)
    """

    def __init__(self, config: TaskConfig, logger: logging.Logger):
        self.config = config
        self.logger = logging.LoggerAdapter(logger, {"task_id": config.task_id})

    @abc.abstractmethod
    def execute(self) -> dict[str, Any]:
        """Execute the task and return result data."""

    def validate(self) -> bool:
        """Override to add task-specific validation."""
        return True


_task_registry: dict[str, type[BaseTask]] = {}


def register_task(task_type: str):
    """Decorator to register a task implementation."""

    def decorator(cls: type[BaseTask]) -> type[BaseTask]:
        if task_type in _task_registry:
            raise ValueError(f"Task type '{task_type}' already registered")
        _task_registry[task_type] = cls
        return cls

    return decorator


def get_task_class(task_type: str) -> type[BaseTask]:
    """Resolve a task implementation class from the registry."""
    if task_type not in _task_registry:
        raise ValueError(f"Unknown task type: {task_type}")
    return _task_registry[task_type]


# ============================================================================
# Example Task Implementations
# ============================================================================


@register_task("http_check")
class HttpCheckTask(BaseTask):
    """
    Performs an HTTP health check against a target URL.
    Expected params:
    - expected_status: int (default 200)
    - method: str (default "GET")
    """

    def execute(self) -> dict[str, Any]:
        import urllib.error
        import urllib.request

        target = self.config.target
        expected = self.config.params.get("expected_status", 200)
        method = self.config.params.get("method", "GET")
        self.logger.info(f"Checking {method} {target}")
        request = urllib.request.Request(target, method=method)
        try:
            with urllib.request.urlopen(request, timeout=10) as response:
                actual_status = response.status
        except urllib.error.HTTPError as exc:
            actual_status = exc.code
        except urllib.error.URLError as exc:
            raise RuntimeError(f"Connection failed: {exc.reason}") from exc
        if actual_status != expected:
            raise RuntimeError(
                f"Status mismatch: expected {expected}, got {actual_status}"
            )
        return {"url": target, "status_code": actual_status, "healthy": True}


@register_task("file_check")
class FileCheckTask(BaseTask):
    """Validates file presence and optional content substring check."""

    def validate(self) -> bool:
        """Ensure the task has a non-empty filesystem target path."""
        if not self.config.target:
            return False
        return True

    def execute(self) -> dict[str, Any]:
        """Check file existence and optional required content substring."""
        must_contain = self.config.params.get("contains")
        file_path = self.config.target
        if not os.path.exists(file_path):
            raise RuntimeError(f"File not found: {file_path}")

        file_size = os.path.getsize(file_path)
        payload: dict[str, Any] = {
            "path": file_path,
            "exists": True,
            "size_bytes": file_size,
        }

        if must_contain is not None:
            with open(file_path, "r", encoding="utf-8") as file_obj:
                content = file_obj.read()
            if must_contain not in content:
                raise RuntimeError(
                    f"File '{file_path}' does not contain expected text '{must_contain}'"
                )
            payload["contains"] = must_contain

        return payload


class TaskTimeoutError(RuntimeError):
    """Raised when a task exceeds its configured timeout."""


def _run_task_in_subprocess(config: TaskConfig, queue: mp.Queue) -> None:
    """Execute a task in a child process and send its outcome through a queue."""
    try:
        logger = setup_logging()
        task_class = get_task_class(config.task_type)
        task = task_class(config, logger)
        if not task.validate():
            raise ValueError(f"Task validation failed: {config.task_id}")
        result_data = task.execute()
        queue.put({"ok": True, "result_data": result_data})
    except Exception as exc:  # pragma: no cover - exercised via parent process tests
        queue.put(
            {
                "ok": False,
                "error_message": str(exc),
                "error_type": type(exc).__name__,
            }
        )


# ============================================================================
# Task Executor
# ============================================================================


class TaskExecutor:
    """Executes tasks with retry and timeout handling."""

    def __init__(self, logger: logging.Logger | None = None):
        """Create an executor with shared logging and result storage."""
        self.logger = logger or setup_logging()
        self.results: list[TaskResult] = []

    def _validate_config(self, config: TaskConfig) -> None:
        """Validate retry/backoff/timeout numeric settings before execution."""
        if config.max_retries < 0:
            raise ValueError("max_retries must be >= 0")
        if config.backoff_seconds < 0:
            raise ValueError("backoff_seconds must be >= 0")
        if config.backoff_multiplier < 1:
            raise ValueError("backoff_multiplier must be >= 1")
        if config.backoff_jitter < 0:
            raise ValueError("backoff_jitter must be >= 0")
        if config.timeout_seconds <= 0:
            raise ValueError("timeout_seconds must be > 0")

    def _compute_backoff(self, config: TaskConfig, attempt: int) -> float:
        """Compute exponential backoff delay with bounded additive jitter."""
        base_delay = config.backoff_seconds * (
            config.backoff_multiplier ** (attempt - 1)
        )
        jitter = random.uniform(0, base_delay * config.backoff_jitter)
        return base_delay + jitter

    def _execute_once_with_timeout(self, config: TaskConfig) -> dict[str, Any]:
        """Run one task attempt in a subprocess and enforce timeout."""
        queue: mp.Queue = mp.Queue(maxsize=1)
        process = mp.Process(target=_run_task_in_subprocess, args=(config, queue))
        process.start()
        process.join(timeout=config.timeout_seconds)

        if process.is_alive():
            process.terminate()
            process.join()
            raise TaskTimeoutError(
                f"Task exceeded timeout after {config.timeout_seconds:.2f}s"
            )

        if queue.empty():
            raise RuntimeError("Task exited without reporting a result")

        outcome = queue.get()
        if outcome["ok"]:
            return outcome["result_data"]
        raise RuntimeError(f"{outcome['error_type']}: {outcome['error_message']}")

    def run_task(self, config: TaskConfig) -> TaskResult:
        """Execute one task with retries/backoff and timeout protection."""
        self._validate_config(config)
        started_at = datetime.now(timezone.utc)

        attempts_allowed = config.max_retries + 1
        attempts_used = 0
        terminal_status = TaskStatus.FAILED
        last_error: str | None = None

        for attempt in range(1, attempts_allowed + 1):
            attempts_used = attempt
            self.logger.info(
                f"Starting task: {config.task_id} (attempt {attempt}/{attempts_allowed})"
            )
            try:
                result_data = self._execute_once_with_timeout(config)
                return TaskResult(
                    task_id=config.task_id,
                    status=TaskStatus.SUCCESS,
                    started_at=started_at,
                    completed_at=datetime.now(timezone.utc),
                    result_data=result_data,
                    attempts=attempt,
                )
            except TaskTimeoutError as exc:
                terminal_status = TaskStatus.TIMEOUT
                last_error = str(exc)
                should_retry = attempt < attempts_allowed and config.retry_on_timeout
                self.logger.error(f"Task timeout: {config.task_id} - {exc}")
            except Exception as exc:
                terminal_status = TaskStatus.FAILED
                last_error = str(exc)
                should_retry = attempt < attempts_allowed
                self.logger.error(f"Task failed: {config.task_id} - {exc}")

            if should_retry:
                backoff_delay = self._compute_backoff(config, attempt)
                self.logger.info(
                    f"Retry scheduled for {config.task_id} in {backoff_delay:.2f}s "
                    f"(next attempt {attempt + 1}/{attempts_allowed})"
                )
                time.sleep(backoff_delay)

        return TaskResult(
            task_id=config.task_id,
            status=terminal_status,
            started_at=started_at,
            completed_at=datetime.now(timezone.utc),
            error_message=last_error,
            attempts=attempts_used,
        )

    def run_all(self, configs: list[TaskConfig]) -> list[TaskResult]:
        """Execute tasks sequentially and always continue after failures."""
        self.results = []
        for config in configs:
            result = self.run_task(config)
            self.results.append(result)
        return self.results

    async def run_all_concurrent(
        self, configs: list[TaskConfig], max_concurrency: int = 10
    ) -> list[TaskResult]:
        """Execute tasks concurrently with bounded parallelism."""
        async with AsyncTaskManager(self, max_concurrency=max_concurrency) as manager:
            self.results = await manager.run_all(configs)
        return self.results

    def summary(self) -> dict[str, Any]:
        """Return aggregate task status and retry attempt statistics."""
        total = len(self.results)
        by_status: dict[str, int] = {}
        total_attempts = 0
        retried_tasks = 0

        for result in self.results:
            status = result.status.value
            by_status[status] = by_status.get(status, 0) + 1
            total_attempts += result.attempts
            if result.attempts > 1:
                retried_tasks += 1

        return {
            "total": total,
            "by_status": by_status,
            "success_rate": by_status.get("success", 0) / total if total else 0,
            "total_attempts": total_attempts,
            "retried_tasks": retried_tasks,
        }


class AsyncTaskManager:
    """Async context manager for bounded concurrent task execution."""

    def __init__(self, executor: TaskExecutor, max_concurrency: int = 10):
        """Initialize bounded async orchestration for task execution."""
        if max_concurrency < 1:
            raise ValueError("max_concurrency must be >= 1")
        self.executor = executor
        self.semaphore = asyncio.Semaphore(max_concurrency)

    async def __aenter__(self) -> AsyncTaskManager:
        """Enter async context manager scope."""
        return self

    async def __aexit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        """Exit async context manager scope."""
        return None

    async def _run_one(
        self,
        index: int,
        config: TaskConfig,
    ) -> tuple[int, TaskResult]:
        """Execute one task under semaphore control and keep its index."""
        async with self.semaphore:
            result = await asyncio.to_thread(self.executor.run_task, config)
            return index, result

    async def run_all(self, configs: list[TaskConfig]) -> list[TaskResult]:
        """Run all tasks concurrently and return results in input order."""
        indexed_results = await asyncio.gather(
            *(
                asyncio.create_task(self._run_one(index, config))
                for index, config in enumerate(configs)
            )
        )
        indexed_results.sort(key=lambda item: item[0])
        return [result for _, result in indexed_results]


# ============================================================================
# CLI Entry Point (OPTIONAL TO MODIFY)
# ============================================================================

if __name__ == "__main__":
    executor = TaskExecutor()

    test_configs = [
        TaskConfig(
            task_id="check-google",
            task_type="http_check",
            target="https://www.google.com",
            params={"expected_status": 200},
            max_retries=2,
            timeout_seconds=5,
        ),
        TaskConfig(
            task_id="check-readme",
            task_type="file_check",
            target="README.md",
            params={"contains": "Question 1"},
            max_retries=1,
            timeout_seconds=3,
        ),
    ]

    executor.run_all(test_configs)
    print(json.dumps(executor.summary(), indent=2))
