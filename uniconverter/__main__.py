"""Lets you run the app with `python -m uniconverter`."""

from uniconverter.cli import main

# The guard matters: conversions run in a helper process, which re-imports this module.
if __name__ == "__main__":
    raise SystemExit(main())
