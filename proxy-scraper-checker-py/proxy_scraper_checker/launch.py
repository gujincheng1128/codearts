"""Entry point used by the EXE build: GUI by default, --cli for the console.

Absolute imports so PyInstaller can run this as a top-level frozen script.
"""

import sys


def main() -> int:
    argv = sys.argv[1:]
    if "--cli" in argv:
        argv.remove("--cli")
        sys.argv = [sys.argv[0]] + argv
        from proxy_scraper_checker.main import main as cli_main

        return cli_main()
    from proxy_scraper_checker.gui import run_gui

    return run_gui()


if __name__ == "__main__":
    sys.exit(main())
