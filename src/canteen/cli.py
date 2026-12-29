"""Command line: `canteen all`, or any single step by name."""

from __future__ import annotations

import argparse

from canteen.pipeline import STEPS, run


def main() -> None:
    parser = argparse.ArgumentParser(prog="canteen", description="Canteen demand pipeline")
    parser.add_argument("steps", nargs="+", choices=["all", *STEPS], help="steps to run, in order")
    args = parser.parse_args()
    run(list(STEPS) if "all" in args.steps else args.steps)


if __name__ == "__main__":
    main()
