# Question 1 Decisions

## 1) Supported configuration sources

I supported:

- JSON files (`--staging-file`, `--production-file`) as the baseline source
- Environment variables (`STAGING_...`, `PRODUCTION_...`) as overrides

Why:

- JSON is a practical stand-in for file/API payloads and is easy to validate
- env vars are common in deployment pipelines and containerized environments
- this combination exercises merge logic and precedence clearly

I excluded remote API sources for this submission because they add network failure, auth, and retry concerns that distract from the core merge/conflict behaviors.

## 2) Precedence rules

Rule: **environment variables override JSON files** within each environment.

Reasoning:

- runtime overrides are a common operational requirement
- it supports emergency or per-deployment tuning without modifying files

Alternatives considered:

- file-over-env precedence (rejected: less operational flexibility)
- last-writer-wins across arbitrary source ordering (rejected: less deterministic without strict source ordering conventions)

## 3) Conflict definition

A conflict is when a flattened key path exists in both resolved environment configs and the final values differ.

- Conflict example: `db.host` is `staging-db` in staging and `prod-db` in production
- Not a conflict example: `api.retry_limit` exists only in production; this is classified as environment drift, not a direct key conflict

## 4) Source failure behavior

Behavior: fail fast if a required base source file is unavailable or invalid.

Why:

- partial results can be misleading for infrastructure changes
- for safety, operators should fix source availability before acting on diff output

The CLI exits with a non-zero code and structured error log entries.

## 5) Tradeoffs and limitations

- I implemented nested merge/diff for dictionaries; lists are treated as whole values (replaced, not merged element-wise)
- env var typing is intentionally simple (`true/false/null/int/float/string`)
- remote sources and retry strategies are not included in this version
- conflict policy is value-difference only; semantic conflict policies (for example allowed divergence by key patterns) are out of scope
