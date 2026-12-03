"""SuperFlow entry point (kept at app/main.py so the build and CI paths stay the same)."""

import sys

from superflow.app import main

if __name__ == "__main__":
    sys.exit(main())
