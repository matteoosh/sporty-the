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
