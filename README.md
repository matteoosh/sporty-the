# Senior Python Engineer Take-Home

This repository currently includes a complete implementation for **Question 1: Configuration Conflict Resolver**.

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

## Tests

```bash
pytest question1/tests -q
```
