from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from question1.resolver import build_logger, mask_sensitive_data, resolve_configuration


def parse_args() -> argparse.Namespace:
    """Parse command-line flags for the configuration resolver."""
    parser = argparse.ArgumentParser(
        description="Resolve and compare staging/production configurations."
    )
    parser.add_argument("--staging-file", required=True, type=Path)
    parser.add_argument("--production-file", required=True, type=Path)
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("question1_diff.json"),
        help="Path to write the diff report when not using --dry-run.",
    )
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--verbose", action="store_true")
    return parser.parse_args()


def main() -> int:
    """Run the CLI workflow and return a process exit code."""
    args = parse_args()
    logger = build_logger(verbose=args.verbose)

    try:
        result = resolve_configuration(
            staging_file=args.staging_file,
            production_file=args.production_file,
            logger=logger,
        )
    except FileNotFoundError as exc:
        logger.error("Source unavailable", extra={"extra": {"error": str(exc)}})
        return 2
    except Exception as exc:  # pragma: no cover - defensive fallback
        logger.error("Unhandled failure", extra={"extra": {"error": str(exc)}})
        return 1

    masked_report = result.masked()
    logger.info(
        "Diff report generated",
        extra={"extra": {"conflicts": len(masked_report["conflicts"])}},
    )

    output_payload = json.dumps(
        mask_sensitive_data(masked_report), indent=2, sort_keys=True
    )

    if args.dry_run:
        print(output_payload)
        logger.info("Dry run enabled; no files written")
        return 0

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(output_payload + "\n", encoding="utf-8")
    logger.info("Diff report saved", extra={"extra": {"output": str(args.output)}})
    print(f"Report written to {args.output}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
