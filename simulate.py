"""Run a simulated age.  Example: python simulate.py --cycles 10 --seed demo"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

from worldgod.cli import main  # noqa: E402

if __name__ == "__main__":
    main()
