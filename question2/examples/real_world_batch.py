from __future__ import annotations

import asyncio
import json
from pathlib import Path
from time import perf_counter

from question2.executor import TaskConfig, TaskExecutor


def _load_items(path: Path) -> list[str]:
    """Load catalog item identifiers from a line-delimited text file."""
    return [
        line.strip() for line in path.read_text(encoding="utf-8").splitlines() if line
    ]


def _build_configs(catalog_path: Path, items: list[str]) -> list[TaskConfig]:
    """Build one file-check task per catalog item for batch validation."""
    return [
        TaskConfig(
            task_id=f"catalog-check-{index:03d}",
            task_type="file_check",
            target=str(catalog_path),
            params={"contains": item},
            max_retries=1,
            timeout_seconds=3,
        )
        for index, item in enumerate(items, start=1)
    ]


def main() -> None:
    """Run a 100-task concurrent batch to simulate realistic load."""
    catalog_path = Path(__file__).with_name("catalog_100_items.txt")
    items = _load_items(catalog_path)
    executor = TaskExecutor()
    configs = _build_configs(catalog_path, items)

    started = perf_counter()
    results = asyncio.run(executor.run_all_concurrent(configs, max_concurrency=10))
    elapsed_seconds = round(perf_counter() - started, 3)

    summary = executor.summary()
    failures = [
        {
            "task_id": result.task_id,
            "status": result.status.value,
            "error": result.error_message,
        }
        for result in results
        if result.status.value != "success"
    ]

    print(
        json.dumps(
            {
                "elapsed_seconds": elapsed_seconds,
                "summary": summary,
                "failure_count": len(failures),
                "sample_failures": failures[:5],
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
