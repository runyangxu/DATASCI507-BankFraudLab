"""Compatibility entry point for the initial artifact audit."""

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.data.audit import main


if __name__ == "__main__":
    main()
