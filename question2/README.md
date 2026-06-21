# Question 2 - Task Executor Extensions

## What this includes

- Configurable retries with exponential backoff + bounded jitter
- Timeout handling with hard process termination for hung tasks
- Additional task type: `file_check`
- Execution summary including retry attempt metrics

## Run

```bash
python -m question2.executor
```

## Configure tasks

Each `TaskConfig` supports:

- `max_retries` (default `0`)
- `backoff_seconds` (default `0.5`)
- `backoff_multiplier` (default `2.0`)
- `backoff_jitter` (default `0.2`)
- `timeout_seconds` (default `10.0`)
- `retry_on_timeout` (default `True`)

## Tests

```bash
pytest question2/tests -q
```

## Concurrent execution for large batches

For higher throughput (for example hundreds of tasks), use the async bounded-concurrency path:

```python
import asyncio

from question2.executor import TaskConfig, TaskExecutor

executor = TaskExecutor()
configs = [
    TaskConfig(task_id=f"job-{i}", task_type="file_check", target="README.md")
    for i in range(500)
]

results = asyncio.run(executor.run_all_concurrent(configs, max_concurrency=10))
print(executor.summary())
```

`max_concurrency=10` is a safe default and can be tuned per environment.

## Real-world 100-item batch example

A sample line-delimited catalog is included at `question2/examples/catalog_100_items.txt`.
You can execute 100 checks concurrently with:

```bash
python -m question2.examples.real_world_batch
```

The script runs 100 `file_check` tasks with `max_concurrency=10` and prints timing plus summary metrics.

## Docker

Build from repository root:

```bash
docker build -f question2/Dockerfile -t question2-executor .
```

Run the executor:

```bash
docker run --rm question2-executor
```

Run tests in Docker:

```bash
docker run --rm --entrypoint python question2-executor -m pytest question2/tests -q
```
