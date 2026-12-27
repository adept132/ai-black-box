import sys

from ai_black_box.cli import main

if __name__ == "__main__":
    # PyInstaller ignores PYTHONUTF8. Keep redirected diagnostics readable in UTF-8.
    for stream in (sys.stdout, sys.stderr):
        if stream is not None and not stream.isatty():
            stream.reconfigure(encoding="utf-8")
    raise SystemExit(main())
