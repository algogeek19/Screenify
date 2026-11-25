"""Screenify entry point: python main.py"""

from __future__ import annotations

import sys


def main() -> int:
    try:
        from screenify.app import main as app_main
    except ModuleNotFoundError as exc:
        print(
            f"Missing dependency: {exc.name}. "
            "Install dependencies with: python -m pip install -r requirements.txt",
            file=sys.stderr,
        )
        return 1
    return app_main()


if __name__ == "__main__":
    sys.exit(main())
