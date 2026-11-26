"""Entry point for UniConverter.exe.

Opens the window (with any files passed in, e.g. from "Send to"),
or converts on the command line if --to is given.
"""

import multiprocessing

from uniconverter.cli import main

if __name__ == "__main__":
    # Needed in the packaged .exe: conversions run in a helper process, and this lets the
    # .exe start as that helper instead of opening a second window.
    multiprocessing.freeze_support()
    raise SystemExit(main())
