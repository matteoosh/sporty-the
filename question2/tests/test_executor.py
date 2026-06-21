from __future__ import annotations

from pathlib import Path

from question2.executor import TaskConfig, TaskExecutor, TaskStatus, TaskTimeoutError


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
