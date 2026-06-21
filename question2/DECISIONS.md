# Question 2 Decisions

## 1) Retry strategy

I implemented per-task retries using exponential backoff with additive jitter.

- `max_retries` controls how many retries happen after the first attempt
- delay formula: `backoff_seconds * backoff_multiplier^(attempt-1)` plus small jitter

Why this choice:

- exponential backoff reduces pressure on failing dependencies over time
- jitter avoids synchronized retry spikes when many tasks fail together
- per-task configuration gives operators control based on task criticality/cost

Alternatives considered:

- fixed backoff (simpler, but can create retry storms)
- global-only retry policy (easier operations, but less flexible)

## 2) Timeout handling approach

I execute each attempt in a separate process and `join()` with `timeout_seconds`.
If the process is still alive after timeout, it is terminated and surfaced as `TaskStatus.TIMEOUT`.

Tradeoffs:

- strong interruption behavior: hanging attempts are forcefully stopped
- clear separation of timeout vs normal failure status
- higher overhead than in-process/thread execution due to process startup cost

## 3) Additional task type

I added `file_check`.

- validates that a file exists
- optionally validates that file content contains expected text

Why this type:

- realistic operational check (deployment artifacts/config files)
- demonstrates framework extensibility with a second registered task class

## 4) Sequential vs concurrency

I kept `run_all` sequential for predictable default behavior and added an optional concurrent path: `run_all_concurrent`.

Concurrent design:

- `AsyncTaskManager` is an async context manager that schedules work with `asyncio`
- concurrency is bounded by a semaphore (`max_concurrency`, default `10`)
- each task run is dispatched via `asyncio.to_thread(...)`
- result ordering is preserved to match input order

Why:

- default path stays simple for operators and debugging
- concurrent path provides a practical answer for large batches (for example 500 tasks)
- bounded parallelism avoids unbounded resource contention

## 5) Behavior after retry exhaustion

If all attempts fail:

- non-timeout failures return `TaskStatus.FAILED`
- timeout failures return `TaskStatus.TIMEOUT`
- `TaskResult.attempts` records total attempts made
- logs include per-attempt starts, failures/timeouts, and retry scheduling

Operators also see retry effects in `summary()` via `total_attempts` and `retried_tasks`.

## 6) Simplifications and production risks

- no task-level circuit breaker or global rate limiting
- no persistent retry state across process crashes
- no concurrent task scheduling for high-throughput workloads
- subprocess model assumes task configs are serializable and process startup overhead is acceptable

At large scale (for example 500+ tasks), this sequential scheduler and per-attempt process startup would become a bottleneck.
