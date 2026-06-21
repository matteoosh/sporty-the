# Senior Python Engineer Take-Home

This repository includes complete implementations for:

- **Question 1: Configuration Conflict Resolver**
- **Question 2: Task Executor Extensions**

## Setup

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## Run Question 1

```bash
python -m question1.cli \
  --staging-file question1/examples/staging.json \
  --production-file question1/examples/production.json \
  --dry-run
```

See `question1/README.md` for full usage details.

Docker (Question 1):

```bash
docker build -f question1/Dockerfile -t question1-resolver .
docker run --rm question1-resolver
```

## Run Question 2

```bash
python -m question2.executor
```

See `question2/README.md` for full usage details.

Docker (Question 2):

```bash
docker build -f question2/Dockerfile -t question2-executor .
docker run --rm question2-executor
```

## Tests

```bash
pytest question1/tests question2/tests -q
```
