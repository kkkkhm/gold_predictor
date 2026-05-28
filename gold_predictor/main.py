from __future__ import annotations

import argparse
import logging
from pathlib import Path

from modules.pipeline import run_prediction


def run(output_path: str | None = None) -> str:
    """Run the full prediction pipeline and return a Markdown report."""
    return run_prediction(output_path=output_path)["report"]


def main() -> None:
    parser = argparse.ArgumentParser(description="Gold one-week trend predictor")
    parser.add_argument(
        "--output",
        default=str(Path("data") / "latest_report.md"),
        help="Markdown report output path. Use an empty string to skip saving.",
    )
    parser.add_argument("--verbose", action="store_true", help="Show data-source warning logs.")
    args = parser.parse_args()

    logging.basicConfig(
        level=logging.WARNING if args.verbose else logging.ERROR,
        format="%(levelname)s:%(name)s:%(message)s",
    )

    report = run(output_path=args.output or None)
    print(report)


if __name__ == "__main__":
    main()
