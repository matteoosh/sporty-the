# Question 1 - Configuration Conflict Resolver

## What this does

This tool compares staging and production configuration states after merging two source types:

1. JSON config files
2. Environment variable overrides

It reports:

- conflicting keys shared by both environments with different resolved values
- keys present only in staging
- keys present only in production

Sensitive values are masked in all output.

## Install

From repository root:

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## Usage

Run in dry-run mode (print masked report only):

```bash
python -m question1.cli \
  --staging-file question1/examples/staging.json \
  --production-file question1/examples/production.json \
  --dry-run
```

Run and save report to file:

```bash
python -m question1.cli \
  --staging-file question1/examples/staging.json \
  --production-file question1/examples/production.json \
  --output question1_diff.json
```

## Environment variable format

- Prefix with `STAGING_` or `PRODUCTION_`
- Use `__` for nesting

Example:

- `STAGING_DB__HOST=staging-override`
- `PRODUCTION_FEATURE_FLAGS__NEW_CHECKOUT=true`

## Logging

The tool emits JSON logs to stdout for production debugging.

- Normal mode: info-level logs
- `--verbose`: debug-level logs

## Tests

From repository root:

```bash
pytest question1/tests -q
```

## Docker

Build from repository root:

```bash
docker build -f question1/Dockerfile -t question1-resolver .
```

Run with the default dry-run example:

```bash
docker run --rm question1-resolver
```

Run with custom arguments:

```bash
docker run --rm question1-resolver \
  --staging-file question1/examples/staging.json \
  --production-file question1/examples/production.json \
  --output /tmp/diff.json
```

Run tests inside Docker (no local Python setup required):

```bash
docker run --rm --entrypoint python question1-resolver -m pytest question1/tests -q
```
