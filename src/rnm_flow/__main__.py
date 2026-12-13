"""Allow `python -m rnm_flow` execution without editable install."""

import sys
from .cli import main

if __name__ == "__main__":
    sys.exit(main())
