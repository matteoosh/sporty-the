from __future__ import annotations

import asyncio
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

from question2.executor import (
    TaskConfig,
    TaskExecutor,
    TaskResult,
    TaskStatus,
    TaskTimeoutError,
)


def test_retry_then_success(monkeypatch) -> None:
    executor = TaskExecutor()
    config = TaskConfig(
        task_id="retry-success",
        task_type="file_check",
        target="README.md",
        max_retries=2,
        backoff_seconds=0.01,
    )

    outcomes = [RuntimeError("transient"), {"ok": True}]

    def fake_execute_once(_config: TaskConfig):
        next_outcome = outcomes.pop(0)
        if isinstance(next_outcome, Exception):
            raise next_outcome
        return next_outcome

    monkeypatch.setattr(executor, "_execute_once_with_timeout", fake_execute_once)
    monkeypatch.setattr("question2.executor.time.sleep", lambda _seconds: None)

    result = executor.run_task(config)
    assert result.status == TaskStatus.SUCCESS
    assert result.attempts == 2


def test_timeout_exhausts_retries_and_is_reported(monkeypatch) -> None:
    executor = TaskExecutor()
    config = TaskConfig(
        task_id="timeout",
        task_type="file_check",
        target="README.md",
        max_retries=1,
        backoff_seconds=0.01,
    )

    def always_timeout(_config: TaskConfig):
        raise TaskTimeoutError("deadline exceeded")

    monkeypatch.setattr(executor, "_execute_once_with_timeout", always_timeout)
    monkeypatch.setattr("question2.executor.time.sleep", lambda _seconds: None)

    results = executor.run_all([config])
    summary = executor.summary()

    assert results[0].status == TaskStatus.TIMEOUT
    assert results[0].attempts == 2
    assert summary["by_status"]["timeout"] == 1
    assert summary["total_attempts"] == 2
    assert summary["retried_tasks"] == 1


def test_file_check_task_works_for_present_file(tmp_path: Path) -> None:
    file_path = tmp_path / "payload.txt"
    file_path.write_text("hello world", encoding="utf-8")

    executor = TaskExecutor()
    config = TaskConfig(
        task_id="file-check",
        task_type="file_check",
        target=str(file_path),
        params={"contains": "hello"},
        timeout_seconds=2,
    )

    result = executor.run_task(config)
    assert result.status == TaskStatus.SUCCESS
    assert result.result_data["exists"] is True
    assert result.result_data["contains"] == "hello"


def test_run_all_concurrent_respects_limit_and_order() -> None:
    executor = TaskExecutor()
    lock = threading.Lock()
    active_count = 0
    peak_count = 0

    configs = [
        TaskConfig(task_id=f"task-{index}", task_type="file_check", target="README.md")
        for index in range(12)
    ]

    def fake_run_task(config: TaskConfig) -> TaskResult:
        nonlocal active_count
        nonlocal peak_count
        with lock:
            active_count += 1
            peak_count = max(peak_count, active_count)
        time.sleep(0.02)
        with lock:
            active_count -= 1
        return TaskResult(
            task_id=config.task_id,
            status=TaskStatus.SUCCESS,
            started_at=datetime.now(timezone.utc),
            completed_at=datetime.now(timezone.utc),
            result_data={"ok": True},
            attempts=1,
        )

    executor.run_task = fake_run_task  # type: ignore[method-assign]

    results = asyncio.run(executor.run_all_concurrent(configs, max_concurrency=3))

    assert len(results) == len(configs)
    assert peak_count <= 3
    assert [result.task_id for result in results] == [
        config.task_id for config in configs
    ]
