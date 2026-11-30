# SPDX-License-Identifier: MPL-2.0
"""Entry point of the packaged desktop app."""
import sys

from rx3lm.desktop.server import main

if __name__ == "__main__":
    sys.exit(main())
