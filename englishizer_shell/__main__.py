"""Entry point: ``python -m englishizer_shell`` (``pythonw`` on Windows)."""

import sys

from .app import main

if __name__ == "__main__":
    sys.exit(main())
