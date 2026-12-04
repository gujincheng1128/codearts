"""Console entry point: CLI by default, --gui for the windowed interface."""

import sys

from .main import main

if __name__ == "__main__":
    if "--gui" in sys.argv[1:]:
        from .gui import run_gui

        sys.exit(run_gui())
    sys.exit(main())
