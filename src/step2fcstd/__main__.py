"""``python -m step2fcstd``: same as the ``step2fcstd`` console script."""
import sys

from .cli import main

if __name__ == "__main__":
    sys.exit(main())
